"""Reportistica RepTech (RF-WEB-DASH-GEN-OBB-004): 4 report × PDF/XLSX/CSV."""
import io
from datetime import datetime, timezone

import pytest
from openpyxl import load_workbook
from sqlalchemy.orm import sessionmaker

from app.reptech import reports as rp
from app.reptech.classifier import FakeReptechClassifier, run_classification
from app.reptech.enrich import run_entities
from app.reptech.interlocutions import run_interlocutions
from tests.reptech_helpers import ENTI, TEMATICO, add, upload

U = timezone.utc


@pytest.fixture
def pid(client, db_engine):
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    S = sessionmaker(bind=db_engine)
    with S() as db:
        from app.models import Dataset
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid, ENTI)
        upload(db, pid, TEMATICO, kind="tematico")
        add(db, pid, ds.id, "@bancaxyz conto bloccato KO", author="anna", external_id="A1",
            at=datetime(2026, 5, 4, 9, tzinfo=U))
        add(db, pid, ds.id, "@anna ci scriva in DM", author="bancaxyz", external_id="R1", parent_external_id="A1",
            at=datetime(2026, 5, 4, 9, 45, tzinfo=U))
        add(db, pid, ds.id, "@bancaxyz grazie, tutto risolto", author="anna", parent_external_id="R1",
            at=datetime(2026, 5, 4, 13, tzinfo=U))
        add(db, pid, ds.id, "@banca_abc app bloccata KO", author="bruno", at=datetime(2026, 6, 1, 9, tzinfo=U))
        add(db, pid, ds.id, "Banca XYZ truffa ai clienti KO", author="Sole", channel="News", title="XYZ, truffa",
            at=datetime(2026, 6, 2, 9, tzinfo=U))
        add(db, pid, ds.id, "Banca ABC conto KO", author="Gazzetta", channel="News", title="ABC sotto accusa",
            at=datetime(2026, 6, 3, 9, tzinfo=U))
        add(db, pid, ds.id, "Banca ABC truffa KO", author="Corriere", channel="News", title="ABC ancora",
            at=datetime(2026, 6, 4, 9, tzinfo=U))
        run_entities(db, pid)
        run_classification(db, pid, FakeReptechClassifier(
            lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("positivo", (), False)))
        run_interlocutions(db, pid)
    return pid


def _get(client, pid, kind, fmt="xlsx", **params):
    return client.get(f"/projects/{pid}/reptech/reports/{kind}", params={"format": fmt, **params})


class _Sheets(dict):
    def __getitem__(self, prefix):        # i nomi dei fogli sono troncati a 28 caratteri
        return next(v for k, v in self.items() if prefix.startswith(k) or k.startswith(prefix))


