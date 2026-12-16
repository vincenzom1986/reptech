"""Casi incerti ed elementi per valutare (core, dati sintetici; nessuna chiamata di rete)."""
from __future__ import annotations

import json

import pytest

np = pytest.importorskip("numpy")     # assente nell'immagine web e nella CI del backend

from app.reptech.core.rdi import review as RV  # noqa: E402
from app.reptech.core.rdi import runner as R  # noqa: E402
from app.reptech.core.rdi.taxonomy import parse_taxonomy  # noqa: E402

P = RV.ReviewParams(margin=0.15, band=0.10, tm_sim=0.30)
PT = RV.ReviewParams(margin=0.15, band=0.20, tm_sim=0.30)     # topic: banda relativa del 20% della soglia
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
    assert e["found"] == 0 and e["cases"] == [] and e["error"] == "boom" and "10%" in e["criterion"]


def test_topic_band_disagreement_and_empty():
    labels, thr = ["Mutui", "Surroga", "Carte"], [0.5, 0.5, 0.5]
    proba = np.array([[0.95, 0.90, 0.02],    # lontano dalle soglie e d'accordo → non incerto
                      [0.10, 0.05, 0.45],    # Carte al 10% della soglia → in bilico (ed è senza topic)
                      [0.95, 0.90, 0.01],    # l'LLM aggiunge Carte → disaccordo
                      [0.20, 0.10, 0.05]])   # nessun topic, lontano dalle soglie → incerto
    local = [["Mutui", "Surroga"], [], ["Mutui", "Surroga"], []]
    llm = [["Mutui", "Surroga"], [], ["Mutui", "Surroga", "Carte"], []]
    final = [["Mutui", "Surroga"], [], ["Mutui", "Surroga", "Carte"], []]
    res = RV.topic_cases(["a", "b", "c", "d"], ["ta", "tb", "tc", "td"], final, labels, thr, proba, local, llm,
                         TAX, None, PT)
    # una sola scala: in bilico 1 - r/banda (b: 0,5), senza topic 0,9 · max min(p/t, 1) (b: 0,81, d: 0,36),
    # disaccordo almeno 0,6 (c); con più motivi vale il massimo
    assert [c["post_id"] for c in res["cases"]] == ["b", "c", "d"]
    assert [c["uncertainty"] for c in res["cases"]] == pytest.approx([0.81, 0.6, 0.36])
    b = res["cases"][0]
    assert b["reasons"] == ["vicino alla soglia", "senza topic"]
    assert b["evidence"]["candidates"] == [{"topic": "Carte", "probability": 0.45, "threshold": 0.5,
                                            "in_bilico": True}]
    assert b["evidence"]["decisions"]["selected"] is None
    assert b["evidence"]["decisions"]["excluded"] == {"topic": "Carte", "probability": 0.45, "threshold": 0.5,
                                                      "in_bilico": True}
    c = res["cases"][1]
    assert c["disagreement"] is True and c["evidence"]["llm_topics"] == ["Mutui", "Surroga", "Carte"]
    assert c["evidence"]["inherited"] == ["Mutui"]                         # Surroga porta Mutui (parent_is_a)
    assert [x["topic"] for x in c["evidence"]["candidates"]] == ["Mutui", "Surroga", "Carte"]
    assert res["cases"][2]["reasons"] == ["senza topic"]


def test_topic_band_is_relative_to_the_threshold():
    """La stessa distanza assoluta conta di più con una soglia bassa: 0,10 sotto una soglia di 0,10 è lontano
    (r = 1), sotto una soglia di 0,50 è vicino (r = 0,2); soglie sotto 0,05 valgono 0,05."""
    labels, thr = ["Mutui", "Surroga", "Carte"], [0.10, 0.50, 0.02]
    proba = np.array([[0.00, 0.95, 0.00],    # esclusi: Mutui r = 1, Carte r = 0,02/0,05 = 0,4 → non incerto
                      [0.00, 0.95, 0.04],    # Carte: |0,04-0,02|/0,05 = 0,4 → non incerto
                      [0.00, 0.95, 0.025]])  # Carte: 0,005/0,05 = 0,1 → in bilico
    local = [["Surroga"]] * 3
    res = RV.topic_cases(["a", "b", "c"], ["ta", "tb", "tc"], local, labels, thr, proba, local, None, TAX, None, PT)
    assert [c["post_id"] for c in res["cases"]] == ["c"]
    assert res["cases"][0]["uncertainty"] == pytest.approx(0.5)



