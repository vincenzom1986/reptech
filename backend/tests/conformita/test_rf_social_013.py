"""Repost e like dei post verso l'ente, per tipo di menzione e con evidenza dei privati."""
from datetime import datetime

import pytest

from app.reptech import analytics as ra
from app.reptech import indicators as ind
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
    # il quinto post non ha né repost né like: resta fuori dalla media (6/4 e 16/4), non conta zero
    assert (p["all"]["reposts"]["avg"], p["all"]["likes"]["avg"]) == (1.5, 4.0)
    assert (p["all"]["reposts"]["available"], p["all"]["likes"]["available"]) == (4, 4)
    assert (p["private"]["reposts"]["avg"], p["private"]["likes"]["avg"]) == (1.67, 5.33)  # 5/3 e 16/3


# --- media solo sui valori noti: un dato mancante non è uno zero ---

def _pop_di(righe):
    return ra.social(righe, {})["posts"]["popularity"]["all"]


def test_like_dieci_zero_e_mancante_media_sui_due_noti():
    like = _pop_di([riga(1, like=10), riga(2, like=0), riga(3, like=None)])["likes"]
    assert (like["total"], like["avg"], like["available"]) == (10, 5.0, 2)      # 10 / 2, non 10 / 3


def test_repost_stessa_regola_dei_like():
    rep = _pop_di([riga(1, repost=7), riga(2, repost=None), riga(3, repost=None), riga(4, repost=2)])["reposts"]
    assert (rep["total"], rep["avg"], rep["available"]) == (9, 4.5, 2)


def test_tutti_mancanti_totale_zero_media_vuota():
    p = _pop_di([riga(1, like=None, repost=None), riga(2, like=None, repost=None)])
    assert (p["likes"]["total"], p["likes"]["avg"], p["likes"]["available"]) == (0, None, 0)
    assert (p["reposts"]["total"], p["reposts"]["avg"], p["reposts"]["available"]) == (0, None, 0)
    assert p["likes"]["monthly_avg"] == [] and p["reposts"]["monthly_avg"] == []


def test_zero_dichiarato_dalla_fonte_conta_come_valore_noto():
    like = _pop_di([riga(1, like=0), riga(2, like=0), riga(3, like=None)])["likes"]
    assert (like["total"], like["avg"], like["available"]) == (0, 0.0, 2)


def test_nessun_post_nessuna_divisione_per_zero():
    p = _pop_di([])
    assert (p["likes"]["total"], p["likes"]["avg"], p["likes"]["available"]) == (0, None, 0)


def test_repost_e_like_disponibili_si_contano_separatamente():
    p = _pop_di([riga(1, like=4, repost=None), riga(2, like=None, repost=None), riga(3, like=2, repost=6)])
    assert (p["likes"]["total"], p["likes"]["avg"], p["likes"]["available"]) == (6, 3.0, 2)
    assert (p["reposts"]["total"], p["reposts"]["avg"], p["reposts"]["available"]) == (6, 6.0, 1)


def test_andamento_mensile_media_sui_noti_del_mese():
    maggio, giugno, luglio = datetime(2026, 5, 10), datetime(2026, 6, 10), datetime(2026, 7, 10)
    like = _pop_di([riga(1, like=10, quando=maggio), riga(2, like=None, quando=maggio), riga(3, like=0, quando=maggio),
                    riga(4, like=None, quando=giugno),                      # mese senza alcun dato: nessun punto
                    riga(5, like=3, quando=luglio), riga(6, like=None, quando=luglio)])["likes"]
    assert like["monthly_avg"] == [{"month": "2026-05", "avg": 5.0}, {"month": "2026-07", "avg": 3.0}]
    assert (like["total"], like["avg"], like["available"]) == (13, 4.33, 3)     # 13 / 3


def test_anche_le_interlocuzioni_e_i_privati_seguono_la_regola():
    righe = [riga(1, privato=True, interlocuzione=True, like=8), riga(2, privato=True, interlocuzione=True, like=None),
             riga(3, like=1)]
    s = ra.social(righe, {})
    priv, il_ = s["posts"]["popularity"]["private"]["likes"], s["interlocutions"]["popularity"]["likes"]
    assert (priv["total"], priv["avg"], priv["available"]) == (8, 8.0, 1)
    assert (il_["total"], il_["avg"], il_["available"]) == (8, 8.0, 1)


def test_file_degli_indicatori_colonne_dei_post_con_dato_disponibile():
    nomi = [c for c, _ in ind.SOCIAL_COLUMNS]
    desc = dict(ind.SOCIAL_COLUMNS)
    assert nomi.index("post_con_repost_disponibili") == nomi.index("repost_medi") + 1
    assert nomi.index("post_con_like_disponibili") == nomi.index("like_medi") + 1
    assert len(nomi) == len(set(nomi))
    for c in ("repost_medi", "like_medi", "repost_medi_privati", "like_medi_privati"):
        assert "sui post per cui il dato è disponibile" in desc[c]
    # una sola coppia di colonne nuove, per l'insieme principale (i post verso l'ente)
    assert [c for c in nomi if "disponibili" in c] == ["post_con_repost_disponibili", "post_con_like_disponibili"]


def test_riga_del_file_like_dieci_zero_e_mancante():
    righe = [riga(1, like=10, repost=None), riga(2, like=0, repost=3), riga(3, like=None, repost=None)]
    r = ind.social_row(righe, {}, "xyz", {}, {})
    assert (r["like_totali"], r["like_medi"], r["post_con_like_disponibili"]) == (10, 5.0, 2)
    assert (r["repost_totali"], r["repost_medi"], r["post_con_repost_disponibili"]) == (3, 3.0, 1)
    assert set(c for c, _ in ind.SOCIAL_COLUMNS) == set(r)


def test_riga_del_file_tutti_mancanti_media_vuota_anche_nel_csv():
    righe = [riga(1, like=None, repost=None), riga(2, like=None, repost=None)]
    r = ind.social_row(righe, {}, "xyz", {}, {})
    assert (r["like_totali"], r["like_medi"], r["post_con_like_disponibili"]) == (0, None, 0)
    assert (r["repost_totali"], r["repost_medi"], r["post_con_repost_disponibili"]) == (0, None, 0)
    testa, dati = ind.to_csv(ind.SOCIAL_COLUMNS, [r]).decode("utf-8").lstrip("﻿").splitlines()
    cella = dict(zip(testa.split(";"), dati.split(";")))
    assert (cella["like_totali"], cella["like_medi"], cella["post_con_like_disponibili"]) == ("0", "", "0")
    assert (cella["repost_totali"], cella["repost_medi"], cella["post_con_repost_disponibili"]) == ("0", "", "0")
