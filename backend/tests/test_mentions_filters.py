"""GET /projects/{id}/mentions con filtri: il totale deve coincidere col numero del widget."""
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.sql_summary import _summary_where, channel_breakdown, sql_domain_breakdown, top_authors
from app.models import Mention, Project


def _d(day):
    return datetime(2026, 3, day, 12, 0, tzinfo=timezone.utc)


ROWS = [
    # channel, handle, domain, sentiment, likes, text, spam, dup, day
    dict(channel="tw", author_handle="@a", domain="x.com", sentiment=0.9, likes=10, text="Casino online 100% sure", day=1),
    dict(channel="tw", author_handle="@a", domain=" x.com ", sentiment=0.5, likes=1, text="casino royale", day=2),
    dict(channel="tw", author_handle="@A", domain="y.org", sentiment=0.0, likes=7, text="under_score here", day=3),
    dict(channel="ig", author_handle="@b", domain="y.org", sentiment=-0.5, likes=3, text="underXscore there", day=4),
    dict(channel="ig", author_handle="@b", domain=None, sentiment=-0.9, likes=None, text="plain text", day=5),
    dict(channel=None, author_handle=None, domain="x.com", sentiment=None, likes=2, text="no channel no author", day=6),
    dict(channel="tw", author_handle="@a", domain="x.com", sentiment=0.9, likes=99, text="casino spam", spam=True, day=7),
    dict(channel="ig", author_handle="@b", domain="y.org", sentiment=-0.9, likes=50, text="casino dup", is_duplicate=True, day=8),
]


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="MF", org_id=org_id)
        s.add(p)
        s.flush()
        for r in ROWS:
            r = dict(r)
            day = r.pop("day")
            s.add(Mention(project_id=p.id, published_at=_d(day), **r))
        s.commit()
        return p.id


def _total(client, pid, qs=""):
    r = client.get(f"/projects/{pid}/mentions?limit=100{qs}")
    assert r.status_code == 200, r.text
    return int(r.headers["X-Total-Count"]), r.json()


def _conds(pid):
    return _summary_where(pid, None, None, None, True, True, None)


def test_no_filter_keeps_legacy_full_table(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    total, items = _total(client, pid)
    assert total == len(ROWS) == len(items)


def test_filters_exclude_spam_and_duplicates_by_default_but_explicit_wins(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    total, _ = _total(client, pid, "&channel=tw")
    assert total == 3  # tw: 3 puliti (la riga spam è esclusa)
    total, _ = _total(client, pid, "&channel=tw&exclude_spam=false")
    assert total == 4
    total, _ = _total(client, pid, "&exclude_spam=true&exclude_duplicates=true")
    assert total == len(ROWS) - 2


def test_channel_total_matches_channel_breakdown(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        items = channel_breakdown(s, _conds(pid))
    assert items
    for it in items:
        ch = it["channel"] if it["channel"] is not None else "(sconosciuto)"
        assert _total(client, pid, f"&channel={ch}")[0] == it["volume"], ch
        for key, name in (("pos", "pos"), ("neu", "neu"), ("neg", "neg")):
            assert _total(client, pid, f"&channel={ch}&sentiment={name}")[0] == it["sentiment"][key], (ch, name)


def test_sentiment_thresholds_exclude_null(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    assert _total(client, pid, "&sentiment=pos")[0] == 2   # 0.9, 0.5
    assert _total(client, pid, "&sentiment=neu")[0] == 1   # 0.0
    assert _total(client, pid, "&sentiment=neg")[0] == 2   # -0.5, -0.9
    assert client.get(f"/projects/{pid}/mentions?sentiment=boh").status_code == 422


def test_author_total_matches_top_authors_and_is_exact(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        items = top_authors(s, _conds(pid))
    vols = {a["author_handle"]: a["volume"] for a in items}
    assert vols["@a"] == 2 and vols["@A"] == 1
    for h, v in vols.items():
        assert _total(client, pid, f"&author={h.replace('@', '%40')}")[0] == v, h
    assert _total(client, pid, "&author=(sconosciuto)")[0] == 1  # handle NULL


def test_domain_total_matches_domain_breakdown_after_strip(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        items = sql_domain_breakdown(s, _conds(pid))
    counts = {d["domain"]: d["volume"] for d in items}
    assert counts["x.com"] == 3  # 'x.com' x2 + ' x.com ' x1 collassano
    for dom, c in counts.items():
        assert _total(client, pid, f"&domain={dom}")[0] == c, dom


def test_q_is_case_insensitive_substring_with_escaped_wildcards(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    assert _total(client, pid, "&q=CASINO")[0] == 2           # spam e dup esclusi di default
    assert _total(client, pid, "&q=100%25")[0] == 1           # '%' letterale
    assert _total(client, pid, "&q=under_score")[0] == 1      # '_' letterale: non matcha 'underXscore'
    assert _total(client, pid, "&q=%25")[0] == 1              # solo il testo che contiene davvero '%'


def test_order_by_interactions_and_date(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    _, by_inter = _total(client, pid, "&exclude_spam=true&exclude_duplicates=true&order=interactions")
    likes = [m["likes"] for m in by_inter]
    assert likes[0] == 10 and likes[1] == 7  # interazioni decrescenti
    _, by_date = _total(client, pid, "&exclude_spam=true&exclude_duplicates=true")
    dates = [m["published_at"] for m in by_date]
    assert dates == sorted(dates, reverse=True)
    assert client.get(f"/projects/{pid}/mentions?order=boh").status_code == 422


def test_global_filters_period_and_validation(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    assert _total(client, pid, "&from=2026-03-01&to=2026-03-02")[0] == 2
    assert client.get(f"/projects/{pid}/mentions?from=notadate").status_code == 422
    assert client.get(f"/projects/{pid}/mentions?brand=Ignoto").status_code == 422
    assert client.get(f"/projects/{pid}/mentions?limit=101").status_code == 422
