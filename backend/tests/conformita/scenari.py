"""Costruttori di casi per le prove di conformità.

Tre livelli:
- regole pure di `interlocutions` (dizionari): `il`, `ep`, `up`;
- indicatori di `analytics.social` a valle di etichette date (oggetti semplici): `riga`, `interloc`,
  `per_coppia`;
- indicatori di `analytics.news` e del file news a valle di etichette date: `articolo`;
- progetti su database: `progetto_cambio_perimetro` (vista annuale con cambio del Dizionario Enti),
  `progetto_due_enti` (contenuti che nominano due enti, I4 e I16).
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

T0 = datetime(2026, 5, 4, 9, 0)
G = timedelta(days=1)
MIN = timedelta(minutes=1)


def il(i, autore="anna", ente="xyz", ext=None, thread=None, canale="Twitter", quando=T0, argomento="conti"):
    """Interlocuzione candidata."""
    return {"id": i, "external_id": ext, "thread_id": thread, "entity_key": ente, "author": autore,
            "channel": canale, "published_at": quando, "topic": argomento}


def ep(i, ente="xyz", padre=None, thread=None, canale="Twitter", quando=T0 + timedelta(hours=2),
       cita=("anna",), testo="@anna verifichiamo", ext=None):
    """Post dell'account dell'ente."""
    return {"id": i, "entity_key": ente, "parent_external_id": padre, "thread_id": thread, "channel": canale,
            "published_at": quando, "mentions": set(cita), "text": testo, "external_id": ext}


def up(i, autore="anna", quando=T0 + timedelta(hours=5), testo="grazie, risolto", giudizio=None, padre=None,
       thread=None, ente="xyz", canale="Twitter", ext=None):
    """Contenuto successivo dell'utente."""
    return {"id": i, "author": autore, "published_at": quando, "text": testo, "sentiment_class": giudizio,
            "parent_external_id": padre, "thread_id": thread, "target_entity": ente, "channel": canale,
            "external_id": ext}


def riga(i, ruolo="utente", tipo="post", ente="xyz", menzione="explicit", privato=False, interlocuzione=False,
         giudizio="neutro", score=0.0, argomento=None, like=0, repost=0, quando=T0, autore="anna",
         canale="Twitter", padre=None, e_repost=None, cita_utente=None, principale=True):
    """Riga come la restituisce `analytics.fetch_rows`: una per valutazione (coppia contenuto + ente,
    I4); `principale` vero per la coppia dell'ente principale e per i post degli enti."""
    return SimpleNamespace(
        id=i, published_at=quando, channel=canale, language="it", likes=like, shares=repost,
        parent_external_id=padre, author_handle=autore, source_type=tipo, author_role=ruolo,
        author_entity=ente if ruolo == "ente" else None, is_private_user=privato, target_entity=ente,
        mention_kind=menzione if ruolo == "utente" else None, sentiment_class=giudizio, sentiment_score=score,
        is_interlocution=interlocuzione, topic_primary=argomento, topic_evidence=None, topic_general=None,
        tone=None, sentiment_refined_from=None, is_repost=e_repost, mentions_user=cita_utente,
        is_primary=principale)


def articolo(i, ente="xyz", testata="Il Sole", giudizio="neutro", score=0.0, ambito=None, parole=None,
             generale=None, quando=T0, canale="News", principale=True):
    """Articolo come lo restituisce `analytics.fetch_rows`: ambito del Dizionario Tematico (`ambito`),
    parole chiave che lo hanno fatto scattare (`parole`), cluster non supervisionato (`generale`).
    Una riga per valutazione (coppia articolo + ente, I16): `principale` per l'ente principale."""
    return SimpleNamespace(
        id=i, published_at=quando, channel=canale, language="it", likes=None, shares=None,
        parent_external_id=None, author_handle=testata, source_type="news", author_role="utente",
        author_entity=None, is_private_user=False, target_entity=ente, mention_kind=None,
        sentiment_class=giudizio, sentiment_score=score, is_interlocution=False, topic_primary=ambito,
        topic_evidence=list(parole) if parole else None, topic_general=generale, tone=None,
        sentiment_refined_from=None, is_repost=None, mentions_user=None, is_primary=principale)


