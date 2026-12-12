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
