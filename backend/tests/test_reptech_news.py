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


# --- anomalie social (RF-SOCIAL-QUAN-002) -------------------------------------------------

def _posts(ent, per_month, inter=True, likes=0, shares=0):
    out = []
    for i, n in enumerate(per_month):
        for _ in range(n):
            r = row(src="post", ent=ent, cls="negativo", inter=inter, at=(2026, i + 1, 10))
            r.likes, r.shares = likes, shares
            out.append(r)
    return out


def test_social_anomaly_interlocution_spike():
    from app.reptech.analytics import detect_social_anomalies
    posts = _posts("xyz", [2, 3, 2, 2, 12]) + _posts("abc", [2, 2, 2, 2, 2])
    out = detect_social_anomalies(posts, META)
    assert [(a["kind"], a["entity"], a["month"], a["value"]) for a in out] == [("interlocutions", "xyz", "2026-05", 12)]
    assert out[0]["baseline"] == 2.2
    assert detect_social_anomalies(posts, META, months_in_scope={"2026-04"}) == []
    assert detect_social_anomalies(_posts("xyz", [1, 1, 9]), META) == []              # storia troppo corta
    # i post che non sono interlocuzioni non contano per l'indicatore "interlocuzioni"
    assert detect_social_anomalies(_posts("xyz", [2, 2, 2, 2, 12], inter=False), META) == []


def test_social_anomaly_likes_and_reposts_with_min_threshold():
    from app.reptech.analytics import detect_social_anomalies
    base = _posts("xyz", [1, 1, 1, 1], inter=False, likes=2, shares=1)
    viral = _posts("xyz", [0, 0, 0, 0, 1], inter=False, likes=300, shares=40)
    kinds = {a["kind"] for a in detect_social_anomalies(base + viral, META)}
    assert kinds == {"likes", "reposts"}
    # crescita piccola in valore assoluto (sotto la soglia di 10) → rumore, non segnalata
    tiny = _posts("xyz", [0, 0, 0, 0, 1], inter=False, likes=8, shares=8)
    assert detect_social_anomalies(base + tiny, META) == []
    # gli articoli e i post dell'ente non entrano
    news_rows = [row(src="news", ent="xyz", at=(2026, 5, 1)) for _ in range(20)]
    assert detect_social_anomalies(base + news_rows, META) == []


def test_social_general_topics_also_on_interlocutions():
    from app.reptech.analytics import social
    gen = {1: {"label": "conto bloccato", "keywords": ["conto", "bloccato"]}, 2: {"label": "app", "keywords": ["app"]}}
    rows = [row(src="post", gen=1, inter=True), row(src="post", gen=1, inter=True), row(src="post", gen=2)]
    s = social(rows, {}, gen, [{"kind": "likes"}])
    assert [(g["label"], g["count"]) for g in s["posts"]["general_topics"]] == [("conto bloccato", 2), ("app", 1)]
    assert [(g["label"], g["count"], g["pct"]) for g in s["interlocutions"]["general_topics"]] == [("conto bloccato", 2, 100.0)]
    assert s["anomalies"] == [{"kind": "likes"}]


def test_social_anomaly_ignores_count_noise():
    from app.reptech.analytics import detect_social_anomalies
    # 9 contro una media di ~5,8: z alto con la sola varianza campionaria, ma è rumore di conteggio
    assert detect_social_anomalies(_posts("xyz", [6, 6, 5, 6, 9]), META) == []
    # crescita sotto il raddoppio: non "repentina"
    assert detect_social_anomalies(_posts("xyz", [20, 20, 20, 20, 36]), META) == []
    assert [a["value"] for a in detect_social_anomalies(_posts("xyz", [20, 20, 20, 20, 45]), META)] == [45]


# --- articolo che nomina più enti (I16, D8) ---------------------------------------------------------

def _coppie(src, valutazioni, primo=True, **kw):
    """Righe di lettura di un contenuto con una valutazione per ente: stesso id, `is_primary` sulla prima."""
    i = next(_ids)
    out = []
    for n, (ent, cls) in enumerate(valutazioni):
        r = row(src=src, ent=ent, cls=cls, **kw)
        r.id, r.is_primary = i, primo and n == 0
        out.append(r)
    return out


def test_news_article_naming_two_entities_counted_once():
    rows = (_coppie("news", [("xyz", "positivo"), ("abc", "negativo")], topic="truffe", ev=["phishing"], gen=1)
            + _coppie("news", [("xyz", "neutro")], at=(2026, 6, 1)))
    out = news(rows, {1: {"label": "phishing"}})
    t = out["totals"]
    assert (t["articles"], t["tutela"], t["tutela_pct"], t["unassigned_general"]) == (2, 1, 50.0, 1)
    assert t["avg_score"] == 0.0                                       # (0.4 − 0.4 + 0) / 3 valutazioni
    sent = {s["class"]: (s["count"], s["pct"]) for s in out["sentiment"]}
    assert sent["negativo"] == (1, 33.3) and sent["positivo"] == (1, 33.3)
    amb = {a["topic"]: a for a in out["ambiti"]}
    assert (amb["truffe"]["count"], amb["truffe"]["pct"]) == (2, 66.7)
    assert [(g["topic"], g["count"]) for g in out["general"]] == [(1, 1)]
    assert out["monthly_sentiment"][0]["total"] == 2


def test_comparison_and_topic_detail_two_entities():
    rows = (_coppie("post", [("xyz", "positivo"), ("abc", "negativo")], topic="app", channel="Twitter")
            + _coppie("news", [("xyz", "negativo"), ("abc", "negativo")], topic="app"))
    out = comparison(rows)
    assert (out["totals"]["posts"], out["totals"]["articles"]) == (1, 1)
    assert out["totals"]["posts_score"] == 0.0 and out["totals"]["articles_score"] == -0.4
    assert out["monthly"][0]["posts"] == 1 and out["monthly"][0]["articles"] == 1
    neg = next(s for s in out["sentiment"] if s["class"] == "negativo")
    assert (neg["posts"], neg["articles"], neg["posts_pct"], neg["articles_pct"]) == (1, 2, 50.0, 100.0)
    d = topic_detail(rows, "app", META)
    assert (d["totals"]["posts"], d["totals"]["articles"]) == (1, 1)
    assert d["sentiment"]["negativo"] == 3
    assert {e["entity"]: (e["posts"], e["articles"]) for e in d["entities"]} == {"xyz": (1, 1), "abc": (1, 1)}
    assert d["monthly"] == [{"month": "2026-05", "posts": 1, "articles": 1}]
