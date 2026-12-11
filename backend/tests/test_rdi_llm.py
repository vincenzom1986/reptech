"""Motore LLM della prova RDI con un modello FINTO che legge i prompt (nessuna chiamata di rete)."""
from __future__ import annotations

import json
import threading

import pytest

pytest.importorskip("sklearn")

from app.reptech.core.rdi import local as L  # noqa: E402
from app.reptech.core.rdi.llm import LLMEngine  # noqa: E402
from app.reptech.core.rdi.taxonomy import parse_taxonomy  # noqa: E402

TAX = parse_taxonomy([
    {"nome": "Mutui", "parent_is_a": None, "propagazione": False},
    {"nome": "Surroga", "parent_is_a": "Mutui", "propagazione": True},
    {"nome": "Carte", "parent_is_a": None, "propagazione": False},
])


class FakeLLM:
    """Risponde in base alle parole del post; registra i prompt; può guastarsi a comando."""

    def __init__(self, fail_if=None, garbage=False):
        self.prompts: list[tuple[str, str]] = []
        self.fail_if = fail_if
        self.garbage = garbage
        self.lock = threading.Lock()

    def __call__(self, messages):
        system, user = messages[0]["content"], messages[1]["content"]
        with self.lock:
            self.prompts.append((system, user))
        if self.garbage:
            return "non so rispondere"
        if "topic_id" in system or "denominazione descrittiva" in system:
            obj = json.loads(user)
            return json.dumps({k: f"Tema {' '.join(v[:2])}" for k, v in obj.items()})
        posts = json.loads(user.split("POST DA CLASSIFICARE:\n")[1])
        if self.fail_if and any(self.fail_if in p["testo"] for p in posts):
            raise RuntimeError("timeout simulato")
        out = []
        for p in posts:
            t = p["testo"].lower()
            if "TASSONOMIA" in system:
                tops = (["Surroga"] if "surroga" in t else []) + (["Carte", "Inventato"] if "carta" in t else [])
                out.append({"i": p["i"], "topics": tops})
            else:
                s = "negativo" if "disastro" in t else "positivo" if "ottim" in t else "neutro"
                out.append({"i": p["i"], "sentiment": s})
        return "Ecco il risultato:\n" + json.dumps(out)


def _data(n=30):
    texts, sent, tops = [], [], []
    for i in range(n):
        k = i % 3
        texts.append([f"surroga del mutuo un disastro n{i}", f"carta ottima davvero n{i}", f"giornata qualunque n{i}"][k])
        sent.append(["negativo", "positivo", "neutro"][k])
        tops.append([["Mutui", "Surroga"], ["Carte"], []][k])
    return texts, sent, tops


def test_sentiment_leave_one_out_and_competition():
    texts, sent, _ = _data()
    test = ["surroga disastro", "carta ottima", "niente"]
    local = L.train_sentiment(texts, sent, test)
    fake = FakeLLM()
    eng = LLMEngine("fake/model", fake, batch_size=5, k_examples=3, concurrency=2)
    chosen = eng.compete_sentiment(local, texts, sent, test, force=True)
    assert chosen.name.startswith("llm")
    assert chosen.test_pred == ["negativo", "positivo", "neutro"]
    # sul training nessun post del lotto compare tra gli esempi (né sé stesso né i compagni di lotto)
    train_set = set(texts)
    for _, user in fake.prompts:
        ex, posts = user.split("\n\nPOST DA CLASSIFICARE:\n")
        batch = {p["testo"] for p in json.loads(posts)}
        if batch <= train_set:
            assert not {e["testo"] for e in json.loads(ex.split("\n", 1)[1])} & batch
    assert any(c.name.startswith("llm+locale") for c in local.candidates)
    assert eng.info["post_senza_risposta_valida"]["sentiment"] == 0


def test_leave_one_out_strict():
    texts, sent, _ = _data(12)
    fake = FakeLLM()
    eng = LLMEngine("fake/model", fake, batch_size=1, k_examples=3, concurrency=1)
    from app.reptech.core.rdi.llm import similarity
    eng.predict_sentiment(texts, sent, texts, similarity(texts, texts), exclude=list(range(len(texts))))
    for _, user in fake.prompts:
        ex, posts = user.split("\n\nPOST DA CLASSIFICARE:\n")
        target = json.loads(posts)[0]["testo"]
        assert target not in {e["testo"] for e in json.loads(ex.split("\n", 1)[1])}


