"""Motori locali della prova RDI (sklearn; saltati dove non installato, es. immagine web/CI core)."""
from __future__ import annotations

import hashlib

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("sklearn")

from app.reptech.core.rdi import local as L  # noqa: E402
from app.reptech.core.rdi.taxonomy import parse_taxonomy  # noqa: E402

TAX = parse_taxonomy([
    {"nome": "Mutui", "parent_is_a": None, "propagazione": False},
    {"nome": "Surroga", "parent_is_a": "Mutui", "propagazione": True},
    {"nome": "Carte", "parent_is_a": None, "propagazione": False},
    {"nome": "Mai visto", "parent_is_a": None, "propagazione": False},
])


def fake_embedder(texts):
    out = np.zeros((len(texts), 32))
    for i, t in enumerate(texts):
        for w in t.lower().split():
            out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % 32] += 1
    n = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.where(n == 0, 1, n)


def _data(n=60):
    texts, sent, tops = [], [], []
    for i in range(n):
        k = i % 3
        if k == 0:
            texts.append(f"la surroga del mutuo è stata un disastro terribile {i}")
            sent.append("negativo")
            tops.append(["Mutui", "Surroga"])
        elif k == 1:
            texts.append(f"la carta funziona benissimo, ottimo servizio {i}")
            sent.append("positivo")
            tops.append(["Carte"])
        else:
            texts.append(f"oggi piove e domani vedremo {i}")
            sent.append("neutro")
            tops.append([])
    return texts, sent, tops


def test_sentiment_selects_best_and_predicts_valid_labels():
    texts, sent, _ = _data()
    res = L.train_sentiment(texts, sent, ["surroga disastro terribile", "ottimo servizio carta"],
                            embedder=fake_embedder)
    assert {c.params["feature"] for c in res.candidates} == {"tfidf", "emb", "tfidf+emb"}
    assert res.best.points == max(c.points for c in res.candidates)
    assert res.best.test_pred == ["negativo", "positivo"]
    assert res.best.oof_proba.shape == (60, 3)


def test_sentiment_without_embedder_uses_tfidf_only():
    texts, sent, _ = _data(30)
    res = L.train_sentiment(texts, sent, ["ottimo"], embedder=None)
    assert {c.params["feature"] for c in res.candidates} == {"tfidf"}


def test_topics_respect_taxonomy_rules_and_report_unseen_labels():
    texts, _, tops = _data()
    res = L.train_topics(texts, tops, ["la surroga del mutuo", "oggi piove", "la carta ottima"], TAX,
                         embedder=fake_embedder)
    assert any("Mai visto" in n for n in res.notes)
    preds = res.best.test_pred
    assert preds[0] == ["Mutui", "Surroga"]
    assert preds[2] == ["Carte"]
    for p in preds:
        assert TAX.violations(p) == []
    assert "Mai visto" not in res.best.extra["labels"]


def test_decode_fallback_and_cap():
    labels = ["Surroga", "Carte"]
    assert L.decode_topics([0.3, 0.1], labels, [0.5, 0.5], TAX, None) == []
    assert L.decode_topics([0.3, 0.1], labels, [0.5, 0.5], TAX, 0.2) == ["Mutui", "Surroga"]
    assert L.decode_topics([0.9, 0.8], labels, [0.5, 0.5], TAX, None) == ["Mutui", "Surroga", "Carte"]


def test_points_helpers():
    assert L.sentiment_points({"neg_precision": 100, "neg_recall": 100, "macro_f1": 100}) == 10
    m = {"hamming_loss": 1.0, "unclassified_rate": 20.0, "unclassified_rate_su_golden_con_topic": 1.0}
    assert L.topic_points(m) == 10
    assert L.topic_points(m, "literal") < 10
