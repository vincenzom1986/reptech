"""Indicatori ondata 2: news, comparativa, approfondimento topic, anomalie (funzioni pure)."""
from datetime import datetime
from itertools import count
from types import SimpleNamespace

from app.reptech.analytics import comparison, detect_anomalies, news, topic_detail
from app.reptech.core.labels import coherent_score

_ids = count(1)
META = {"xyz": {"name": "Banca XYZ"}, "abc": {"name": "Banca ABC"}}
SCORE = {"fortemente negativo": -0.8, "negativo": -0.4, "neutro": 0.0, "positivo": 0.4, "fortemente positivo": 0.8}


def row(src="news", ent="xyz", cls="neutro", topic=None, ev=(), gen=None, at=(2026, 5, 4), channel=None,
        author="Il Sole", role="utente", inter=False, score=None):
    return SimpleNamespace(
        id=next(_ids), published_at=datetime(*at), channel=channel or ("News" if src == "news" else "Twitter"),
        author_handle=author, source_type=src, author_role=role, target_entity=ent, mention_kind="implicit",
        sentiment_class=cls, sentiment_score=SCORE[cls] if score is None else score, is_interlocution=inter,
        topic_primary=topic, topic_evidence=list(ev), topic_general=gen, likes=0, shares=0,
        parent_external_id=None, is_private_user=src == "post", language="it")


def test_news_totals_breakdowns_and_keywords():
    rows = [row(cls="negativo", topic="truffe", ev=["phishing"], gen=1),
            row(cls="fortemente negativo", topic="truffe", ev=["phishing", "sms falso"], gen=1),
            row(cls="positivo", topic="conti", ev=["conto"], gen=2, at=(2026, 6, 1)),
            row(cls="neutro", gen=None, at=(2026, 6, 2)),
            row(src="post", cls="negativo", topic="truffe")]          # i post non contano nelle news
    general = {1: {"label": "phishing · sms · clienti", "keywords": ["phishing", "sms"]}, 2: {"label": "conto"}}
    out = news(rows, general)
    t = out["totals"]
    assert (t["articles"], t["tutela"], t["tutela_pct"], t["unassigned_general"]) == (4, 3, 75.0, 1)
    assert t["avg_score_tutela"] == round((-0.4 - 0.8 + 0.4) / 3, 2)
    assert {s["class"]: (s["count"], s["pct"]) for s in out["sentiment"]}["negativo"] == (1, 25.0)
    assert out["ambiti"][-1]["topic"] == "__none__"                    # "nessun ambito" sempre in fondo
    amb = {a["topic"]: a for a in out["ambiti"]}
    assert (amb["truffe"]["count"], amb["truffe"]["pct"]) == (2, 50.0)
    assert amb["truffe"]["keywords"] == [{"keyword": "phishing", "count": 2}, {"keyword": "sms falso", "count": 1}]
    assert [(g["topic"], g["count"], g["label"]) for g in out["general"]] == [(1, 2, "phishing · sms · clienti"), (2, 1, "conto")]
    assert out["monthly_sentiment"][0] == {"month": "2026-05", "fortemente negativo": 1, "negativo": 1, "neutro": 0,
                                           "positivo": 0, "fortemente positivo": 0, "total": 2}
    mt = out["monthly_topics"]
    assert mt["series"][:2] == ["truffe", "conti"] and mt["rows"][1]["__none__"] == 1


def test_comparison_monthly_sentiment_and_sources():
    rows = [row(src="post", cls="negativo", channel="Twitter", at=(2026, 5, 1)),
            row(src="post", cls="negativo", channel="Facebook", at=(2026, 5, 2)),
            row(src="post", cls="positivo", channel="Twitter", at=(2026, 6, 1)),
            row(src="post", cls="positivo", role="ente", at=(2026, 6, 1)),      # post dell'ente: escluso
            row(cls="negativo", author="Il Sole", at=(2026, 5, 3)),
            row(cls="negativo", author=None, at=(2026, 6, 3))]
    out = comparison(rows)
    assert out["totals"]["posts"] == 3 and out["totals"]["articles"] == 2
    assert out["monthly"][0] == {"month": "2026-05", "posts": 2, "articles": 1, "posts_score": -0.4,
                                 "articles_score": -0.4}
    neg = next(s for s in out["sentiment"] if s["class"] == "negativo")
    assert (neg["posts"], neg["articles"], neg["posts_pct"], neg["articles_pct"]) == (2, 2, 66.7, 100.0)
    assert neg["posts_by_source"] == [{"source": "Facebook", "count": 1}, {"source": "Twitter", "count": 1}]
    assert {s["source"] for s in neg["articles_by_source"]} == {"Il Sole", "(sconosciuta)"}


