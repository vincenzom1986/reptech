import pytest
from openpyxl import load_workbook

from reptech_ml.corpus import CorpusRecord
from reptech_ml.dictionaries import Topic
from reptech_ml.golden import (
    AnnotationError, Annotation, adjudication_sheet, agreement, cohen_kappa, disagreements, finalize,
    read_annotation_sheet, sample_golden, write_annotation_sheet, write_gold)
from reptech_ml.labels import SENTIMENT_CLASSES

TOPICS = [Topic("truffe", "Truffe", "", ("truffa",)), Topic("mutui", "Mutui", "", ("mutuo",))]
FN, N, NE, P, FP = SENTIMENT_CLASSES


def rec(i, src="post"):
    return CorpusRecord(uid=f"u{i:04d}", source_type=src, channel=None, lang=None, published_at=None,
                        author_pseudo=None, text=f"Banca XYZ {i}", text_masked=f"[ENTE_TARGET] {i}",
                        target_entity="x", mention_kind="implicit", tool_sentiment=None)


# --- campionamento -------------------------------------------------------------------------

def test_sample_golden_shares_extremes_and_no_contamination():
    recs = [rec(i, "post" if i % 2 else "news") for i in range(4000)]
    distilled = {r.uid: (FN if i % 10 in (0, 1) else SENTIMENT_CLASSES[(i % 3) + 1]) for i, r in enumerate(recs)}
    for r in recs[:200]:
        distilled[r.uid] = FP
    train = {r.uid for r in recs[1000:2000]}
    s = sample_golden(recs, distilled, 500, exclude_uids=train)
    assert len(s) == 500 and len({r.uid for r in s}) == 500
    assert sum(r.source_type == "post" for r in s) == 300
    assert not {r.uid for r in s} & train
    posts = [r for r in s if r.source_type == "post"]
    assert sum(distilled[r.uid] == FN for r in posts) >= round(300 * 0.12) - 1
    assert [r.uid for r in s] == [r.uid for r in sample_golden(recs, distilled, 500, exclude_uids=train)]


# --- fogli ---------------------------------------------------------------------------------

def _fill(path, values):
    wb = load_workbook(path)
    ws = wb["Annotazione"]
    for row in range(2, ws.max_row + 1):
        uid = ws.cell(row=row, column=1).value
        if uid in values:
            for col, v in zip((4, 5, 6, 7), values[uid]):
                ws.cell(row=row, column=col, value=v)
    wb.save(path)


def test_sheet_roundtrip_with_dropdowns(tmp_path):
    recs = [rec(1), rec(2, "news")]
    p = tmp_path / "a.xlsx"
    write_annotation_sheet(recs, TOPICS, p, "anna")
    wb = load_workbook(p)
    ws = wb["Annotazione"]
    assert len(ws.data_validations.dataValidation) == 4                  # sentiment, topic, interlocuzione, tono
    assert "Linee guida" in wb.sheetnames
    texts = {ws.cell(row=r, column=3).value for r in (2, 3)}
    assert texts == {"[ENTE_TARGET] 1", "[ENTE_TARGET] 2"}           # solo testo mascherato
    _fill(p, {"u0001": ("Negativo", "truffe", "mutui", "sì"), "u0002": ("neutro", "nessuno", None, None)})
    ann = read_annotation_sheet(p, TOPICS)
    assert ann["u0001"] == Annotation("u0001", N, "truffe", ("mutui",), True, "")
    assert ann["u0002"].interlocution is None and ann["u0002"].topic == "nessuno"


def test_sheet_errors_are_reported(tmp_path):
    p = tmp_path / "a.xlsx"
    write_annotation_sheet([rec(1), rec(2), rec(3)], TOPICS, p, "anna")
    _fill(p, {"u0001": ("arrabbiato", "truffe", None, "sì"), "u0002": ("neutro", "inventato", None, "no"),
              "u0003": ("neutro", "truffe", None, None)})
    with pytest.raises(AnnotationError) as exc:
        read_annotation_sheet(p, TOPICS)
    msg = str(exc.value)
    assert "3 righe" in msg and "sentiment" in msg and "topic" in msg and "interlocuzione" in msg