def test_failures_retry_split_and_fall_back_to_local():
    texts, sent, _ = _data()
    test = ["surroga disastro", "VELENO carta ottima", "niente", "carta ottima"]
    local = L.train_sentiment(texts, sent, test)
    eng = LLMEngine("fake/model", FakeLLM(fail_if="VELENO"), batch_size=4, k_examples=2, concurrency=2)
    chosen = eng.compete_sentiment(local, texts, sent, test, force=True)
    assert eng.info["post_senza_risposta_valida"]["sentiment"] == 1          # solo il post "avvelenato"
    assert chosen.test_pred[0] == "negativo" and chosen.test_pred[3] == "positivo"
    assert chosen.test_pred[1] == local.best.test_pred[1]                     # ripiego locale


def test_garbage_output_everything_falls_back():
    texts, sent, _ = _data()
    local = L.train_sentiment(texts, sent, ["a", "b"])
    eng = LLMEngine("fake/model", FakeLLM(garbage=True), batch_size=5, concurrency=2)
    chosen = eng.compete_sentiment(local, texts, sent, ["a", "b"], force=True)
    assert chosen.test_pred == local.best.test_pred
    assert eng.info["post_senza_risposta_valida"]["sentiment"] == 2 + len(texts)


def test_topics_drop_unknown_labels_and_propagate():
    texts, _, tops = _data()
    test = ["la surroga", "la carta", "boh"]
    local = L.train_topics(texts, tops, test, TAX)
    eng = LLMEngine("fake/model", FakeLLM(), batch_size=5, concurrency=2)
    chosen = eng.compete_topics(local, texts, tops, test, TAX, force=True)
    assert chosen.test_pred[0] == ["Mutui", "Surroga"]                       # genitore propagato
    assert chosen.test_pred[1] == ["Carte"]                                   # "Inventato" scartato
    assert chosen.test_pred[2] == []
    assert "TASSONOMIA" in eng.info["prompts"]["topic"]


def test_name_topics_and_invalid_answer():
    eng = LLMEngine("fake/model", FakeLLM())
    assert eng.name_topics({0: ["mutuo", "surroga"], 1: ["carta", "app"]}) == {0: "Tema mutuo surroga",
                                                                             1: "Tema carta app"}
    assert LLMEngine("fake/model", FakeLLM(garbage=True)).name_topics({0: ["a"]}) is None


def test_runner_with_llm_writes_info_in_methodology(tmp_path):
    from app.reptech.core.rdi import runner as R
    texts, sent, tops = _data(60)
    rows = ['"id";"testo";"sentiment";"topic"'] + [f'"{i}";"{t}";"{s}";"{"|".join(tp)}"'
                                                   for i, (t, s, tp) in enumerate(zip(texts, sent, tops))]
    test = ['"id";"testo"'] + [f'"T{i}";"{t}"' for i, t in enumerate(["surroga disastro", "carta ottima"] * 15)]
    tax_json = json.dumps([{"nome": n.name, "parent_is_a": n.parent, "propagazione": n.propagate}
                           for n in TAX.nodes]).encode()
    inputs = R.Inputs("\n".join(rows).encode(), "train.csv", "\n".join(test).encode(), "test.csv", tax_json)
    eng = LLMEngine("fake/model", FakeLLM(), batch_size=10, concurrency=2)
    rep = R.run(inputs, tmp_path, R.RunConfig(embedding_model=None, tm_sizes=(5,)), llm=eng)
    assert all(v["ok"] for v in rep.validation)
    doc = (tmp_path / "metodologia.md").read_text("utf-8")
    assert "## Modello linguistico" in doc and "fake/model" in doc
    assert any(c["motore"].startswith("llm") for c in rep.tasks["sentiment"]["candidati"])


class DownLLM:
    """Modello irraggiungibile (chiave assente, rete, deployment sbagliato): ogni chiamata fallisce."""

    def __init__(self):
        self.n = 0
        self.lock = threading.Lock()

    def __call__(self, messages):
        with self.lock:
            self.n += 1
        raise RuntimeError("AuthenticationError: chiave mancante")


def test_circuit_breaker_stops_calling_a_dead_model():
    from app.reptech.core.rdi.llm import LLMUnavailable
    texts, sent, tops = _data()
    local = L.train_sentiment(texts, sent, ["a", "b"])
    down = DownLLM()
    eng = LLMEngine("azure/giu", down, batch_size=5, concurrency=2, max_consecutive_errors=4)
    with pytest.raises(LLMUnavailable):
        eng.compete_sentiment(local, texts, sent, ["a", "b"])
    first = down.n
    assert first <= 4 + 2 * 2                              # soglia + chiamate già partite in parallelo
    assert "chiave mancante" in eng.info["disattivato"]
    with pytest.raises(LLMUnavailable):                     # task successivo: nessuna nuova chiamata
        eng.compete_topics(L.train_topics(texts, tops, ["a"], TAX), texts, tops, ["a"], TAX)
    assert eng.name_topics({0: ["a", "b"]}) is None
    assert down.n == first


