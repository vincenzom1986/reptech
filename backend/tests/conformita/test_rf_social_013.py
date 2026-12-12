"""Repost e like dei post verso l'ente, per tipo di menzione e con evidenza dei privati."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-013")


def _pop():
    righe = [riga(1, privato=True, like=4, repost=2), riga(2, like=0, repost=1),
             riga(3, menzione="implicit", privato=True, like=2, repost=0),
             riga(4, menzione="implicit", privato=True, like=10, repost=3),
             riga(5, menzione="implicit", like=None, repost=None)]
    return ra.social(righe, {})["posts"]["popularity"]


def _tot(p, chiave):
    return p[chiave]["reposts"]["total"], p[chiave]["likes"]["total"]


def test_totali_per_menzione_esplicita_e_implicita():
    p = _pop()
    assert _tot(p, "explicit") == (3, 4) and _tot(p, "explicit_private") == (2, 4)
    assert _tot(p, "implicit") == (3, 12) and _tot(p, "implicit_private") == (3, 12)


def test_medie_per_post():
    p = _pop()
    assert (p["all"]["reposts"]["avg"], p["all"]["likes"]["avg"]) == (1.2, 3.2)          # 6/5 e 16/5
    assert (p["private"]["reposts"]["avg"], p["private"]["likes"]["avg"]) == (1.67, 5.33)  # 5/3 e 16/3
