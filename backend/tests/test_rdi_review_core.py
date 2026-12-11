"""Casi incerti ed elementi per valutare (core, dati sintetici; nessuna chiamata di rete)."""
from __future__ import annotations

import json

import numpy as np
import pytest

from app.reptech.core.rdi import review as RV
from app.reptech.core.rdi import runner as R
from app.reptech.core.rdi.taxonomy import parse_taxonomy

P = RV.ReviewParams(margin=0.15, band=0.10, tm_sim=0.30)
CLASSES = ["positivo", "negativo", "neutro"]
TAX = parse_taxonomy([
    {"nome": "Mutui", "parent_is_a": None, "propagazione": False},
    {"nome": "Surroga", "parent_is_a": "Mutui", "propagazione": True},
    {"nome": "Carte", "parent_is_a": None, "propagazione": False},
])


def test_sentiment_margin_and_disagreement():
    ids, texts = ["a", "b", "c", "d"], ["t a", "t b", "t c", "t d"]
    proba = np.array([[0.90, 0.05, 0.05],    # sicuro e d'accordo
                      [0.45, 0.40, 0.15],    # margine 0,05 → incerto
                      [0.80, 0.10, 0.10],    # sicuro ma l'LLM dice negativo → disaccordo
                      [0.50, 0.40, 0.10]])   # margine 0,10 → incerto
    local = ["positivo"] * 4
    llm = ["positivo", "positivo", "negativo", None]
    final = ["positivo", "positivo", "negativo", "positivo"]
    seen: list[int] = []

    def neighbors(q):
        seen.extend(q)
        return {i: [{"text": "simile", "label": "neutro", "similarity": 0.9}] for i in q}
    res = RV.sentiment_cases(ids, texts, final, CLASSES, proba, local, llm, neighbors, P)
    assert res["found"] == 3 and "margine" in res["criterion"]
    assert [c["post_id"] for c in res["cases"]] == ["b", "d", "c"]            # incertezza decrescente
    b = res["cases"][0]
    assert b["reasons"] == ["margine"] and b["uncertainty"] == pytest.approx(0.95) and b["model"] == "positivo"
    assert b["evidence"]["probabilities"] == {"positivo": 0.45, "negativo": 0.4, "neutro": 0.15}
    assert b["evidence"]["local"] == {"label": "positivo", "probability": 0.45}
    assert b["evidence"]["llm"] == {"label": "positivo"} and b["evidence"]["rationale"] is None
    c = res["cases"][2]
    assert c["disagreement"] is True and c["reasons"] == ["disaccordo"] and c["model"] == "negativo"
    assert sorted(seen) == [1, 2, 3] and b["evidence"]["similar"][0]["label"] == "neutro"
    assert res["cases"][1]["evidence"]["llm"] is None                         # l'LLM non ha risposto per «d»


def test_sentiment_without_probabilities_uses_disagreement_and_caps(monkeypatch):
    monkeypatch.setattr(RV, "MAX_CASES", 2)
    n = 5
    res = RV.sentiment_cases([str(i) for i in range(n)], ["x"] * n, ["neutro"] * n, CLASSES, None,
                             ["neutro"] * n, ["negativo"] * n, None, P)
    assert res["found"] == 5 and len(res["cases"]) == 2
    assert all(c["uncertainty"] == 1.0 and c["evidence"]["margin"] is None for c in res["cases"])


def test_nearest_train_by_cosine():
    sim = np.array([[0.1, 0.9, 0.5, 0.7]])
    out = RV.nearest_train([0], sim, ["a", "b", "c", "d"], ["l0", "l1", "l2", "l3"])
    assert [(x["text"], x["label"], x["similarity"]) for x in out[0]] == \
        [("b", "l1", 0.9), ("d", "l3", 0.7), ("c", "l2", 0.5)]


def test_similarity_without_embeddings_uses_tfidf():
    pytest.importorskip("sklearn")
    sim = RV.similarity(["mutuo surroga banca", "carta di credito"], ["surroga del mutuo"])
    assert sim.shape == (1, 2) and sim[0, 0] > sim[0, 1]


def test_empty_task_keeps_the_criterion():
    e = RV.empty("topic", P, error="boom")
    assert e["found"] == 0 and e["cases"] == [] and e["error"] == "boom" and "0.10" in e["criterion"]
