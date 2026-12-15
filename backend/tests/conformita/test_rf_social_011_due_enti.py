"""Dimensione ente per ogni ente nominato in un post (RF-SOCIAL-OBB-011), decisioni I4, D1, D5, D6.

Prima della decisione I4 un post aveva un solo ente destinatario (il primo citato con account,
altrimenti il primo nominato) e gli altri enti nominati non lo ricevevano. Ora l'unità di
valutazione è la coppia post + ente: ogni ente nominato da un utente ha il proprio giudizio, score,
argomento e interlocuzione, calcolati sullo stesso testo. Scenario: `scenari.progetto_due_enti`."""
import pytest

from app.models import MentionEntity
from app.reptech import analytics as ra
from app.reptech.pairs import EVAL_FIELDS
from tests.conformita.scenari import progetto_due_enti

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-011")


def _righe(db, pid, **filtri):
    return ra.fetch_rows(db, pid, ra.ReptechFilters(**filtri), ra.entity_meta(db, pid))


def test_ogni_ente_nominato_ha_la_sua_dimensione(db, db_org_id):
    """«@banca_alfa ottima, @banca_beta non funziona»: due righe, una per ente (I4, D1). Banca Alfa,
    ente principale, positivo; Banca Beta negativo e interlocuzione. Fonte, lingua e data sono del
    post, uguali nelle due righe."""
    pid, ids = progetto_due_enti(db, db_org_id)
    r = {x.target_entity: x for x in _righe(db, pid) if x.id == ids["u1"]}
    assert set(r) == {"a", "b"}
    a, b = r["a"], r["b"]
    assert (a.is_primary, a.mention_kind, a.sentiment_class, a.sentiment_score, a.is_interlocution) == \
        (True, "explicit", "positivo", 0.5, False)
    assert (b.is_primary, b.mention_kind, b.sentiment_class, b.sentiment_score, b.is_interlocution) == \
        (False, "explicit", "negativo", -0.5, True)
    assert (a.channel, a.language, a.published_at) == (b.channel, b.language, b.published_at)


def test_filtro_per_ente_vede_il_post_con_la_valutazione_di_quell_ente(db, db_org_id):
    """Vista di Banca Beta: il post di anna c'è, con il giudizio verso Beta (D7)."""
    pid, ids = progetto_due_enti(db, db_org_id)
    beta = [x for x in _righe(db, pid, entities=("b",)) if x.author_role == "utente"]
    assert [(x.id, x.sentiment_class) for x in beta] == [(ids["u1"], "negativo")]


def test_post_di_un_ente_resta_sull_ente_autore(db, db_org_id):
    """Banca Alfa nomina Banca Beta: il post resta una riga sola, su Banca Alfa e senza giudizio; Banca
    Beta non lo riceve (I24, D6)."""
    pid, ids = progetto_due_enti(db, db_org_id)
    r = [x for x in _righe(db, pid) if x.id == ids["post_a"]]
    assert [(x.target_entity, x.author_role, x.sentiment_class) for x in r] == [("a", "ente", None)]
    assert ids["post_a"] not in {x.id for x in _righe(db, pid, entities=("b",))}


def test_coppia_non_ancora_valutata_non_entra(db, db_org_id):
    """Una coppia che non è dell'ente principale entra solo quando è valutata (I23, D5): prima del
    ricalcolo il post resta sul solo ente principale, come con un ente per testo."""
    pid, ids = progetto_due_enti(db, db_org_id)
    coppia = db.query(MentionEntity).filter_by(project_id=pid, mention_id=ids["u1"], entity_key="b").one()
    for f in EVAL_FIELDS:
        setattr(coppia, f, None)
    db.commit()
    assert [x.target_entity for x in _righe(db, pid) if x.id == ids["u1"]] == ["a"]
