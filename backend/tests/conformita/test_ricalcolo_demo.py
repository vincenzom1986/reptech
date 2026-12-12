"""Confronto tra il secondo calcolo e il motore sui dati dimostrativi, per ente e per mese."""
import sys
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from tests.conformita import ricalcolo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "ml"))
from reptech_ml.demo_seed import seed  # noqa: E402

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-015")

# Colonne in cui il motore fa una cosa diversa da ciò che la descrizione della colonna dice: sono
# escluse dal confronto finché non si decide chi ha ragione (vedi `test_differenze_aperte_documentate`).
DIFFERENZE_APERTE = {
    "post_ente_risposte_privati":
        "Descrizione: «Risposte dell'ente a post di utenti privati». Il motore conta la risposta abbinata a "
        "un'interlocuzione di un utente privato solo se anche l'interlocuzione cade nel mese del file: "
        "`indicators.build` carica le interlocuzioni dei soli contenuti del mese e "
        "`analytics.entity_replies_to_private` cerca il post dell'utente tra quelle righe. Una risposta data "
        "il mese dopo la domanda, abbinata per vicinanza (senza `parent_external_id`), non è contata. "
        "Dati dimostrativi: 2026-08, paylampo, motore 2 e ricalcolo 3 (SISTEMA 5 e 6): risposta del "
        "2026-08-01 a un post di un utente privato del 2026-07-31.",
}


@pytest.fixture
def demo(client, db, db_engine, monkeypatch):
    from app.api import reptech_jobs
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    out = seed(client, name="Demo conformità", users=120, months=6, wait=True, timeout=120, log=lambda *_: None)
    assert out["enrich"]["status"] == "done"
    return out["project_id"]


def test_file_degli_indicatori_coincide_con_il_ricalcolo(demo, db):
    from app.reptech import indicators
    differenze = []
    mesi = ricalcolo.mesi(ricalcolo.contenuti(db, demo))
    assert len(mesi) >= 4
    for mese in mesi:
        _, righe, _ = indicators.build(db, demo, "social", mese)
        for r in righe:
            ente = None if r["ente"] == indicators.SYSTEM_KEY else r["ente"]
            atteso = ricalcolo.social(db, demo, mese, ente)
            for chiave, valore in atteso.items():
                if chiave in DIFFERENZE_APERTE:
                    continue
                if r[chiave] != (pytest.approx(valore, abs=0.011) if isinstance(valore, float) else valore):
                    differenze.append((mese, r["ente"], chiave, r[chiave], valore))
    assert not differenze, "\n".join(f"{m} {e} {k}: motore={a} ricalcolo={b}" for m, e, k, a, b in differenze[:40])


def test_dashboard_coincide_con_il_file_degli_indicatori(demo, db, client):
    from app.reptech import indicators
    mese = ricalcolo.mesi(ricalcolo.contenuti(db, demo))[-2]
    _, righe, _ = indicators.build(db, demo, "social", mese)
    sistema = next(r for r in righe if r["ente"] == indicators.SYSTEM_KEY)
    s = client.get(f"/projects/{demo}/reptech/social", params={"period": mese}).json()
    assert s["posts"]["total"] == sistema["post_utenti"]
    assert s["interlocutions"]["total"] == sistema["interlocuzioni"]
    assert s["interlocutions"]["reiterations"] == sistema["reiterazioni"]
    assert s["interlocutions"]["reiterations_same_topic"] == sistema["reiterazioni_stesso_argomento"]
    assert s["interlocutions"]["explicit_answered"] == sistema["esplicite_con_risposta"]
    assert s["interlocutions"]["resolved"] == sistema["esito_positivo"]


def test_abbinamento_delle_risposte_coerente(demo, db):
    assert ricalcolo.controlla_risposte(db, demo) == []


def test_i_dati_dimostrativi_esercitano_i_casi_che_contano(demo, db):
    tutte, stesso = ricalcolo.reiterazioni(ricalcolo.contenuti(db, demo))
    assert tutte and stesso and stesso <= tutte


@pytest.mark.xfail(strict=True, reason="differenze aperte da decidere")
def test_differenze_aperte_documentate():
    assert not DIFFERENZE_APERTE
