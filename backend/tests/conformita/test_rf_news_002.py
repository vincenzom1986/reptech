"""Perimetro degli articoli (RF-NEWS-OBB-002): corpo o titolo assenti o troppo corti, corpo che ripete
il solo titolo, rubriche di mercato e rassegne, articoli che citano troppi enti senza un ambito del
Dizionario Tematico, duplicati. Decisioni I17, I18, I19."""
from datetime import datetime, timezone

import pytest

from app.reptech.core.sources import exclusion_reason

pytestmark = pytest.mark.requisito("RF-NEWS-OBB-002")
U = timezone.utc
CORPO = ("L'istituto ha presentato oggi il piano industriale dei prossimi tre anni, con nuove filiali "
         "e investimenti nella formazione del personale.")
TITOLO = "Banca XYZ, nuovo piano industriale"


def _news(title, text, n=1, **kw):
    return exclusion_reason("news", title, text, n, **kw)


# --- corpo e titolo ---------------------------------------------------------------------------------

@pytest.mark.parametrize("corpo", [None, "", "  ab "])
def test_corpo_assente_o_piu_corto_di_tre_caratteri_esclude(corpo):
    """Corpo assente, vuoto o sotto i 3 caratteri dopo gli spazi: `empty_body`."""
    assert _news(TITOLO, corpo) == "empty_body"


def test_corpo_di_tre_caratteri_non_esclude():
    """Tre caratteri bastano al corpo, se il titolo è valido."""
    assert _news(TITOLO, "abc") is None


@pytest.mark.parametrize("titolo", [None, "", "   "])
def test_titolo_assente_esclude(titolo):
    """Titolo assente o vuoto: `no_title` (I18)."""
    assert _news(titolo, CORPO) == "no_title"


def test_titolo_piu_corto_di_tre_caratteri_esclude():
    """Titolo presente ma sotto i 3 caratteri: `short_title`."""
    assert _news("XY", CORPO) == "short_title"


def test_titolo_di_tre_caratteri_non_esclude():
    """Tre caratteri bastano al titolo."""
    assert _news("XYZ", CORPO) is None


def test_corpo_uguale_al_titolo_esclude():
    """Corpo che, a meno di maiuscole e punteggiatura, ripete il titolo: `title_only` (I19)."""
    assert _news("Banca XYZ, nuove commissioni", "Banca XYZ: nuove commissioni!") == "title_only"


def test_corpo_che_comincia_col_titolo_e_continua_non_esclude():
    """Un corpo che riprende il titolo e poi prosegue è un articolo vero."""
    assert _news("Banca XYZ, nuove commissioni", "Banca XYZ: nuove commissioni! " + CORPO) is None


# --- rubriche e rassegne (I17) ----------------------------------------------------------------------

@pytest.mark.parametrize("titolo", ["Borsa: Milano chiude in rialzo", "Piazza Affari, giornata nera"])
def test_rubrica_di_mercato_nel_titolo_esclude(titolo):
    """Espressioni di mercato nel titolo: `roundup`."""
    assert _news(titolo, CORPO) == "roundup"


def test_espressione_di_mercato_nel_corpo_non_esclude():
    """«Piazza Affari» nel corpo di un articolo sull'ente non lo rende una rubrica (I17)."""
    corpo = "La banca, quotata a Piazza Affari, è finita sotto indagine dopo le denunce dei clienti. " + CORPO
    assert _news("Banca XYZ sotto indagine per truffe", corpo) is None


def test_rassegna_all_inizio_del_corpo_esclude():
    """Segno di rassegna nei primi 300 caratteri del corpo: `roundup`."""
    assert _news(TITOLO, "Rassegna stampa del 4 maggio. " + CORPO) == "roundup"


def test_rassegna_nel_titolo_esclude():
    """Segno di rassegna nel titolo: `roundup`."""
    assert _news("Le notizie del giorno", CORPO) == "roundup"


# --- articoli che citano più enti (I17) -------------------------------------------------------------

def test_piu_di_quattro_enti_senza_ambito_esclude():
    """Più di 4 enti e nessun ambito del Dizionario Tematico: `multi_entity`."""
    assert _news(TITOLO, CORPO, 5, has_topic=False) == "multi_entity"


