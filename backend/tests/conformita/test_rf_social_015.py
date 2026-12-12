"""Indicatori sulle interlocuzioni, a valle di etichette date. Risultati attesi calcolati a mano."""
import pytest

from app.reptech import analytics as ra
from app.reptech import indicators as ind
from tests.conformita.scenari import interloc, riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-015")


def _caso():
    righe = [
        riga(1, privato=True, interlocuzione=True, giudizio="negativo", score=-0.8, argomento="conti",
             like=4, repost=2, autore="anna"),
        riga(2, interlocuzione=True, giudizio="negativo", score=-0.4, argomento="conti", repost=1, autore="anna"),
        riga(3, menzione="implicit", privato=True, interlocuzione=True, giudizio="negativo", score=-0.6,
             argomento="truffe", like=2, autore="bruno"),
        riga(4, menzione="implicit", privato=True, giudizio="positivo", score=0.6, argomento="app",
             like=10, repost=3, autore="carla"),
        riga(5, ruolo="ente", padre="E1"),
        riga(6, ruolo="ente", e_repost=True),
    ]
    inter = {1: interloc(1, risposta=5, minuti=90.0, esito="positivo", minuti_risoluzione=300.0),
             2: interloc(2, reiterazione_di=101, stesso_argomento=True),
             3: interloc(3, risposta=7, minuti=30.0, reiterazione_di=102, esito="negativo")}
    return righe, inter


def test_conteggi_delle_interlocuzioni():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["total"], i["explicit"], i["implicit"]) == (3, 2, 1)
    assert (i["reiterations"], i["reiterations_pct"], i["reiterations_same_topic"]) == (2, 66.7, 1)
    assert i["avg_score"] == -0.6
    assert [t["topic"] for t in i["topics"]] == ["conti", "truffe"]


def test_risposte_ed_esiti():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["explicit_answered"], i["explicit_answered_pct"]) == (1, 50.0)
    assert i["avg_first_response_minutes"] == 90.0
    assert (i["answered"], i["resolved"], i["resolved_pct"]) == (2, 1, 50.0)
    assert i["avg_resolution_minutes"] == 300.0


def test_post_dello_stesso_utente():
    a = ra.social(*_caso())["posts"]["authors"]
    assert (a["users"], a["multi_post_users"], a["avg_posts_per_user"]) == (3, 1, 1.33)


def test_file_degli_indicatori_ha_le_due_colonne():
    righe, inter = _caso()
    nomi = [c for c, _ in ind.SOCIAL_COLUMNS]
    assert nomi.index("reiterazioni_stesso_argomento") == nomi.index("reiterazioni") + 1
    r = ind.social_row(righe, inter, "xyz", {}, {})
    assert (r["reiterazioni"], r["reiterazioni_stesso_argomento"], r["reiterazioni_pct"]) == (2, 1, 66.7)
    assert set(nomi) == set(r)                                  # ogni colonna dichiarata ha un valore
