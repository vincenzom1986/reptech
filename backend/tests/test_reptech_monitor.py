import io
from datetime import datetime, timezone

import pytest
from openpyxl import Workbook, load_workbook

from app.models import GeneralTopic, TopicModelRun
from app.reptech import monitor as mon
from app.reptech.classifier import FakeReptechClassifier
from tests.reptech_helpers import ENTI, TEMATICO, make_project, upload


@pytest.fixture
def pid(db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    upload(db, pid, TEMATICO, kind="tematico")
    return pid


def clf_fn(it):
    t = it.text_masked.lower()
    if "truff" in t:
        return ("fortemente negativo", (), True)
    if "grazie" in t:
        return ("positivo", (), False)
    return ("neutro", (), False)


def xlsx(rows) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_analyze_single_explains(db, pid):
    run = TopicModelRun(project_id=pid, status="done", model_version="fake")
    db.add(run)
    db.flush()
    db.add(GeneralTopic(project_id=pid, run_id=run.id, scope="post", topic_id=3, label="sms · truffa",
                        keywords=["sms", "truffa", "conto"], size=5))
    db.commit()
    fake = FakeReptechClassifier(clf_fn)
    [r] = mon.analyze(db, pid, [{"text": "@bancaxyz mi hanno truffato con un sms falso sul conto"}], fake)
    assert (r["entity"], r["mention_kind"], r["sentiment_class"], r["interlocution"]) == ("xyz", "explicit", "fortemente negativo", True)
    assert "[ENTE_TARGET]" in r["masked_text"] and "bancaxyz" not in r["masked_text"]
    assert fake.seen[0].text_masked == r["masked_text"]                             # l'LLM vede il testo mascherato
    assert r["topic"] == "truffe" and set(r["topic_evidence"]) >= {"truffato", "sms falso"}
    assert r["general_topic"]["id"] == 3 and set(r["general_topic"]["matched"]) >= {"sms", "conto"}
    assert r["sentiment_score"] == -1.0 and r["model"] == "fake@0"


def test_analyze_target_by_user_and_topic_only(db, pid):
    fake = FakeReptechClassifier(clf_fn)
    [r] = mon.analyze(db, pid, [{"text": "Banca XYZ e Banca ABC: grazie ABC", "target": "@banca_abc", "source": "news"}],
                      fake, analysis="topic")
    assert r["entity"] == "abc" and r["source_type"] == "news" and fake.seen == []   # topic: nessuna chiamata LLM
    assert "sentiment_class" not in r
    with pytest.raises(mon.InputError):
        mon.analyze(db, pid, [{"text": "x"}], fake, analysis="boh")


def test_batch_workbook_appends_result_columns(db, pid):
    content = xlsx([("Testo", "Ente", "Fonte"), ("@bancaxyz truffa!", None, "Twitter"), (None, None, None),
                    ("Grazie PayFast", "payfast", None)])
    data, n = mon.batch_workbook(db, pid, content, FakeReptechClassifier(clf_fn), analysis="sentiment")
    ws = load_workbook(io.BytesIO(data)).active
    rows = list(ws.iter_rows(values_only=True))
    assert n == 2
    assert rows[0] == ("Testo", "Ente", "Fonte", "sentiment_giudizio", "sentiment_score", "motivazione",
                       "sentiment_prima_del_tono")
    assert rows[1][3:5] == ("fortemente negativo", -1.0)
    assert rows[2][3] is None                                                         # riga vuota lasciata vuota
    assert rows[3][3:5] == ("positivo", 0.5)


def test_workbook_errors(db, pid):
    with pytest.raises(mon.InputError):
        mon.read_workbook(b"non un excel")
    with pytest.raises(mon.InputError):
        mon.read_workbook(xlsx([("Testo",)]))


def test_evaluate_metrics_and_points(db, pid):
    content = xlsx([("testo", "sentiment", "topic"),
                    ("@bancaxyz truffa subita", "fortemente negativo", "Truffe"),
                    ("@bancaxyz truffa sul conto", "negativo", "truffe"),
                    ("Banca ABC grazie", "positivo", "nessuno"),
                    ("Banca ABC app lenta", "negativo", "app")])
    data, s = mon.evaluate_workbook(db, pid, content, FakeReptechClassifier(clf_fn))
    se = s["sentiment"]
    # negativi aggregati: gold 3, previsti 2 (entrambi corretti) → P 100, R 66,7
    assert (se["n"], se["neg_precision"], se["neg_recall"]) == (4, 100.0, 66.7)
    assert se["points"]["neg_precision"] == 10 and se["points"]["neg_recall"] == 2
    to = s["topic"]
    # predetti: truffe, truffe, nessuno, app → tutti corretti
    assert (to["n"], to["misclassification"], to["unclassified"]) == (4, 0.0, 25.0)
    wb = load_workbook(io.BytesIO(data))
    assert wb.sheetnames == ["Risultati", "Metriche"]
    with pytest.raises(mon.InputError):
        mon.evaluate_workbook(db, pid, xlsx([("testo", "sentiment"), ("x", "arrabbiato")]), FakeReptechClassifier())
    with pytest.raises(mon.InputError):
        mon.evaluate_workbook(db, pid, xlsx([("testo", "altro"), ("x", "y")]), FakeReptechClassifier())


def test_bias_masking_neutralises_entity_name(db, pid):
    # modello "distorto": negativo quando legge il nome Banca XYZ
    biased = FakeReptechClassifier(lambda it: ("negativo", (), True) if "xyz" in it.text_masked.lower()
                                   else ("positivo", (), False))
    content = xlsx([("testo", "ente"), ("Banca XYZ ha cambiato le condizioni", "xyz"),
                    ("Nuove regole per Banca XYZ", None)])
    data, s = mon.bias_workbook(db, pid, content, biased, substitutes=["abc", "PayFast"])
    masked, raw = s["modes"]["mascherato"], s["modes"]["senza_maschera"]
    assert masked["changed_pct"] == 0.0 and all(b["mean_delta"] == 0 for b in masked["by_substitute"])
    assert raw["changed_pct"] == 100.0 and {b["substitute"] for b in raw["by_substitute"]} == {"Banca ABC", "PayFast"}
    assert raw["by_substitute"][0]["mean_delta"] == 1.0                               # negativo (-0,5) → positivo (+0,5)
    assert load_workbook(io.BytesIO(data)).sheetnames == ["Dettaglio", "Sintesi"]
    with pytest.raises(mon.InputError):
        mon.bias_workbook(db, pid, xlsx([("testo",), ("nessun ente qui",)]), biased)