def _sheets(content: bytes) -> dict[str, list[tuple]]:
    wb = load_workbook(io.BytesIO(content))
    return _Sheets({ws.title: [tuple(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets})


@pytest.mark.parametrize("kind,params", [("ente", {"entity": "xyz", "year": 2026}), ("tematico", {}),
                                         ("tematico", {"topics_": "truffe"}), ("periodico", {"period": "2026"}),
                                         ("classifica", {})])
@pytest.mark.parametrize("fmt,ctype,magic", [("pdf", "application/pdf", b"%PDF"),
                                             ("xlsx", "application/vnd.openxmlformats", b"PK"),
                                             ("csv", "text/csv", "﻿".encode())])
def test_every_report_every_format(client, pid, kind, params, fmt, ctype, magic):
    if "topics_" in params:
        params = {"topic": params["topics_"]}
    r = _get(client, pid, kind, fmt, **params)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith(ctype) and r.content.startswith(magic)
    assert f".{fmt}" in r.headers["content-disposition"] and "attachment" in r.headers["content-disposition"]


def test_entity_report_content(client, pid):
    sh = _sheets(_get(client, pid, "ente", entity="xyz", year=2026).content)
    assert sh["Report"][0][0] == rp.KIND_TITLES["ente"] and "Banca XYZ" in sh["Report"][1][0]
    social = dict(r[:2] for r in sh["Social media e interazioni digitali"][1:])
    assert social["Interlocuzioni"] == 1 and social["Interlocuzioni con risposta"] == 1
    # la risposta sposta in DM ma l'utente torna a dire "risolto" → esito positivo in 4 ore
    assert social["Esito positivo sulle interlocuzioni con risposta (%)"] == 100.0
    assert social["Tempo medio di risoluzione (min)"] == 240 and social["Interlocuzioni passate in privato (DM, e-mail, numero verde)"] == 1
    # risposta in DM alle 9:45 (intervento a 45 minuti), nessuna risoluzione dichiarata dall'ente,
    # «grazie, tutto risolto» dell'utente alle 13:00 (240 minuti dalle 9:00)
    assert social["Tempo medio di intervento (min)"] == 45
    assert social["Tempo medio di risoluzione dichiarata dall'ente (min)"] is None
    assert social["Tempo medio di conferma dell'utente (min)"] == 240
    news = dict(r[:2] for r in sh["News"][1:])
    assert news["Articoli"] == 1
    neg = sh["Contenuti più negativi"]
    assert neg[1][0] == "Data" and len(neg) == 4                        # titolo, intestazione, 2 contenuti
    # dati Banca: 3 anni (anno + 2 precedenti) anche senza statistiche
    bank = sh["Dati della Banca"]
    assert [r[0] for r in bank[2:5]] == ["2024", "2025", "2026"] and bank[5][0].startswith("Nota: Ottile")


def test_ranking_orders(client, pid):
    sh = _sheets(_get(client, pid, "classifica").content)
    by_il = [r[1] for r in sh["Ordinati per volume di interlo"][2:]]
    by_art = [r[1] for r in sh["Ordinati per articoli con sen"][2:]]
    assert by_il[:2] == ["Banca ABC", "Banca XYZ S.p.A."] or by_il[:2] == ["Banca XYZ S.p.A.", "Banca ABC"]
    assert by_art[0] == "Banca ABC" and by_art[-1] == "PayFast"         # 2 articoli negativi, poi 1, poi 0
    assert len(by_il) == 3                                              # anche gli enti senza contenuti


def test_thematic_topic_and_periodic(client, pid):
    sh = _sheets(_get(client, pid, "tematico", topic="truffe").content)
    assert sh["Report"][1][0] == "Truffe"
    conc = sh["Concentrazione per ente"]
    assert {r[0] for r in conc[2:]} == {"Banca XYZ S.p.A.", "Banca ABC"}
    sh = _sheets(_get(client, pid, "periodico", period="2026").content)
    mon = sh["Andamento mensile degli indica"]
    assert [r[0] for r in mon[2:]] == ["2026-05", "2026-06"]
    csv = _get(client, pid, "periodico", "csv", period="2026").content.decode("utf-8-sig")
    assert "## Andamento mensile degli indicatori" in csv and "periodo 2026" in csv


def test_errors(client, pid):
    assert _get(client, pid, "ente").status_code == 422                            # ente mancante
    assert _get(client, pid, "ente", entity="nessuno").status_code == 422
    assert _get(client, pid, "tematico", topic="boh").status_code == 422
    assert _get(client, pid, "altro").status_code == 422
    assert _get(client, pid, "classifica", "docx").status_code == 422
    assert _get(client, pid, "classifica", model=999).status_code == 422
    lst = client.post("/projects", json={"name": "L"}).json()["id"]
    assert _get(client, lst, "classifica").status_code == 409


def test_ranking_rows_pure_and_format():
    from types import SimpleNamespace as N
    rows = [N(target_entity="a", source_type="post", author_role="utente", is_interlocution=True, sentiment_class="negativo"),
            N(target_entity="a", source_type="news", author_role=None, is_interlocution=False, sentiment_class="neutro"),
            N(target_entity="b", source_type="news", author_role=None, is_interlocution=False, sentiment_class="negativo")]
    out = {x["entity"]: x for x in rp.ranking_rows(rows, {"c": {"name": "C"}})}
    assert (out["a"]["interlocutions"], out["a"]["interlocutions_negative"], out["a"]["articles_negative"]) == (1, 1, 0)
    assert out["b"]["articles_negative_pct"] == 100.0 and out["c"]["interlocutions"] == 0
    assert rp._fmt(1234.5) == "1.234,5" and rp._fmt(12000) == "12.000" and rp._fmt(None) == "-" and rp._fmt(0.0) == "0"


def test_pdf_custom_template(tmp_path):
    rep = rp.Report("classifica", "Titolo è", "Sottotitolo 😀 <b>", [("Filtri", "x & y")],
                    [rp.Section("Vuota", columns=["A", "Testo"], rows=[]), rp.Section("KV", kv=[("k", 1.5)], notes=["nota"])])
    pdf = rp.to_pdf(rep, {**rp.DEFAULT_TEMPLATE, "intestazione": "Banca - modello concordato",
                          "colore": "#003366", "logo": str(tmp_path / "manca.png")})
    assert pdf.startswith(b"%PDF") and len(pdf) > 1000