def test_order_differs_between_annotators(tmp_path):
    recs = [rec(i) for i in range(30)]
    write_annotation_sheet(recs, TOPICS, tmp_path / "a.xlsx", "anna")
    write_annotation_sheet(recs, TOPICS, tmp_path / "b.xlsx", "bruno")
    col = lambda p: [c.value for c in load_workbook(p)["Annotazione"]["A"][1:]]
    assert col(tmp_path / "a.xlsx") != col(tmp_path / "b.xlsx")
    assert sorted(col(tmp_path / "a.xlsx")) == sorted(col(tmp_path / "b.xlsx"))


# --- kappa ---------------------------------------------------------------------------------

def test_kappa_known_values():
    cats = list(SENTIMENT_CLASSES)
    assert cohen_kappa([N, P, NE], [N, P, NE], cats) == pytest.approx(1.0)
    # esempio classico 2x2: po=0.7, pe=0.5 → κ=0.4
    a = ["s"] * 5 + ["n"] * 5
    b = ["s"] * 4 + ["n"] + ["s"] * 2 + ["n"] * 3
    assert cohen_kappa(a, b, ["s", "n"]) == pytest.approx(0.4)


def test_quadratic_kappa_penalises_distance():
    cats = list(SENTIMENT_CLASSES)
    base = [FN, N, NE, P, FP] * 4
    near = [N, N, NE, P, P] * 4
    far = [FP, N, NE, P, FN] * 4
    assert cohen_kappa(base, near, cats, weights="quadratic") > cohen_kappa(base, far, cats, weights="quadratic")


def test_quadratic_kappa_matches_sklearn():
    sk = pytest.importorskip("sklearn.metrics")
    a = [FN, N, N, NE, NE, P, FP, N, NE, P, FN, P]
    b = [N, N, NE, NE, P, P, FP, FN, NE, NE, FN, FP]
    cats = list(SENTIMENT_CLASSES)
    assert cohen_kappa(a, b, cats, weights="quadratic") == pytest.approx(
        sk.cohen_kappa_score(a, b, labels=cats, weights="quadratic"))


# --- accordo, adjudicazione, split ---------------------------------------------------------

def A(u, s, t="truffe", inter=True):
    return Annotation(u, s, t, (), inter)


def test_agreement_adjudication_finalize(tmp_path):
    recs = {f"u{i:04d}": rec(i) for i in range(40)}
    a = {u: A(u, N) for u in recs}
    b = {u: A(u, N) for u in recs}
    b["u0001"] = A("u0001", NE)                      # disaccordo sentiment
    b["u0002"] = A("u0002", N, "mutui")              # disaccordo topic
    rep = agreement(a, b)
    assert rep["n"] == 40 and rep["sentiment_exact"] == pytest.approx(97.5)
    assert rep["sentiment_within_1"] == 100.0 and rep["confusion"][N][NE] == 1

    p = tmp_path / "adj.xlsx"
    assert adjudication_sheet(a, b, recs, TOPICS, p) == 2
    ws = load_workbook(p)["Annotazione"]
    assert ws.cell(row=1, column=9).value == "tono" and ws.cell(row=1, column=10).value == "proposta_A"

    adjudicated = {"u0001": A("u0001", NE)}          # u0002 non ancora deciso → escluso
    tune, test = finalize(a, b, adjudicated, recs, tune_size=30)
    all_uids = [x.uid for x in tune + test]
    assert len(all_uids) == len(set(all_uids)) == 39
    assert "u0002" not in all_uids
    assert {x.sentiment for x in tune + test if x.uid == "u0001"} == {NE}
    assert 27 <= len(tune) <= 33
    assert [x.uid for x in finalize(a, b, adjudicated, recs, tune_size=30)[0]] == [x.uid for x in tune]

    write_gold(test, tmp_path / "test.xlsx")
    hdr = [c.value for c in load_workbook(tmp_path / "test.xlsx")["gold"][1]]
    assert hdr[0] == "testo" and "sentiment_atteso" in hdr and "topic_atteso" in hdr