def test_low_coverage_llm_does_not_compete():
    texts, sent, _ = _data()
    local = L.train_sentiment(texts, sent, ["a", "b"])
    eng = LLMEngine("fake/model", FakeLLM(garbage=True), batch_size=5, concurrency=2)
    chosen = eng.compete_sentiment(local, texts, sent, ["a", "b"])
    assert chosen is local.best
    assert not any(c.name.startswith("llm") for c in local.candidates)
    assert any("escluso dal confronto" in n for n in local.notes)
    assert eng.info["copertura"]["sentiment"] == 0.0


def test_runner_with_dead_llm_reports_local_engines_honestly(tmp_path):
    from app.reptech.core.rdi import runner as R
    texts, sent, tops = _data(60)
    rows = ['"id";"testo";"sentiment";"topic"'] + [f'"{i}";"{t}";"{s}";"{"|".join(tp)}"'
                                                   for i, (t, s, tp) in enumerate(zip(texts, sent, tops))]
    test = ['"id";"testo"'] + [f'"T{i}";"{t}"' for i, t in enumerate(["surroga disastro", "carta ottima"] * 15)]
    tax_json = json.dumps([{"nome": n.name, "parent_is_a": n.parent, "propagazione": n.propagate}
                           for n in TAX.nodes]).encode()
    inputs = R.Inputs("\n".join(rows).encode(), "train.csv", "\n".join(test).encode(), "test.csv", tax_json)
    down = DownLLM()
    eng = LLMEngine("azure/giu", down, batch_size=10, concurrency=2, max_consecutive_errors=3)
    rep = R.run(inputs, tmp_path, R.RunConfig(embedding_model=None, tm_sizes=(5,)), llm=eng)
    assert all(v["ok"] for v in rep.validation)
    assert rep.tasks["sentiment"]["motore"].startswith("locale")
    assert rep.tasks["topic_analysis"]["motore"].startswith("locale")
    assert down.n <= 3 + 2
    doc = (tmp_path / "metodologia.md").read_text("utf-8")
    assert "composto dalle prime tre parole chiave" in doc and "disattivato" in doc


def test_runner_embedding_failure_falls_back(tmp_path, monkeypatch):
    """Foundry giù mentre si calcolano gli embedding: il giro NON fallisce. Si prova il ripiego locale,
    e se manca anche quello si prosegue col solo TF-IDF; tutto dichiarato nel registro."""
    import numpy as np

    from app.reptech.core.rdi import local as L
    from app.reptech.core.rdi import runner as R
    texts, sent, tops = _data(60)
    rows = ['"id";"testo";"sentiment";"topic"'] + [f'"{i}";"{t}";"{s}";"{"|".join(tp)}"'
                                                   for i, (t, s, tp) in enumerate(zip(texts, sent, tops))]
    test = ['"id";"testo"'] + [f'"T{i}";"{t}"' for i, t in enumerate(["surroga disastro", "carta ottima"] * 15)]
    tax_json = json.dumps([{"nome": n.name, "parent_is_a": n.parent, "propagazione": n.propagate}
                           for n in TAX.nodes]).encode()
    inputs = R.Inputs("\n".join(rows).encode(), "train.csv", "\n".join(test).encode(), "test.csv", tax_json)

    def broken(texts):
        raise RuntimeError("Foundry non raggiungibile")
    broken.model_name = "azure/text-embedding-3-large"
    used = []

    def fake_local(name):
        used.append(name)

        def emb(texts):
            return np.random.default_rng(0).normal(size=(len(texts), 8)).astype("float32")
        emb.model_name = name
        return emb
    monkeypatch.setattr(L, "sentence_embedder", fake_local)
    rep = R.run(inputs, tmp_path, R.RunConfig(embedding_model="azure/text-embedding-3-large", tm_sizes=(5,),
                                              llm_topic_names=False), embedder=broken)
    assert all(v["ok"] for v in rep.validation) and "errore" not in rep.tasks["sentiment"]
    assert used == [R.FALLBACK_EMBEDDING]
    assert any("ripiego" in l and R.FALLBACK_EMBEDDING in l for l in rep.log)

    def no_local(name):
        raise OSError("modello non presente nell'immagine")
    monkeypatch.setattr(L, "sentence_embedder", no_local)
    rep = R.run(inputs, tmp_path / "b", R.RunConfig(embedding_model="azure/text-embedding-3-large",
                                                    tm_sizes=(5,), llm_topic_names=False), embedder=broken)
    assert all(v["ok"] for v in rep.validation) and "errore" not in rep.tasks["sentiment"]
    assert any("solo TF-IDF" in l for l in rep.log)
