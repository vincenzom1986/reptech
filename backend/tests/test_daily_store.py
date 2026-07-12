"""Store aggregato metrics_daily: rebuild, self-heal, staleness, concorrenza, parita' col GROUP BY live."""
from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.metrics import daily_store
from app.models import Mention, Project
from app.models.metrics_daily import MetricsDaily


def _seed(db_engine, org_id, specs):
    """specs: list di (text, sentiment, channel, day_iso|None, likes, reach)."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="md", org_id=org_id); s.add(p); s.flush()
        for i, (txt, sent, ch, day, likes, reach) in enumerate(specs):
            pub = datetime.fromisoformat(day).replace(tzinfo=timezone.utc) if day else None
            s.add(Mention(project_id=p.id, text=txt, author_handle=f"@u{i}", url=f"http://x/{i}",
                          sentiment=sent, channel=ch, likes=likes, reach=reach, published_at=pub))
        s.commit(); return p.id


def _key(r: dict) -> tuple:
    return (r["day"], r["channel"], r["vol"], r["pos"], r["neu"], r["neg"], r["unk"],
            round(r["sent_sum"], 6), r["sent_cnt"], r["reach"],
            round(r["engagement"], 6), round(r["inter"], 6))


@pytest.fixture
def counting_rebuild(monkeypatch):
    calls = {"n": 0}
    real = daily_store._insert_grouped
    def wrap(*a, **k):
        calls["n"] += 1
        return real(*a, **k)
    monkeypatch.setattr(daily_store, "_insert_grouped", wrap)
    return calls


def test_load_selfheals_once(db_engine, db_org_id, counting_rebuild):
    pid = _seed(db_engine, db_org_id, [
        ("a", 0.9, "tw", "2026-01-05", 3, 10), ("b", -0.9, "tw", "2026-01-05", 1, 5),
        ("c", 0.0, "ig", "2026-01-06", 0, 0), ("d", None, "tw", None, 2, 4)])  # d senza data -> bucket NULL
    S = sessionmaker(bind=db_engine)
    with S() as s:
        rows1 = daily_store.load_daily_rows(s, pid, None, None, None)
        assert counting_rebuild["n"] == 1
        rows2 = daily_store.load_daily_rows(s, pid, None, None, None)
        assert counting_rebuild["n"] == 1  # niente ri-rebuild
    # verifica buckets: (2026-01-05,tw) vol2 pos1 neg1; (2026-01-06,ig) vol1 neu1; (NULL,tw) vol1 unk1
    days = {(r["day"], r["channel"]): r for r in rows1}
    assert days[("2026-01-05", "tw")]["vol"] == 2 and days[("2026-01-05", "tw")]["pos"] == 1 and days[("2026-01-05", "tw")]["neg"] == 1
    assert days[(None, "tw")]["vol"] == 1 and days[(None, "tw")]["unk"] == 1
    assert rows1 == rows2


def test_count_change_rebuilds(db_engine, db_org_id, counting_rebuild):
    pid = _seed(db_engine, db_org_id, [
        ("a", 0.9, "tw", "2026-01-05", 3, 10), ("b", -0.9, "tw", "2026-01-05", 1, 5)])
    S = sessionmaker(bind=db_engine)
    with S() as s:
        rows1 = daily_store.load_daily_rows(s, pid, None, None, None)
    assert counting_rebuild["n"] == 1
    days1 = {(r["day"], r["channel"]): r for r in rows1}
    assert days1[("2026-01-05", "tw")]["vol"] == 2
    # nuova mention SENZA passare da un append -> count Mention cambia -> marker disallineato
    with S() as s:
        s.add(Mention(project_id=pid, text="c", author_handle="@z", url="http://x/z",
                      sentiment=0.1, channel="tw", likes=0, reach=0,
                      published_at=datetime(2026, 1, 5, tzinfo=timezone.utc)))
        s.commit()
    with S() as s:
        rows2 = daily_store.load_daily_rows(s, pid, None, None, None)
        assert counting_rebuild["n"] == 2  # rebuild completo
    days2 = {(r["day"], r["channel"]): r for r in rows2}
    assert days2[("2026-01-05", "tw")]["vol"] == 3


def test_rebuild_recheck_is_noop(db_engine, db_org_id, counting_rebuild):
    pid = _seed(db_engine, db_org_id, [("a", 0.9, "tw", "2026-01-05", 3, 10)])
    S = sessionmaker(bind=db_engine)
    with S() as s:
        daily_store.load_daily_rows(s, pid, None, None, None)  # heal completo (marker valido)
    assert counting_rebuild["n"] == 1
    with S() as s:
        daily_store.rebuild_metrics_daily(s, pid)  # marker gia' valido -> no-op
        assert counting_rebuild["n"] == 1
        daily_store.rebuild_metrics_daily(s, pid)  # di nuovo -> ancora no-op
        assert counting_rebuild["n"] == 1


def test_unique_blocks_duplicates(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, [("a", 0.9, "tw", "2026-01-05", 3, 10)])
    S = sessionmaker(bind=db_engine)
    with S() as s:
        daily_store.load_daily_rows(s, pid, None, None, None)  # popola
    with S() as s:
        row = s.query(MetricsDaily).filter(MetricsDaily.project_id == pid,
                                           MetricsDaily.day.isnot(None)).one()
        s.add(MetricsDaily(project_id=row.project_id, day=row.day, channel=row.channel,
                           mention_count=1, pos_count=1, neu_count=0, neg_count=0, unk_count=0,
                           sent_sum=0.0, sent_cnt=0, reach_sum=0, engagement_sum=0.0, interactions_sum=0.0))
        with pytest.raises(IntegrityError):
            s.commit()


def test_date_channel_filter(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, [
        ("a", 0.9, "tw", "2026-01-05", 3, 10), ("b", 0.1, "ig", "2026-01-06", 0, 0),
        ("c", -0.5, "tw", "2026-01-10", 1, 2), ("d", None, "tw", None, 2, 4)])
    S = sessionmaker(bind=db_engine)
    with S() as s:
        # solo canale tw, nessun filtro data -> 2026-01-05 + 2026-01-10 + bucket NULL, mai ig
        tw_only = daily_store.load_daily_rows(s, pid, None, None, "tw")
        assert all(r["channel"] == "tw" for r in tw_only)
        assert {r["day"] for r in tw_only} == {"2026-01-05", "2026-01-10", None}
        # filtro data [01-05, 01-06] -> esclude 01-10 E il bucket NULL, include ig
        ranged = daily_store.load_daily_rows(s, pid, "2026-01-05", "2026-01-06", None)
        assert {(r["day"], r["channel"]) for r in ranged} == {("2026-01-05", "tw"), ("2026-01-06", "ig")}
        assert all(r["day"] is not None for r in ranged)
        # combinato: canale + data
        combo = daily_store.load_daily_rows(s, pid, "2026-01-05", "2026-01-06", "tw")
        assert {(r["day"], r["channel"]) for r in combo} == {("2026-01-05", "tw")}


def test_spam_dup_excluded_from_store(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="md-spam", org_id=db_org_id); s.add(p); s.flush()
        pid = p.id
        s.add_all([
            Mention(project_id=pid, text="clean", author_handle="@u0", url="http://x/0",
                    sentiment=0.5, channel="tw", likes=1, reach=1,
                    published_at=datetime(2026, 2, 1, tzinfo=timezone.utc)),
            Mention(project_id=pid, text="is spam", author_handle="@u1", url="http://x/1",
                    sentiment=0.5, channel="tw", likes=1, reach=1, spam=True,
                    published_at=datetime(2026, 2, 1, tzinfo=timezone.utc)),
            Mention(project_id=pid, text="is dup", author_handle="@u2", url="http://x/2",
                    sentiment=0.5, channel="tw", likes=1, reach=1, is_duplicate=True,
                    published_at=datetime(2026, 2, 1, tzinfo=timezone.utc)),
        ])
        s.commit()
    with S() as s:
        rows = daily_store.load_daily_rows(s, pid, None, None, None)
    days = {(r["day"], r["channel"]): r for r in rows}
    assert days[("2026-02-01", "tw")]["vol"] == 1  # solo la mention pulita


def test_force_rebuild_after_inplace_sentiment_mutation(db_engine, db_org_id):
    """Regressione C1 (review finale): il job sentiment-enrich muta Mention.sentiment
    IN PLACE (UPDATE, count(Mention) invariato). Il marker metrics_daily_ver E'
    count(Mention) -> il rebuild di default (force=False) resta un no-op anche
    quando lo store e' stantio. force=True deve bypassare il corto-circuito e
    ricostruire davvero."""
    pid = _seed(db_engine, db_org_id, [
        ("a", None, "tw", "2026-03-01", 0, 0), ("b", None, "tw", "2026-03-01", 0, 0)])
    S = sessionmaker(bind=db_engine)
    with S() as s:
        rows = daily_store.load_daily_rows(s, pid, None, None, None)  # build iniziale
    days = {(r["day"], r["channel"]): r for r in rows}
    assert days[("2026-03-01", "tw")]["unk"] == 2
    assert days[("2026-03-01", "tw")]["pos"] == 0

    # Mutazione IN PLACE del sentiment (come fa _run_job): count(Mention) invariato.
    with S() as s:
        s.query(Mention).filter(Mention.project_id == pid).update({"sentiment": 0.9})
        s.commit()

    # Senza force: il marker == count(Mention) ancora -> corto-circuito -> store STANTIO.
    with S() as s:
        daily_store.rebuild_metrics_daily(s, pid)
        stale = (s.query(MetricsDaily)
                 .filter(MetricsDaily.project_id == pid, MetricsDaily.day == "2026-03-01").one())
    assert stale.unk_count == 2 and stale.pos_count == 0  # ancora stantio (pin del bug)

    # Con force=True: bypassa il corto-circuito, ricostruisce davvero.
    with S() as s:
        daily_store.rebuild_metrics_daily(s, pid, force=True)
        fresh_row = (s.query(MetricsDaily)
                     .filter(MetricsDaily.project_id == pid, MetricsDaily.day == "2026-03-01").one())
        live = daily_store._live_daily_rows(s, pid, None, None, None)
    assert fresh_row.pos_count == 2 and fresh_row.unk_count == 0
    live_row = next(r for r in live if r["day"] == "2026-03-01")
    assert live_row["pos"] == fresh_row.pos_count and live_row["unk"] == fresh_row.unk_count


def test_parity_group_by_live(db_engine, db_org_id):
    """load_daily_rows (materializzato) == GROUP BY live sulle stesse righe (day,channel)."""
    pid = _seed(db_engine, db_org_id, [
        ("a", 0.9, "tw", "2026-01-05", 3, 10), ("b", -0.5, "tw", "2026-01-05", 1, 5),
        ("c", 0.1, "ig", "2026-01-06", 0, 7), ("d", None, "tw", None, 2, 4)])
    S = sessionmaker(bind=db_engine)
    with S() as s:
        mat = daily_store.load_daily_rows(s, pid, None, None, None)
        live = daily_store._live_daily_rows(s, pid, None, None, None)  # helper interno che fa il GROUP BY diretto
    # set, non sorted: (day,channel) e' unico per riga ma day puo' essere None
    # e sorted() non ordina None contro str
    assert set(map(_key, mat)) == set(map(_key, live))
    # anche con i filtri data/canale che load_daily_rows applica
    with S() as s:
        mat2 = daily_store.load_daily_rows(s, pid, "2026-01-05", "2026-01-06", None)
        live2 = daily_store._live_daily_rows(s, pid, "2026-01-05", "2026-01-06", None)
    assert set(map(_key, mat2)) == set(map(_key, live2))
    assert all(r["day"] is not None for r in live2)  # il bucket NULL resta escluso anche nel path live
