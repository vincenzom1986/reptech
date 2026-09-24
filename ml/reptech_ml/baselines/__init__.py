"""Baseline per la misura S4 "distanza dalla soglia": tutte dietro `eval.predictors.Predictor`."""
from __future__ import annotations


def make_predictor(task: str, spec: str, *, dict_tematico: str | None = None):
    """Factory usata dalla CLI.  spec:
    - sentiment:   "llm:<modello LiteLLM>"
    - topic_rules: "rules"                       (richiede dict_tematico)
    - topic_unsup: "bertopic" | "bertopic:<modello di embedding>"
    """
    if task == "sentiment" and spec.startswith("llm:"):
        from reptech_ml.baselines.llm_sentiment import LLMSentimentBaseline
        return LLMSentimentBaseline(spec[4:])
    if task == "topic_rules" and spec == "rules":
        if not dict_tematico:
            raise ValueError("topic_rules: serve --dict-tematico")
        from reptech_ml.baselines.rules_topics import RulesTopicBaseline
        from reptech_ml.dictionaries import load_topics
        return RulesTopicBaseline(load_topics(dict_tematico))
    if task == "topic_unsup" and spec.split(":")[0] == "bertopic":
        from reptech_ml.baselines.bertopic_default import BERTopicDefaultBaseline
        emb = spec.split(":", 1)[1] if ":" in spec else None
        return BERTopicDefaultBaseline(embedding_model=emb) if emb else BERTopicDefaultBaseline()
    raise ValueError(f"combinazione task/modello non supportata: {task} / {spec}")
