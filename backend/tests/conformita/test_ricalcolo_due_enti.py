"""Secondo calcolo per coppia contenuto + ente (I4, I16) confrontato con il motore sullo scenario
«due enti» (`scenari.progetto_due_enti`, con l'articolo che nomina i due enti).

Si confrontano tutte le grandezze che il secondo calcolo ricalcola: indicatori social del file per
ogni ente e per la riga di sistema, abbinamento delle risposte e regole degli esiti per (post, ente),
indicatori news nel file e nella dashboard, vista annuale nel motore e nell'API. Lo stesso confronto
si ripete con la coppia non principale non ancora valutata (D5) e con la coppia principale senza
valutazione propria (dati precedenti alla valutazione per coppia: vale quella del contenuto)."""
import pytest

from app.models import EntityStats, MentionEntity
from app.reptech import analytics as ra
from app.reptech import indicators
from app.reptech.annual import annual
from app.reptech.pairs import EVAL_FIELDS
from tests.conformita import ricalcolo
from tests.conformita.scenari import progetto_due_enti

pytestmark = [pytest.mark.requisito("RF-SOCIAL-OBB-011"), pytest.mark.requisito("RF-SOCIAL-OBB-012"),
              pytest.mark.requisito("RF-NEWS-OBB-006")]
MESE = "2026-05"


@pytest.fixture
def due_enti(db, db_org_id):
    pid, ids = progetto_due_enti(db, db_org_id, articolo=True)
    for k in ("a", "b"):
        db.add(EntityStats(project_id=pid, entity_key=k, year=2026, rapporti=100_000, reclami=10))
    db.commit()
    return pid, ids


def _social_contro_file(db, pid):
    differenze = []
    for mese in ricalcolo.mesi(ricalcolo.contenuti(db, pid)):
        _, righe, _ = indicators.build(db, pid, "social", mese)
        for r in righe:
            ente = None if r["ente"] == indicators.SYSTEM_KEY else r["ente"]
            for k, atteso in ricalcolo.social(db, pid, mese, ente).items():
                if not ricalcolo.uguali(r[k], atteso):
                    differenze.append((mese, r["ente"], k, r[k], atteso))
    return differenze


def _news_contro_file(db, pid):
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


def _tutte_le_differenze(db, client, pid):
    out = [("social",) + d for d in _social_contro_file(db, pid)]
    out += [("risposte", m, d, None, None, None) for m, d in ricalcolo.controlla_risposte(db, pid)]
    out += [("esiti", m, d, None, None, None) for m, d in ricalcolo.controlla_esiti(db, pid)]
    out += [("news file",) + d for d in _news_contro_file(db, pid)]
    out += [("news dashboard",) + d for d in ricalcolo.news_contro_dashboard(client, db, pid)]
    atteso = ricalcolo.vista_annuale(db, pid, 2026)
    out += [("annuale",) + d for d in ricalcolo.confronta_annuale(annual(db, pid, ra.ReptechFilters(), 2026), atteso)]
    api = client.get(f"/projects/{pid}/reptech/annual", params={"year": 2026}).json()
    out += [("annuale API",) + d for d in ricalcolo.confronta_annuale(api, atteso)]
    return out


def _testo(differenze):
    return "\n".join(" ".join(str(x) for x in d) for d in differenze[:40])


def test_valutazioni_per_coppia_ricostruite(db, due_enti):
    """Il secondo calcolo ricostruisce le coppie: il post di anna ha due valutazioni (Alfa principale
    positiva, Beta negativa con interlocuzione), l'articolo due (I16), il post di Banca Alfa una sola
    riga sull'ente autore (D6)."""
    pid, ids = due_enti
    v = {(m.id, x.target_entity): x for m, x in ricalcolo.valutazioni(db, pid)}
    assert set(v) == {(ids["u1"], "a"), (ids["u1"], "b"), (ids["u2"], "a"), (ids["post_a"], "a"),
                      (ids["risposta_b"], "b"), (ids["articolo"], "a"), (ids["articolo"], "b")}
    assert (v[(ids["u1"], "a")].principale, v[(ids["u1"], "a")].sentiment_class) == (True, "positivo")
    b = v[(ids["u1"], "b")]
    assert (b.principale, b.sentiment_class, b.sentiment_score, b.is_interlocution) == (False, "negativo", -0.5, True)
    assert (v[(ids["articolo"], "b")].sentiment_class, v[(ids["articolo"], "a")].sentiment_class) == \
        ("negativo", "positivo")


