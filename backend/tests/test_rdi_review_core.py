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


def test_topic_band_disagreement_and_empty():
    labels, thr = ["Mutui", "Surroga", "Carte"], [0.5, 0.5, 0.5]
    proba = np.array([[0.95, 0.90, 0.02],    # lontano dalle soglie e d'accordo → non incerto
                      [0.10, 0.05, 0.45],    # Carte a 0,05 dalla soglia → incerto (ed è senza topic)
                      [0.95, 0.90, 0.01],    # l'LLM aggiunge Carte → disaccordo
                      [0.20, 0.10, 0.05]])   # nessun topic → incerto
    local = [["Mutui", "Surroga"], [], ["Mutui", "Surroga"], []]
    llm = [["Mutui", "Surroga"], [], ["Mutui", "Surroga", "Carte"], []]
    final = [["Mutui", "Surroga"], [], ["Mutui", "Surroga", "Carte"], []]
    res = RV.topic_cases(["a", "b", "c", "d"], ["ta", "tb", "tc", "td"], final, labels, thr, proba, local, llm,
                         TAX, None, P)
    assert [c["post_id"] for c in res["cases"]] == ["b", "d", "c"]
    b = res["cases"][0]
    assert b["reasons"] == ["vicino alla soglia", "senza topic"] and b["uncertainty"] == pytest.approx(0.95)
    assert b["evidence"]["candidates"] == [{"topic": "Carte", "probability": 0.45, "threshold": 0.5}]
    c = res["cases"][2]
    assert c["disagreement"] is True and c["evidence"]["llm_topics"] == ["Mutui", "Surroga", "Carte"]
    assert c["evidence"]["inherited"] == ["Mutui"]                         # Surroga porta Mutui (parent_is_a)
    assert [x["topic"] for x in c["evidence"]["candidates"]] == ["Mutui", "Surroga", "Carte"]
    assert res["cases"][1]["reasons"] == ["senza topic"]


def test_topic_modeling_outliers_weak_members_and_neighbours():
    V = np.array([[1, 0, 0], [1, 0, 0], [0, 1, 0], [0, 1, 0], [0, 0, 1], [0, 0.6, 0.8]], dtype="float32")
    assign = [0, 0, 1, 1, 0, -1]
    words = {0: ["mutuo", "tasso"], 1: ["carta", "frode"]}
    names = {0: "Mutui e tassi", 1: "Carte e frodi"}
    ids = [str(i) for i in range(6)]
    res = RV.tm_cases(ids, [f"post {i}" for i in ids], assign, words, names, V, RV.ReviewParams(tm_sim=0.5))
    assert [c["post_id"] for c in res["cases"]] == ["5", "4"]
    out, weak = res["cases"]
    assert out["model"] == -1 and out["reasons"] == ["outlier"] and out["uncertainty"] == 1.0
    assert out["evidence"]["topic"]["id"] == -1
    assert [t["id"] for t in out["evidence"]["nearest"]] == [1, 0]
    assert out["evidence"]["nearest"][0]["similarity"] == pytest.approx(0.6, abs=1e-3)
    assert [r["post_id"] for r in out["evidence"]["representatives"]] == ["2", "3"]
    assert weak["model"] == 0 and weak["reasons"] == ["appartenenza debole"]
    assert weak["evidence"]["topic"] == {"id": 0, "name": "Mutui e tassi", "keywords": ["mutuo", "tasso"],
                                         "similarity": pytest.approx(0.4472, abs=1e-3)}
    assert [r["post_id"] for r in weak["evidence"]["representatives"]] == ["0", "1"]


def test_doc_vectors_normalized_with_or_without_embeddings():
    v = RV.doc_vectors(["a b", "c d"], np.array([[3.0, 4.0], [0.0, 2.0]]))
    assert np.allclose(v, [[0.6, 0.8], [0.0, 1.0]])
    pytest.importorskip("sklearn")
    t = RV.doc_vectors(["surroga mutuo", "carta credito"], None)
    assert np.allclose(np.linalg.norm(t, axis=1), 1.0)