def test_top_sources_groups_the_rest():
    rows = [row(cls="neutro", author=f"T{i}") for i in range(7)]
    srcs = next(s for s in comparison(rows)["sentiment"] if s["class"] == "neutro")["articles_by_source"]
    assert len(srcs) == 6 and srcs[-1] == {"source": "altre", "count": 2}


def test_topic_detail_concentration():
    rows = [row(topic="truffe", ent="xyz", cls="negativo", ev=["phishing"]),
            row(src="post", topic="truffe", ent="xyz", cls="negativo", inter=True, ev=["truffa"]),
            row(src="post", topic="truffe", ent="abc", cls="positivo", at=(2026, 6, 1)),
            row(src="post", topic="conti", ent="abc")]
    d = topic_detail(rows, "truffe", META)
    assert d["totals"] == {"posts": 2, "articles": 1, "interlocutions": 1, "avg_score": round(-0.4 / 3, 2)}
    assert [(e["entity"], e["count"], e["share_pct"], e["negative_pct"]) for e in d["entities"]] == \
        [("xyz", 2, 66.7, 100.0), ("abc", 1, 33.3, 0.0)]
    assert d["monthly"] == [{"month": "2026-05", "posts": 1, "articles": 1}, {"month": "2026-06", "posts": 1, "articles": 0}]
    assert {k["keyword"] for k in d["keywords"]} == {"phishing", "truffa"}


def _series(ent, counts, cls="neutro", topic="truffe", start_month=1):
    return [row(ent=ent, topic=topic, cls=cls, at=(2026, start_month + i, 5)) for i, c in enumerate(counts) for _ in range(c)]


def test_anomaly_volume_spike():
    arts = _series("xyz", [1, 2, 1, 1, 6]) + _series("abc", [1, 1, 1, 1, 1])
    out = detect_anomalies(arts, META)
    assert [(a["kind"], a["entity"], a["month"], a["value"]) for a in out] == [("volume", "xyz", "2026-05", 6)]
    assert out[0]["baseline"] == 1.2 and out[0]["name"] == "Banca XYZ"
    # fuori dal periodo richiesto → non segnalata
    assert detect_anomalies(arts, META, months_in_scope={"2026-04"}) == []
    # storia troppo corta (2 mesi precedenti) → nessuna segnalazione
    assert detect_anomalies(_series("xyz", [1, 1, 8]), META) == []


def test_anomaly_months_without_articles_count_as_zero():
    arts = _series("xyz", [0, 0, 0, 0, 4]) + _series("abc", [1, 0, 0, 0, 0])
    assert [(a["entity"], a["month"]) for a in detect_anomalies(arts, META)] == [("xyz", "2026-05")]


def test_anomaly_sentiment_turns_negative():
    arts = (_series("xyz", [2, 2, 0], cls="positivo") + _series("xyz", [0, 0, 3], cls="fortemente negativo"))
    out = [a for a in detect_anomalies(arts, META) if a["kind"] == "sentiment"]
    assert [(a["month"], a["value"], a["baseline"]) for a in out] == [("2026-03", -0.8, 0.4)]
    # già negativo prima: nessuna "transizione"
    arts = _series("xyz", [2, 2, 3], cls="fortemente negativo")
    assert [a for a in detect_anomalies(arts, META) if a["kind"] == "sentiment"] == []


def test_scores_match_labels_scale():
    assert coherent_score("negativo", -0.4, "news") == -0.4