def test_piu_di_quattro_enti_con_un_ambito_non_esclude():
    """Più di 4 enti ma almeno un ambito del Dizionario Tematico: l'articolo resta (I17)."""
    assert _news(TITOLO, CORPO, 5, has_topic=True) is None


def test_quattro_enti_non_escludono():
    """Fino a 4 enti l'articolo resta."""
    assert _news(TITOLO, CORPO, 4) is None


# --- post social: regole invariate ------------------------------------------------------------------

def test_post_social_invariati():
    """Per i post contano solo le sponsorizzazioni; il titolo assente non conta."""
    assert exclusion_reason("post", None, "Fantastico conto! #adv @bancaxyz", 1) == "sponsor"
    assert exclusion_reason("post", None, "@bancaxyz conto bloccato", 1) is None
    assert exclusion_reason("post", None, "@bancaxyz conto bloccato", 9) is None


# --- sul database -----------------------------------------------------------------------------------

ENTI5 = {"entities": [
    {"id": e.lower(), "denominazione": f"Banca {e}", "keyword": [f"banca {e.lower()}"], "classificazione": "banca"}
    for e in ("Alfa", "Beta", "Gamma", "Delta", "Omega")
]}
CINQUE = "Banca Alfa, Banca Beta, Banca Gamma, Banca Delta e Banca Omega hanno presentato i risultati semestrali."


def _articoli(db, db_org_id):
    from app.reptech.enrich import run_entities
    from app.reptech.exclusions import run_exclusions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI5)
    upload(db, pid, TEMATICO, kind="tematico")
    A = lambda text, title, **kw: add(db, pid, ds, text, channel="News", title=title, **kw)
    ids = {
        "con_ambito": A(CINQUE + " Al centro dell'incontro la truffa ai danni dei clienti.", "Le banche e la truffa",
                        author="Il Sole"),
        "senza_ambito": A(CINQUE + " Utili in crescita per tutti.", "Semestrali delle banche", author="Il Sole"),
        "originale": A("Banca Alfa apre dieci nuove filiali al sud.", "Banca Alfa cresce", author="Il Sole",
                       at=datetime(2026, 5, 1, tzinfo=U)),
        "copia": A("Banca Alfa apre dieci nuove filiali, al sud!", "Banca Alfa cresce.", author="Corriere",
                   at=datetime(2026, 5, 2, tzinfo=U)),
        "solo_titolo": A("Banca Beta, nuove commissioni.", "Banca Beta: nuove commissioni", author="Il Sole"),
        "senza_titolo": A("Banca Gamma rivede le condizioni dei mutui.", None, author="Il Sole"),
    }
    run_entities(db, pid)
    run_exclusions(db, pid)
    return pid, ids


def test_esclusioni_sul_database(db, db_org_id):
    """Sulle righe caricate: l'articolo con più di 4 enti resta solo se tocca un ambito di tutela; dei
    duplicati resta il più vecchio; corpo uguale al titolo e titolo assente escludono."""
    from app.models import MentionEnrichment

    _, ids = _articoli(db, db_org_id)
    motivo = {e.mention_id: e.excluded_reason for e in db.query(MentionEnrichment)}
    assert {k: motivo[v] for k, v in ids.items()} == {
        "con_ambito": None, "senza_ambito": "multi_entity", "originale": None, "copia": "duplicate",
        "solo_titolo": "title_only", "senza_titolo": "no_title"}


def test_righe_escluse_fuori_dagli_indicatori(db, db_org_id):
    """Le righe escluse non arrivano al calcolo degli indicatori (`fetch_rows`)."""
    from app.reptech.analytics import ReptechFilters, entity_meta, fetch_rows

    pid, ids = _articoli(db, db_org_id)
    righe = fetch_rows(db, pid, ReptechFilters(), entity_meta(db, pid))
    assert {r.id for r in righe} == {ids["con_ambito"], ids["originale"]}