def test_cli_golden_end_to_end(tmp_path, capsys):
    import json as _json

    from reptech_ml.cli import main
    from reptech_ml.corpus import write_jsonl

    recs = [rec(i, "post") for i in range(12)]
    write_jsonl(recs, tmp_path / "sample.jsonl")
    (tmp_path / "tem.json").write_text(_json.dumps({"topics": [
        {"id": "truffe", "name": "Truffe", "keywords": ["truffa"]}]}), encoding="utf-8")
    common = ["--dict-tematico", str(tmp_path / "tem.json")]
    main(["golden", "sheets", "--sample", str(tmp_path / "sample.jsonl"), "--annotators", "a,b",
          "--out-dir", str(tmp_path)] + common)
    for who, sent in (("a", "negativo"), ("b", "negativo")):
        _fill(tmp_path / f"annotazione_{who}.xlsx", {r.uid: (sent, "truffe", None, "sì") for r in recs})
    capsys.readouterr()
    ab = ["--a", str(tmp_path / "annotazione_a.xlsx"), "--b", str(tmp_path / "annotazione_b.xlsx")]
    main(["golden", "agreement"] + ab + common)
    assert _json.loads(capsys.readouterr().out)["sentiment_exact"] == 100.0
    main(["golden", "finalize"] + ab + common + ["--sample", str(tmp_path / "sample.jsonl"),
                                                 "--tune-size", "8", "--out-dir", str(tmp_path / "gold")])
    assert _json.loads(capsys.readouterr().out) == {"tune": 8, "test": 4}


def test_tone_is_optional_and_validated(tmp_path):
    recs = [rec(i, "post") for i in range(3)]
    p = tmp_path / "a.xlsx"
    write_annotation_sheet(recs, TOPICS, p, "A")
    wb = load_workbook(p)
    ws = wb["Annotazione"]
    for r in range(2, 5):
        ws.cell(row=r, column=4, value="negativo")
        ws.cell(row=r, column=5, value="truffe")
        ws.cell(row=r, column=7, value="sì")
    ws.cell(row=2, column=9, value="Frustrazione")
    wb.save(p)
    got = read_annotation_sheet(p, TOPICS)
    assert sorted(x.tone or "" for x in got.values()) == ["", "", "frustrazione"]
    ws.cell(row=3, column=9, value="felicità")
    wb.save(p)
    with pytest.raises(AnnotationError, match="tono sconosciuto"):
        read_annotation_sheet(p, TOPICS)


def test_tone_agreement_and_gold_column(tmp_path):
    recs = {f"u{i:04d}": rec(i) for i in range(4)}
    a = {u: Annotation(u, N, "truffe", (), True, "", "rabbia") for u in recs}
    b = {u: Annotation(u, N, "truffe", (), True, "", "rabbia") for u in recs}
    b["u0001"] = Annotation("u0001", N, "truffe", (), True, "", "frustrazione")
    rep = agreement(a, b)
    assert rep["tone_n"] == 4 and rep["tone_exact"] == 75.0 and rep["tone_kappa"] is not None
    assert "u0001" in disagreements(a, b)
    tune, test = finalize(a, b, {}, recs, tune_size=0)
    write_gold(test, tmp_path / "g.xlsx")
    rows = list(load_workbook(tmp_path / "g.xlsx")["gold"].iter_rows(values_only=True))
    assert rows[0][-1] == "tono_atteso" and {r[-1] for r in rows[1:]} == {"rabbia"}