def test_topic_modeling_outliers_weak_members_and_neighbours():
    V = np.array([[1, 0, 0], [1, 0, 0], [0, 1, 0], [0, 1, 0], [0, 0, 1], [0, 0.6, 0.8]], dtype="float32")
    assign = [0, 0, 1, 1, 0, -1]
    words = {0: ["mutuo", "tasso"], 1: ["carta", "frode"]}
    names = {0: "Mutui e tassi", 1: "Carte e frodi"}
    ids = [str(i) for i in range(6)]
    res = RV.tm_cases(ids, [f"post {i}" for i in ids], assign, words, names, V, RV.ReviewParams(tm_sim=0.5, tm_quota=0))
    assert [c["post_id"] for c in res["cases"]] == ["4", "5"]
    weak, out = res["cases"]
    assert out["model"] == -1 and out["reasons"] == ["outlier"] and out["uncertainty"] == 1.0
    assert out["evidence"]["topic"]["id"] == -1
    assert [t["id"] for t in out["evidence"]["nearest"]] == [1, 0]
    assert out["evidence"]["nearest"][0]["similarity"] == pytest.approx(0.6, abs=1e-3)
    assert [r["post_id"] for r in out["evidence"]["representatives"]] == ["2", "3"]
    # senza il post stesso la similarità è 0 (con il post dentro il centro sarebbe 0,45)
    assert weak["model"] == 0 and weak["reasons"] == ["appartenenza debole", "caso ambiguo"]
    assert weak["evidence"]["topic"] == {"id": 0, "name": "Mutui e tassi", "keywords": ["mutuo", "tasso"],
                                         "similarity": pytest.approx(0.0, abs=1e-6)}
    assert [r["post_id"] for r in weak["evidence"]["representatives"]] == ["0", "1"]


@pytest.mark.parametrize("as_sparse", [False, True])
def test_topic_modeling_similarity_leaves_the_post_out(as_sparse):
    from scipy import sparse
    rng = np.random.default_rng(1)
    V = RV._l2(rng.normal(size=(12, 5)))
    assign = [0] * 5 + [1] * 6 + [2]
    res = RV.tm_cases([str(i) for i in range(12)], ["t"] * 12, assign, {0: ["a"], 1: ["b"], 2: ["c"]},
                      {0: "A", 1: "B", 2: "C"}, sparse.csr_matrix(V) if as_sparse else V, RV.ReviewParams(tm_sim=2.0))
    assert res["found"] == 12
    for c in res["cases"]:
        i = c["index"]
        rest = [j for j in range(12) if assign[j] == assign[i] and j != i]
        m = V[rest].sum(axis=0) if rest else None
        want = float(V[i] @ m / np.linalg.norm(m)) if rest else None      # un post da solo: non misurabile
        got = c["evidence"]["topic"]["similarity"]
        assert got is None if not rest else got == pytest.approx(want, abs=1e-3)


def _two_groups(n=20):
    rng = np.random.default_rng(3)
    V = np.vstack([np.eye(3)[0] + rng.normal(scale=0.05, size=(n, 3)), np.eye(3)[1] + rng.normal(scale=0.05, size=(n, 3))])
    return [str(i) for i in range(2 * n)], [0] * n + [1] * n, RV._l2(V)


def test_control_sample_mixes_least_similar_and_random_posts():
    """Senza outlier (NMF) e senza nessun caso sotto soglia resta il campione: metà meno vicini, metà a caso."""
    ids, assign, V = _two_groups()
    run = lambda **k: RV.tm_cases(ids, ["t"] * len(ids), assign, {0: ["a"], 1: ["b"]}, {0: "A", 1: "B"}, V,  # noqa: E731
                                  RV.ReviewParams(**k))
    assert run(tm_quota=0.0)["found"] == 0
    res = run(tm_quota=0.2)                                                  # 4 post per gruppo: 2 + 2
    assert res["by_reason"] == {RV.TM_FAR: 4, RV.TM_RANDOM: 4} and res["found"] == 8
    assert run(tm_quota=0.01)["by_reason"] == {RV.TM_FAR: 2, RV.TM_RANDOM: 2}   # almeno uno e uno per gruppo
    assert run(tm_quota=0.2) == res                                          # stesso seed, stesso campione
    far = [c["evidence"]["topic"]["similarity"] for c in res["cases"] if c["reasons"] == [RV.TM_FAR] and c["model"] == 0]
    rnd = [c["evidence"]["topic"]["similarity"] for c in res["cases"] if c["reasons"] == [RV.TM_RANDOM] and c["model"] == 0]
    assert max(far) <= min(rnd)


