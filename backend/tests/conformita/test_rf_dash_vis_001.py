"""Vista annuale: per ogni ente post e interlocuzioni dell'anno accanto ai dati della Banca.

Definizione di «post» allineata a `analytics.social` (`posts.total`): contenuto non news (canale
social) scritto da un utente, cioè non dall'account dell'ente; i commenti e le risposte degli utenti
sono post come gli altri; sono esclusi spam, duplicati e contenuti fuori dal perimetro (filtri di
`analytics.fetch_rows`). «Interlocuzioni» = post degli utenti con `is_interlocution`.
Valori attesi calcolati a mano."""
from datetime import datetime, timezone

import pytest

from app.reptech import analytics as ra
from app.reptech.annual import annual, year_block
from tests.conformita.scenari import articolo, riga

pytestmark = pytest.mark.requisito("RF-WEB-DASH-VIS-OBB-001")
U = timezone.utc
META = {"xyz": {"name": "Banca XYZ", "category": "banca"}, "pay": {"name": "PayFast", "category": "ip"}}


def _blocco():
    righe = [riga(1, interlocuzione=True), riga(2, interlocuzione=True), riga(3),
             riga(4, padre="t1", interlocuzione=True),          # risposta di un utente: è un post
             riga(5, ruolo="ente"),                             # account dell'ente: non è un post
             riga(6, tipo="news"), articolo(7),                 # articoli: non sono post
             riga(8, ente="pay", interlocuzione=True)]
    stats = {"xyz": {"rapporti": 400_000, "reclami": 12}}
    return {e["entity"]: e for e in year_block(righe, stats, META, ["pay", "xyz"])["entities"]}


def test_post_e_interlocuzioni_dell_ente():
    """xyz: 4 post degli utenti (anche la risposta), 3 interlocuzioni; il post dell'ente e gli articoli no."""
    e = _blocco()["xyz"]
    assert (e["posts"], e["interlocutions"]) == (4, 3)


def test_dati_della_banca_e_valori_ogni_100mila_rapporti():
    """Accanto ai conteggi: rapporti della Banca e valori ogni 100.000 rapporti (4 e 3 su 400.000 → 1,0 e 0,75)."""
    e = _blocco()["xyz"]
    assert (e["has_stats"], e["rapporti"], e["reclami"]) == (True, 400_000, 12)
    assert (e["posts_100k"], e["interlocutions_100k"], e["reclami_100k"]) == (1.0, 0.75, 3.0)


def test_ente_senza_dati_della_banca():
    """pay non ha dati della Banca: `has_stats` falso, conteggi presenti, valori /100k assenti."""
    e = _blocco()["pay"]
    assert (e["has_stats"], e["posts"], e["interlocutions"]) == (False, 1, 1)
    assert (e["rapporti"], e["posts_100k"], e["interlocutions_100k"], e["reclami_100k"]) == (None, None, None, None)


# --- su database: stessi conteggi della pagina Social per lo stesso anno ---------------------------

ENTI = {"anno_riferimento": 2025, "entities": [
    {"id": "xyz", "denominazione": "Banca XYZ", "account": {"x": ["bancaxyz"]}, "classificazione": "banca",
     "statistiche": {"2025": {"reclami": 100, "esposti": 10, "ricorsi_abf": 4, "rapporti": 1_000_000}}},
    {"id": "abc", "denominazione": "Banca ABC", "account": {"x": ["banca_abc"]}, "classificazione": "banca",
     "statistiche": {"2025": {"reclami": 30, "esposti": 1, "ricorsi_abf": 1, "rapporti": 200_000}}},
    {"id": "pay", "denominazione": "PayFast", "keyword": ["payfast"], "classificazione": "istituto di pagamento"},
]}


@pytest.fixture
def progetto(db, db_org_id):
    """2025: xyz 4 post «KO» (interlocuzioni) + 1 «tutto ok», più uno spam, un duplicato e un post
    dell'account dell'ente; abc 1 «KO»; pay 1 «KO». 2024: xyz 1 «KO»."""
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    upload(db, pid, TEMATICO, kind="tematico")
    for i in range(4):
        add(db, pid, ds, "@bancaxyz KO conto bloccato", author=f"u{i}", at=datetime(2025, 3, 1 + i, tzinfo=U))
    add(db, pid, ds, "@bancaxyz tutto ok", author="u9", at=datetime(2025, 4, 1, tzinfo=U))
    add(db, pid, ds, "@bancaxyz KO spam", author="s1", at=datetime(2025, 4, 2, tzinfo=U), spam=True)
    add(db, pid, ds, "@bancaxyz KO copia", author="d1", at=datetime(2025, 4, 3, tzinfo=U), is_duplicate=True)
    add(db, pid, ds, "@u0 ci scriva in privato", author="bancaxyz", at=datetime(2025, 3, 1, 10, tzinfo=U))
    add(db, pid, ds, "@banca_abc KO app", author="v1", at=datetime(2025, 5, 1, tzinfo=U))
    add(db, pid, ds, "PayFast KO", author="z1", at=datetime(2025, 6, 1, tzinfo=U))
    add(db, pid, ds, "@bancaxyz KO", author="w1", at=datetime(2024, 5, 1, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("positivo", (), False)))
    return pid


def test_su_database_conteggi_dell_anno(db, progetto):
    """2025: xyz 5 post e 4 interlocuzioni (spam, duplicato, post dell'ente e post del 2024 esclusi), abc 1 e 1, pay 1 e 1."""
    e = {x["entity"]: x for x in annual(db, progetto, ra.ReptechFilters(), 2025)["by_year"]["2025"]["entities"]}
    assert {k: (v["posts"], v["interlocutions"]) for k, v in e.items()} == {"xyz": (5, 4), "abc": (1, 1),
                                                                             "pay": (1, 1)}
    assert (e["xyz"]["posts_100k"], e["xyz"]["interlocutions_100k"]) == (0.5, 0.4)
    assert (e["abc"]["posts_100k"], e["abc"]["interlocutions_100k"]) == (0.5, 0.5)
    assert (e["pay"]["has_stats"], e["pay"]["posts_100k"]) == (False, None)
    # il post dell'account dell'ente è tra le righe dell'anno, ma non è contato come post
    righe = ra.fetch_rows(db, progetto, ra.ReptechFilters(period="2025"), ra.entity_meta(db, progetto))
    assert [(r.target_entity, r.author_role) for r in righe if r.author_role == "ente"] == [("xyz", "ente")]


@pytest.mark.parametrize("ente", ["xyz", "abc", "pay"])
def test_su_database_stessi_conteggi_della_pagina_social(db, progetto, ente):
    """Per ogni ente, post e interlocuzioni della vista annuale 2025 = quelli di `analytics.social` sul 2025."""
    meta = ra.entity_meta(db, progetto)
    righe = ra.fetch_rows(db, progetto, ra.ReptechFilters(period="2025", entities=(ente,)), meta)
    s = ra.social(righe, {})
    e = {x["entity"]: x for x in annual(db, progetto, ra.ReptechFilters(), 2025)["by_year"]["2025"]["entities"]}
    assert (e[ente]["posts"], e[ente]["interlocutions"]) == (s["posts"]["total"], s["interlocutions"]["total"])
