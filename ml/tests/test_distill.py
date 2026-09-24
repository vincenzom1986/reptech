import json

import pytest

from reptech_ml import guidelines as g
from reptech_ml.corpus import CorpusRecord
from reptech_ml.dictionaries import Topic
from reptech_ml.labeling.distill import (
    FakeLabeler, Label, LiteLLMLabeler, distill, labels_path, merge, parse_response, read_labels)
from reptech_ml.labeling.prompts import PROMPT_VERSION, build_messages

TOPICS = [Topic("truffe", "Truffe", "truffe e phishing", ("truffa",)),
          Topic("mutui", "Mutui", "mutui", ("mutuo",))]


def rec(i, src="post", text=None):
    return CorpusRecord(uid=f"u{i}", source_type=src, channel=None, lang=None, published_at=None,
                        author_pseudo=None, text=f"Banca XYZ testo {i}",
                        text_masked=text or f"[ENTE_TARGET] testo {i}", target_entity="xyz",
                        mention_kind="implicit", tool_sentiment=None)


BATCH = [rec(1), rec(2), rec(3, "news")]


# --- prompt --------------------------------------------------------------------------------

def test_prompt_contains_guideline_definitions_verbatim():
    system = build_messages([("post", "x")], TOPICS)[0]["content"]
    for d in g.SENTIMENT_DEFINITIONS.values():
        assert d["definizione"] in system
    assert g.INTERLOCUTION_DEFINITION["definizione"] in system
    assert "truffe: Truffe" in system


def test_prompt_uses_masked_text_only():
    msgs = build_messages([(r.source_type, r.text_masked) for r in BATCH], TOPICS)
    assert "Banca XYZ" not in json.dumps(msgs, ensure_ascii=False)


# --- parsing -------------------------------------------------------------------------------

def _resp(items, prefix="Ecco il risultato:\n", suffix="\nFine."):
    return prefix + json.dumps(items, ensure_ascii=False) + suffix


def test_parse_valid_response_with_noise_and_nested_lists():
    out = _resp([
        {"i": 1, "sentiment": "Molto negativo", "rationale": "accusa", "topics": ["truffe", "inventato"], "interlocution": True},
        {"i": 2, "sentiment": "neutro", "topics": [], "interlocution": False},
        {"i": 3, "sentiment": "positivo", "topics": ["mutui"], "interlocution": True},
    ])
    l1, l2, l3 = parse_response(out, BATCH, TOPICS, "m")
    assert (l1.sentiment, l1.topics, l1.interlocution) == ("fortemente negativo", ("truffe",), True)
    assert l2.topics == () and l2.interlocution is False
    assert l3.interlocution is None          # news: interlocuzione non applicabile
    assert l1.prompt_version == PROMPT_VERSION


def test_parse_invalid_item_only_invalidates_that_item():
    out = _resp([{"i": 1, "sentiment": "arrabbiato"}, {"i": 2, "sentiment": "negativo"}])
    l1, l2, l3 = parse_response(out, BATCH, TOPICS, "m")
    assert l1 is None and l2.sentiment == "negativo" and l3 is None


def test_parse_garbage_invalidates_batch():
    assert parse_response("non so rispondere", BATCH, TOPICS, "m") == [None, None, None]
    assert parse_response("[1, 2", BATCH, TOPICS, "m") == [None, None, None]


def test_litellm_labeler_uses_complete(monkeypatch):
    seen = {}

    def fake_complete(messages, *, model=None, timeout=30.0, **kw):
        seen["model"] = model
        return _resp([{"i": i, "sentiment": "neutro", "topics": []} for i in (1, 2, 3)])

    monkeypatch.setattr("app.ingest.ai.llm.complete", fake_complete)
    labels = LiteLLMLabeler("openai/gpt-x", batch_size=3).label(BATCH, TOPICS)
    assert seen["model"] == "openai/gpt-x" and all(l.sentiment == "neutro" for l in labels)


def test_litellm_labeler_provider_error_is_retryable(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("rate limit")
    monkeypatch.setattr("app.ingest.ai.llm.complete", boom)
    assert LiteLLMLabeler("m").label(BATCH, TOPICS) == [None, None, None]


# --- distill / resume ----------------------------------------------------------------------

def test_distill_appends_and_resumes(tmp_path):
    recs = [rec(i) for i in range(10)]
    lab = FakeLabeler("a/model", batch_size=4, fail_uids={"u3"})
    s1 = distill(recs, [lab], TOPICS, tmp_path)
    assert s1["a/model"] == {"labeled": 9, "failed": 1, "skipped": 0}
    calls = lab.calls
    lab.fail_uids = set()
    s2 = distill(recs, [lab], TOPICS, tmp_path)
    assert s2["a/model"] == {"labeled": 1, "failed": 0, "skipped": 9}   # solo u3 ritentato
    assert lab.calls == calls + 1
    assert len(read_labels(labels_path(tmp_path, "a/model"))) == 10
    assert labels_path(tmp_path, "a/model").name == f"a_model__{PROMPT_VERSION}.jsonl"


# --- merge ---------------------------------------------------------------------------------

def L(uid, s, topics=(), inter=None, who="a"):
    return Label(uid, who, PROMPT_VERSION, s, None, tuple(topics), inter)


def test_merge_rules():
    a = {"1": L("1", "negativo", ["truffe"], True), "2": L("2", "negativo"), "3": L("3", "negativo"),
         "4": L("4", "positivo", inter=True), "5": L("5", "neutro"), "6": L("6", "neutro")}
    b = {"1": L("1", "negativo", ["truffe", "mutui"], True), "2": L("2", "fortemente negativo"),
         "3": L("3", "neutro"), "4": L("4", "positivo", inter=False), "5": L("5", "positivo")}
    examples, review = merge(a, b)
    ex = {e.uid: e for e in examples}
    assert (ex["1"].sentiment, ex["1"].weight, ex["1"].topics) == ("negativo", 1.0, {"truffe": 1.0, "mutui": 0.5})
    assert (ex["2"].sentiment, ex["2"].weight) == ("negativo", 0.5)          # adiacenti → meno estrema
    assert (ex["3"].sentiment, ex["3"].weight) == ("neutro", 0.5)
    assert (ex["5"].sentiment, ex["5"].weight) == ("neutro", 0.5)
    assert review == ["4"]                                                   # interlocuzione discordante
    assert "6" not in ex                                                     # etichettato da uno solo


def test_merge_distance_two_goes_to_review():
    _, review = merge({"1": L("1", "negativo")}, {"1": L("1", "positivo")})
    assert review == ["1"]


def test_cli_label_merge(tmp_path, capsys):
    from reptech_ml.cli import main

    def dump(path, labels):
        path.write_text("".join(json.dumps({**l.__dict__, "topics": list(l.topics)}) + "\n" for l in labels))

    dump(tmp_path / "a.jsonl", [L("1", "negativo"), L("2", "negativo")])
    dump(tmp_path / "b.jsonl", [L("1", "negativo"), L("2", "positivo")])
    main(["label", "merge", "--a", str(tmp_path / "a.jsonl"), "--b", str(tmp_path / "b.jsonl"),
          "--out", str(tmp_path / "train.jsonl"), "--review", str(tmp_path / "review.txt")])
    assert json.loads(capsys.readouterr().out) == {"examples": 1, "full_agreement": 1, "review": 1}
    assert (tmp_path / "review.txt").read_text() == "2\n"