def test_secondo_calcolo_a_mano_sullo_scenario(db, due_enti):
    """Valori del secondo calcolo verificati a mano. Vista di Beta: un post, negativo, un'interlocuzione
    con la risposta di Beta. Riga di sistema: 2 post (contenuti), 3 giudizi (valutazioni), anna scrive a
    due enti con un solo post (D12). News: l'articolo conta per Alfa e per Beta e una volta nel sistema,
    con due giudizi (I16)."""
    pid, ids = due_enti
    b = ricalcolo.social(db, pid, MESE, "b")
    assert (b["post_utenti"], b["n_negativo"], b["interlocuzioni"], b["interlocuzioni_con_risposta"]) == (1, 1, 1, 1)
    assert (b["post_ente"], b["like_totali"]) == (1, 10)
    a = ricalcolo.social(db, pid, MESE, "a")
    assert (a["post_utenti"], a["n_positivo"], a["n_neutro"], a["interlocuzioni"], a["post_ente"]) == (2, 1, 1, 0, 1)
    s = ricalcolo.social(db, pid, MESE)
    assert (s["post_utenti"], s["n_positivo"], s["n_negativo"], s["n_neutro"]) == (2, 1, 1, 1)
    assert (s["like_totali"], s["utenti_distinti"], s["utenti_verso_piu_enti"], s["post_ente"]) == (14, 2, 1, 2)
    assert s["score_medio_post"] == 0.0
    assert ricalcolo.risposte_attese(db, pid) == {(ids["u1"], "b"): (ids["risposta_b"], "metadata", 60.0)}
    n = {k: ricalcolo.news(db, pid, MESE, k) for k in (None, "a", "b")}
    assert [(x["articoli"], x["n_positivo"], x["n_negativo"]) for x in n.values()] == [(1, 1, 1), (1, 1, 0), (1, 0, 1)]
    blk = ricalcolo.vista_annuale(db, pid, 2026)["by_year"]["2026"]
    assert (blk["entities"]["a"]["posts"], blk["entities"]["b"]["interlocutions"]) == (2, 1)
    assert (blk["totals"]["posts"], blk["totals"]["interlocutions"]) == (2, 1)


def test_motore_e_secondo_calcolo_coincidono_sullo_scenario(db, client, due_enti):
    pid, _ = due_enti
    differenze = _tutte_le_differenze(db, client, pid)
    assert not differenze, _testo(differenze)


def _svuota(db, pid, mention_id, ente):
    coppia = db.query(MentionEntity).filter_by(project_id=pid, mention_id=mention_id, entity_key=ente).one()
    for f in EVAL_FIELDS:
        setattr(coppia, f, None)
    db.commit()


def test_coppie_non_valutate_fuori_dai_conti_anche_nel_secondo_calcolo(db, client, due_enti):
    """D5: con le coppie di Beta non ancora valutate i numeri sono quelli di un solo ente per testo
    (Beta non riceve né il post né l'articolo); motore e secondo calcolo coincidono."""
    from app.reptech.interlocutions import run_interlocutions
    pid, ids = due_enti
    _svuota(db, pid, ids["u1"], "b")
    _svuota(db, pid, ids["articolo"], "b")
    run_interlocutions(db, pid)
    b = ricalcolo.social(db, pid, MESE, "b")
    assert (b["post_utenti"], b["interlocuzioni"]) == (0, 0)
    assert ricalcolo.news(db, pid, MESE, "b")["articoli"] == 0
    assert ricalcolo.social(db, pid, MESE)["n_negativo"] == 0
    differenze = _tutte_le_differenze(db, client, pid)
    assert not differenze, _testo(differenze)


def test_coppia_principale_senza_valutazione_vale_il_contenuto(db, client, due_enti):
    """Dati precedenti alla valutazione per coppia: la coppia principale non ha valutazione, il
    contenuto sì. La riga principale prende la valutazione del contenuto, nel motore e nel secondo
    calcolo."""
    pid, ids = due_enti
    _svuota(db, pid, ids["u1"], "a")
    _svuota(db, pid, ids["u2"], "a")
    a = ricalcolo.social(db, pid, MESE, "a")
    assert (a["post_utenti"], a["n_positivo"], a["n_neutro"]) == (2, 1, 1)
    differenze = _tutte_le_differenze(db, client, pid)
    assert not differenze, _testo(differenze)
