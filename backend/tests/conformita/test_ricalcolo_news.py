"""Secondo calcolo delle news confrontato con il motore: motivi di esclusione articolo per articolo,
indicatori per ente, riga di sistema e mese contro il file degli indicatori e contro la dashboard.

Due insiemi di dati: un piccolo progetto costruito qui, con almeno un articolo per ogni motivo di
esclusione, e i dati dimostrativi (`demo_seed`). In caso di differenza la prova riporta ente, mese,
indicatore e i due valori."""
from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from tests.conformita import ricalcolo

U = timezone.utc
MOTIVI = {"empty_body", "no_title", "short_title", "title_only", "roundup", "multi_entity", "duplicate"}

ENTI = {"entities": [
    {"id": "xyz", "denominazione": "Banca XYZ S.p.A.", "account": {"x": ["bancaxyz"]}, "keyword": ["banca xyz"],
     "classificazione": "banca"},
    {"id": "abc", "denominazione": "Banca ABC", "keyword": ["banca abc"], "classificazione": "banca"},
    {"id": "pay", "denominazione": "PayFast", "keyword": ["payfast"], "classificazione": "istituto di pagamento"},
    {"id": "alfa", "denominazione": "Banca Alfa", "keyword": ["banca alfa"], "classificazione": "banca"},
    {"id": "beta", "denominazione": "Banca Beta", "keyword": ["banca beta"], "classificazione": "banca"},
    {"id": "quiet", "denominazione": "Banca Silenziosa", "keyword": ["banca silenziosa"],
     "classificazione": "banca"},                                                   # nessun articolo
]}
CINQUE = "Banca XYZ, Banca ABC, PayFast, Banca Alfa e Banca Beta hanno presentato i risultati semestrali."
# giudizio e score dati dal classificatore di prova secondo una sigla nel testo
GIUDIZI = {"KO": ("fortemente negativo", -0.8), "NO": ("negativo", -0.4), "NE": ("neutro", 0.0),
           "OK": ("positivo", 0.5), "TOP": ("fortemente positivo", 0.7)}


def _classifica(it):
    for sigla, (classe, score) in GIUDIZI.items():
        if f" {sigla} " in f" {it.text_masked} ":
            return classe, (), False, score
    return "neutro", (), False, 0.1


def _articoli():
    """(titolo, corpo, testata, data, motivo atteso) — i motivi attesi scritti a mano."""
    mag, giu = (lambda d, h=9: datetime(2026, 5, d, h, tzinfo=U)), (lambda d, h=9: datetime(2026, 6, d, h, tzinfo=U))
    return [
        # articoli che restano: due enti, due mesi, ambiti e giudizi diversi
        ("Truffa ai clienti XYZ", "Banca XYZ KO truffa con sms falso ai clienti.", "Il Sole", mag(2), None),
        ("Phishing XYZ", "Banca XYZ NO phishing, clienti truffati.", "Corriere", mag(3), None),
        ("Conti in Banca XYZ", "Banca XYZ OK nuovo conto per i giovani.", "Il Sole", mag(4), None),
        ("Banca XYZ, utili", "Banca XYZ TOP utile record nel trimestre.", "Il Sole", mag(5), None),
        ("Banca ABC e il conto", "Banca ABC NO conto bloccato a molti clienti.", "Corriere", mag(6), None),
        ("Banca ABC cresce", "Banca ABC NE apre nuove filiali.", "Il Sole", giu(1), None),
        ("Banca ABC, truffa", "Banca ABC KO truffa online, quotata a Piazza Affari.", "Corriere", giu(2), None),
        ("PayFast, app nuova", "PayFast OK nuova app per i pagamenti.", "Il Sole", giu(3), None),
        ("Le banche e la truffa", CINQUE + " Al centro la truffa ai danni dei clienti NO .", "Il Sole", giu(4), None),
        # un motivo di esclusione per riga
        ("Banca XYZ, corpo vuoto", "  ab ", "Il Sole", mag(7), "empty_body"),
        (None, "Banca XYZ rivede le condizioni dei mutui.", "Il Sole", mag(8), "no_title"),
        ("   ", "Banca ABC rivede le condizioni dei mutui.", "Il Sole", mag(8, 10), "no_title"),
        ("XY", "Banca XYZ rivede le condizioni dei conti.", "Il Sole", mag(9), "short_title"),
        ("Banca ABC, nuove commissioni", "Banca ABC: nuove commissioni!", "Il Sole", mag(10), "title_only"),
        ("Borsa: Milano chiude in rialzo", "Banca XYZ guadagna il due per cento.", "Il Sole", mag(11), "roundup"),
        ("Piazza Affari, giornata nera", "Banca ABC perde il tre per cento.", "Corriere", mag(12), "roundup"),
        ("Banca XYZ, la giornata", "Rassegna stampa del 13 maggio. Banca XYZ e altri.", "Il Sole", mag(13), "roundup"),
        ("Semestrali delle banche", CINQUE + " Utili in crescita per tutti.", "Il Sole", mag(14), "multi_entity"),
        ("Truffa ai clienti XYZ", "Banca XYZ KO truffa con sms falso ai clienti.", "Altro", mag(2, 15), "duplicate"),
        ("Banca ABC cresce.", "Banca ABC NE apre nuove filiali!", "Corriere", giu(1, 12), "duplicate"),
    ]