def interloc(mention_id, risposta=None, minuti=None, reiterazione_di=None, stesso_argomento=False, esito=None,
             minuti_risoluzione=None, privato=False, metodo="none", minuti_intervento=None,
             minuti_risoluzione_ente=None, minuti_conferma_utente=None, dopo_reiterazione=False, ente="xyz"):
    """Riga della tabella `interlocution`: una per coppia contenuto + ente (`ente`, D3)."""
    return SimpleNamespace(
        mention_id=mention_id, entity_key=ente, response_mention_id=risposta, response_minutes=minuti,
        reiteration_of=reiterazione_di, reiteration_same_topic=stesso_argomento, outcome=esito,
        resolution_minutes=minuti_risoluzione, private_handoff=privato,
        intervention_minutes=minuti_intervento, entity_resolution_minutes=minuti_risoluzione_ente,
        user_confirmation_minutes=minuti_conferma_utente, resolved_after_reiteration=dopo_reiterazione,
        match_method=metodo if risposta is None else ("metadata" if metodo == "none" else metodo))


def per_coppia(*interlocuzioni):
    """Interlocuzioni per chiave di riga (`mention_id`, `entity_key`), come le restituisce
    `analytics.fetch_interlocutions` e le cerca `analytics.social` (`pairs.row_key`)."""
    return {(i.mention_id, i.entity_key): i for i in interlocuzioni}


# --- progetto su database con cambio di perimetro (vista annuale) ----------------------------------

def _ente(k, nome, handle, categoria, statistiche):
    return {"id": k, "denominazione": nome, "account": {"x": [handle]}, "classificazione": categoria,
            "statistiche": statistiche}


_R = {"rapporti": 100_000}
ENTI_V1 = {"entities": [                                # in vigore dal 2024-01-01
    _ente("xyz", "Banca XYZ", "bancaxyz", "banca", {"2024": _R, "2025": _R}),
    _ente("abc", "Banca ABC", "banca_abc", "banca", {"2024": _R, "2025": _R}),
    _ente("old", "Vecchia SpA", "bancaold", "ip", {"2024": _R, "2025": _R}),
]}
ENTI_V2 = {"entities": [                                # in vigore dal 2026-01-01
    _ente("xyz", "Banca XYZ", "bancaxyz", "banca", {"2026": _R}),
    _ente("abc", "Banca ABC Nuova", "banca_abc", "banca", {"2026": _R}),
    _ente("new", "Nuova SpA", "bancanew", "ip", {"2026": _R}),
]}


def progetto_cambio_perimetro(db, org_id):
    """Dizionario Enti v1 (dal 2024-01-01: xyz, abc, old) e v2 (dal 2026-01-01: xyz, abc, new);
    interlocuzioni («KO»), 100.000 rapporti per ogni ente e anno:
    2024: xyz 1, abc 2, old 3; 2025: xyz 3, abc 1, old 2 (+ un post «ok» di old) e un post attribuito a
    new (fuori dal perimetro del 2025); 2026: xyz 2, abc 2, new 1. Restituisce l'id del progetto."""
    from app.models import Mention, MentionEnrichment
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, org_id)
    v1 = upload(db, pid, ENTI_V1, when=datetime(2023, 12, 5, tzinfo=U))
    v2 = upload(db, pid, ENTI_V2, when=datetime(2025, 12, 5, tzinfo=U))
    assert (str(v1.effective_from), str(v2.effective_from)) == ("2024-01-01", "2026-01-01")
    upload(db, pid, TEMATICO, kind="tematico")
    n = 0

    def ko(handle, anno, k, testo="KO conto bloccato"):
        nonlocal n
        for _ in range(k):
            n += 1
            add(db, pid, ds, f"@{handle} {testo}", author=f"u{n}", at=datetime(anno, 3, 1 + n % 25, tzinfo=U))

    ko("bancaxyz", 2024, 1), ko("banca_abc", 2024, 2), ko("bancaold", 2024, 3)
    ko("bancaxyz", 2025, 3), ko("banca_abc", 2025, 1), ko("bancaold", 2025, 2)
    ko("bancaold", 2025, 1, testo="tutto ok")
    fuori = add(db, pid, ds, "@bancanew KO", author="z1", at=datetime(2025, 6, 1, tzinfo=U))
    ko("bancaxyz", 2026, 2), ko("banca_abc", 2026, 2), ko("bancanew", 2026, 1)
    run_entities(db, pid)
    # contenuto del 2025 attribuito a new (es. elaborato con un'altra versione del dizionario)
    db.query(MentionEnrichment).filter(MentionEnrichment.mention_id == fuori).update({"target_entity": "new"})
    db.commit()
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("positivo", (), False)))
    assert db.query(Mention).filter(Mention.project_id == pid).count() == 19
    return pid


