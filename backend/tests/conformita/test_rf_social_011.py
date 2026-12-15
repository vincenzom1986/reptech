"""Dimensioni di ogni post: ente, giudizio e score, argomento, fonte e lingua."""
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-011")
U = timezone.utc
GIUDIZI = {"molto_negativo", "negativo", "neutro", "positivo", "molto_positivo"}


def _righe(db, db_org_id, post):
    """Esegue i tre stadi sui post dati (testo, è un'interlocuzione, altri campi) e ritorna le righe
    degli indicatori nell'ordine di inserimento."""
    from app.reptech import analytics as ra
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    ids = [add(db, pid, ds, testo, author="anna", at=datetime(2026, 5, 4, 9 + i, tzinfo=U), **campi)
           for i, (testo, _, campi) in enumerate(post)]
    domande = {testo for testo, e_domanda, _ in post if e_domanda}
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), any(it.text_masked.endswith(t.split(" ", 1)[1]) for t in domande))))
    run_interlocutions(db, pid)
    by_id = {r.id: r for r in ra.fetch_rows(db, pid, ra.ReptechFilters(), ra.entity_meta(db, pid))}
    return pid, [by_id[i] for i in ids]


def test_post_e_interlocuzione_espongono_tutte_le_dimensioni(db, db_org_id):
    _, (semplice, domanda) = _righe(db, db_org_id, [
        ("@bancaxyz che fatica aprire un conto da voi", False, {"language": "it"}),
        ("@bancaxyz ho ricevuto un sms falso, cosa devo fare?", True, {"language": "it", "channel": "Facebook"}),
    ])
    assert (semplice.is_interlocution, domanda.is_interlocution) == (False, True)
    for r, argomento, canale in ((semplice, "conti", "Twitter"), (domanda, "truffe", "Facebook")):
        assert r.target_entity == "xyz"
        assert r.sentiment_class == "negativo" and r.sentiment_class in GIUDIZI
        assert r.sentiment_score is not None and -1 <= r.sentiment_score < 0
        assert r.topic_primary == argomento
        assert r.channel == canale
        assert r.language == "it"


# --- lingua dedotta dal testo quando la fonte non la indica ---

@pytest.mark.parametrize("testo,lingua", [
    ("Il servizio clienti della banca non risponde da tre giorni, è una vergogna", "it"),
    ("The customer service of this bank is not answering and I have been waiting for days", "en"),
    ("Le service client de cette banque ne répond pas depuis trois jours, c'est une honte", "fr"),
    ("Der Kundenservice dieser Bank antwortet seit drei Tagen nicht und das ist eine Schande", "de"),
    ("El servicio de atención al cliente de este banco no responde desde hace tres días y es una vergüenza", "es"),
])
def test_una_frase_tipica_per_ciascuna_delle_cinque_lingue(testo, lingua):
    from app.reptech.core.language import detect
    assert detect(testo) == lingua


@pytest.mark.parametrize("testo", [
    "Conto bloccato",                       # due parole: troppo corto
    "@bancaxyz conto bloccato",             # il nome dell'account non è una parola del testo
    "xyzzy plugh qwerty foo",               # nessuna parola riconosciuta
    "un taxi a casa",                       # «un» e «a» valgono per italiano, francese e spagnolo: parità
    "il bonus fintech",                     # una sola parola riconosciuta: prova insufficiente
    "", None,
])
def test_senza_prove_sufficienti_la_lingua_non_si_deduce(testo):
    from app.reptech.core.language import detect
    assert detect(testo) is None


def _lingue(db, pid):
    from app.models import Mention, MentionEnrichment
    db.expire_all()
    return {m.id: (m.language, e.language_origin) for m, e in
            db.query(Mention, MentionEnrichment).join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
            .filter(Mention.project_id == pid)}


def test_lingua_della_fonte_dedotta_o_non_determinata(db, db_org_id):
    pid, (it, en, corto, fonte) = _righe(db, db_org_id, [
        ("@bancaxyz il conto è bloccato da ieri e non ho ancora una risposta", True, {}),
        ("@bancaxyz the app is not working and I have no access to my account", False, {}),
        ("@bancaxyz conto bloccato", False, {}),
        # la fonte dice italiano: resta italiano anche se il testo è in inglese
        ("@bancaxyz the app is not working and I have no access to my account today", False, {"language": "it"}),
    ])
    assert (it.language, en.language, corto.language, fonte.language) == ("it", "en", "und", "it")
    assert _lingue(db, pid) == {it.id: ("it", "dedotta"), en.id: ("en", "dedotta"), corto.id: ("und", "dedotta"),
                                fonte.id: ("it", "fonte")}
    # gli altri indicatori non cambiano per il post senza lingua determinata
    assert corto.target_entity == "xyz" and corto.sentiment_class == "negativo" and corto.topic_primary == "conti"


