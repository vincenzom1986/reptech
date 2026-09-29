import base64
import csv
import io
from datetime import datetime, timezone

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy.orm import sessionmaker

from app.api.deps import AuthCtx, get_current_user
from app.main import app
from app.models import Dataset, ReptechModel
from app.reptech import pipeline
from app.reptech.classifier import FakeReptechClassifier, apply_topic_rules, run_classification
from app.reptech.enrich import run_entities
from app.reptech.exclusions import run_exclusions
from app.reptech.interlocutions import run_interlocutions
from tests.reptech_helpers import ENTI, TEMATICO, add, upload

U = timezone.utc


def clf(it):
    return ("negativo", (), True) if "KO" in it.text_masked else ("positivo", (), False)


@pytest.fixture
def pid(client, db_engine, monkeypatch):
    from app.api import reptech_jobs
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    monkeypatch.setattr(pipeline, "CLASSIFIER_FACTORY", lambda: FakeReptechClassifier(clf))
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    S = sessionmaker(bind=db_engine)
    with S() as db:
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid, ENTI)
        upload(db, pid, TEMATICO, kind="tematico")
        add(db, pid, ds.id, "@bancaxyz conto bloccato KO", author="anna", external_id="A1",
            at=datetime(2026, 5, 4, 9, tzinfo=U))
        add(db, pid, ds.id, "@anna ci scriva in DM", author="bancaxyz", parent_external_id="A1",
            at=datetime(2026, 5, 4, 9, 45, tzinfo=U))
        add(db, pid, ds.id, "Banca ABC app OK", author="bruno", at=datetime(2026, 5, 6, 9, tzinfo=U))
        add(db, pid, ds.id, "Banca XYZ multata KO per truffa", author="Sole", channel="News", title="XYZ multata",
            at=datetime(2026, 5, 7, 9, tzinfo=U))
        run_entities(db, pid)
        run_exclusions(db, pid)
        run_classification(db, pid, FakeReptechClassifier(clf))
        apply_topic_rules(db, pid)
        run_interlocutions(db, pid)
    return pid


def xlsx(rows) -> bytes:
    wb = Workbook()
    for r in rows:
        wb.active.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def as_member(db_org_id):
    from app.models import User
    member = User(id=2, org_id=db_org_id, email="m@t.io", password_hash="x", name="M", role="member",
                  email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=member, org_id=db_org_id, role="member")


def test_supervisor_only(client, pid, db_org_id):
    as_member(db_org_id)
    P = f"/projects/{pid}/reptech"
    for method, path in (("get", "/models"), ("post", "/playground/analyze"), ("get", "/interchange/indicators"),
                         ("get", "/interchange/indicators/social/2026-05"), ("post", "/models/run")):
        kw = {"json": {"text": "x"}} if method == "post" else {}
        assert getattr(client, method)(P + path, **kw).status_code == 403, path
    assert client.get(P + "/home").status_code == 200


def test_playground_single_and_batch(client, pid):
    P = f"/projects/{pid}/reptech"
    r = client.post(P + "/playground/analyze", json={"text": "@bancaxyz truffa KO", "analysis": "all"}).json()
    assert (r["entity"], r["sentiment_class"], r["interlocution"], r["topic"]) == ("xyz", "negativo", True, "truffe")
    assert client.post(P + "/playground/analyze", json={"text": "x", "analysis": "boh"}).status_code == 422
    assert client.post(P + "/playground/analyze", json={"text": "x", "model_id": 999}).status_code == 422
    res = client.post(P + "/playground/batch", data={"analysis": "sentiment"},
                      files={"file": ("test.xlsx", xlsx([("testo",), ("KO!",), ("bene",)]), "application/octet-stream")})
    assert res.status_code == 200 and res.headers["x-rows"] == "2"
    assert 'test_risultati.xlsx' in res.headers["content-disposition"]
    rows = list(load_workbook(io.BytesIO(res.content)).active.iter_rows(values_only=True))
    assert [r[1] for r in rows[1:]] == ["negativo", "positivo"]
    bad = client.post(P + "/playground/batch", files={"file": ("x.xlsx", b"nope", "application/octet-stream")})
    assert bad.status_code == 422


