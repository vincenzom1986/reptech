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
    from scipy import sparse
    t = RV.doc_vectors(["surroga mutuo", "carta credito"], None)
    assert sparse.issparse(t)                                     # mai denso righe × vocabolario
    assert np.allclose(np.asarray(t.multiply(t).sum(axis=1)).ravel(), 1.0)


def test_cap_keeps_the_most_uncertain_in_order(monkeypatch):
    monkeypatch.setattr(RV, "MAX_CASES", 2)
    proba = np.array([[0.50, 0.40, 0.10],    # margine 0,10
                      [0.45, 0.44, 0.11],    # margine 0,01 → il più incerto
                      [0.52, 0.40, 0.08],    # margine 0,12
                      [0.47, 0.42, 0.11]])   # margine 0,05
    res = RV.sentiment_cases(list("abcd"), ["x"] * 4, ["positivo"] * 4, CLASSES, proba, ["positivo"] * 4, None,
                             None, P)
    assert res["found"] == 4 and [c["post_id"] for c in res["cases"]] == ["b", "d"]


def test_all_confident_data_finds_nothing():
    proba = np.array([[0.90, 0.05, 0.05], [0.05, 0.90, 0.05]])
    res = RV.sentiment_cases(["a", "b"], ["x", "y"], ["positivo", "negativo"], CLASSES, proba,
                             ["positivo", "negativo"], ["positivo", "negativo"], None, P)
    assert res["found"] == 0 and res["cases"] == []
    tp = np.array([[0.95, 0.90, 0.02]])
    res = RV.topic_cases(["a"], ["t"], [["Mutui", "Surroga"]], ["Mutui", "Surroga", "Carte"], [0.5, 0.5, 0.5], tp,
                         [["Mutui", "Surroga"]], [["Mutui", "Surroga"]], TAX, None, P)
    assert res["found"] == 0


def test_nan_and_inf_probabilities_never_reach_json():
    proba = np.array([[np.nan, 0.5, 0.5], [np.inf, -np.inf, 0.1]])
    res = RV.sentiment_cases(["a", "b"], ["x", "y"], ["neutro"] * 2, CLASSES, proba, ["neutro"] * 2, None, None, P)
    json.dumps(res, allow_nan=False)
    assert res["cases"][0]["evidence"]["probabilities"]["positivo"] == 0.0
    tp = np.array([[np.nan, np.inf, 0.45]])
    res = RV.topic_cases(["a"], ["t"], [[]], ["Mutui", "Surroga", "Carte"], [0.5, 0.5, 0.5], tp, [[]], None, TAX,
                         None, P)
    json.dumps(res, allow_nan=False)
    assert res["found"] == 1


def test_topic_cases_rejects_mismatched_lengths():
    with pytest.raises(ValueError, match="soglie"):
        RV.topic_cases(["a"], ["t"], [[]], ["Mutui", "Carte"], [0.5], np.array([[0.1, 0.2]]), None, None, TAX,
                       None, P)
    with pytest.raises(ValueError, match="probabilità"):
        RV.topic_cases(["a"], ["t"], [[]], ["Mutui", "Carte"], [0.5, 0.5], np.array([[0.1, 0.2, 0.3]]), None, None,
                       TAX, None, P)


def test_topic_modeling_ignores_the_outlier_topic_in_words():
    V = np.array([[1, 0], [1, 0], [0, 1]], dtype="float32")
    res = RV.tm_cases(["0", "1", "2"], ["a", "b", "c"], [0, 0, -1], {-1: ["rumore"], 0: ["mutuo"]},
                      {-1: "outlier", 0: "Mutui"}, V, RV.ReviewParams(tm_sim=0.5))
    assert [c["post_id"] for c in res["cases"]] == ["2"]
    out = res["cases"][0]
    assert out["uncertainty"] == 1.0 and out["evidence"]["topic"]["id"] == -1
    assert [t["id"] for t in out["evidence"]["nearest"]] == [0]
    assert [r["post_id"] for r in out["evidence"]["representatives"]] == ["0", "1"]


def test_topic_modeling_with_only_outliers():
    V = np.eye(3, dtype="float32")
    res = RV.tm_cases(["0", "1", "2"], ["a", "b", "c"], [-1, -1, -1], {}, {}, V, P)
    assert res["found"] == 3 and all(c["reasons"] == ["outlier"] and c["uncertainty"] == 1.0 for c in res["cases"])
    assert all(c["evidence"]["nearest"] == [] and c["evidence"]["representatives"] == [] for c in res["cases"])


def test_topic_modeling_on_sparse_tfidf_vectors():
    pytest.importorskip("sklearn")
    texts = ["surroga del mutuo", "mutuo e surroga", "carta di credito", "carta bloccata", "meteo di oggi"]
    V = RV.doc_vectors(texts, None)
    res = RV.tm_cases([str(i) for i in range(5)], texts, [0, 0, 1, 1, -1], {0: ["mutuo"], 1: ["carta"]},
                      {0: "Mutui", 1: "Carte"}, V, RV.ReviewParams(tm_sim=0.0))
    assert [c["post_id"] for c in res["cases"]] == ["4"]
    json.dumps(res, allow_nan=False)


@pytest.mark.parametrize("use_emb", [False, True])
def test_train_neighbors_in_blocks_matches_full_similarity(use_emb):
    pytest.importorskip("sklearn")
    tr = ["mutuo surroga banca", "carta di credito", "tasso del mutuo", "app della banca", "frode carta"]
    labs = ["Mutui", "Carte", "Mutui", "App", "Carte"]
    te = ["surroga del mutuo", "carta clonata", "app lenta"]
    rng = np.random.default_rng(0)
    e_tr, e_te = (rng.normal(size=(5, 4)), rng.normal(size=(3, 4))) if use_emb else (None, None)
    full = RV.nearest_train([0, 2], RV.similarity(tr, te, e_tr, e_te), tr, labs)
    near = RV.train_neighbors(tr, labs, te, e_tr, e_te, block=1)([0, 2])
    assert near == full
    assert RV.train_neighbors(tr, labs, te)([]) == {}
