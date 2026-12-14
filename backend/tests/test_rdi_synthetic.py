"""Dati sintetici con parametri e anteprima completa (training, test e golden) per controllare i dati."""
from __future__ import annotations

import base64
import random

import pytest

from app.reptech.core.rdi.kit import HARMFUL, KitOptions, _post, kit_files


def _posts(n=600, seed=5, **kw):
    rng = random.Random(seed)
    opt = KitOptions(**kw)
    return [_post(rng, opt) for _ in range(n)]


def test_coherent_posts_never_praise_a_fraud():
    for text, sent, _ in _posts(2000):
        if sent == "positivo":
            assert "Ottima esperienza con un sms" not in text
            assert not any(f"con {h}" in text for h in HARMFUL), text
            assert "l'aumento dei tassi" not in text, text


def test_coherent_posts_use_articulated_prepositions():
    texts = " ".join(t for t, _, _ in _posts(2000))
    for bad in (" da il ", " su l'", " da la ", " su il ", " di il "):
        assert bad not in texts


def test_mix_and_off_topic_follow_the_options():
    only_neg = _posts(300, negativo=100, positivo=0, neutro=0, fuori_tema=0, incidentali=0)
    assert {s for _, s, _ in only_neg} == {"negativo"}
    assert all(tp for _, _, tp in only_neg)
    off = _posts(300, fuori_tema=0.9, incidentali=0.1)
    assert all(tp == [] for _, _, tp in off)


def test_irony_share():
    ironic = _posts(300, negativo=100, positivo=0, neutro=0, fuori_tema=0, incidentali=0, ironia=1.0)
    single = [t for t, _, tp in ironic if "Complimenti davvero" in t or "Fantastico" in t]
    assert len(single) > 100
    none = _posts(300, negativo=100, positivo=0, neutro=0, fuori_tema=0, incidentali=0, ironia=0.0)
    assert not any("Complimenti davvero" in t or "Fantastico" in t for t, _, _ in none)


@pytest.mark.parametrize("kw", [dict(negativo=-1), dict(negativo=0, positivo=0, neutro=0), dict(fuori_tema=1.5),
                                dict(fuori_tema=0.8, incidentali=0.5), dict(ironia=2)])
def test_invalid_options(kw):
    with pytest.raises(ValueError):
        KitOptions(**kw)


def test_same_seed_same_files():
    assert kit_files("C", seed=3, n_train=50, n_test=60) == kit_files("C", seed=3, n_train=50, n_test=60)


def test_synthetic_endpoint_and_full_preview(client):
    r = client.post("/rdi/synthetic", json={"formato": "a", "n_train": 80, "n_test": 120, "seed": 9})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["variant"] == "A" and set(d["files"]) == {"train", "test", "taxonomy", "golden"}
    files = {k: (v["name"], base64.b64decode(v["data"])) for k, v in d["files"].items()}
    p = client.post("/rdi/preview", files={k: files[k] for k in ("train", "test", "taxonomy", "golden")}).json()
    assert p["errors"] == []
    assert len(p["train"]["righe_tutte"]) == 80 and len(p["test"]["righe_tutte"]) == 120
    assert p["golden"] == {"name": "golden_test.csv", "righe": 120, "senza_test": 0, "test_senza_golden": 0}
    row = p["test"]["righe_tutte"][0]
    assert row["sentiment_atteso"] in {"negativo", "positivo", "neutro"} and isinstance(row["topic_atteso"], list)
    no_golden = client.post("/rdi/preview", files={k: files[k] for k in ("train", "test", "taxonomy")}).json()
    assert no_golden["golden"] is None and "sentiment_atteso" not in no_golden["test"]["righe_tutte"][0]


@pytest.mark.parametrize("body", [{"formato": "Z"}, {"n_train": 5}, {"n_test": 99999}, {"fuori_tema": 0.95},
                                  {"negativo": 0, "positivo": 0, "neutro": 0}])
def test_synthetic_rejects_bad_parameters(client, body):
    assert client.post("/rdi/synthetic", json=body).status_code == 422


def test_synthetic_needs_login(raw_client):
    assert raw_client.post("/rdi/synthetic", json={}).status_code == 401