# --- progetto su database con contenuti che nominano due enti (I4, I16) -----------------------------

ENTI_DUE = {"anno_riferimento": 2025, "entities": [
    {"id": "a", "denominazione": "Banca Alfa", "account": {"x": ["banca_alfa"]}, "classificazione": "banca"},
    {"id": "b", "denominazione": "Banca Beta", "account": {"x": ["banca_beta"]}, "classificazione": "banca"},
]}


def giudizio_per_ente(it):
    """Classificatore di prova che legge il segnaposto dell'ente della coppia: negativo con
    interlocuzione se il segnaposto è subito prima di «non funziona»; positivo se il testo dice
    «ottima»; altrimenti neutro. Score ±0.5: dentro l'intervallo delle classi, così la classificazione
    li conserva (0.6 sarebbe riportato a 0.59)."""
    t = it.text_masked
    if "[ENTE_TARGET] non funziona" in t:
        return ("negativo", (), True, -0.5)
    if "ottima" in t:
        return ("positivo", (), False, 0.5)
    return ("neutro", (), False, 0.0)


def progetto_due_enti(db, org_id, articolo: bool = False):
    """Progetto «due enti», costruito con la pipeline reale (Dizionario Enti, stadio degli enti,
    classificazione con `giudizio_per_ente`, interlocuzioni):

    - `u1` (anna) scrive «@banca_alfa ottima, @banca_beta non funziona»: coppia `a` (principale)
      positivo +0.5, coppia `b` negativo −0.5 e interlocuzione; Banca Beta risponde nella discussione;
    - `u2` (bruno) scrive un post solo su Banca Alfa, neutro;
    - Banca Alfa pubblica un post che nomina Banca Beta (D6: resta solo sull'ente autore);
    - con `articolo=True`, un articolo che nomina entrambi gli enti (I16): `a` positivo, `b` negativo.

    Restituisce (id del progetto, {nome: id del contenuto})."""
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, org_id)
    upload(db, pid, ENTI_DUE)
    upload(db, pid, TEMATICO, kind="tematico")
    ids = {
        "u1": add(db, pid, ds, "@banca_alfa ottima, @banca_beta non funziona", author="anna",
                  external_id="P1", likes=10, shares=2, at=datetime(2026, 5, 4, 9, tzinfo=U)),
        "risposta_b": add(db, pid, ds, "@anna ci scriva in DM", author="banca_beta", parent_external_id="P1",
                          at=datetime(2026, 5, 4, 10, tzinfo=U)),
        "u2": add(db, pid, ds, "@banca_alfa orari della filiale?", author="bruno", likes=4, shares=0,
                  at=datetime(2026, 5, 5, 9, tzinfo=U)),
        "post_a": add(db, pid, ds, "Con @banca_beta per il fintech day", author="banca_alfa",
                      at=datetime(2026, 5, 6, 9, tzinfo=U)),
    }
    if articolo:
        ids["articolo"] = add(db, pid, ds, "Banca Alfa ottima, Banca Beta non funziona", author="Il Sole",
                              channel="News", title="Due banche a confronto", at=datetime(2026, 5, 7, 9, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(giudizio_per_ente))
    run_interlocutions(db, pid)
    return pid, ids
