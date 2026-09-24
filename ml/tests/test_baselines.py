import pytest

from reptech_ml.baselines import make_predictor
from reptech_ml.baselines.llm_sentiment import LLMSentimentBaseline
from reptech_ml.baselines.rules_topics import RulesTopicBaseline
from reptech_ml.dictionaries import Topic
from reptech_ml.labeling.distill import FakeLabeler

TOPICS = [
    Topic("truffe", "Truffe", "", ("truffa", "truffato", "phishing", "sms falso"), exclude=("nessuna truffa",), priority=5),
    Topic("carte", "Carte", "", ("carta", "addebito"), priority=1),
    Topic("app", "App", "", ("app",), priority=1),
]


# --- LLM sentiment -------------------------------------------------------------------------

def test_llm_sentiment_maps_labels_to_coherent_scores():
    lab = FakeLabeler("m", fn=lambda r: ("fortemente negativo" if "truffa" in r.text_masked else "positivo", (), None),
                      batch_size=2)
    b = LLMSentimentBaseline("m", labeler=lab)
    out = b.predict(["truffa!", "ottimo", "bene"], [{"fonte": "post"}, {"fonte": "news"}, {}])
    assert [(o["sentiment"], o["score"]) for o in out] == [
        ("fortemente negativo", -1.0), ("positivo", 0.5), ("positivo", 0.5)]


def test_llm_sentiment_retries_then_falls_back():
    lab = FakeLabeler("m", batch_size=5, fail_uids={"1"})
    b = LLMSentimentBaseline("m", labeler=lab, retries=1)
    out = b.predict(["a", "b", "c"], [{}, {}, {}])
    assert out[1]["sentiment"] == "neutro" and out[1]["evidence"].startswith("fallback")
    assert b.fallbacks == 1 and lab.calls == 2          # un solo ritentativo, solo per il fallito


# --- topic a regole ------------------------------------------------------------------------

@pytest.fixture
def rules():
    return RulesTopicBaseline(TOPICS)


def test_rules_primary_topic_by_distinct_hits(rules):
    tid, conf, hits = rules.classify("Sms falso, phishing: truffato! Poi addebito sulla carta")
    assert tid == "truffe" and hits == ["phishing", "sms falso", "truffato"]
    assert conf == pytest.approx(3 / 5)


def test_rules_tie_break_by_priority_then_order(rules):
    assert rules.classify("truffa con la carta")[0] == "truffe"      # 1 vs 1 → priorità
    assert rules.classify("carta e app")[0] == "carte"              # stessa priorità → ordine


def test_rules_exclusion_and_none(rules):
    assert rules.classify("Con loro nessuna truffa, mai")[0] == "__none__"
    assert rules.classify("bel tempo")[0] == "__none__"
    assert rules.classify("appuntamento in filiale")[0] == "__none__"   # confini di parola


def test_rules_on_proxy_dictionary_and_harness_output(rules):
    out = rules.predict(["phishing!", ""], [{}, {}])
    assert out == [{"topic": "truffe", "confidence": 1.0, "evidence": "keyword: phishing"},
                   {"topic": "__none__", "confidence": 0.0, "evidence": ""}]


# --- factory -------------------------------------------------------------------------------

def test_make_predictor(tmp_path):
    import json
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"topics": [{"id": "a", "name": "A", "keywords": ["x"]}]}), encoding="utf-8")
    assert make_predictor("topic_rules", "rules", dict_tematico=str(p)).task == "topic_rules"
    assert make_predictor("sentiment", "llm:openai/gpt-x").version == "baseline-llm:openai/gpt-x"
    assert make_predictor("topic_unsup", "bertopic:foo").embedding_model == "foo"
    with pytest.raises(ValueError):
        make_predictor("topic_rules", "rules")
    with pytest.raises(ValueError):
        make_predictor("sentiment", "rules")


# --- BERTopic (opzionale) ------------------------------------------------------------------

def test_bertopic_baseline_runs_on_precomputed_embeddings():
    pytest.importorskip("bertopic")
    import numpy as np
    from reptech_ml.baselines.bertopic_default import BERTopicDefaultBaseline

    rng = np.random.default_rng(0)
    groups = [("mutuo tasso rata surroga", 0), ("truffa sms phishing link", 5), ("app login otp errore", 10)]
    texts, embs = [], []
    for words, center in groups:
        for i in range(40):
            texts.append(f"{words} caso {i}")
            v = np.zeros(16)
            v[center % 16] = 10
            embs.append(v + rng.normal(0, 0.1, 16))
    b = BERTopicDefaultBaseline(embeddings=np.array(embs), min_topic_size=10)
    out = b.predict(texts, [{}] * len(texts))
    assert len(out) == 120 and len(b.topics_words) >= 2
