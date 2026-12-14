"""Indicatori sui post verso l'ente, con evidenza degli utenti privati."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-012")


def _righe():
    return [riga(1, privato=True, giudizio="negativo", score=-0.8, argomento="conti"),
            riga(2, giudizio="negativo", score=-0.4, argomento="conti"),
            riga(3, menzione="implicit", privato=True, giudizio="negativo", score=-0.6, argomento="truffe"),
            riga(4, menzione="implicit", privato=True, giudizio="positivo", score=0.6, argomento="app"),
            riga(5, ruolo="ente"),                                   # non è un post di utenti
            riga(6, tipo="news", giudizio="negativo", score=-1.0)]   # non è un post


def test_numero_di_post_con_evidenza_dei_privati():
    p = ra.social(_righe(), {})["posts"]
    assert (p["total"], p["private"]) == (4, 3)
    assert (p["explicit"], p["explicit_private"]) == (2, 1)
    assert (p["implicit"], p["implicit_private"], p["implicit_pct"]) == (2, 2, 50.0)


def test_score_medio_con_evidenza_dei_privati():
    p = ra.social(_righe(), {})["posts"]
    assert p["avg_score"] == -0.3                                 # (-0.8 - 0.4 - 0.6 + 0.6) / 4
    assert p["avg_score_private"] == -0.27                        # (-0.8 - 0.6 + 0.6) / 3


def test_argomenti_piu_diffusi_con_evidenza_dei_privati():
    p = ra.social(_righe(), {})["posts"]
    assert [(t["topic"], t["count"]) for t in p["topics"]] == [("conti", 2), ("app", 1), ("truffe", 1)]
    assert [(t["topic"], t["count"]) for t in p["topics_private"]] == [("app", 1), ("conti", 1), ("truffe", 1)]


# --- post che nomina due enti (I4) ----------------------------------------------------------------

def _due_enti():
    """Post 1 di un utente privato: verso «xyz» (ente principale, esplicito) negativo −0,8, verso «abc»
    (nominato, implicito) positivo 0,4. Post 2 di un altro utente, solo verso «xyz», neutro 0."""
    return [riga(1, privato=True, giudizio="fortemente negativo", score=-0.8, argomento="conti"),
            riga(1, ente="abc", menzione="implicit", privato=True, giudizio="positivo", score=0.4,
                 argomento="app", principale=False),
            riga(2, autore="bruno", giudizio="neutro", score=0.0, argomento="conti")]


def test_post_a_due_enti_conta_per_ciascun_ente():
    """Ogni ente nominato riceve il post con il proprio giudizio (I4, D7): per «abc» un post implicito
    da un utente privato, score 0,4."""
    righe = _due_enti()
    abc = ra.social([r for r in righe if r.target_entity == "abc"], {})["posts"]
    assert (abc["total"], abc["private"], abc["implicit"], abc["avg_score"]) == (1, 1, 1, 0.4)
    xyz = ra.social([r for r in righe if r.target_entity == "xyz"], {})["posts"]
    assert (xyz["total"], xyz["private"], xyz["explicit"], xyz["avg_score"]) == (2, 1, 2, -0.4)


def test_riga_di_sistema_conta_il_post_una_volta_e_le_valutazioni_tutte():
    """Riga di sistema (D8): post, privati ed espliciti/impliciti per contenuto, con il tipo di
    menzione dell'ente principale; score medio, ripartizione per giudizio e argomenti per valutazione."""
    p = ra.social(_due_enti(), {})["posts"]
    assert (p["total"], p["evaluations"], p["private"]) == (2, 3, 1)
    assert (p["explicit"], p["implicit"], p["explicit_private"]) == (2, 0, 1)
    assert p["avg_score"] == -0.13                                # (-0,8 + 0,4 + 0) / 3
    assert p["avg_score_private"] == -0.2                         # (-0,8 + 0,4) / 2, valutazioni del privato
    assert (p["sentiment"]["fortemente negativo"], p["sentiment"]["positivo"], p["sentiment"]["neutro"]) == (1, 1, 1)
    assert [(t["topic"], t["count"]) for t in p["topics_private"]] == [("app", 1), ("conti", 1)]