def test_evaluate_and_bias_return_summary_and_file(client, pid):
    P = f"/projects/{pid}/reptech"
    ev = client.post(P + "/monitor/evaluate", files={"file": ("g.xlsx", xlsx([("testo", "sentiment"), ("KO", "negativo"),
                                                                                ("ok", "positivo")]), "x")}).json()
    assert ev["sentiment"]["macro_f1"] == 100.0 and ev["file"]["name"] == "valutazione.xlsx"
    assert load_workbook(io.BytesIO(base64.b64decode(ev["file"]["content_base64"]))).sheetnames == ["Risultati", "Metriche"]
    b = client.post(P + "/monitor/bias", data={"substitutes": "abc"},
                    files={"file": ("b.xlsx", xlsx([("testo",), ("Banca XYZ KO",)]), "x")}).json()
    assert b["modes"]["mascherato"]["changed_pct"] == 0.0 and b["substitutes"] == ["Banca ABC"]


def test_models_run_activate_and_model_filter(client, pid, db_engine):
    P = f"/projects/{pid}/reptech"
    models = client.get(P + "/models").json()
    assert [(m["version"], m["active"], m["predictions"]) for m in models] == [("fake@0", True, 3)]
    job = client.post(P + "/models/run", json={"backend": "lexicon"}).json()
    assert job["status"] == "done" and job["kind"] == "model_run" and job["classified"] == 3
    lex = next(m for m in client.get(P + "/models").json() if m["backend"] == "lexicon")
    assert not lex["active"]
    # RETR-001: stessa sezione, risultati di un altro modello
    s_act = client.get(P + "/social").json()["posts"]["sentiment"]
    s_lex = client.get(P + "/social", params={"model": lex["id"]}).json()["posts"]["sentiment"]
    assert s_act != s_lex
    assert client.get(P + "/social", params={"model": 999}).status_code == 422
    meta = client.get(P + "/filters-meta").json()["models"]
    assert {m["id"] for m in meta} == {models[0]["id"], lex["id"]}
    act = client.post(P + f"/models/{lex['id']}/activate").json()
    assert act["status"] == "done" and act["classified"] == 3
    assert next(m for m in client.get(P + "/models").json() if m["id"] == lex["id"])["active"]
    assert client.get(P + "/social").json()["posts"]["sentiment"] == s_lex        # cache svuotata a fine job


def test_models_run_busy_and_no_keys(client, pid, db_engine):
    from app.api import reptech_jobs
    P = f"/projects/{pid}/reptech"
    reptech_jobs._JOBS[pid] = {"status": "running"}
    assert client.post(P + "/models/run", json={"backend": "lexicon"}).status_code == 409
    reptech_jobs._JOBS.clear()
    assert client.post(P + "/models/run", json={"backend": "llm"}).status_code == 409   # org senza chiavi LLM


def test_interchange_indicator_files(client, pid):
    P = f"/projects/{pid}/reptech/interchange/indicators"
    lst = client.get(P).json()
    assert "2026-05" in lst["months"] and lst["current"] in lst["months"]
    x = client.get(P + "/social/2026-05")
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Indicatori", "Legenda", "Informazioni"]
    rows = list(wb["Indicatori"].iter_rows(values_only=True))
    head = rows[0]
    by = {r[0]: dict(zip(head, r)) for r in rows[1:]}
    assert set(by) == {"SISTEMA", "xyz", "abc", "pay"}
    assert (by["SISTEMA"]["post_utenti"], by["xyz"]["interlocuzioni"], by["xyz"]["esplicite_con_risposta_pct"]) == (2, 1, 100.0)
    assert by["xyz"]["tempo_medio_prima_risposta_min"] == 45.0 and by["pay"]["post_utenti"] == 0
    c = client.get(P + "/news/2026-05", params={"format": "csv"})
    assert c.headers["content-type"].startswith("text/csv") and c.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(c.content.decode("utf-8-sig")), delimiter=";"))
    news = {r[0]: dict(zip(rows[0], r)) for r in rows[1:]}
    assert news["xyz"]["articoli"] == "1" and news["xyz"]["articoli_tutela"] == "1"
    assert client.get(P + "/altro/2026-05").status_code == 404
    assert client.get(P + "/social/2026-13").status_code == 422