def test_articolo_a_piu_enti_rimasto_conta_per_ogni_ente(db, db_org_id):
    """L'articolo con cinque enti che resta (tocca un ambito di tutela) dà, dopo la valutazione, una riga
    per ciascuno dei cinque enti, non solo per il primo nominato (I4, I16, D5); gli articoli esclusi
    non ne danno nessuna."""
    from app.reptech.analytics import ReptechFilters, entity_meta, fetch_rows
    from app.reptech.classifier import FakeReptechClassifier, run_classification

    pid, ids = _articoli(db, db_org_id)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), False)))
    righe = fetch_rows(db, pid, ReptechFilters(), entity_meta(db, pid))
    assert sorted(r.target_entity for r in righe if r.id == ids["con_ambito"]) == \
        ["alfa", "beta", "delta", "gamma", "omega"]
    assert sum(r.is_primary for r in righe if r.id == ids["con_ambito"]) == 1
    assert {r.id for r in righe} == {ids["con_ambito"], ids["originale"]}


@pytest.mark.parametrize("motivo,etichetta", [("no_title", "titolo assente"),
                                              ("title_only", "corpo assente (solo titolo)")])
def test_etichette_dei_nuovi_motivi(motivo, etichetta):
    """I nuovi motivi hanno un'etichetta leggibile."""
    from app.reptech.core.sources import EXCLUSION_LABELS
    assert EXCLUSION_LABELS[motivo] == etichetta


# --- accesso all'articolo ---------------------------------------------------------------------------

def test_l_articolo_si_apre_con_titolo_testo_e_indirizzo(client, db_engine):
    """L'elenco degli articoli restituisce titolo, testo completo e indirizzo dell'articolo."""
    from sqlalchemy.orm import sessionmaker

    from app.models import Dataset
    from app.reptech.enrich import run_entities
    from app.reptech.exclusions import run_exclusions
    from tests.reptech_helpers import ENTI, add, upload

    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    testo = "Banca XYZ ha rivisto le condizioni dei conti. " + "Dettagli dell'offerta e commenti. " * 40
    with sessionmaker(bind=db_engine)() as db:
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid, ENTI)
        add(db, pid, ds.id, testo, channel="News", author="Il Sole", title="Banca XYZ, nuove condizioni",
            url="https://giornale.example/articolo-1")
        run_entities(db, pid)
        run_exclusions(db, pid)
    righe = client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "articles"}).json()
    assert [(r["title"], r["text"], r["url"]) for r in righe] == \
        [("Banca XYZ, nuove condizioni", testo, "https://giornale.example/articolo-1")]


# --- avviso al caricamento (I18) --------------------------------------------------------------------

def _carica(client, kind, csv):
    import io

    pid = client.post("/projects", json={"name": "RT", "kind": kind}).json()["id"]
    prev = client.post(f"/projects/{pid}/ingest/preview",
                       files={"files": ("news.csv", io.BytesIO(csv), "text/csv")}).json()
    fp = prev["files"][0]
    mapping = {"Canale": "channel", "Titolo": "title", "Testo": "text", "Autore": "author_handle"}
    r = client.post(f"/projects/{pid}/ingest/confirm",
                    json={"upload_id": prev["upload_id"],
                          "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]})
    assert r.status_code == 200
    return r.json()["results"][0]


CSV = ("Canale,Titolo,Testo,Autore\n"
       "News,Banca XYZ cresce,Banca XYZ apre nuove filiali,Il Sole\n"
       "News,,Banca XYZ rivede i mutui,Il Sole\n"
       "Notizie,  ,Banca ABC rivede i conti,Corriere\n"
       "Twitter,,@bancaxyz conto bloccato,anna\n").encode()


def test_il_caricamento_avvisa_degli_articoli_senza_titolo(client):
    """Il riepilogo del caricamento segnala quanti articoli non hanno titolo: saranno esclusi (I18).
    I post social senza titolo non contano."""
    esito = _carica(client, "reptech", CSV)
    assert esito["status"] == "done" and esito["rows_ok"] == 4
    assert "2 articoli senza titolo: saranno esclusi dagli indicatori (RF-NEWS-OBB-002)" in esito["warnings"]


def test_nessun_avviso_se_gli_articoli_hanno_il_titolo(client):
    """Se ogni articolo ha il titolo, nessun avviso."""
    esito = _carica(client, "reptech", "Canale,Titolo,Testo,Autore\nNews,Banca XYZ cresce,Testo,Il Sole\n".encode())
    assert not any("senza titolo" in w for w in esito["warnings"])