def test_single_post_group_has_no_similarity():
    V = np.array([[1, 0, 0], [1, 0, 0], [0, 1, 0]], dtype="float32")
    res = RV.tm_cases(["0", "1", "2"], ["t"] * 3, [0, 0, 1], {0: ["a"], 1: ["b"]}, {0: "A", 1: "B"}, V,
                      RV.ReviewParams(tm_quota=0))
    assert [(c["post_id"], c["reasons"]) for c in res["cases"]] == [("2", [RV.TM_SINGLE])]
    e = res["cases"][0]["evidence"]
    assert e["topic"]["similarity"] is None and e["representatives"] == [] and e["nearest"][0]["id"] == 0
    json.dumps(res, allow_nan=False)


def test_cap_keeps_the_control_sample_and_counts_everything(monkeypatch):
    monkeypatch.setattr(RV, "MAX_CASES", 12)
    ids, assign, V = _two_groups()
    ids += [f"o{i}" for i in range(30)]
    V = np.vstack([V, np.tile([0, 0, 1.0], (30, 1))])
    res = RV.tm_cases(ids, ["t"] * len(ids), assign + [-1] * 30, {0: ["a"], 1: ["b"]}, {0: "A", 1: "B"}, V,
                      RV.ReviewParams(tm_quota=0.2))
    assert res["found"] == 38 and res["by_reason"] == {"outlier": 30, RV.TM_FAR: 4, RV.TM_RANDOM: 4}
    assert len(res["cases"]) == 12 and sum(c["reasons"] != ["outlier"] for c in res["cases"]) == 3


def test_topic_modeling_reports_posts_closer_to_another_group():
    V = np.array([[1, 0], [1, 0], [1, 0], [0.6, 0.8], [0, 1], [0, 1]], dtype="float32")
    res = RV.tm_cases([str(i) for i in range(6)], ["t"] * 6, [0, 0, 0, 0, 1, 1], {0: ["a"], 1: ["b"]},
                      {0: "A", 1: "B"}, V, RV.ReviewParams(tm_quota=0))
    assert [(c["post_id"], c["reasons"]) for c in res["cases"]] == [("3", ["caso ambiguo"])]
    assert res["cases"][0]["evidence"]["nearest"][0]["id"] == 1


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
                      {-1: "outlier", 0: "Mutui"}, V, RV.ReviewParams(tm_sim=0.5, tm_quota=0))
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
                      {0: "Mutui", 1: "Carte"}, V, RV.ReviewParams(tm_sim=0.0, tm_quota=0))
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


class EchoLLM:
    """Modello finto: sentiment e topic per parole chiave, motivazioni brevi (con ritardo a scelta)."""

    def __init__(self, delay: float = 0.0):
        self.systems: list[str] = []
        self.delay = delay

    def __call__(self, messages):
        import time
        system, user = messages[0]["content"], messages[1]["content"]
        self.systems.append(system)
        if '"motivazione"' in system:
            time.sleep(self.delay)
            return json.dumps([{"i": it["i"], "motivazione": f"caso dubbio {it['i']}"} for it in json.loads(user)])
        if "denominazione descrittiva" in system:
            return json.dumps({k: f"Tema {k}" for k in json.loads(user)})
        posts = json.loads(user.split("POST DA CLASSIFICARE:\n")[1])
        out = []
        for p in posts:
            t = p["testo"].lower()
            if "TASSONOMIA" in system:
                out.append({"i": p["i"], "topics": (["Surroga"] if "surroga" in t else []) + (["Carte"] if "carta" in t else [])})
            else:
                out.append({"i": p["i"], "sentiment": "negativo" if "disastr" in t else "positivo" if "ottim" in t else "neutro"})
        return json.dumps(out)


def _kit() -> R.Inputs:
    rows = ['"id";"testo";"sentiment";"topic"']
    for i in range(60):
        k = i % 3
        t = [f"la surroga del mutuo è un disastro {i}", f"la carta funziona ottimamente {i}", f"oggi piove a Roma {i}"][k]
        rows.append(f'"{i}";"{t}";"{["negativo", "positivo", "neutro"][k]}";"{["Mutui|Surroga", "Carte", ""][k]}"')
    tests = ["surroga del mutuo disastrosa", "carta ottima", "traffico in città", "mutuo e carta, bene e male"]
    test = ['"id";"testo"'] + [f'"t{i}";"{tests[i % 4]} {i}"' for i in range(40)]
    tax = json.dumps([{"nome": n.name, "parent_is_a": n.parent, "propagazione": n.propagate} for n in TAX.nodes]).encode()
    return R.Inputs("\n".join(rows).encode(), "train.csv", "\n".join(test).encode(), "test.csv", tax)