def test_un_contenuto_senza_lingua_compare_filtrando_per_la_lingua_dedotta(db, db_org_id):
    from app.reptech import analytics as ra

    pid, (senza, con, corto) = _righe(db, db_org_id, [
        ("@bancaxyz il conto è bloccato da ieri e non ho ancora una risposta", True, {}),
        ("@bancaxyz conto bloccato anche a me", True, {"language": "it"}),
        ("@bancaxyz conto bloccato", True, {}),
    ])
    meta = ra.entity_meta(db, pid)
    assert {r.id for r in ra.fetch_rows(db, pid, ra.ReptechFilters(langs=("it",)), meta)} == {senza.id, con.id}
    assert {r.id for r in ra.fetch_rows(db, pid, ra.ReptechFilters(langs=("und",)), meta)} == {corto.id}
    assert ra.filters_meta(db, pid, meta)["langs"] == ["it", "und"]       # «und» = non determinata


def test_riesecuzione_ricalcola_le_dedotte_e_non_tocca_quelle_della_fonte(db, db_org_id):
    from app.models import Mention
    from app.reptech.enrich import run_entities

    pid, (dedotta, fonte, corto) = _righe(db, db_org_id, [
        ("@bancaxyz il conto è bloccato da ieri e non ho ancora una risposta", True, {}),
        ("@bancaxyz il conto è bloccato da ieri e non ho ancora una risposta, grazie", True, {"language": "en"}),
        ("@bancaxyz conto bloccato", True, {}),
    ])
    prima = _lingue(db, pid)
    assert prima == {dedotta.id: ("it", "dedotta"), fonte.id: ("en", "fonte"), corto.id: ("und", "dedotta")}
    run_entities(db, pid)
    assert _lingue(db, pid) == prima                                      # idempotente
    # il testo cambia: la lingua dedotta si ricalcola, quella della fonte resta
    nuovo = "@bancaxyz the app is not working and I have no access to my account"
    for i in (dedotta.id, fonte.id, corto.id):
        db.get(Mention, i).text = nuovo
    db.commit()
    run_entities(db, pid)
    assert _lingue(db, pid) == {dedotta.id: ("en", "dedotta"), fonte.id: ("en", "fonte"), corto.id: ("en", "dedotta")}


def test_il_lettore_espone_lingua_e_origine(client, db, db_org_id):
    pid, (dedotta, fonte) = _righe(db, db_org_id, [
        ("@bancaxyz il conto è bloccato da ieri e non ho ancora una risposta", True, {}),
        ("@bancaxyz conto bloccato anche a me", True, {"language": "it"}),
    ])
    letti = {m["id"]: (m["language"], m["language_origin"])
             for m in client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "posts"}).json()}
    assert letti == {dedotta.id: ("it", "dedotta"), fonte.id: ("it", "fonte")}


# --- lingua indicata dalla fonte in forme diverse ---

_IT = "@bancaxyz il conto è bloccato da ieri e non ho ancora una risposta"
_EN = "@bancaxyz the app is not working and I have no access to my account"


@pytest.mark.parametrize("dalla_fonte", ["und", "UND", "", "   "])
def test_lingua_della_fonte_und_o_vuota_vale_non_indicata_e_si_deduce(db, db_org_id, dalla_fonte):
    pid, (r,) = _righe(db, db_org_id, [(_IT, False, {"language": dalla_fonte})])
    assert _lingue(db, pid) == {r.id: ("it", "dedotta")}


@pytest.mark.parametrize("dalla_fonte, attesa", [
    ("IT", "it"), (" it ", "it"), ("ita", "it"), ("it-IT", "it"), ("it_IT", "it"), ("ITA", "it"),
    ("eng", "en"), ("en-GB", "en"), ("fra", "fr"), ("fre", "fr"), ("deu", "de"), ("ger", "de"), ("spa", "es"),
    ("es_ES", "es"), ("pt-BR", "pt"),
])
def test_lingua_della_fonte_normalizzata_al_codice_a_due_lettere(db, db_org_id, dalla_fonte, attesa):
    # il testo è inglese: se la lingua si deducesse verrebbe «en»; quella della fonte prevale
    pid, (r,) = _righe(db, db_org_id, [(_EN + " today", False, {"language": dalla_fonte})])
    assert _lingue(db, pid) == {r.id: (attesa, "fonte")}


@pytest.mark.parametrize("dalla_fonte, attesa", [("Klingon", "klingon"), (" Italiano ", "italiano"),
                                                 ("por", "por")])
def test_lingua_della_fonte_non_riconoscibile_resta_com_e_in_minuscolo(db, db_org_id, dalla_fonte, attesa):
    pid, (r,) = _righe(db, db_org_id, [(_IT, False, {"language": dalla_fonte})])
    assert _lingue(db, pid) == {r.id: (attesa, "fonte")}


def test_lingua_della_fonte_normalizzata_resta_alla_riesecuzione(db, db_org_id):
    from app.reptech.enrich import run_entities
    pid, (a, b) = _righe(db, db_org_id, [(_EN, False, {"language": "it_IT"}), (_IT, False, {"language": "und"})])
    prima = _lingue(db, pid)
    assert prima == {a.id: ("it", "fonte"), b.id: ("it", "dedotta")}
    run_entities(db, pid)
    assert _lingue(db, pid) == prima