@pytest.fixture
def piccolo(client, db_engine):
    from app.models import Dataset
    from app.reptech.classifier import FakeReptechClassifier, apply_topic_rules, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.exclusions import run_exclusions
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, upload

    pid = client.post("/projects", json={"name": "RT news", "kind": "reptech"}).json()["id"]
    attesi = {}
    with sessionmaker(bind=db_engine)() as db:
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid, ENTI)
        upload(db, pid, TEMATICO, kind="tematico")
        for titolo, corpo, testata, quando, motivo in _articoli():
            attesi[add(db, pid, ds.id, corpo, channel="News", author=testata, title=titolo, at=quando)] = motivo
        add(db, pid, ds.id, "@bancaxyz KO truffa subita", author="anna", at=datetime(2026, 5, 6, 9, tzinfo=U))
        run_entities(db, pid)
        run_exclusions(db, pid)
        run_classification(db, pid, FakeReptechClassifier(_classifica))
        apply_topic_rules(db, pid)
        run_interlocutions(db, pid)
    return pid, attesi


def _testo(differenze):
    return "\n".join(f"{m} {e} {k}: motore={a} ricalcolo={b}" for m, e, k, a, b in differenze[:40])


def _contro_file(db, pid):
    """Indicatori ricalcolati contro il file degli indicatori news, per ogni mese e ogni riga."""
    from app.reptech import indicators
    nomi = ricalcolo.nomi_ambiti(db, pid)
    differenze = []
    for mese in ricalcolo.news_mesi(db, pid):
        _, righe, _ = indicators.build(db, pid, "news", mese)
        for r in righe:
            ente = None if r["ente"] == indicators.SYSTEM_KEY else r["ente"]
            for k, atteso in ricalcolo.news(db, pid, mese, ente, nomi).items():
                if not ricalcolo.uguali(r[k], atteso):
                    differenze.append((mese, r["ente"], k, r[k], atteso))
    return differenze


# --- piccolo progetto -------------------------------------------------------------------------------

@pytest.mark.requisito("RF-NEWS-OBB-002")
def test_motivi_di_esclusione_ricalcolati_coincidono_sul_piccolo_progetto(piccolo, db):
    """Ogni motivo di esclusione delle news compare; il secondo calcolo, i valori scritti a mano e il
    motore danno lo stesso motivo a ogni articolo."""
    pid, scritti = piccolo
    attesi = ricalcolo.motivi_attesi(db, pid)
    assert set(scritti.values()) - {None} == MOTIVI
    assert attesi == scritti
    differenze = ricalcolo.controlla_esclusioni(db, pid)
    assert differenze == [], "\n".join(f"articolo {i}: motore={a} ricalcolo={b}" for i, a, b in differenze)


@pytest.mark.requisito("RF-NEWS-OBB-003")
@pytest.mark.requisito("RF-NEWS-OBB-006")
def test_indicatori_news_ricalcolati_coincidono_sul_piccolo_progetto(piccolo, db, client):
    """Per ogni ente, la riga di sistema e ogni mese: file degli indicatori e dashboard coincidono
    con il secondo calcolo; alcuni valori del secondo calcolo sono verificati a mano."""
    pid, _ = piccolo
    assert ricalcolo.news_mesi(db, pid) == ["2026-05", "2026-06"]
    maggio = ricalcolo.news(db, pid, "2026-05")
    assert (maggio["articoli"], maggio["articoli_tutela"]) == (5, 4)      # utile record senza ambito
    xyz = ricalcolo.news(db, pid, "2026-05", "xyz")
    assert (xyz["articoli"], xyz["n_fortemente_negativo"], xyz["articoli_tutela_fortemente_positivo"]) == (4, 1, 0)
    assert ricalcolo.news(db, pid, "2026-06", "quiet")["articoli"] == 0
    assert _contro_file(db, pid) == [], _testo(_contro_file(db, pid))
    differenze = ricalcolo.news_contro_dashboard(client, db, pid)
    assert differenze == [], _testo(differenze)


# --- dati dimostrativi ------------------------------------------------------------------------------

@pytest.mark.requisito("RF-NEWS-OBB-002")
@pytest.mark.requisito("RF-NEWS-OBB-003")
@pytest.mark.requisito("RF-NEWS-OBB-006")
def test_news_dei_dati_dimostrativi_coincidono_con_il_ricalcolo(demo, db, client):
    """Sui dati dimostrativi: stessi motivi di esclusione articolo per articolo; stessi indicatori news
    per ogni ente, la riga di sistema e ogni mese, nel file e nella dashboard."""
    attesi = ricalcolo.motivi_attesi(db, demo)
    motivi = {m for m in attesi.values() if m}
    assert len(attesi) >= 50 and {"roundup", "duplicate"} <= motivi
    differenze = ricalcolo.controlla_esclusioni(db, demo)
    assert differenze == [], "\n".join(f"articolo {i}: motore={a} ricalcolo={b}" for i, a, b in differenze[:40])
    assert len(ricalcolo.news_mesi(db, demo)) >= 4
    differenze = _contro_file(db, demo)
    assert differenze == [], _testo(differenze)
    differenze = ricalcolo.news_contro_dashboard(client, db, demo)
    assert differenze == [], _testo(differenze)
