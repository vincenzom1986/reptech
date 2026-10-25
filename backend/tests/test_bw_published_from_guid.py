from datetime import datetime

from sqlalchemy.orm import sessionmaker

from app.ingest.sources.brandwatch import normalize_bw_mention, published_from_twitter_guid
from app.migrations_support import backfill_bw_published_from_guid
from app.models import Dataset, IndexConfig, Mention, Project

# A real tweet id: published 2026-10-23 22:39:27.825 UTC (Brandwatch captured it two minutes later).
GUID = "2113762254046863745"


def test_published_from_twitter_guid_decodes_the_snowflake():
    assert published_from_twitter_guid(GUID) == datetime(2026, 10, 23, 22, 39, 27, 825000)


def test_published_from_twitter_guid_rejects_non_ids():
    for bad in (None, "", "abc", "12345", "2113762254046863745x", "99999999999999999999", 2113762254046863745.5):
        assert published_from_twitter_guid(bad) is None
    # before Twitter existed / far in the future: not a snowflake we can trust
    assert published_from_twitter_guid("1000000000000000") is None
    assert published_from_twitter_guid("9000000000000000000") is None


def test_normalize_uses_the_guid_only_when_date_is_missing_and_page_is_twitter():
    base = {"resourceId": 1, "pageType": "twitter", "guid": GUID, "snippet": "x"}
    assert normalize_bw_mention(base)["published_at"] == datetime(2026, 10, 23, 22, 39, 27, 825000)
    # a real date always wins
    assert normalize_bw_mention({**base, "date": "2026-10-01T10:00:00.000+0000"})["published_at"] == datetime(2026, 10, 1, 10, 0)
    # other platforms: the guid is not a tweet id, leave the date empty (never invent it)
    assert normalize_bw_mention({**base, "pageType": "reddit"})["published_at"] is None
    assert normalize_bw_mention({**base, "pageType": None})["published_at"] is None
    # `added` is the capture time (days later): it must NOT be used
    assert normalize_bw_mention({"resourceId": 2, "pageType": "reddit", "added": "2026-10-23T22:41:30.090+0000"})["published_at"] is None


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="BW", org_id=org_id)
        s.add(p)
        s.flush()
        bw = Dataset(project_id=p.id, filename="brandwatch:1:2026-10-01:2026-10-23")
        csv = Dataset(project_id=p.id, filename="export.csv")
        s.add_all([bw, csv])
        s.flush()
        s.add_all([
            Mention(project_id=p.id, dataset_id=bw.id, text="undated tweet", raw={"pageType": "twitter", "guid": GUID}),
            Mention(project_id=p.id, dataset_id=bw.id, text="undated reddit", raw={"pageType": "reddit", "guid": GUID}),
            Mention(project_id=p.id, dataset_id=bw.id, text="already dated", published_at=datetime(2026, 9, 1),
                    raw={"pageType": "twitter", "guid": GUID}),
            Mention(project_id=p.id, dataset_id=csv.id, text="from a file", raw={"pageType": "twitter", "guid": GUID}),
        ])
        s.add(IndexConfig(project_id=p.id, config={}, metrics_daily_ver=4))
        s.commit()
        return p.id


def test_backfill_dates_only_undated_brandwatch_tweets_and_invalidates_daily_store(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with db_engine.begin() as conn:
        assert backfill_bw_published_from_guid(conn) == 1
        assert backfill_bw_published_from_guid(conn) == 0  # idempotent

    S = sessionmaker(bind=db_engine)
    with S() as s:
        rows = {m.text: m.published_at for m in s.query(Mention).filter(Mention.project_id == pid)}
        marker = s.query(IndexConfig).filter(IndexConfig.project_id == pid).one().metrics_daily_ver
    naive = lambda d: d.replace(tzinfo=None) if d is not None else None  # Postgres returns timestamptz as aware
    assert naive(rows["undated tweet"]) == datetime(2026, 10, 23, 22, 39, 27, 825000)
    assert rows["undated reddit"] is None
    assert naive(rows["already dated"]) == datetime(2026, 9, 1)
    assert rows["from a file"] is None
    # the day-level store was built before the dates existed: force it to rebuild
    assert marker is None
