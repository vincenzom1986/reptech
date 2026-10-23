"""Core RepTech condiviso con ml/ (la suite completa del core gira in ml/tests)."""
from app.reptech.core.dictionaries import Entity, Topic
from app.reptech.core.entities import EntityMatcher, target_of
from app.reptech.core.labels import coherent_score, score_to_class
from app.reptech.core.llm_labeler import LabelItem, build_messages, parse_response
from app.reptech.core.topics_rules import NONE_TOPIC, RulesTopicClassifier


def _ent(eid, name, accounts=None):
    return Entity(eid, name, None, None, accounts or {}, (), None, {})


def test_explicit_implicit_and_mask():
    m = EntityMatcher([_ent("xyz", "Banca XYZ S.p.A.", {"x": ("bancaxyz",)}), _ent("abc", "Banca ABC")])
    hits = m.match("@bancaxyz vergogna, meglio Banca ABC")
    assert [(h.entity_id, h.kind) for h in hits] == [("xyz", "explicit"), ("abc", "implicit")]
    assert target_of(hits).entity_id == "xyz"
    assert m.mask("@bancaxyz vergogna, meglio Banca ABC", "xyz") == "@[ENTE_TARGET] vergogna, meglio [ENTE_ALTRO]"


def test_score_coherent_with_class():
    assert coherent_score("negativo", -0.4444, "post") == -0.44
    assert score_to_class(coherent_score("neutro", 0.2, "news")) == "neutro"


def test_rules_topics():
    clf = RulesTopicClassifier([Topic("truffe", "Truffe", "", ("truffa", "phishing"), exclude=("nessuna truffa",)),
                                Topic("app", "App", "", ("app",))])
    assert clf.classify("phishing e truffa sull'app")[0] == "truffe"
    assert clf.all_topics("phishing e truffa sull'app") == ["truffe", "app"]
    assert clf.classify("nessuna truffa")[0] == NONE_TOPIC


def test_llm_labeler_parse_duck_typed():
    items = [LabelItem("a", "post", "[ENTE_TARGET] truffa"), LabelItem("b", "news", "[ENTE_TARGET] ok")]
    topics = [Topic("truffe", "Truffe", "", ("truffa",))]
    msgs = build_messages([(i.source_type, i.text_masked) for i in items], topics)
    assert "Banca" not in msgs[1]["content"]
    out = parse_response('[{"i":1,"sentiment":"negativo","topics":["truffe"],"interlocution":true},'
                         '{"i":2,"sentiment":"neutro","interlocution":true}]', items, topics, "m")
    assert (out[0].sentiment, out[0].topics, out[0].interlocution) == ("negativo", ("truffe",), True)
    assert out[1].interlocution is None      # news: non applicabile