def test_runner_saves_review_and_full_predictions(tmp_path):
    pytest.importorskip("sklearn")
    live: dict = {}
    rep = R.run(_kit(), tmp_path, R.RunConfig(embedding_model=None, sentiment_engine="local", topic_engine="local",
                                              llm_topic_names=False, tm_sizes=(5,)), live=live)
    assert set(rep.review["tasks"]) == {"sentiment", "topic", "topic_modeling"}
    assert rep.review["params"] == {"margin": 0.15, "band": 0.15, "tm_sim": 0.30, "tm_quota": 0.05, "seed": 42}
    assert rep.review["rationale"]["status"] == "off"
    p = rep.predictions
    assert len(p["ids"]) == len(p["sentiment"]) == len(p["topic"]) == len(p["tm_assign"]) == 40
    assert p["ids"][0] == "t0" and all(isinstance(t, list) for t in p["topic"]) and p["llm_info"] is None
    assert set(live["incerti"]) == {"sentiment", "topic", "topic_modeling"}
    for task in rep.review["tasks"].values():
        for c in task["cases"]:
            assert p["ids"][c["index"]] == c["post_id"]
    report = json.loads((tmp_path / "report.json").read_text("utf-8"))
    assert "review" not in report and "predictions" not in report
    json.dumps(rep.review)
    json.dumps(rep.predictions)                       # tutto serializzabile: va in colonne JSON


def test_runner_with_llm_keeps_llm_verdicts(tmp_path):
    pytest.importorskip("sklearn")
    from app.reptech.core.rdi.llm import LLMEngine
    eng = LLMEngine("fake/m", EchoLLM(), batch_size=10, concurrency=2)
    rep = R.run(_kit(), tmp_path, R.RunConfig(embedding_model=None, llm_topic_names=False, tm_sizes=(5,),
                                              review_rationale_timeout=0), llm=eng)
    assert len(eng.raw_test["sentiment"]) == 40 and len(eng.raw_test["topic"]) == 40
    assert eng.seconds >= 0 and eng.calls > 0
    for c in rep.review["tasks"]["sentiment"]["cases"]:
        assert c["evidence"]["llm"] is None or c["evidence"]["llm"]["label"] in ("positivo", "negativo", "neutro")
    assert rep.predictions["llm_info"]["modello"] == "fake/m"
    assert rep.review["rationale"]["status"] == "off"


def test_runner_review_failure_never_loses_the_run(tmp_path, monkeypatch):
    """Un errore nel calcolo dei casi incerti finisce nel registro del giro: i file di consegna escono."""
    pytest.importorskip("sklearn")

    def boom(*a, **k):
        raise RuntimeError("rotto")
    monkeypatch.setattr(RV, "sentiment_cases", boom)
    monkeypatch.setattr(RV, "tm_cases", boom)
    rep = R.run(_kit(), tmp_path, R.RunConfig(embedding_model=None, sentiment_engine="local", topic_engine="local",
                                              llm_topic_names=False, tm_sizes=(5,)))
    assert "errore" not in rep.tasks["sentiment"] and "errore" not in rep.tasks["topic_modeling"]
    assert rep.review["tasks"]["sentiment"]["error"].startswith("RuntimeError")
    assert rep.review["tasks"]["sentiment"]["found"] == 0
    assert any("casi incerti non calcolati" in line for line in rep.log)
    assert (tmp_path / "predizioni_classificazione.csv").exists()


def test_runner_review_that_breaks_after_build_keeps_deliverables_consistent(tmp_path, monkeypatch):
    """Anche se il risultato dei casi incerti è malformato (errore fuori da `build`), i task non ripiegano e gli
    output completi coincidono con i CSV."""
    pytest.importorskip("sklearn")
    import csv
    monkeypatch.setattr(RV, "sentiment_cases", lambda *a, **k: {})
    monkeypatch.setattr(RV, "tm_cases", lambda *a, **k: {})
    rep = R.run(_kit(), tmp_path, R.RunConfig(embedding_model=None, sentiment_engine="local", topic_engine="local",
                                              llm_topic_names=False, tm_sizes=(5,)))
    assert "errore" not in rep.tasks["sentiment"] and "errore" not in rep.tasks["topic_modeling"]
    assert not rep.tasks["sentiment"]["motore"].startswith("RIPIEGO")
    assert rep.review["tasks"]["sentiment"]["found"] == 0 and "error" in rep.review["tasks"]["sentiment"]
    assert not any("0 casi incerti" in line and "Task 1" in line for line in rep.log)
    with open(tmp_path / "assegnazioni_topic_modeling.csv", encoding="utf-8") as f:
        rows = list(csv.reader(f, delimiter=";"))[1:]
    assert [int(r[1]) for r in rows] == rep.predictions["tm_assign"]


