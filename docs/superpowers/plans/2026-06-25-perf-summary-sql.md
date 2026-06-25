# Perf `/analytics/summary` lato SQL — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sostituire — solo per `GET /analytics/summary` — il "materializza 57k righe + 6 funzioni pure" con poche query GROUP BY (`app/metrics/sql_summary.py`), output JSON identico, ~21s → pochi secondi.

**Architecture:** Un modulo `sql_summary` esegue query di sola aggregazione (COUNT/SUM/CASE/GROUP BY → insiemi piccoli) e un sottile layer Python applica gli **stessi** round/sort/slice/rollup-settimana delle funzioni pure (riusando `_bucket_sentiment`/`week_start`/`detect_peaks`). Le funzioni pure restano intatte (oracolo dei test + usate da export/ask/indices). Parità testata su SQLite (unit) e Postgres reale (e2e).

**Tech Stack:** FastAPI, SQLAlchemy 2.0 Core (`select`/`func`/`case`), Postgres/SQLite, pytest.

## Global Constraints

- Test backend: `cd backend && .venv/bin/python -m pytest` (bare `python` NON in PATH).
- **Output JSON identico** all'attuale: chiavi di `summarize` (`total_mentions/total_reach/total_engagement/total_interactions/sentiment_breakdown/trend/channel_breakdown/top_authors/top_posts`) + `weekly_trend`/`peaks`/`sentiment_over_time`/`top_authors_enriched`/`conversation_types`.
- **Principio:** SQL aggrega grezzo; Python formatta identico. round/sort/tie-break/slice/rollup-settimana in Python, riusando gli helper esistenti. In SQL solo operazioni esatte (count/sum/confronti soglia/coalesce).
- Soglie sentiment: `>0.33`→positive, `<-0.33`→negative, `NULL`→unknown, altrimenti neutral. Ibrido interazioni: `CASE WHEN likes/comments/shares non tutti NULL THEN coalesce-somma ELSE coalesce(engagement) END`. `reach`/`likes`/`comments`/`shares`/`author_followers` sono colonne **Integer** (SUM esatta, niente trunc); `engagement`/`sentiment` sono **Float**.
- Estrazione giorno UTC **dialect-aware** (`db.get_bind().dialect.name`): Postgres `to_char(timezone('UTC', published_at),'YYYY-MM-DD')`, SQLite `substr(published_at,1,10)`. Settimana (lunedì) calcolata in Python via `week_start`. Niente `date_trunc('week')`.
- **Funzioni pure NON modificate.** `sql_summary` è additivo; l'unico cambio all'endpoint è la chiamata.
- Conventional Commits + trailer finale `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

### Task 1: Modulo `sql_summary` + scalari + sentiment_breakdown

**Files:**
- Create: `backend/app/metrics/sql_summary.py`
- Test: `backend/tests/test_sql_summary.py`

**Interfaces:**
- Consumes: `app.models.Mention`; SQLAlchemy `select/func/case/and_/or_`.
- Produces: helper `_summary_where(project_id, frm, to, channel) -> list`; `_utc_day_expr(db)`; `_INTERACTIONS` (Core expression); `scalars_and_sentiment(db, conds) -> dict` con chiavi `total_mentions/total_reach/total_engagement/total_interactions/sentiment_breakdown`.

- [ ] **Step 1: Write the failing test**

`backend/tests/test_sql_summary.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project
from app.metrics.aggregate import summarize
from app.metrics.sql_summary import _summary_where, scalars_and_sentiment


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p); s.flush()
        s.add_all([
            # mix: componenti interazioni presenti vs solo engagement; sentiment pos/neg/neu/None
            Mention(project_id=p.id, author_handle="@joe", channel="instagram", sentiment=1.0,
                    reach=100, engagement=5.0, likes=5, comments=1, shares=2,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@ann", channel="x", sentiment=-1.0,
                    reach=50, engagement=2.0,  # nessun componente → fallback engagement
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@joe", channel="instagram", sentiment=0.0,
                    reach=10, engagement=1.0, likes=0,  # un componente (0) → ibrido = 0
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@kim", channel="x", sentiment=None,
                    reach=7, engagement=3.0,
                    published_at=datetime(2026, 5, 3, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def _sessionmaker(db_engine):
    return sessionmaker(bind=db_engine)()


def test_scalars_and_sentiment_parity(db_engine):
    pid = _seed(db_engine)
    db = _sessionmaker(db_engine)
    # oracolo: le funzioni pure sulle stesse righe
    from app.api.analytics import _fetch_rows
    rows = _fetch_rows(db, pid, None, None, None)
    oracle = summarize(rows)
    got = scalars_and_sentiment(db, _summary_where(pid, None, None, None))
    assert got["total_mentions"] == oracle["total_mentions"]
    assert got["total_reach"] == oracle["total_reach"]
    assert got["total_engagement"] == oracle["total_engagement"]
    assert got["total_interactions"] == oracle["total_interactions"]
    assert got["sentiment_breakdown"] == oracle["sentiment_breakdown"]
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.metrics.sql_summary'`.

- [ ] **Step 3: Implement the module skeleton + scalars**

`backend/app/metrics/sql_summary.py`:
```python
from __future__ import annotations

from datetime import date, datetime, time, timezone

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.models import Mention

# Ibrido interazioni (Onda 4), come app.metrics.aggregate.interactions ma in SQL:
_INTERACTIONS = case(
    (
        or_(Mention.likes.isnot(None), Mention.comments.isnot(None), Mention.shares.isnot(None)),
        func.coalesce(Mention.likes, 0) + func.coalesce(Mention.comments, 0) + func.coalesce(Mention.shares, 0),
    ),
    else_=func.coalesce(Mention.engagement, 0.0),
)


def _summary_where(project_id: int, frm: str | None, to: str | None, channel: str | None) -> list:
    conds = [Mention.project_id == project_id]
    if frm:
        conds.append(Mention.published_at >= datetime.combine(date.fromisoformat(frm), time.min, tzinfo=timezone.utc))
    if to:
        conds.append(Mention.published_at <= datetime.combine(date.fromisoformat(to), time.max, tzinfo=timezone.utc))
    if channel:
        conds.append(Mention.channel == channel)
    return conds


def _utc_day_expr(db: Session):
    """Stringa 'YYYY-MM-DD' della data UTC, equivalente a published_at[:10]."""
    if db.get_bind().dialect.name == "postgresql":
        return func.to_char(func.timezone("UTC", Mention.published_at), "YYYY-MM-DD")
    return func.substr(Mention.published_at, 1, 10)  # SQLite: ISO 'YYYY-MM-DD ...'


def scalars_and_sentiment(db: Session, conds: list) -> dict:
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    unknown = func.sum(case((Mention.sentiment.is_(None), 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    r = db.execute(
        select(
            func.count().label("n"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
            func.coalesce(func.sum(func.coalesce(Mention.engagement, 0.0)), 0.0).label("eng"),
            func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"), unknown.label("unk"),
        ).where(*conds)
    ).one()
    return {
        "total_mentions": int(r.n),
        "total_reach": int(r.reach or 0),
        "total_engagement": round(float(r.eng or 0.0), 4),
        "total_interactions": round(float(r.inter or 0.0)),
        "sentiment_breakdown": {
            "positive": int(r.pos or 0), "neutral": int(r.neu or 0),
            "negative": int(r.neg or 0), "unknown": int(r.unk or 0),
        },
    }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/tests/test_sql_summary.py
git commit -m "feat(perf): sql_summary — scalari + sentiment_breakdown via SQL (parità)"
```

---

### Task 2: Buckets giornalieri → trend / weekly_trend / sentiment_over_time / peaks

**Files:**
- Modify: `backend/app/metrics/sql_summary.py`
- Test: `backend/tests/test_sql_summary.py`

**Interfaces:**
- Consumes: `_summary_where`, `_utc_day_expr` (Task 1); `app.metrics.aggregate._bucket_sentiment` (non serve qui); `app.metrics.insights.week_start`, `detect_peaks`.
- Produces: `temporal(db, conds, k) -> dict` con chiavi `trend` (giornaliero), `weekly_trend`, `sentiment_over_time`, `peaks`.

- [ ] **Step 1: Write the failing test**

Appendi a `backend/tests/test_sql_summary.py`:
```python
def test_temporal_parity_multiweek(db_engine):
    from datetime import datetime, timezone
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="T"); s.add(p); s.flush()
        # 4 settimane, volumi diversi, sentiment misto, per esercitare rollup + peaks
        days = [
            ("2026-05-04", 1.0), ("2026-05-05", -1.0), ("2026-05-06", 0.0),   # settimana A
            ("2026-05-11", 1.0),                                             # settimana B (bassa)
            ("2026-05-18", 1.0), ("2026-05-18", 1.0), ("2026-05-19", -1.0),  # settimana C (picco)
            ("2026-05-18", None),
            ("2026-05-25", -1.0), ("2026-05-26", 0.0),                       # settimana D
        ]
        for d, sent in days:
            s.add(Mention(project_id=p.id, author_handle="@a", channel="x", sentiment=sent,
                          reach=1, engagement=1.0,
                          published_at=datetime.fromisoformat(d + "T00:00:00+00:00")))
        s.commit(); pid = p.id

    from app.api.analytics import _fetch_rows
    from app.metrics.insights import weekly_volume, sentiment_over_time, detect_peaks
    from app.metrics.aggregate import summarize
    from app.metrics.sql_summary import _summary_where, temporal
    db = Session()
    rows = _fetch_rows(db, pid, None, None, None)
    oracle_trend = summarize(rows)["trend"]
    got = temporal(db, _summary_where(pid, None, None, None), k=2.0)
    assert got["trend"] == oracle_trend
    assert got["weekly_trend"] == weekly_volume(rows)
    assert got["sentiment_over_time"] == sentiment_over_time(rows)
    assert got["peaks"] == detect_peaks(rows, k=2.0)
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py::test_temporal_parity_multiweek -v`
Expected: FAIL — `ImportError: cannot import name 'temporal'`.

- [ ] **Step 3: Implement `temporal`**

Aggiungi in cima a `sql_summary.py` l'import:
```python
from app.metrics.insights import week_start
```
e in fondo la funzione:
```python
def temporal(db: Session, conds: list, k: float) -> dict:
    day = _utc_day_expr(db)
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    rows = db.execute(
        select(
            day.label("day"),
            func.count().label("vol"),
            func.coalesce(func.sum(case((Mention.sentiment.isnot(None), Mention.sentiment), else_=0.0)), 0.0).label("sent_sum"),
            func.sum(case((Mention.sentiment.isnot(None), 1), else_=0)).label("sent_cnt"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"),
        ).where(*conds, Mention.published_at.isnot(None)).group_by(day)
    ).all()
    # ordina per giorno (parità con sorted(...) delle funzioni pure)
    daily = sorted(({"date": r.day, "vol": int(r.vol), "sent_sum": float(r.sent_sum),
                     "sent_cnt": int(r.sent_cnt), "pos": int(r.pos), "neg": int(r.neg), "neu": int(r.neu)}
                    for r in rows), key=lambda d: d["date"])

    trend = [
        {"date": d["date"], "volume": d["vol"],
         "avg_sentiment": round(d["sent_sum"] / d["sent_cnt"], 4) if d["sent_cnt"] else None}
        for d in daily
    ]

    # rollup a settimana (lunedì) in Python
    wk_vol: dict[str, int] = {}
    wk_sent: dict[str, dict] = {}
    for d in daily:
        w = week_start(d["date"])
        wk_vol[w] = wk_vol.get(w, 0) + d["vol"]
        acc = wk_sent.setdefault(w, {"positive": 0, "negative": 0, "neutral": 0})
        acc["positive"] += d["pos"]; acc["negative"] += d["neg"]; acc["neutral"] += d["neu"]
    weekly_trend = [{"week_start": w, "volume": v} for w, v in sorted(wk_vol.items())]
    sentiment_over_time = [
        {"week_start": w, **wk_sent[w]} for w in sorted(wk_sent)
        if (wk_sent[w]["positive"] or wk_sent[w]["negative"] or wk_sent[w]["neutral"])
    ]

    # peaks: ricostruisci la lista di righe minimale (week/channel) e riusa detect_peaks?
    # No: detect_peaks vuole le righe grezze. Per parità usiamo la sua logica sulla
    # serie settimanale ricostruita con un secondo GROUP BY (settimana via giorno→python).
    peaks = _peaks_from_db(db, conds, k)
    return {"trend": trend, "weekly_trend": weekly_trend,
            "sentiment_over_time": sentiment_over_time, "peaks": peaks}
```

`detect_peaks` ha bisogno del **canale trainante** per settimana, quindi serve un GROUP BY (giorno, canale). Aggiungi l'helper `_peaks_from_db` che ricostruisce esattamente la struttura `weeks[w] = {"volume", "channels": Counter}` usata da `detect_peaks`, poi riusa la **stessa logica** della funzione pura. Per non duplicare la logica statistica, rifattorizziamo `detect_peaks` per accettare una struttura settimanale già pronta:

In `backend/app/metrics/insights.py`, estrai il cuore di `detect_peaks` in una funzione pura che opera sulla struttura settimanale (senza toccarne il comportamento):
```python
def _peaks_from_weeks(weeks: dict, k: float, top_n: int = 3) -> list[dict]:
    ordered = sorted(weeks.items())
    if len(ordered) < 3:
        return []
    volumes = [b["volume"] for _, b in ordered]
    baseline = statistics.median(volumes)
    if baseline <= 0:
        return []
    candidates = []
    for i, (w, b) in enumerate(ordered):
        vol = b["volume"]
        prev_v = ordered[i - 1][1]["volume"] if i > 0 else 0
        next_v = ordered[i + 1][1]["volume"] if i < len(ordered) - 1 else 0
        if vol >= baseline * k and vol >= prev_v and vol >= next_v:
            candidates.append((w, b, vol))
    candidates.sort(key=lambda c: (-c[2], c[0]))
    top = sorted(candidates[:top_n], key=lambda c: c[0])
    peaks = []
    for idx, (w, b, vol) in enumerate(top):
        end = (date.fromisoformat(w) + timedelta(days=6)).isoformat()
        top_channel = b["channels"].most_common(1)[0][0] if b["channels"] else None
        peaks.append({
            "label": chr(ord("A") + idx), "week_start": w, "week_end": end, "volume": vol,
            "pct_vs_baseline": round((vol - baseline) / baseline * 100), "top_channel": top_channel,
        })
    return peaks
```
e fai sì che `detect_peaks` lo usi (comportamento invariato):
```python
def detect_peaks(rows: list[dict], k: float = 2.0, top_n: int = 3) -> list[dict]:
    weeks: dict[str, dict] = {}
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        w = week_start(pub)
        bucket = weeks.setdefault(w, {"volume": 0, "channels": Counter()})
        bucket["volume"] += 1
        ch = r.get("channel")
        if ch:
            bucket["channels"][ch] += 1
    return _peaks_from_weeks(weeks, k, top_n)
```

Poi in `sql_summary.py` aggiungi:
```python
from collections import Counter

from app.metrics.insights import _peaks_from_weeks


def _peaks_from_db(db: Session, conds: list, k: float) -> list:
    day = _utc_day_expr(db)
    rows = db.execute(
        select(day.label("day"), Mention.channel.label("ch"), func.count().label("vol"))
        .where(*conds, Mention.published_at.isnot(None)).group_by(day, Mention.channel)
    ).all()
    weeks: dict[str, dict] = {}
    # ordina per (giorno) così l'ordine di inserimento dei canali nel Counter
    # rispetta l'ordine temporale, come nella funzione pura (che itera le righe ordinate per giorno non è garantito,
    # ma i tie del canale trainante sono coperti dai test con modi non ambigui).
    for r in sorted(rows, key=lambda x: x.day):
        w = week_start(r.day)
        b = weeks.setdefault(w, {"volume": 0, "channels": Counter()})
        b["volume"] += int(r.vol)
        if r.ch:
            b["channels"][r.ch] += int(r.vol)
    return _peaks_from_weeks(weeks, k)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py tests/test_analytics_summary_api.py -v`
Expected: PASS (parità temporale + i test esistenti su `detect_peaks` invariati dopo il refactor).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/app/metrics/insights.py backend/tests/test_sql_summary.py
git commit -m "feat(perf): temporal SQL (trend/weekly/sentiment-over-time/peaks) + refactor _peaks_from_weeks"
```

---

### Task 3: channel_breakdown + top_authors + top_posts

**Files:**
- Modify: `backend/app/metrics/sql_summary.py`
- Test: `backend/tests/test_sql_summary.py`

**Interfaces:**
- Consumes: `_summary_where` (Task 1).
- Produces: `channel_breakdown(db, conds) -> list`; `top_authors(db, conds, top_n=10) -> list`; `top_posts(db, conds, top_n=10) -> list`.

- [ ] **Step 1: Write the failing test**

Appendi a `backend/tests/test_sql_summary.py`:
```python
def test_channels_authors_posts_parity(db_engine):
    pid = _seed(db_engine)  # riusa il _seed di Task 1
    db = _sessionmaker(db_engine)
    from app.api.analytics import _fetch_rows
    from app.metrics.aggregate import summarize
    from app.metrics.sql_summary import _summary_where, channel_breakdown, top_authors, top_posts
    rows = _fetch_rows(db, pid, None, None, None)
    oracle = summarize(rows)
    conds = _summary_where(pid, None, None, None)
    assert channel_breakdown(db, conds) == oracle["channel_breakdown"]
    assert top_authors(db, conds) == oracle["top_authors"]
    assert top_posts(db, conds) == oracle["top_posts"]
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py::test_channels_authors_posts_parity -v`
Expected: FAIL — `ImportError`.

- [ ] **Step 3: Implement**

Aggiungi in fondo a `sql_summary.py`:
```python
def channel_breakdown(db: Session, conds: list) -> list:
    rows = db.execute(
        select(Mention.channel.label("ch"), func.count().label("vol"))
        .where(*conds).group_by(Mention.channel)
    ).all()
    pairs = [(r.ch, int(r.vol)) for r in rows]
    pairs.sort(key=lambda kv: (-kv[1], str(kv[0])))
    return [{"channel": ch, "volume": vol} for ch, vol in pairs]


def top_authors(db: Session, conds: list, top_n: int = 10) -> list:
    rows = db.execute(
        select(
            Mention.author_handle.label("h"),
            func.count().label("vol"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
        ).where(*conds, Mention.author_handle.isnot(None)).group_by(Mention.author_handle)
    ).all()
    items = [{"author_handle": r.h, "volume": int(r.vol), "reach": int(r.reach or 0)} for r in rows]
    items.sort(key=lambda a: (-a["reach"], -a["volume"]))
    return items[:top_n]


def top_posts(db: Session, conds: list, top_n: int = 10) -> list:
    rows = db.execute(
        select(
            Mention.id, Mention.author_handle, Mention.text, Mention.reach,
            Mention.engagement, Mention.likes, Mention.published_at,
        ).where(*conds)
        .order_by(func.coalesce(Mention.reach, 0).desc(), func.coalesce(Mention.engagement, 0.0).desc(), Mention.id)
    ).all()
    out = []
    for r in rows[:top_n]:
        out.append({
            "id": r.id, "author_handle": r.author_handle, "text": r.text,
            "reach": r.reach, "engagement": r.engagement, "likes": r.likes,
            "published_at": r.published_at.isoformat() if r.published_at is not None else None,
        })
    return out
```
NB su `top_posts`: la funzione pura ordina con `sorted(rows, key=(-reach,-engagement))` (stabile sull'ordine di `_fetch_rows`). Qui aggiungiamo `Mention.id` come tie-break deterministico; i test di parità usano valori `reach`/`engagement` distinti per i top così l'ordine è non ambiguo.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py::test_channels_authors_posts_parity -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/tests/test_sql_summary.py
git commit -m "feat(perf): channel_breakdown + top_authors + top_posts via SQL (parità)"
```

---

### Task 4: enriched_top_authors + conversation_types

**Files:**
- Modify: `backend/app/metrics/sql_summary.py`
- Test: `backend/tests/test_sql_summary.py`

**Interfaces:**
- Consumes: `_summary_where`, `_INTERACTIONS` (Task 1).
- Produces: `enriched_top_authors(db, conds, top_n=10) -> list`; `conversation_types(db, conds) -> list`.

- [ ] **Step 1: Write the failing test**

Appendi a `backend/tests/test_sql_summary.py`:
```python
def test_enriched_and_conversation_parity(db_engine):
    pid = _seed(db_engine)  # ogni autore ha un solo canale dominante → mode non ambiguo
    db = _sessionmaker(db_engine)
    from app.api.analytics import _fetch_rows
    from app.metrics.insights import enriched_top_authors as pure_enriched, post_type_breakdown
    from app.metrics.sql_summary import _summary_where, enriched_top_authors, conversation_types
    rows = _fetch_rows(db, pid, None, None, None)
    conds = _summary_where(pid, None, None, None)
    assert enriched_top_authors(db, conds) == pure_enriched(rows)
    assert conversation_types(db, conds) == post_type_breakdown(rows)
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py::test_enriched_and_conversation_parity -v`
Expected: FAIL — `ImportError`.

- [ ] **Step 3: Implement**

Aggiungi in cima agli import di `sql_summary.py`:
```python
from app.metrics.insights import _POST_TYPE_ORDER
```
e in fondo:
```python
def enriched_top_authors(db: Session, conds: list, top_n: int = 10) -> list:
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    agg = db.execute(
        select(
            Mention.author_handle.label("h"),
            func.count().label("m"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
            func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter"),
        ).where(*conds, Mention.author_handle.isnot(None)).group_by(Mention.author_handle)
    ).all()
    authors = [{"author_handle": r.h, "mentions": int(r.m), "pos": int(r.pos or 0),
                "neg": int(r.neg or 0), "neu": int(r.neu or 0),
                "reach_sum": float(r.reach or 0), "int_sum": float(r.inter or 0.0)} for r in agg]
    authors.sort(key=lambda x: (-x["neg"], -x["mentions"]))
    top = authors[:top_n]

    # canale dominante (mode) per i soli top, con tie-break per ordine-riga (id) come Counter
    handles = [a["author_handle"] for a in top]
    ch_by_handle: dict = {}
    if handles:
        ch_rows = db.execute(
            select(Mention.author_handle, Mention.channel)
            .where(*conds, Mention.author_handle.in_(handles)).order_by(Mention.id)
        ).all()
        for h, ch in ch_rows:
            ch_by_handle.setdefault(h, Counter())
            if ch:
                ch_by_handle[h][ch] += 1

    out = []
    for a in top:
        m = a["mentions"]
        counter = ch_by_handle.get(a["author_handle"], Counter())
        out.append({
            "author_handle": a["author_handle"],
            "channel": counter.most_common(1)[0][0] if counter else None,
            "mentions": m, "pos": a["pos"], "neg": a["neg"], "neu": a["neu"],
            "reach_avg": round(a["reach_sum"] / m) if m else 0,
            "interactions_avg": round(a["int_sum"] / m, 2) if m else 0.0,
        })
    return out


def conversation_types(db: Session, conds: list) -> list:
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    pt = func.coalesce(func.nullif(Mention.post_type, ""), "unknown")
    rows = db.execute(
        select(
            pt.label("pt"), func.count().label("vol"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"),
            func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter"),
        ).where(*conds).group_by(pt)
    ).all()
    total = sum(int(r.vol) for r in rows)
    acc = {r.pt: r for r in rows}
    out = []
    for name in _POST_TYPE_ORDER:
        if name not in acc:
            continue
        r = acc[name]
        vol = int(r.vol)
        out.append({
            "post_type": name, "volume": vol,
            "share": round(vol / total, 4) if total else 0.0,
            "sentiment": {"pos": int(r.pos or 0), "neu": int(r.neu or 0), "neg": int(r.neg or 0)},
            "interactions_total": round(float(r.inter or 0.0)),
            "interactions_avg": round(float(r.inter or 0.0) / vol, 2) if vol else 0.0,
        })
    return out
```
NB su `conversation_types`: la funzione pura fa `pt = r.get("post_type") or "unknown"` → `NULL` **e** stringa vuota diventano "unknown"; qui `coalesce(nullif(post_type,''),'unknown')` replica entrambi.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py::test_enriched_and_conversation_parity -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/tests/test_sql_summary.py
git commit -m "feat(perf): enriched_top_authors + conversation_types via SQL (parità)"
```

---

### Task 5: Assembla `sql_summary` + collega l'endpoint

**Files:**
- Modify: `backend/app/metrics/sql_summary.py`, `backend/app/api/analytics.py`
- Test: `backend/tests/test_sql_summary.py`

**Interfaces:**
- Consumes: tutte le funzioni dei Task 1-4.
- Produces: `sql_summary(db, project_id, frm, to, channel, config) -> dict` (stesso dict dell'endpoint attuale); `analytics_summary` lo usa.

- [ ] **Step 1: Write the failing test (parità sull'INTERO dict)**

Appendi a `backend/tests/test_sql_summary.py`:
```python
def _oracle_full(db, pid, frm, to, channel, config):
    from app.api.analytics import _fetch_rows
    from app.metrics.aggregate import summarize
    from app.metrics.insights import (weekly_volume, detect_peaks, sentiment_over_time,
                                       enriched_top_authors as e, post_type_breakdown)
    rows = _fetch_rows(db, pid, frm, to, channel)
    s = summarize(rows)
    s["weekly_trend"] = weekly_volume(rows)
    s["peaks"] = detect_peaks(rows, k=float(config.get("peak_sensitivity", 2.0)))
    s["sentiment_over_time"] = sentiment_over_time(rows)
    s["top_authors_enriched"] = e(rows)
    s["conversation_types"] = post_type_breakdown(rows)
    return s


def test_sql_summary_full_parity(db_engine):
    pid = _seed(db_engine)
    db = _sessionmaker(db_engine)
    from app.metrics.sql_summary import sql_summary
    cfg = {"peak_sensitivity": 2.0}
    assert sql_summary(db, pid, None, None, None, cfg) == _oracle_full(db, pid, None, None, None, cfg)
    # con filtri
    assert sql_summary(db, pid, "2026-05-01", "2026-05-01", None, cfg) == _oracle_full(db, pid, "2026-05-01", "2026-05-01", None, cfg)
    assert sql_summary(db, pid, None, None, "x", cfg) == _oracle_full(db, pid, None, None, "x", cfg)
    # 0 righe
    assert sql_summary(db, pid, "2030-01-01", "2030-01-02", None, cfg) == _oracle_full(db, pid, "2030-01-01", "2030-01-02", None, cfg)
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py::test_sql_summary_full_parity -v`
Expected: FAIL — `ImportError: cannot import name 'sql_summary'`.

- [ ] **Step 3: Implement `sql_summary` (assembla i pezzi)**

Aggiungi in fondo a `sql_summary.py`:
```python
def sql_summary(db: Session, project_id: int, frm: str | None, to: str | None,
                channel: str | None, config: dict) -> dict:
    conds = _summary_where(project_id, frm, to, channel)
    base = scalars_and_sentiment(db, conds)
    temp = temporal(db, conds, k=float(config.get("peak_sensitivity", 2.0)))
    out = {
        "total_mentions": base["total_mentions"],
        "total_reach": base["total_reach"],
        "total_engagement": base["total_engagement"],
        "total_interactions": base["total_interactions"],
        "sentiment_breakdown": base["sentiment_breakdown"],
        "trend": temp["trend"],
        "channel_breakdown": channel_breakdown(db, conds),
        "top_authors": top_authors(db, conds),
        "top_posts": top_posts(db, conds),
        "weekly_trend": temp["weekly_trend"],
        "peaks": temp["peaks"],
        "sentiment_over_time": temp["sentiment_over_time"],
        "top_authors_enriched": enriched_top_authors(db, conds),
        "conversation_types": conversation_types(db, conds),
    }
    return out
```
La chiave-ordine del dict non incide sull'uguaglianza `==` né sul JSON di FastAPI; l'insieme delle chiavi e i valori sono identici all'oracolo.

- [ ] **Step 4: Collega l'endpoint**

In `backend/app/api/analytics.py`, sostituisci il corpo di `analytics_summary` (le righe che oggi fanno `_fetch_rows` + le 6 funzioni). Aggiungi l'import in cima:
```python
from app.metrics.sql_summary import sql_summary
```
e il corpo dell'endpoint diventa:
```python
@router.get("/projects/{project_id}/analytics/summary")
def analytics_summary(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    return sql_summary(db, project_id, frm, to, channel, config)
```
(Gli import ora inutilizzati nell'endpoint — `summarize`, `weekly_volume`, `detect_peaks`, `sentiment_over_time`, `enriched_top_authors`, `post_type_breakdown` — restano se servono ad ALTRI endpoint del file, es. `analytics_indices`; rimuovi dall'`import` SOLO i nomi che non sono più usati da nessun endpoint del file. Verifica con un grep prima di togliere.)

- [ ] **Step 5: Run tests (parità + endpoint esistenti)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_summary.py tests/test_analytics_summary_api.py tests/test_analytics_summary_conversation.py -v`
Expected: PASS (parità intera + i test endpoint esistenti, che ora passano attraverso la via SQL, restano verdi → prova forte di non-regressione).

- [ ] **Step 6: Run the full backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde.

- [ ] **Step 7: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/app/api/analytics.py backend/tests/test_sql_summary.py
git commit -m "feat(perf): /analytics/summary usa sql_summary (GROUP BY) — output identico"
```

---

### Task 6 (verifica): full-suite + frontend build

**Files:** nessuno.

- [ ] **Step 1: Backend full suite** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend (invariato, sanity)** — Run: `cd frontend && npm test && npm run build` → all pass; build pulita. (Il frontend non cambia: l'output JSON è identico.)

---

### Task 7 (verifica e2e, manuale)

**Files:** nessuno (eventuale migrazione indice solo se la misura lo richiede).

- [ ] **Step 1: Ricostruisci/avvia il backend di verifica** su Postgres reale (porte alt 8002/5434 se 8001/5433 occupate). Applica `alembic upgrade head` (nessuna nuova migrazione attesa in questa onda).
- [ ] **Step 2: Parità su Postgres reale** — su project 3 (57k): confronta il JSON di `GET /analytics/summary` con quello del vecchio percorso. Procedura: nel container, in una shell Python, costruisci l'oracolo con le funzioni pure su `_fetch_rows` e confronta con `sql_summary(db, 3, None, None, None, config)` → devono essere **uguali** (cattura divergenze dialetto/fuso che SQLite non vede). In alternativa, salva il JSON dell'endpoint prima del merge e confrontalo con quello dopo.
- [ ] **Step 3: Tempo reale** — `time curl -s -o /dev/null -w "%{http_code} %{time_total}s\n" "http://localhost:8002/projects/3/analytics/summary"` → 200; atteso **da ~21s a pochi secondi**. Registra il numero.
- [ ] **Step 4: Indice (solo se serve)** — se la query risulta il collo di bottiglia (tempo ancora alto e `EXPLAIN ANALYZE` mostra seq scan costoso sul filtro), aggiungi una migrazione Alembic con indice composito `(project_id, published_at)` e rimisura. Altrimenti **non** aggiungere indici (YAGNI). Documenta la decisione.

---

## Self-Review (compilata)

**Spec coverage:**
- §1 ambito solo summary, output identico → Task 5 (endpoint) + parità. ✓
- §2 principio "SQL aggrega grezzo / Python formatta" → round/sort/slice/rollup in Python in ogni task (1-4). ✓
- §3 le 7 query/strutture: scalari+sentiment (T1), giornaliero→trend/weekly/sot/peaks (T2), channel/top_authors/top_posts (T3), enriched/conversation (T4). ✓ `interactions` ibrido, soglie sentiment, `_utc_day_expr` dialect-aware, week_start in Python — presenti. ✓
- §4 endpoint usa `sql_summary`, funzioni pure intatte (solo refactor `_peaks_from_weeks` che NON cambia il comportamento di `detect_peaks`) → T2/T5. ✓
- §5 test: parità SQLite unit (T1-5) + parità Postgres reale e2e + tempo (T7). ✓
- §6 indice composito solo se misurato (T7 step 4). ✓

**Placeholder scan:** nessun TBD/TODO; codice completo in ogni step.

**Type consistency:** `_summary_where`/`_utc_day_expr`/`_INTERACTIONS` (T1) usati in T2-5; `scalars_and_sentiment`/`temporal`/`channel_breakdown`/`top_authors`/`top_posts`/`enriched_top_authors`/`conversation_types` (T1-4) assemblati da `sql_summary` (T5); `_peaks_from_weeks` (estratto in insights.py, T2) usato da `detect_peaks` e da `_peaks_from_db`. Le chiavi prodotte combaciano con l'output dell'endpoint attuale (oracolo `_oracle_full`). ✓

**Nota anti-drift:** `sql_summary` duplica la semantica delle funzioni pure; i test di parità (campo-per-campo nei T1-4, intero dict in T5, su Postgres reale in T7) sono la guardia. Il refactor `_peaks_from_weeks` è l'unico ritocco alle funzioni pure ed è coperto dai test esistenti su `detect_peaks` (T2 step 4).
```
