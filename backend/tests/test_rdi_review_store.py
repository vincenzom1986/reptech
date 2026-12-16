"""Revisione dei casi incerti: modello dati, decisioni, registro, metodologia."""
from __future__ import annotations

import io
import json
import zipfile

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import RdiCorrection, RdiRun
from app.reptech import rdi_jobs as J

JUNK = {"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")}


def test_run_has_review_columns_and_corrections_are_unique(db, db_org_id):
    run = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    assert run.review is None and run.predictions is None
    run.review, run.predictions = {"version": 1, "tasks": {}}, {"ids": ["1"]}
    db.add(RdiCorrection(run_id=run.id, task="sentiment", post_id="1", value="negativo", confirmed_model=False))
    db.commit()
    db.refresh(run)
    assert run.review["version"] == 1 and run.predictions["ids"] == ["1"]
    db.add(RdiCorrection(run_id=run.id, task="sentiment", post_id="1", value="neutro"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    c = db.query(RdiCorrection).one()
    assert c.value == "negativo" and c.confirmed_model is False and c.created_at is not None


def test_alembic_has_a_single_head():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    assert ScriptDirectory.from_config(Config("alembic.ini")).get_heads() == ["f8a9b0c1d2e3"]   # valutazione per coppia contenuto-ente


def test_correction_records_who_decided(db, db_org_id):
    run = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    db.add(RdiCorrection(run_id=run.id, task="topic", post_id="7", value=["Carte"], decided_by="a@b.it"))
    db.commit()
    assert db.query(RdiCorrection).one().decided_by == "a@b.it"


def test_deleting_a_run_removes_its_corrections_also_on_sqlite(client, db, db_org_id):
    run = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    other = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    run.status = other.status = "done"
    db.add_all([RdiCorrection(run_id=run.id, task="sentiment", post_id="1", value="neutro"),
                RdiCorrection(run_id=run.id, task="topic", post_id="1", value=[]),
                RdiCorrection(run_id=other.id, task="sentiment", post_id="1", value="neutro")])
    db.commit()
    run_id, other_id = run.id, other.id
    assert client.delete(f"/rdi/runs/{run_id}").status_code == 204
    db.expire_all()
    assert db.query(RdiCorrection).filter_by(run_id=run_id).count() == 0
    assert db.query(RdiCorrection).filter_by(run_id=other_id).count() == 1
    assert db.get(RdiRun, run_id) is None


# --- validazione e applicazione delle correzioni (puro) ------------------------------------------

from app.reptech import rdi_review as RR  # noqa: E402
from app.reptech.core.rdi.taxonomy import load_taxonomy  # noqa: E402
from tests.test_rdi_product import TAX  # noqa: E402

PRED = {"ids": ["1", "2", "3"], "sentiment": ["positivo", "neutro", "negativo"],
        "topic": [["Carte"], [], ["Mutui", "Surroga"]], "tm_assign": [0, -1, 1],
        "tm_topics": [[0, "Carte e frodi", ["carta", "frode"]], [1, "Mutui", ["mutuo"]]], "llm_info": None}


def test_normalize_value_per_task():
    tax = load_taxonomy(TAX)
    assert RR.normalize_value("sentiment", "Negativo", tax=tax, tm_ids={0, 1}) == "negativo"
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("sentiment", 3, tax=tax, tm_ids={0, 1})
    assert RR.normalize_value("topic", ["surroga"], tax=tax, tm_ids=set()) == ["Mutui", "Surroga"]   # genitore aggiunto
    assert RR.normalize_value("topic", [], tax=tax, tm_ids=set()) == []
    with pytest.raises(RR.ReviewError, match="tassonomia"):
        RR.normalize_value("topic", ["Inesistente"], tax=tax, tm_ids=set())
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("topic", "Carte", tax=tax, tm_ids=set())
    assert RR.normalize_value("topic_modeling", -1, tax=tax, tm_ids={0, 1}) == -1
    assert RR.normalize_value("topic_modeling", 1, tax=tax, tm_ids={0, 1}) == 1
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("topic_modeling", 7, tax=tax, tm_ids={0, 1})
    with pytest.raises(RR.ReviewError):
        RR.normalize_value("topic_modeling", True, tax=tax, tm_ids={0, 1})


def test_more_than_five_topics_is_rejected():
    tax = load_taxonomy(json.dumps([{"nome": f"T{i}", "parent_is_a": None, "propagazione": False}
                                    for i in range(7)]).encode())
    with pytest.raises(RR.ReviewError, match="5"):
        RR.normalize_value("topic", [f"T{i}" for i in range(6)], tax=tax, tm_ids=set())


def test_model_value_apply_and_format():
    assert RR.model_value(PRED, "topic", 2) == ["Mutui", "Surroga"]
    assert RR.model_value(PRED, "topic_modeling", 1) == -1
    sent, top, tm = RR.apply_corrections(PRED, {("sentiment", "2"): "negativo", ("topic", "2"): ["Carte"],
                                                ("topic_modeling", "2"): 0, ("sentiment", "zzz"): "neutro"})
    assert sent == ["positivo", "negativo", "negativo"] and top[1] == ["Carte"] and tm == [0, 0, 1]
    assert PRED["sentiment"][1] == "neutro"                          # gli output del modello non cambiano
    names = {"0": "Carte e frodi"}
    assert RR.fmt_value("topic", [], names) == "nessun topic"
    assert RR.fmt_value("topic", ["Mutui", "Surroga"], names) == "Mutui | Surroga"
    assert RR.fmt_value("topic_modeling", -1, names) == "-1 · outlier"
    assert RR.fmt_value("topic_modeling", 0, names) == "0 · Carte e frodi"
    assert RR.fmt_value("sentiment", "neutro", names) == "neutro"


DUP = {"ids": ["1", "2", "1"], "sentiment": ["positivo", "neutro", "negativo"],
       "topic": [["Carte"], [], ["Mutui"]], "tm_assign": [0, -1, 1],
       "tm_topics": [[0, "Carte e frodi", ["carta"]], [1, "Mutui", ["mutuo"]]], "llm_info": None}


def test_repeated_post_id_correction_applies_to_every_row():
    sent, top, tm = RR.apply_corrections(DUP, {("sentiment", "1"): "neutro", ("topic", "1"): ["Surroga"],
                                               ("topic_modeling", "1"): -1})
    assert sent == ["neutro", "neutro", "neutro"]
    assert top == [["Surroga"], [], ["Surroga"]]
    assert tm == [-1, -1, -1]


def test_repeated_post_id_confirmed_and_log_use_the_first_row(db, db_org_id):
    run = _reviewed_run(db, db_org_id)
    run.predictions = dict(DUP)
    db.commit()
    assert RR.save_decision(db, run, "sentiment", "1", "positivo", None, None).confirmed_model is True   # prima riga
    c = RR.save_decision(db, run, "sentiment", "1", "negativo", None, None)                             # = ultima riga
    assert c.confirmed_model is False
    log = RR.corrections_log(db, run)
    assert [(r["post_id"], r["model"], r["value"]) for r in log] == [("1", "positivo", "negativo")]


# --- decisioni nel DB, casi da rivedere, registro --------------------------------------------------

def _case(i: int, pid: str, model, task: str) -> dict:
    return {"index": i, "post_id": pid, "text": f"testo {pid}", "model": model, "uncertainty": 0.9,
            "disagreement": False, "reasons": ["margine"], "evidence": {}}


def _reviewed_run(db, org_id):
    """Giro «done» con revisione finta (niente modelli: veloce)."""
    run = J.create_run(db, org_id, files={"train": ("a", b"x"), "test": ("b", b"y"),
                                          "taxonomy": ("tassonomia.json", TAX)},
                       overrides=None, label="prova", user=None)
    run.status = "done"
    run.predictions = dict(PRED)
    run.review = {"version": 1, "params": {}, "rationale": {"status": "off"}, "tasks": {
        "sentiment": {"criterion": "c1", "found": 2, "cases": [_case(1, "2", "neutro", "sentiment"),
                                                               _case(0, "1", "positivo", "sentiment")]},
        "topic": {"criterion": "c2", "found": 1, "cases": [_case(1, "2", [], "topic")]},
        "topic_modeling": {"criterion": "c3", "found": 1, "cases": [_case(1, "2", -1, "topic_modeling")]}}}
    db.commit()
    return run


def test_save_confirm_replace_and_delete(db, db_org_id):
    run = _reviewed_run(db, db_org_id)
    c = RR.save_decision(db, run, "sentiment", "2", "negativo", " troppo dubbio ", "a@b.it")
    assert c.value == "negativo" and c.confirmed_model is False and c.note == "troppo dubbio"
    assert c.decided_by == "a@b.it"
    c = RR.save_decision(db, run, "sentiment", "2", "neutro", None, "a@b.it")      # sostituisce
    assert c.confirmed_model is True and db.query(RdiCorrection).count() == 1
    RR.save_decision(db, run, "topic", "2", ["Surroga"], None, None)
    assert db.query(RdiCorrection).filter_by(task="topic").one().value == ["Mutui", "Surroga"]
    assert RR.counts(db, run) == {"sentiment": {"cases": 2, "reviewed": 1, "corrected": 0},
                                  "topic": {"cases": 1, "reviewed": 1, "corrected": 1},
                                  "topic_modeling": {"cases": 1, "reviewed": 0, "corrected": 0}}
    assert RR.delete_decision(db, run, "topic", "2") is True
    assert RR.delete_decision(db, run, "topic", "2") is False


def test_save_rejects_unknown_post_old_and_running_runs(db, db_org_id):
    run = _reviewed_run(db, db_org_id)
    with pytest.raises(RR.ReviewError, match="non presente"):
        RR.save_decision(db, run, "sentiment", "999", "neutro", None, None)
    with pytest.raises(RR.ReviewError):
        RR.save_decision(db, run, "boh", "1", "neutro", None, None)
    run.status = "running"
    with pytest.raises(RR.ReviewConflict):
        RR.save_decision(db, run, "sentiment", "1", "neutro", None, None)
    run.status, run.review = "done", None
    with pytest.raises(RR.ReviewConflict, match="rilancialo"):
        RR.save_decision(db, run, "sentiment", "1", "neutro", None, None)


def test_review_payload_options_and_corrections_log(db, db_org_id):
    run = _reviewed_run(db, db_org_id)
    RR.save_decision(db, run, "sentiment", "2", "negativo", "ironico", "a@b.it")
    RR.save_decision(db, run, "sentiment", "1", "positivo", None, "a@b.it")          # conferma
    RR.save_decision(db, run, "topic_modeling", "2", 1, None, "a@b.it")
    p = RR.review_payload(db, run, "sentiment")
    assert p["available"] is True and p["criterion"] == "c1" and p["found"] == 2
    assert [c["post_id"] for c in p["cases"]] == ["2", "1"]
    assert p["cases"][0]["decision"]["value"] == "negativo" and p["cases"][0]["decision"]["note"] == "ironico"
    assert p["cases"][0]["decision"]["decided_by"] == "a@b.it"
    assert p["cases"][1]["decision"]["confirmed_model"] is True
    assert [o["value"] for o in p["options"]] == ["negativo", "neutro", "positivo"]
    assert p["counts"]["sentiment"]["reviewed"] == 2
    tm = RR.review_payload(db, run, "topic_modeling")["options"]
    assert [o["value"] for o in tm] == [0, 1, -1] and tm[0]["label"] == "0 · Carte e frodi"
    tp = RR.review_payload(db, run, "topic")["options"]
    assert {"value": "Surroga", "label": "Surroga", "parent": "Mutui", "propagate": True} in tp
    log = RR.corrections_log(db, run)
    assert [(r["task"], r["post_id"]) for r in log] == [("sentiment", "2"), ("topic_modeling", "2")]
    assert log[0]["model_label"] == "neutro" and log[0]["value_label"] == "negativo"
    assert log[0]["text"] == "testo 2" and log[1]["value_label"] == "1 · Mutui"
    assert log[0]["decided_by"] == "a@b.it"
    run.review = None
    old = RR.review_payload(db, run, "sentiment")
    assert old["available"] is False and "rilancialo" in old["message"] and old["cases"] == []


# --- metodologia: sezione «Revisione umana» ---------------------------------------------------------

RV_DOC = {"version": "corrected",
          "tasks": {"sentiment": {"label": "Task 1 — sentiment", "criterion": "margine sotto 0.15", "found": 12,
                                  "reviewed": 5, "corrected": 2},
                    "topic": {"label": "Task 2 — topic analysis", "criterion": "banda", "found": 3, "reviewed": 0,
                              "corrected": 0}},
          "rows": [{"task_label": "Task 1 — sentiment", "post_id": "p|1", "model_label": "neutro",
                    "value_label": "negativo", "note": "ironico", "decided_by": "a@b.it",
                    "created_at": "2026-12-17T10:00"}]}


def test_review_section_corrected_and_model():
    from app.reptech.core.rdi.methodology import review_section
    md = review_section(RV_DOC)
    assert md.startswith("## Revisione umana") and "con correzioni" in md
    assert "margine sotto 0.15" in md and "| 12 | 5 | 2 |" in md
    assert "p/1" in md and "ironico" in md and "a@b.it" in md     # «|» non spezza la tabella
    assert "10 post fra i casi incerti non rivisti" in md and "rimasti come deciso dai modelli" in md
    model = review_section({**RV_DOC, "version": "model", "rows": []})
    assert "solo modello" in model and "Non ci sono correzioni" in model and "Registro" not in model


def test_render_puts_review_before_section_7():
    from app.reptech.core.rdi.methodology import render
    rep = {"tasks": {}, "config": {"embedding_model": None, "seed": 1}, "environment": {}, "started_at": 0,
           "seconds": 1, "validation": [], "inputs": {}, "log": [],
           "data": {"train": {"righe": 1, "colonne": "x", "sentiment": {}, "senza_topic": 0, "avvisi": []},
                    "test": {"righe": 1, "colonne": "x", "avvisi": []}},
           "taxonomy": {"topic": 1, "macro_topic": 1, "specificazioni": 0, "con_propagazione": 0, "avvisi": []}}
    md = render(rep, review=RV_DOC)
    assert md.index("## Revisione umana") < md.index("## Controlli sui file consegnati (§7)")
    assert "## Revisione umana" not in render(rep)


# --- consegna rigenerata -------------------------------------------------------------------------

def _golden() -> bytes:
    rows = ['"id";"sentiment";"topic"']
    for i in range(30):
        rows.append(f'"t{i}";"{["negativo", "positivo", "neutro"][i % 3]}";"{["Mutui|Surroga", "Carte", ""][i % 3]}"')
    return ("\n".join(rows) + "\n").encode()


def _real_run(db, db_engine, org_id, *, llm=None, overrides=None):
    """Giro vero con i motori locali (scikit-learn), soglie larghe per avere casi in tutti i task."""
    pytest.importorskip("sklearn")
    from sqlalchemy.orm import sessionmaker
    from tests.test_rdi_product import LOCAL_ONLY, _test, _train
    run = J.create_run(db, org_id, files={"train": ("train.csv", _train()), "test": ("test.csv", _test()),
                                          "taxonomy": ("tassonomia.json", TAX), "golden": ("golden.csv", _golden())},
                       overrides={**LOCAL_ONLY, "review_margin": 50, "review_band": 50, "review_tm_sim": 100,
                                  **(overrides or {})},
                       label=None, user=None)
    J.claim_next(db)
    assert J.process(sessionmaker(bind=db_engine), run.id, llm=llm) == "done"
    db.refresh(run)
    return run


def test_delivery_model_is_byte_identical_and_corrected_applies_decisions(db, db_engine, db_org_id):
    from app.reptech.core.rdi import writer as W
    from app.reptech.core.rdi.methodology import review_section
    run = _real_run(db, db_engine, db_org_id)
    assert RR.has_review(run) and run.review["tasks"]["sentiment"]["found"] > 0
    original = RR.original_files(run)
    model = RR.build_delivery(db, run, "model")
    for name in (W.CLASSIFICATION_FILE, W.ASSIGNMENTS_FILE, W.TOPICS_FILE):
        assert model.files[name] == original[name], name
    assert all(v["ok"] for v in model.validation)
    md = model.files["metodologia.md"].decode()
    assert "## Revisione umana" in md and "solo modello" in md
    # la metodologia «solo modello» è quella del giro con in più la sezione della revisione
    section = review_section(RR.review_doc(db, run, "model")) + "\n"
    assert md.replace(section, "") == original["metodologia.md"].decode()

    i0 = run.predictions["ids"].index("t0")
    new = "positivo" if run.predictions["sentiment"][i0] != "positivo" else "negativo"
    RR.save_decision(db, run, "sentiment", "t0", new, "verificato a mano", "a@b.it")
    RR.save_decision(db, run, "topic_modeling", "t1", -1, None, "a@b.it")
    RR.save_decision(db, run, "topic", "t2", ["Surroga"], None, "a@b.it")      # il genitore si aggiunge
    i3 = run.predictions["ids"].index("t3")
    RR.save_decision(db, run, "sentiment", "t3", run.predictions["sentiment"][i3], None, "a@b.it")   # conferma
    corr = RR.build_delivery(db, run, "corrected")
    csv = corr.files[W.CLASSIFICATION_FILE].decode()
    assert f'"t0";"{new}";' in csv and csv != original[W.CLASSIFICATION_FILE].decode()
    assert '"t2";' in csv and csv.split('"t2";', 1)[1].split("\n", 1)[0].endswith('"Mutui|Surroga"')
    assert '"t1";"-1"' in corr.files[W.ASSIGNMENTS_FILE].decode()
    assert corr.files[W.TOPICS_FILE] == original[W.TOPICS_FILE]
    assert all(v["ok"] for v in corr.validation), corr.validation
    md = corr.files["metodologia.md"].decode()
    assert "con correzioni" in md and "verificato a mano" in md and "t0" in md
    assert "| t3 |" not in md                                            # la conferma non è una correzione
    assert corr.files["metodologia.pdf"].startswith(b"%PDF")
    assert corr.golden is not None and "sentiment_punti" in corr.golden
    assert corr.files["report.json"] == original["report.json"]          # il report del modello non cambia
    assert RR.build_delivery(db, run, "model").files[W.CLASSIFICATION_FILE] == original[W.CLASSIFICATION_FILE]
    names = zipfile.ZipFile(io.BytesIO(RR.zip_files(corr.files))).namelist()
    assert names == sorted(corr.files)


def test_delivery_of_an_old_run_is_the_original_zip(db, db_engine, db_org_id):
    run = _real_run(db, db_engine, db_org_id)
    run.review = run.predictions = None
    db.commit()
    d = RR.build_delivery(db, run, "corrected")
    assert d.files == RR.original_files(run)
    assert d.validation and all("file" in v for v in d.validation)
    with pytest.raises(RR.ReviewError):
        RR.build_delivery(db, run, "boh")


def _section(md: str, head: str) -> str:
    start = md.index(head)
    end = md.find("\n## ", start + 1)
    return md[start:] if end == -1 else md[start:end]        # -1: è l'ultima sezione


def test_regenerated_methodology_keeps_the_llm_section_of_the_run(db, db_engine, db_org_id):
    """Le istruzioni date all'LLM restano nella metodologia rigenerata, uguali a quelle del giro."""
    pytest.importorskip("sklearn")
    from app.reptech.core.rdi.llm import LLMEngine
    from tests.test_rdi_review_core import EchoLLM
    llm = LLMEngine("fake/m", EchoLLM(), batch_size=10, concurrency=2)
    run = _real_run(db, db_engine, db_org_id, llm=llm,
                    overrides={"sentiment_engine": "auto", "topic_engine": "auto"})
    original = RR.original_files(run)["metodologia.md"].decode()
    head = "## Modello linguistico"
    assert "### Istruzioni date al modello" in _section(original, head)
    RR.save_decision(db, run, "sentiment", "t0", "neutro" if run.predictions["sentiment"][0] != "neutro"
                     else "negativo", None, None)
    report = json.loads(RR.original_files(run)["report.json"])
    assert "ironia" in report["modello_linguistico"]["prompts"]["sentiment"]      # testi completi nel report
    for version in ("corrected", "model"):
        md = RR.build_delivery(db, run, version).files["metodologia.md"].decode()
        assert _section(md, head) == _section(original, head), version


def test_review_doc_counts_only_flagged_cases_as_reviewed(db, db_org_id):
    from app.reptech.core.rdi.methodology import review_section
    run = _reviewed_run(db, db_org_id)
    run.review = {**run.review, "tasks": {**run.review["tasks"],
                                          "sentiment": {**run.review["tasks"]["sentiment"], "found": 5}}}  # 2 tenuti
    db.commit()
    RR.save_decision(db, run, "sentiment", "2", "negativo", None, "a@b.it")      # caso incerto, corretto
    RR.save_decision(db, run, "sentiment", "1", "positivo", None, "a@b.it")      # caso incerto, confermato
    RR.save_decision(db, run, "sentiment", "3", "neutro", None, "a@b.it")        # post non segnalato
    doc = RR.review_doc(db, run, "corrected")
    s = doc["tasks"]["sentiment"]
    assert (s["found"], s["reviewed"], s["corrected"], s["others"]) == (5, 2, 1, 1)
    md = review_section(doc)
    assert "decisioni su altri post" in md and "| 5 | 2 | 1 | 1 |" in md
    assert "5 post fra i casi incerti non rivisti" in md               # 3 sentiment + 1 topic + 1 topic modeling
    model = RR.review_doc(db, run, "model")["tasks"]["sentiment"]
    assert (model["reviewed"], model["corrected"], model["others"]) == (0, 0, 0)


def test_corrected_methodology_numbers_follow_the_corrections(db, db_engine, db_org_id):
    import re
    run = _real_run(db, db_engine, db_org_id)
    pred = run.predictions
    assert pred["tm_topics"], "serve almeno un topic"
    i = next((k for k, a in enumerate(pred["tm_assign"]) if a == -1), 0)
    pid, before = pred["ids"][i], pred["tm_assign"][i]
    target = int(pred["tm_topics"][0][0]) if before == -1 else -1    # fuori da -1 se possibile, altrimenti dentro
    delta = -1 if before == -1 else 1
    outlier0 = pred["tm_assign"].count(-1)
    j = next(k for k, t in enumerate(pred["topic"]) if t)              # un post con topic → nessun topic
    RR.save_decision(db, run, "topic_modeling", pid, target, None, None)
    RR.save_decision(db, run, "topic", pred["ids"][j], [], None, None)

    def outlier(md):
        return int(re.search(r"fuori da ogni topic \(`-1`\) sono (\d+)", md).group(1))

    def no_topic(md):
        return int(re.search(r"Nel test (\d+) post sono senza topic", md).group(1))

    model = RR.build_delivery(db, run, "model").files["metodologia.md"].decode()
    corr = RR.build_delivery(db, run, "corrected").files["metodologia.md"].decode()
    assert outlier(model) == outlier0 and outlier(corr) == outlier0 + delta
    assert no_topic(corr) == no_topic(model) + 1
    tid = target if target != -1 else before
    report = json.loads(RR.original_files(run)["report.json"])
    docs = {int(x["topic_id"]): x["documenti"] for x in report["tasks"]["topic_modeling"]["topic"]}
    row = re.search(rf"^\| {tid} \| [^|]* \| (\d+) \|", corr, re.M)
    assert int(row.group(1)) == docs[tid] - delta


def test_concurrent_insert_of_the_same_decision_is_retried(db, db_org_id, monkeypatch):
    """Un'altra persona salva lo stesso caso fra la lettura e la scrittura: si riprova e vince l'ultima."""
    run = _reviewed_run(db, db_org_id)
    RR.save_decision(db, run, "sentiment", "2", "negativo", None, "a@b.it")
    real, seen = db.query, []

    class _Missing:                                    # la prima lettura non vede la riga dell'altra persona
        def filter_by(self, **_):
            return self
        populate_existing = with_for_update = filter_by

        def first(self):
            return None

    def query(*a, **k):
        if a and a[0] is RdiCorrection and not seen:
            seen.append(1)
            return _Missing()
        return real(*a, **k)
    monkeypatch.setattr(db, "query", query)
    c = RR.save_decision(db, run, "sentiment", "2", "positivo", None, "c@d.it")
    assert seen and c.value == "positivo" and c.decided_by == "c@d.it"
    monkeypatch.undo()
    assert db.query(RdiCorrection).count() == 1 and run.status == "done"


def test_pdf_failure_in_delivery_is_logged(db, db_engine, db_org_id, monkeypatch, caplog):
    import logging
    from app.reptech.core.rdi import pdf as P
    run = _real_run(db, db_engine, db_org_id)

    def boom(*a, **k):
        raise RuntimeError("reportlab rotto")
    monkeypatch.setattr(P, "markdown_to_pdf", boom)
    with caplog.at_level(logging.ERROR, logger="app.reptech.rdi_review"):
        d = RR.build_delivery(db, run, "model")
    assert "metodologia.pdf" not in d.files and "metodologia.md" in d.files
    rec = [r for r in caplog.records if r.name == "app.reptech.rdi_review"]
    assert rec and rec[0].exc_info and "reportlab rotto" in str(rec[0].exc_info[1])


def test_empty_topic_modeling_list_says_why(db, db_org_id):
    """Con NMF nessun post resta fuori dai gruppi: la lista vuota va spiegata, non lasciata muta."""
    from app.reptech import rdi_review as R
    run = J.create_run(db, db_org_id, files=JUNK, overrides=None, label=None, user=None)
    run.status = "done"
    empty = {"criterion": "c", "found": 0, "cases": []}
    run.review = {"version": 1, "tasks": {t: dict(empty) for t in R.TASKS}}
    run.predictions = {"ids": ["1", "2"], "sentiment": ["neutro"] * 2, "topic": [[], []], "tm_assign": [0, 0],
                       "tm_topics": [[0, "Mutui", ["mutuo"]]]}
    db.commit()
    assert "ogni post in un gruppo" in R.review_payload(db, run, "topic_modeling")["message"]
    assert R.review_payload(db, run, "sentiment")["message"] is None
    run.predictions = {**run.predictions, "tm_assign": [0, -1]}
    db.commit()
    assert R.review_payload(db, run, "topic_modeling")["message"] is None