def test_runner_predictions_keep_llm_info_with_prompts(tmp_path):
    pytest.importorskip("sklearn")
    from app.reptech.core.rdi.llm import LLMEngine
    eng = LLMEngine("fake/m", EchoLLM(), batch_size=10, concurrency=2)
    rep = R.run(_kit(), tmp_path, R.RunConfig(embedding_model=None, llm_topic_names=False, tm_sizes=(5,)), llm=eng)
    info = rep.predictions["llm_info"]
    assert info["modello"] == "fake/m" and info["prompts"]["sentiment"]     # servono alla metodologia rigenerata
    assert info == json.loads(json.dumps(eng.info))


def test_topic_band_looks_only_at_the_two_decisions():
    """Conta solo il topic scelto più debole e l'escluso più forte (rispetto alla scelta del motore locale):
    un topic escluso vicino alla soglia ma non il più forte degli esclusi non rende incerto il post."""
    labels, thr = ["Mutui", "Surroga", "Carte"], [0.5, 0.5, 0.5]
    proba = np.array([[0.95, 0.42, 0.90],    # scelti Mutui+Carte (fallback incluso): esclusa Surroga a -0,08
                      [0.95, 0.30, 0.70],    # scelti Mutui+Surroga dal locale (es. top1), escluso Carte +0,20
                      [0.56, 0.05, 0.05]])   # scelto più debole Mutui +0,06
    local = [["Mutui", "Carte"], ["Mutui", "Surroga"], ["Mutui"]]
    res = RV.topic_cases(["a", "b", "c"], ["ta", "tb", "tc"], local, labels, thr, proba, local, None, TAX, None, PT)
    by = {c["post_id"]: c for c in res["cases"]}
    assert set(by) == {"a", "c"}
    a = by["a"]
    assert a["uncertainty"] == pytest.approx(0.2)                        # r = 0,16: 1 - 0,16/0,20
    assert a["evidence"]["decisions"]["excluded"]["topic"] == "Surroga"
    assert a["evidence"]["decisions"]["selected"]["topic"] == "Carte" and not a["evidence"]["decisions"]["selected"]["in_bilico"]
    assert [x["topic"] for x in a["evidence"]["candidates"] if x["in_bilico"]] == ["Surroga"]
    assert by["c"]["uncertainty"] == pytest.approx(0.4)
    assert [c["post_id"] for c in res["cases"]] == ["c", "a"]


# --- motivazioni dell'LLM ---------------------------------------------------------------------------

def _task(n: int) -> dict:
    return {"criterion": "x", "found": n, "cases": [
        {"index": i, "post_id": f"p{i}", "text": f"testo {i}", "model": "neutro", "uncertainty": 0.9,
         "disagreement": False, "reasons": ["margine"], "evidence": {"rationale": None}} for i in range(n)]}


def test_rationales_fill_cases_and_report_status():
    from app.reptech.core.rdi.llm import LLMEngine
    eng = LLMEngine("fake/m", EchoLLM(), batch_size=10, concurrency=2)
    tasks = {"sentiment": _task(3), "topic": _task(2), "topic_modeling": _task(4)}
    st = RV.add_rationales(tasks, eng, timeout=10)
    assert st == {"status": "ok", "requested": 5, "received": 5}
    assert tasks["sentiment"]["cases"][1]["evidence"]["rationale"] == "caso dubbio 2"   # numerazione 1..n nel lotto
    assert all(c["evidence"]["rationale"] is None for c in tasks["topic_modeling"]["cases"])   # il task 3 non ne ha
    assert any('"motivazione"' in s for s in eng.complete.systems)


def test_rationales_timeout_is_partial_and_never_raises():
    from app.reptech.core.rdi.llm import LLMEngine
    eng = LLMEngine("fake/m", EchoLLM(delay=1.0), batch_size=1, concurrency=1)
    tasks = {"sentiment": _task(4), "topic": _task(0), "topic_modeling": _task(0)}
    st = RV.add_rationales(tasks, eng, timeout=0.3)
    assert st["status"] in ("partial", "failed") and st["requested"] == 4 and st["received"] < 4
    assert RV.add_rationales(tasks, None, timeout=10)["status"] == "off"
    assert RV.add_rationales(tasks, eng, timeout=0) == {"status": "off", "requested": 4, "received": 0}


def test_short_caps_words():
    from app.reptech.core.rdi.llm import _short
    assert _short(" ".join(["parola"] * 50)).count("parola") == 30
    assert _short(None) is None and _short("  ") is None
