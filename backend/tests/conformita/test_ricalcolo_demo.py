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
DIFFERENZE_APERTE: dict[str, str] = {}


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
    mesi = ricalcolo.mesi(ricalcolo.contenuti(db, demo))
    # 2026-08: una risposta dell'ente a un'interlocuzione del 31 luglio (caso a cavallo di periodo)
    mese = "2026-08" if "2026-08" in mesi else mesi[-2]
    _, righe, _ = indicators.build(db, demo, "social", mese)
    sistema = next(r for r in righe if r["ente"] == indicators.SYSTEM_KEY)
    s = client.get(f"/projects/{demo}/reptech/social", params={"period": mese}).json()
    assert s["posts"]["total"] == sistema["post_utenti"]
    assert s["interlocutions"]["total"] == sistema["interlocuzioni"]
    assert s["interlocutions"]["reiterations"] == sistema["reiterazioni"]
    assert s["interlocutions"]["reiterations_same_topic"] == sistema["reiterazioni_stesso_argomento"]
    assert s["interlocutions"]["explicit_answered"] == sistema["esplicite_con_risposta"]
    assert s["interlocutions"]["explicit_answered_pct"] == sistema["esplicite_con_risposta_pct"]
    assert s["interlocutions"]["avg_first_response_minutes"] == sistema["tempo_medio_prima_risposta_min"]
    assert s["interlocutions"]["answered_pct"] == sistema["interlocuzioni_con_risposta_pct"]
    assert s["interlocutions"]["avg_first_response_minutes_all"] == sistema["tempo_medio_prima_risposta_tutte_min"]
    # la dashboard conta gli esiti positivi delle sole interlocuzioni con risposta
    assert s["interlocutions"]["resolved"] == sistema["esito_positivo_con_risposta"]
    assert s["interlocutions"]["resolved_all"] == sistema["esito_positivo"]
    assert s["interlocutions"]["resolved_pct"] == sistema["esito_positivo_pct"]
    assert s["entity_posts"]["replies_to_private"] == sistema["post_ente_risposte_privati"]
    assert s["entity_posts"]["to_users"] == sistema["post_ente_verso_utenti"]


def test_abbinamento_delle_risposte_coerente(demo, db):
    assert ricalcolo.controlla_risposte(db, demo) == []


def test_i_dati_dimostrativi_esercitano_i_casi_che_contano(demo, db):
    tutte, stesso = ricalcolo.reiterazioni(ricalcolo.contenuti(db, demo))
    assert tutte and stesso and stesso <= tutte
    # esito rilevato anche dove l'ente non ha risposto, e mai un tempo di risoluzione senza risposta
    from app.models import Interlocution
    senza = [i for i in db.query(Interlocution).filter(Interlocution.project_id == demo)
             if not i.response_mention_id]
    assert any(i.outcome for i in senza)
    assert all(i.outcome in (None, "positivo", "negativo") and i.resolution_minutes is None
               and not i.private_handoff for i in senza)


def test_differenze_aperte_documentate():
    assert not DIFFERENZE_APERTE
