# Dashboard Analytics D2 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Arricchire la Dashboard con pannelli di social listening "stile Brandwatch" (volume+picchi, sentiment nel tempo, top autori arricchita, word cloud, lista canali) sui dati già presenti, più un fix di performance abilitante.

**Architecture:** Funzioni pure deterministiche in `backend/app/metrics/insights.py` (nessuna nuova tabella, nessun LLM), esposte estendendo `GET /analytics/summary` e con un nuovo `GET /analytics/wordcloud` (lazy). Frontend: nuovi componenti dashboard sui primitivi del redesign D1; `Dashboard.tsx` riorganizza il layout (indici+KPI in cima, poi i pannelli ricchi).

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.0 (Core select), pytest. React 18 + TS + Vite + Tailwind + shadcn/ui + Recharts, vitest, Playwright (verifica).

## Global Constraints

- **Branch `dashboard-analytics`** (off `redesign-d1`). Backend + frontend.
- **Nessuna nuova tabella / migrazione**; tutto on-the-fly sulle righe filtrate (pattern M3). **Nessuna chiamata LLM** (funzioni pure deterministiche).
- Test backend `pytest` (SQLite in-memory via `tests/conftest.py`); frontend `vitest` (6 verdi) + `npm run build` pulito. TypeScript strict.
- Sentiment: la classificazione pos/neu/neg **riusa `app.metrics.aggregate._bucket_sentiment`** (soglie `>0.33` / `<-0.33`). Colori dato costanti: pos `--pos` / neu `--neu` / neg `--neg`; accento grafici `--chart`.
- Default decisi: picchi **settimanali**, soglia **k=2.0**, **top 3**, etichette A/B/C; word cloud **emoji incluse**, stopword IT+EN, top ~80; colonna autori **"Engagement medio"** (non "Impatto").
- Conventional Commits; ogni commit termina con il trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

## File Structure

**Backend — creati:** `backend/app/metrics/insights.py`, `backend/tests/test_insights.py`, `backend/tests/test_analytics_wordcloud_api.py`.
**Backend — modificati:** `backend/app/api/analytics.py` (`_fetch_rows` ottimizzato; `summary` esteso; nuovo endpoint `wordcloud`), `backend/tests/test_analytics_summary_api.py` (asserzioni nuovi campi).
**Frontend — creati:** `frontend/src/components/dashboard/{VolumePeaks,SentimentOverTime,TopAuthorsTable,ChannelList,WordCloud}.tsx`, `frontend/src/lib/peakFormat.ts` (+ test).
**Frontend — modificati:** `frontend/src/api.ts` (tipi + `getWordCloud` + estensione `AnalyticsSummary`), `frontend/src/components/dashboard/Dashboard.tsx` (layout), `frontend/src/api.test.ts` (test getWordCloud), `CLAUDE.md`, `README.md`.

---

## Task 1: Fix performance `_fetch_rows` (Core select, niente `raw`)

**Files:**
- Modify: `backend/app/api/analytics.py:68-82`
- Test: `backend/tests/test_fetch_rows.py` (create)

**Interfaces:**
- Produces: `_fetch_rows(db, project_id, frm, to, channel) -> list[dict]` — stessa firma/output di prima (dict con chiavi `_MENTION_COLUMNS`, `published_at` come stringa ISO), ma **non carica `raw`** e non materializza l'entità ORM.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_fetch_rows.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _MENTION_COLUMNS, _fetch_rows
from app.models import Mention, Project


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p)
        s.flush()
        s.add(Mention(
            project_id=p.id, author_handle="@joe", text="love", channel="instagram",
            sentiment=1.0, reach=100, engagement=5.0,
            published_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
            raw={"huge": "x" * 10000},
        ))
        s.commit()
        return p.id


def test_fetch_rows_excludes_raw_and_keeps_values(db_engine):
    Session = sessionmaker(bind=db_engine)
    pid = _seed(db_engine)
    with Session() as db:
        rows = _fetch_rows(db, pid, None, None, None)
    assert len(rows) == 1
    row = rows[0]
    assert "raw" not in row
    assert set(row.keys()) == set(_MENTION_COLUMNS)
    assert row["author_handle"] == "@joe"
    assert row["channel"] == "instagram"
    assert row["reach"] == 100
    assert row["published_at"] == "2026-05-01T00:00:00+00:00"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_fetch_rows.py -v`
Expected: FAIL (the current `_fetch_rows` works, but this is a regression guard; if it already passes, still proceed to implement the Core-select optimization in Step 3 and keep the test green). If it errors on import, fix the import path.

> Nota: questo test passa anche con l'implementazione attuale (che però carica `raw`). È un guard di non-regressione: lo scopo del task è cambiare l'implementazione mantenendolo verde, evitando il caricamento di `raw`.

- [ ] **Step 3: Implement — Core columns-only select**

Replace `_fetch_rows` in `backend/app/api/analytics.py` (lines ~68-82) with:
```python
def _fetch_rows(db: Session, project_id: int, frm: str | None, to: str | None, channel: str | None) -> list[dict]:
    cols = [getattr(Mention, c) for c in _MENTION_COLUMNS]
    stmt = select(*cols).where(Mention.project_id == project_id)
    if frm:
        stmt = stmt.where(Mention.published_at >= datetime.combine(date.fromisoformat(frm), time.min, tzinfo=timezone.utc))
    if to:
        stmt = stmt.where(Mention.published_at <= datetime.combine(date.fromisoformat(to), time.max, tzinfo=timezone.utc))
    if channel:
        stmt = stmt.where(Mention.channel == channel)
    rows: list[dict] = []
    for record in db.execute(stmt):
        row = dict(zip(_MENTION_COLUMNS, record))
        if row["published_at"] is not None:
            row["published_at"] = row["published_at"].isoformat()
        rows.append(row)
    return rows
```
> `select(*cols)` carica solo le colonne servite (mai `raw`); `db.execute` restituisce `Row` di soli valori, mappate ai nomi di `_MENTION_COLUMNS` con `zip`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_fetch_rows.py tests/test_analytics_summary_api.py tests/test_analytics_indices_api.py -v`
Expected: PASS (parity con summary/indices invariata).

- [ ] **Step 5: Commit**
```bash
git add backend/app/api/analytics.py backend/tests/test_fetch_rows.py
git commit -m "perf(analytics): _fetch_rows carica solo le colonne servite (no raw) — scala a dataset grandi"
```

---

## Task 2: `weekly_volume` + `detect_peaks` (insights.py)

**Files:**
- Create: `backend/app/metrics/insights.py`
- Test: `backend/tests/test_insights.py` (create)

**Interfaces:**
- Consumes: `app.metrics.aggregate._bucket_sentiment`, `_num` (importati nelle task successive).
- Produces:
  - `week_start(iso: str) -> str` — lunedì ISO della settimana di una data ISO (`"YYYY-MM-DD..."` → `"YYYY-MM-DD"`).
  - `weekly_volume(rows: list[dict]) -> list[dict]` — `[{"week_start": str, "volume": int}]` ordinato per data.
  - `detect_peaks(rows: list[dict], k: float = 2.0, top_n: int = 3) -> list[dict]` — `[{"label","week_start","week_end","volume","pct_vs_baseline","top_channel"}]`.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_insights.py`:
```python
from app.metrics.insights import detect_peaks, week_start, weekly_volume


def _row(day, channel="x"):
    return {"published_at": f"{day}T00:00:00+00:00", "channel": channel, "sentiment": 0.0, "text": "", "author_handle": None, "reach": 0, "engagement": 0.0}


def test_week_start_is_monday():
    # 2026-05-06 is a Wednesday -> Monday 2026-05-04
    assert week_start("2026-05-06T12:00:00+00:00") == "2026-05-04"


def test_weekly_volume_buckets_by_iso_week():
    rows = [_row("2026-05-04"), _row("2026-05-06"), _row("2026-05-11")]
    assert weekly_volume(rows) == [
        {"week_start": "2026-05-04", "volume": 2},
        {"week_start": "2026-05-11", "volume": 1},
    ]


def test_detect_peaks_finds_spike_with_channel_and_pct():
    # baseline weeks of volume 1, one spike week of volume 10 driven by "news"
    rows = []
    for wk in ["2026-01-05", "2026-01-12", "2026-01-19", "2026-01-26", "2026-02-02"]:
        rows.append(_row(wk, channel="x"))
    rows += [_row("2026-02-09", channel="news") for _ in range(10)]
    rows.append(_row("2026-02-16", channel="x"))
    peaks = detect_peaks(rows, k=2.0, top_n=3)
    assert len(peaks) == 1
    p = peaks[0]
    assert p["label"] == "A"
    assert p["week_start"] == "2026-02-09"
    assert p["week_end"] == "2026-02-15"
    assert p["volume"] == 10
    assert p["top_channel"] == "news"
    assert p["pct_vs_baseline"] == 900  # (10-1)/1*100


def test_detect_peaks_empty_when_too_few_weeks():
    rows = [_row("2026-05-04"), _row("2026-05-11")]
    assert detect_peaks(rows) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_insights.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.metrics.insights'`.

- [ ] **Step 3: Implement**

Create `backend/app/metrics/insights.py`:
```python
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta


def week_start(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    monday = d - timedelta(days=d.weekday())
    return monday.isoformat()


def weekly_volume(rows: list[dict]) -> list[dict]:
    acc: dict[str, int] = defaultdict(int)
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        acc[week_start(pub)] += 1
    return [{"week_start": w, "volume": v} for w, v in sorted(acc.items())]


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
    candidates.sort(key=lambda c: -c[2])
    top = sorted(candidates[:top_n], key=lambda c: c[0])
    peaks = []
    for idx, (w, b, vol) in enumerate(top):
        end = (date.fromisoformat(w) + timedelta(days=6)).isoformat()
        top_channel = b["channels"].most_common(1)[0][0] if b["channels"] else None
        peaks.append({
            "label": chr(ord("A") + idx),
            "week_start": w,
            "week_end": end,
            "volume": vol,
            "pct_vs_baseline": round((vol - baseline) / baseline * 100),
            "top_channel": top_channel,
        })
    return peaks
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_insights.py -v`
Expected: PASS (4 test).

- [ ] **Step 5: Commit**
```bash
git add backend/app/metrics/insights.py backend/tests/test_insights.py
git commit -m "feat(analytics): weekly_volume + detect_peaks (picchi settimanali con canale trainante)"
```

---

## Task 3: `sentiment_over_time` (insights.py)

**Files:**
- Modify: `backend/app/metrics/insights.py`
- Test: `backend/tests/test_insights.py` (append)

**Interfaces:**
- Consumes: `app.metrics.aggregate._bucket_sentiment`, `week_start` (Task 2).
- Produces: `sentiment_over_time(rows: list[dict]) -> list[dict]` — `[{"week_start","positive","negative","neutral"}]` ordinato; il sentiment `unknown` è escluso dalle linee.

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_insights.py`:
```python
from app.metrics.insights import sentiment_over_time


def test_sentiment_over_time_weekly_counts():
    rows = [
        {"published_at": "2026-05-04T00:00:00+00:00", "sentiment": 1.0},
        {"published_at": "2026-05-05T00:00:00+00:00", "sentiment": -1.0},
        {"published_at": "2026-05-06T00:00:00+00:00", "sentiment": 0.0},
        {"published_at": "2026-05-11T00:00:00+00:00", "sentiment": None},
        {"published_at": "2026-05-12T00:00:00+00:00", "sentiment": 0.9},
    ]
    assert sentiment_over_time(rows) == [
        {"week_start": "2026-05-04", "positive": 1, "negative": 1, "neutral": 1},
        {"week_start": "2026-05-11", "positive": 1, "negative": 0, "neutral": 0},
    ]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_insights.py::test_sentiment_over_time_weekly_counts -v`
Expected: FAIL with `ImportError: cannot import name 'sentiment_over_time'`.

- [ ] **Step 3: Implement**

Add to the top of `backend/app/metrics/insights.py` (imports) and the function body:
```python
from app.metrics.aggregate import _bucket_sentiment
```
```python
def sentiment_over_time(rows: list[dict]) -> list[dict]:
    acc: dict[str, dict] = defaultdict(lambda: {"positive": 0, "negative": 0, "neutral": 0})
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        bucket = _bucket_sentiment(r.get("sentiment"))
        if bucket == "unknown":
            continue
        acc[week_start(pub)][bucket] += 1
    return [{"week_start": w, **counts} for w, counts in sorted(acc.items())]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_insights.py -v`
Expected: PASS (5 test).

- [ ] **Step 5: Commit**
```bash
git add backend/app/metrics/insights.py backend/tests/test_insights.py
git commit -m "feat(analytics): sentiment_over_time (conteggi settimanali pos/neg/neu)"
```

---

## Task 4: `enriched_top_authors` (insights.py)

**Files:**
- Modify: `backend/app/metrics/insights.py`
- Test: `backend/tests/test_insights.py` (append)

**Interfaces:**
- Consumes: `app.metrics.aggregate._bucket_sentiment`, `_num`.
- Produces: `enriched_top_authors(rows: list[dict], top_n: int = 10) -> list[dict]` — `[{"author_handle","channel","mentions","pos","neg","neu","reach_avg","engagement_avg"}]`, ordinato per `neg` desc poi `mentions` desc.

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_insights.py`:
```python
from app.metrics.insights import enriched_top_authors


def test_enriched_top_authors_breakdown_and_order():
    rows = [
        {"author_handle": "@a", "channel": "instagram", "sentiment": -1.0, "reach": 100, "engagement": 4.0},
        {"author_handle": "@a", "channel": "instagram", "sentiment": -1.0, "reach": 50, "engagement": 2.0},
        {"author_handle": "@a", "channel": "x", "sentiment": 1.0, "reach": 0, "engagement": 0.0},
        {"author_handle": "@b", "channel": "x", "sentiment": -1.0, "reach": 10, "engagement": 1.0},
        {"author_handle": None, "channel": "x", "sentiment": 0.0, "reach": 5, "engagement": 0.0},
    ]
    out = enriched_top_authors(rows, top_n=10)
    assert out[0] == {
        "author_handle": "@a", "channel": "instagram", "mentions": 3,
        "pos": 1, "neg": 2, "neu": 0, "reach_avg": 50, "engagement_avg": 2.0,
    }
    assert out[1]["author_handle"] == "@b"
    assert len(out) == 2  # None handle escluso
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_insights.py::test_enriched_top_authors_breakdown_and_order -v`
Expected: FAIL with `ImportError: cannot import name 'enriched_top_authors'`.

- [ ] **Step 3: Implement**

Add the import and function to `backend/app/metrics/insights.py`:
```python
from app.metrics.aggregate import _bucket_sentiment, _num
```
```python
def enriched_top_authors(rows: list[dict], top_n: int = 10) -> list[dict]:
    acc: dict[str, dict] = {}
    for r in rows:
        handle = r.get("author_handle")
        if handle is None:
            continue
        a = acc.setdefault(handle, {
            "mentions": 0, "pos": 0, "neg": 0, "neu": 0,
            "reach_sum": 0.0, "eng_sum": 0.0, "channels": Counter(),
        })
        a["mentions"] += 1
        bucket = _bucket_sentiment(r.get("sentiment"))
        if bucket == "positive":
            a["pos"] += 1
        elif bucket == "negative":
            a["neg"] += 1
        elif bucket == "neutral":
            a["neu"] += 1
        a["reach_sum"] += _num(r.get("reach"))
        a["eng_sum"] += _num(r.get("engagement"))
        ch = r.get("channel")
        if ch:
            a["channels"][ch] += 1
    out = []
    for handle, a in acc.items():
        m = a["mentions"]
        out.append({
            "author_handle": handle,
            "channel": a["channels"].most_common(1)[0][0] if a["channels"] else None,
            "mentions": m, "pos": a["pos"], "neg": a["neg"], "neu": a["neu"],
            "reach_avg": round(a["reach_sum"] / m) if m else 0,
            "engagement_avg": round(a["eng_sum"] / m, 2) if m else 0.0,
        })
    out.sort(key=lambda x: (-x["neg"], -x["mentions"]))
    return out[:top_n]
```
> `_num` esiste già in `app/metrics/aggregate.py` (`float(value) if value is not None else 0.0`).

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_insights.py -v`
Expected: PASS (6 test).

- [ ] **Step 5: Commit**
```bash
git add backend/app/metrics/insights.py backend/tests/test_insights.py
git commit -m "feat(analytics): enriched_top_authors (split pos/neg/neu + reach/engagement medio)"
```

---

## Task 5: `word_cloud` + stopword IT/EN (insights.py)

**Files:**
- Modify: `backend/app/metrics/insights.py`
- Test: `backend/tests/test_insights.py` (append)

**Interfaces:**
- Consumes: `app.metrics.aggregate._bucket_sentiment`.
- Produces: `word_cloud(rows: list[dict], top_n: int = 80) -> list[dict]` — `[{"term","count","sentiment"}]` (top per frequenza; `sentiment` ∈ `positive|neutral|negative|unknown`).

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_insights.py`:
```python
from app.metrics.insights import word_cloud


def test_word_cloud_filters_stopwords_and_colors_by_sentiment():
    rows = [
        {"text": "Amo questo prodotto, prodotto super! https://x.co @tizio #beauty", "sentiment": 1.0},
        {"text": "Prodotto pessimo e lento", "sentiment": -1.0},
        {"text": "the and con di un", "sentiment": 0.0},  # solo stopword IT/EN
    ]
    out = word_cloud(rows, top_n=10)
    terms = {t["term"]: t for t in out}
    assert "prodotto" in terms
    assert terms["prodotto"]["count"] == 3
    # prodotto compare in una mention pos (sent 1.0) e una neg (-1.0) -> media 0.0 -> neutral
    assert terms["prodotto"]["sentiment"] == "neutral"
    # stopword e url/mention rimossi
    assert "the" not in terms and "and" not in terms and "con" not in terms
    assert "https" not in terms and "tizio" not in terms
    # hashtag: la parola resta senza '#'
    assert "beauty" in terms


def test_word_cloud_includes_emoji():
    rows = [{"text": "bellissimo 😍😍 prodotto", "sentiment": 1.0}]
    out = word_cloud(rows, top_n=10)
    terms = {t["term"]: t["count"] for t in out}
    assert terms.get("😍") == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_insights.py::test_word_cloud_filters_stopwords_and_colors_by_sentiment -v`
Expected: FAIL with `ImportError: cannot import name 'word_cloud'`.

- [ ] **Step 3: Implement**

Add to `backend/app/metrics/insights.py` (after the existing imports add `import re`):
```python
import re
```
```python
STOPWORDS = {
    # IT
    "di", "a", "da", "in", "con", "su", "per", "tra", "fra", "il", "lo", "la", "i", "gli",
    "le", "un", "uno", "una", "e", "ed", "o", "ma", "se", "che", "chi", "cui", "non", "come",
    "dove", "quando", "perche", "perché", "anche", "ancora", "questo", "questa", "questi",
    "queste", "quello", "quella", "sono", "sei", "siamo", "siete", "essere", "stato", "stata",
    "ho", "hai", "ha", "abbiamo", "avete", "hanno", "mi", "ti", "ci", "vi", "si", "ne", "del",
    "dello", "della", "dei", "degli", "delle", "al", "allo", "alla", "ai", "agli", "alle",
    "nel", "nella", "nei", "negli", "nelle", "dal", "dalla", "col", "più", "piu", "molto",
    "tutto", "tutti", "tutte", "fa", "già", "gia", "solo", "io", "tu", "lui", "lei", "noi", "voi", "loro",
    # EN
    "the", "and", "or", "but", "if", "of", "to", "in", "on", "at", "for", "with", "as", "is",
    "are", "was", "were", "be", "been", "this", "that", "these", "those", "it", "its", "he",
    "she", "they", "we", "you", "your", "my", "our", "their", "a", "an", "not", "no", "so",
    "very", "all", "can", "will", "just", "from", "by", "about", "out", "up", "do", "does",
    "did", "has", "have", "had", "i", "me", "him", "her", "them", "what", "which", "who",
}
_WORD_RE = re.compile(r"[^\W\d_]{3,}", re.UNICODE)
_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F0FF\U0001F1E6-\U0001F1FF]"
)
_URL_RE = re.compile(r"https?://\S+")
_MENTION_RE = re.compile(r"@\w+")


def word_cloud(rows: list[dict], top_n: int = 80) -> list[dict]:
    counts: Counter = Counter()
    sent_sum: dict[str, float] = defaultdict(float)
    sent_cnt: dict[str, int] = defaultdict(int)
    for r in rows:
        text = r.get("text")
        if not text:
            continue
        cleaned = _MENTION_RE.sub(" ", _URL_RE.sub(" ", text)).replace("#", " ")
        words = [w for w in _WORD_RE.findall(cleaned.lower()) if w not in STOPWORDS]
        emojis = _EMOJI_RE.findall(text)
        tokens = words + emojis
        if not tokens:
            continue
        for t in tokens:
            counts[t] += 1
        sentiment = r.get("sentiment")
        if sentiment is not None:
            for t in set(tokens):
                sent_sum[t] += float(sentiment)
                sent_cnt[t] += 1
    out = []
    for term, count in counts.most_common(top_n):
        if sent_cnt[term]:
            sentiment = _bucket_sentiment(sent_sum[term] / sent_cnt[term])
        else:
            sentiment = "unknown"
        out.append({"term": term, "count": count, "sentiment": sentiment})
    return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_insights.py -v`
Expected: PASS (8 test).

- [ ] **Step 5: Commit**
```bash
git add backend/app/metrics/insights.py backend/tests/test_insights.py
git commit -m "feat(analytics): word_cloud (frequenza termini, stopword IT/EN, emoji, colore per sentiment)"
```

---

## Task 6: API — `summary` esteso + nuovo `wordcloud`

**Files:**
- Modify: `backend/app/api/analytics.py` (funzione `analytics_summary`; nuovo endpoint)
- Test: `backend/tests/test_analytics_summary_api.py` (append), `backend/tests/test_analytics_wordcloud_api.py` (create)

**Interfaces:**
- Consumes: `weekly_volume`, `detect_peaks`, `sentiment_over_time`, `enriched_top_authors`, `word_cloud` (Task 2-5).
- Produces:
  - `GET /projects/{id}/analytics/summary` ora include anche `weekly_trend`, `peaks`, `sentiment_over_time`, `top_authors_enriched` (i campi esistenti restano invariati).
  - `GET /projects/{id}/analytics/wordcloud?from&to&channel` → `{"terms": [...]}`.

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_analytics_summary_api.py`:
```python
def test_summary_includes_new_panels(client, db_engine):
    pid = _seed(db_engine)
    body = client.get(f"/projects/{pid}/analytics/summary").json()
    assert "weekly_trend" in body
    assert "peaks" in body and isinstance(body["peaks"], list)
    assert "sentiment_over_time" in body
    assert "top_authors_enriched" in body
    assert body["top_authors_enriched"][0]["author_handle"] == "@joe"
    assert "mentions" in body["top_authors_enriched"][0]
```

Create `backend/tests/test_analytics_wordcloud_api.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p)
        s.flush()
        s.add_all([
            Mention(project_id=p.id, text="prodotto bellissimo prodotto", sentiment=1.0,
                    channel="instagram", published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="prodotto pessimo", sentiment=-1.0,
                    channel="x", published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_wordcloud_endpoint(client, db_engine):
    pid = _seed(db_engine)
    body = client.get(f"/projects/{pid}/analytics/wordcloud").json()
    terms = {t["term"]: t for t in body["terms"]}
    assert terms["prodotto"]["count"] == 3


def test_wordcloud_respects_channel_filter(client, db_engine):
    pid = _seed(db_engine)
    body = client.get(f"/projects/{pid}/analytics/wordcloud?channel=x").json()
    terms = {t["term"]: t for t in body["terms"]}
    assert terms["prodotto"]["count"] == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_analytics_summary_api.py::test_summary_includes_new_panels tests/test_analytics_wordcloud_api.py -v`
Expected: FAIL (`weekly_trend` assente; endpoint `wordcloud` 404).

- [ ] **Step 3: Implement**

In `backend/app/api/analytics.py`, update imports near line 9:
```python
from app.metrics.aggregate import daily_visibility_components, summarize
from app.metrics.insights import (
    detect_peaks, enriched_top_authors, sentiment_over_time, weekly_volume, word_cloud,
)
```
Replace `analytics_summary` body so it returns the extended dict:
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
    rows = _fetch_rows(db, project_id, frm, to, channel)
    summary = summarize(rows)
    summary["weekly_trend"] = weekly_volume(rows)
    summary["peaks"] = detect_peaks(rows)
    summary["sentiment_over_time"] = sentiment_over_time(rows)
    summary["top_authors_enriched"] = enriched_top_authors(rows)
    return summary
```
Add a new endpoint after `analytics_summary`:
```python
@router.get("/projects/{project_id}/analytics/wordcloud")
def analytics_wordcloud(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    rows = _fetch_rows(db, project_id, frm, to, channel)
    return {"terms": word_cloud(rows)}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_analytics_summary_api.py tests/test_analytics_wordcloud_api.py -v`
Expected: PASS.

- [ ] **Step 5: Run the full backend suite (no regressions)**

Run: `cd backend && python -m pytest -q`
Expected: tutti verdi (77 precedenti + i nuovi).

- [ ] **Step 6: Commit**
```bash
git add backend/app/api/analytics.py backend/tests/test_analytics_summary_api.py backend/tests/test_analytics_wordcloud_api.py
git commit -m "feat(api): summary esteso (weekly_trend/peaks/sentiment_over_time/top_authors_enriched) + endpoint wordcloud"
```

---

## Task 7: Frontend `api.ts` — tipi + `getWordCloud`

**Files:**
- Modify: `frontend/src/api.ts:126-171`
- Test: `frontend/src/api.test.ts` (append)

**Interfaces:**
- Produces: tipi `WeeklyPoint`, `Peak`, `SentimentWeekPoint`, `EnrichedAuthorRow`, `WordCloudTerm`; `AnalyticsSummary` esteso; `getWordCloud(projectId, filters)`.

- [ ] **Step 1: Write the failing test**

In `frontend/src/api.test.ts`, aggiungi `getWordCloud` all'import esistente da `./api` (riga 2 diventa `import { createProject, previewIngest, getIndices, generateInsight, exportUrl, getWordCloud } from "./api";`) e appendi questo test (stesso stile dei test esistenti: `test`, `Response` reale, `afterEach(vi.restoreAllMocks)` già presente — niente `mockRestore` manuale):
```typescript
test("getWordCloud fetches the wordcloud endpoint and returns terms", async () => {
  const terms = [{ term: "prodotto", count: 3, sentiment: "neutral" }];
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ terms }), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getWordCloud(1, { channel: "x" });
  expect(out).toEqual(terms);
  expect(spy).toHaveBeenCalledWith("/api/projects/1/analytics/wordcloud?channel=x");
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npm run test -- --run`
Expected: FAIL (`getWordCloud` non esiste).

- [ ] **Step 3: Implement**

In `frontend/src/api.ts`, after the `AnalyticsSummary` interface (line ~143) add:
```typescript
export interface WeeklyPoint { week_start: string; volume: number }
export interface Peak {
  label: string; week_start: string; week_end: string;
  volume: number; pct_vs_baseline: number; top_channel: string | null;
}
export interface SentimentWeekPoint { week_start: string; positive: number; negative: number; neutral: number }
export interface EnrichedAuthorRow {
  author_handle: string | null; channel: string | null; mentions: number;
  pos: number; neg: number; neu: number; reach_avg: number; engagement_avg: number;
}
export interface WordCloudTerm { term: string; count: number; sentiment: "positive" | "neutral" | "negative" | "unknown" }
```
Extend `AnalyticsSummary` (add these fields inside the interface):
```typescript
  weekly_trend: WeeklyPoint[];
  peaks: Peak[];
  sentiment_over_time: SentimentWeekPoint[];
  top_authors_enriched: EnrichedAuthorRow[];
```
Add the fetch function after `getAnalyticsSummary`:
```typescript
export async function getWordCloud(projectId: number, filters: AnalyticsFilters = {}): Promise<WordCloudTerm[]> {
  const r = await fetch(`${BASE}/projects/${projectId}/analytics/wordcloud${qs(filters)}`);
  if (!r.ok) throw new Error(`getWordCloud failed: ${r.status}`);
  return (await r.json()).terms;
}
```

- [ ] **Step 4: Run test + build**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde (7 test), build pulita.

- [ ] **Step 5: Commit**
```bash
git add frontend/src/api.ts frontend/src/api.test.ts
git commit -m "feat(ui): tipi analytics D2 + getWordCloud in api.ts"
```

---

## Task 8: Frontend — componenti dei nuovi pannelli + helper

**Files:**
- Create: `frontend/src/lib/peakFormat.ts`, `frontend/src/lib/peakFormat.test.ts`
- Create: `frontend/src/components/dashboard/{VolumePeaks,SentimentOverTime,TopAuthorsTable,ChannelList,WordCloud}.tsx`

**Interfaces:**
- Consumes: `@/api` (`WeeklyPoint`, `Peak`, `SentimentWeekPoint`, `EnrichedAuthorRow`, `WordCloudTerm`, `ChannelPoint`), `@/components/ui/{card,badge}`, Recharts.
- Produces: i 5 componenti + `pctLabel(pct: number) -> string`.

- [ ] **Step 1: Write the failing test (helper puro)**

Create `frontend/src/lib/peakFormat.ts`:
```typescript
export function pctLabel(pct: number): string {
  return `${pct >= 0 ? "↑" : "↓"}${Math.abs(pct)}%`;
}
```
Create `frontend/src/lib/peakFormat.test.ts`:
```typescript
import { describe, it, expect } from "vitest";
import { pctLabel } from "./peakFormat";

describe("pctLabel", () => {
  it("formats positive and negative pct", () => {
    expect(pctLabel(979)).toBe("↑979%");
    expect(pctLabel(-12)).toBe("↓12%");
  });
});
```

- [ ] **Step 2: Run test to verify it fails, then passes**

Run: `cd frontend && npm run test -- --run`
Expected: PASS (il file ts esiste già con l'implementazione; 8 test totali).

- [ ] **Step 3: Create `VolumePeaks.tsx`**

`frontend/src/components/dashboard/VolumePeaks.tsx`:
```typescript
import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Peak, WeeklyPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { pctLabel } from "@/lib/peakFormat";

export function VolumePeaks({ data, peaks }: { data: WeeklyPoint[]; peaks: Peak[] }) {
  const peakByWeek = new Map(peaks.map((p) => [p.week_start, p]));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Volume nel tempo · picchi rilevati</CardTitle></CardHeader>
      <CardContent>
        <div className="grid gap-4 md:grid-cols-[1.6fr_1fr]">
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={data} margin={{ left: -20, right: 8, top: 12 }}>
              <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
              <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
              <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
              <Area type="monotone" dataKey="volume" stroke="hsl(var(--chart))" strokeWidth={2.5} fill="hsl(var(--chart) / 0.12)" />
              {data.map((d) => {
                const p = peakByWeek.get(d.week_start);
                return p ? (
                  <ReferenceDot key={d.week_start} x={d.week_start} y={d.volume} r={11}
                    fill="hsl(var(--chart))" stroke="white" strokeWidth={2}
                    label={{ value: p.label, fill: "white", fontSize: 11, fontWeight: 700 }} />
                ) : null;
              })}
            </AreaChart>
          </ResponsiveContainer>
          <div className="space-y-2">
            {peaks.length === 0 && <p className="text-sm text-muted-foreground">Nessun picco rilevato nel periodo.</p>}
            {peaks.map((p) => (
              <div key={p.label} className="rounded-lg border border-border p-3">
                <div className="flex items-center gap-2">
                  <span className="grid h-5 w-5 place-items-center rounded-full bg-primary text-[11px] font-bold text-primary-foreground">{p.label}</span>
                  <span className="text-xs text-muted-foreground">{p.week_start} → {p.week_end}</span>
                  <span className="ml-auto text-sm font-semibold text-primary">{pctLabel(p.pct_vs_baseline)}</span>
                </div>
                <div className="mt-1 text-xs text-muted-foreground">Canale trainante: <span className="font-medium text-foreground">{p.top_channel ?? "(n/d)"}</span></div>
              </div>
            ))}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 4: Create `SentimentOverTime.tsx`**

`frontend/src/components/dashboard/SentimentOverTime.tsx`:
```typescript
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SentimentWeekPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function SentimentOverTime({ data }: { data: SentimentWeekPoint[] }) {
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Sentiment nel tempo</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <LineChart data={data} margin={{ left: -20, right: 8, top: 4 }}>
            <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
            <Line type="monotone" dataKey="positive" stroke="hsl(var(--pos))" strokeWidth={2} dot={false} name="Positivi" />
            <Line type="monotone" dataKey="neutral" stroke="hsl(var(--neu))" strokeWidth={2} dot={false} name="Neutri" />
            <Line type="monotone" dataKey="negative" stroke="hsl(var(--neg))" strokeWidth={2} dot={false} name="Negativi" />
          </LineChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 5: Create `TopAuthorsTable.tsx`**

`frontend/src/components/dashboard/TopAuthorsTable.tsx`:
```typescript
import { EnrichedAuthorRow } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function TopAuthorsTable({ rows }: { rows: EnrichedAuthorRow[] }) {
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Top autori</CardTitle></CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted-foreground">
                <th className="py-1.5 pr-2 font-medium">Autore</th>
                <th className="py-1.5 pr-2 font-medium">Canale</th>
                <th className="py-1.5 pr-2 text-right font-medium">Mentions</th>
                <th className="py-1.5 pr-2 text-right font-medium">P/N/Neu</th>
                <th className="py-1.5 pr-2 text-right font-medium">Reach medio</th>
                <th className="py-1.5 text-right font-medium">Eng. medio</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 && <tr><td colSpan={6} className="py-3 text-muted-foreground">nessun dato</td></tr>}
              {rows.map((a, i) => (
                <tr key={i} className="border-b border-border/60">
                  <td className="py-1.5 pr-2 truncate max-w-[160px]">{a.author_handle ?? "(n/d)"}</td>
                  <td className="py-1.5 pr-2 text-muted-foreground">{a.channel ?? "(n/d)"}</td>
                  <td className="py-1.5 pr-2 text-right">{a.mentions}</td>
                  <td className="py-1.5 pr-2 text-right">
                    <span className="text-pos">{a.pos}</span> / <span className="text-neg">{a.neg}</span> / <span className="text-muted-foreground">{a.neu}</span>
                  </td>
                  <td className="py-1.5 pr-2 text-right">{a.reach_avg.toLocaleString("it-IT")}</td>
                  <td className="py-1.5 text-right">{a.engagement_avg}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}
```
> `text-pos`/`text-neg` esistono nel mapping Tailwind del redesign D1 (`pos`/`neg` colors). Se mancano come utility `text-*`, usa `style={{ color: "hsl(var(--pos))" }}`.

- [ ] **Step 6: Create `ChannelList.tsx`**

`frontend/src/components/dashboard/ChannelList.tsx`:
```typescript
import { ChannelPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function ChannelList({ data }: { data: ChannelPoint[] }) {
  const max = Math.max(1, ...data.map((d) => d.volume));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Mention per canale</CardTitle></CardHeader>
      <CardContent>
        <ul className="space-y-1.5 text-sm">
          {data.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
          {data.map((d, i) => (
            <li key={i} className="flex items-center gap-2">
              <span className="w-28 shrink-0 truncate">{d.channel ?? "(n/d)"}</span>
              <span className="h-2 rounded-full bg-chart" style={{ width: `${(d.volume / max) * 100}%`, minWidth: 4 }} />
              <span className="ml-auto shrink-0 text-xs text-muted-foreground">{d.volume.toLocaleString("it-IT")}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
```
> `bg-chart` usa il token `--chart`. Se non disponibile come utility, usa `style={{ background: "hsl(var(--chart))", width: ... }}`.

- [ ] **Step 7: Create `WordCloud.tsx`**

`frontend/src/components/dashboard/WordCloud.tsx`:
```typescript
import { WordCloudTerm } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const COLOR: Record<string, string> = {
  positive: "hsl(var(--pos))", negative: "hsl(var(--neg))",
  neutral: "hsl(var(--muted-foreground))", unknown: "hsl(var(--muted-foreground))",
};

export function WordCloud({ terms, loading }: { terms: WordCloudTerm[]; loading: boolean }) {
  const max = Math.max(1, ...terms.map((t) => t.count));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Word cloud</CardTitle></CardHeader>
      <CardContent>
        {loading ? (
          <p className="text-sm text-muted-foreground">Caricamento termini…</p>
        ) : terms.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun termine nel periodo.</p>
        ) : (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {terms.map((t) => (
              <span key={t.term} title={`${t.count}`} style={{ color: COLOR[t.sentiment], fontSize: `${0.8 + (t.count / max) * 1.8}rem`, lineHeight: 1.1 }} className="font-medium">
                {t.term}
              </span>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 8: Verify build + tests**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde, build pulita (i componenti compilano anche se non ancora montati).

- [ ] **Step 9: Commit**
```bash
git add frontend/src/lib/peakFormat.ts frontend/src/lib/peakFormat.test.ts frontend/src/components/dashboard/VolumePeaks.tsx frontend/src/components/dashboard/SentimentOverTime.tsx frontend/src/components/dashboard/TopAuthorsTable.tsx frontend/src/components/dashboard/ChannelList.tsx frontend/src/components/dashboard/WordCloud.tsx
git commit -m "feat(ui): componenti VolumePeaks, SentimentOverTime, TopAuthorsTable, ChannelList, WordCloud"
```

---

## Task 9: Dashboard — riorganizza layout + monta i pannelli + word cloud lazy

**Files:**
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: i 5 nuovi componenti (Task 8), `getWordCloud` (Task 7), `AnalyticsSummary` esteso.

- [ ] **Step 1: Riscrivi `Dashboard.tsx`**

Sostituisci `frontend/src/components/dashboard/Dashboard.tsx` con (mantiene KPI+indici in cima, poi i pannelli ricchi; carica la word cloud in lazy):
```typescript
import { useEffect, useMemo, useState } from "react";
import {
  AnalyticsFilters, AnalyticsSummary, IndicesResult, WordCloudTerm,
  getAnalyticsSummary, getIndices, getWordCloud,
} from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Filters } from "./Filters";
import { IndexCard } from "./IndexCard";
import { SentimentChart } from "./SentimentChart";
import { SentimentOverTime } from "./SentimentOverTime";
import { VolumePeaks } from "./VolumePeaks";
import { ChannelList } from "./ChannelList";
import { TopAuthorsTable } from "./TopAuthorsTable";
import { WordCloud } from "./WordCloud";
import { IndexSettings } from "./IndexSettings";

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <Card><CardContent className="p-4">
      <div className="text-xs uppercase tracking-wide text-muted-foreground">{label}</div>
      <div className="mt-1 text-2xl font-bold tracking-tight">{value}</div>
    </CardContent></Card>
  );
}

export function Dashboard({
  projectId, filters, onFilters,
}: { projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void }) {
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [indices, setIndices] = useState<IndicesResult | null>(null);
  const [cloud, setCloud] = useState<WordCloudTerm[] | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    getAnalyticsSummary(projectId, filters).then(setSummary).catch(() => setSummary(null));
    getIndices(projectId, filters).then(setIndices).catch(() => setIndices(null));
    setCloud(null);
    getWordCloud(projectId, filters).then(setCloud).catch(() => setCloud([]));
  }, [projectId, filters, reloadKey]);

  const channels = useMemo(
    () => (summary?.channel_breakdown ?? []).map((c) => c.channel).filter((c): c is string => !!c),
    [summary],
  );

  if (!summary) return <div className="grid grid-cols-2 gap-4 md:grid-cols-4">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24 rounded-xl" />)}</div>;
  if (summary.total_mentions === 0) {
    return (
      <div className="space-y-4">
        <Filters value={filters} channels={channels} onChange={onFilters} />
        <Card><CardContent className="grid place-items-center p-12 text-center text-sm text-muted-foreground">Nessun dato per i filtri selezionati.</CardContent></Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Filters value={filters} channels={channels} onChange={onFilters} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Kpi label="Mentions" value={String(summary.total_mentions)} />
        <Kpi label="Reach totale" value={summary.total_reach.toLocaleString("it-IT")} />
        <Kpi label="Engagement" value={summary.total_engagement.toLocaleString("it-IT")} />
        <Kpi label="Positivi" value={String(summary.sentiment_breakdown.positive)} />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {indices && !indices.insufficient_data ? (
          <>
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo" />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks} />
          </>
        ) : (
          <Card className="md:col-span-2"><CardContent className="p-8 text-center text-sm text-muted-foreground">Indici: dati insufficienti (serve più di un giorno di dati).</CardContent></Card>
        )}
      </div>
      <VolumePeaks data={summary.weekly_trend} peaks={summary.peaks} />
      <div className="grid gap-4 md:grid-cols-2">
        <SentimentChart summary={summary} />
        <SentimentOverTime data={summary.sentiment_over_time} />
        <ChannelList data={summary.channel_breakdown} />
        <TopAuthorsTable rows={summary.top_authors_enriched} />
      </div>
      <WordCloud terms={cloud ?? []} loading={cloud === null} />
      <IndexSettings projectId={projectId} onSaved={() => setReloadKey((k) => k + 1)} />
    </div>
  );
}
```
> Rimosse dalla griglia: `TrendChart`, `ChannelChart`, `TopList` autori/post (sostituite da VolumePeaks/ChannelList/TopAuthorsTable). I file restano nel repo (potranno servire altrove); non importarli qui. Se `tsc` segnala import inutilizzati, assicurati che `Dashboard.tsx` non importi più i componenti rimossi.

- [ ] **Step 2: Verify build + tests**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde, build pulita.

- [ ] **Step 3: Commit**
```bash
git add frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(ui): Dashboard riorganizzata con Volume+Picchi, Sentiment nel tempo, Top autori, Word cloud (lazy)"
```

---

## Task 10: Verifica e2e + docs (controller-run)

**Files:**
- Modify: `CLAUDE.md`, `README.md`

- [ ] **Step 1: Build runtime + avvio stack** (porte ≠ 5173)
```bash
cd frontend && npm run build
# backend su 8001 (docker-compose.verify.yml); frontend dev su 5199 (vite.config.dev8001.mjs)
```

- [ ] **Step 2: Verifica e2e browser (Playwright, ≠ 5173)** — su un **progetto con molti dati** (es. il dataset ~57k): la Dashboard carica **senza timeout** (fix Task 1); compaiono Volume+Picchi (badge A/B/C + card laterali con % e canale), Sentiment + Sentiment nel tempo, Mention per canale (lista), Top autori (tabella con P/N/Neu + reach/eng medio), Word cloud (lazy). Screenshot di evidenza. Verifica che `GET /analytics/summary` sul progetto grande risponda 200 in tempi ragionevoli.

- [ ] **Step 3: Aggiorna `CLAUDE.md`** — nota la milestone:
```markdown
- **Dashboard Analytics (D2):** nuovi pannelli on-the-fly in `backend/app/metrics/insights.py` (`weekly_volume`, `detect_peaks`, `sentiment_over_time`, `enriched_top_authors`, `word_cloud`, funzioni pure, nessun LLM). `GET /analytics/summary` esteso (`weekly_trend`/`peaks`/`sentiment_over_time`/`top_authors_enriched`) + nuovo `GET /analytics/wordcloud` (lazy). `_fetch_rows` ottimizzato (solo colonne servite, no `raw`) → scala ai dataset grandi. Frontend: componenti `dashboard/{VolumePeaks,SentimentOverTime,TopAuthorsTable,ChannelList,WordCloud}`. Rimandati (2ª ondata): ruota dei topic, engagement-earned (post vs reply).
```

- [ ] **Step 4: Aggiorna `README.md`** — breve nota sui nuovi pannelli analitici della Dashboard.

- [ ] **Step 5: Commit**
```bash
git add CLAUDE.md README.md
git commit -m "chore: docs Dashboard Analytics D2 e verifica e2e"
```

---

## Self-Review (completata in planning)

- **Copertura spec:** fix perf `_fetch_rows` ✅ (Task 1); picchi ✅ (Task 2); sentiment nel tempo ✅ (Task 3); top autori arricchita ✅ (Task 4); word cloud ✅ (Task 5); API summary esteso + wordcloud ✅ (Task 6); tipi/fetch frontend ✅ (Task 7); componenti ✅ (Task 8); layout Dashboard ✅ (Task 9); e2e+docs ✅ (Task 10). Ruota topic / engagement-earned esplicitamente fuori scope. Lista canali coperta in Task 8/9. ✅
- **Placeholder scan:** nessun TBD; codice completo per ogni funzione/endpoint/componente; stopword IT/EN elencate; nessun "simile a…". ✅
- **Coerenza tipi/firme:** `weekly_trend: WeeklyPoint[]`, `peaks: Peak[]`, `sentiment_over_time: SentimentWeekPoint[]`, `top_authors_enriched: EnrichedAuthorRow[]` coerenti tra Task 6 (API), Task 7 (api.ts) e Task 8/9 (componenti). `detect_peaks(rows,...)` prende `rows` (non il solo weekly) perché serve il canale per settimana (raffinamento rispetto alla firma indicativa della spec §2). `_bucket_sentiment`/`_num` importati da `aggregate`. `getWordCloud` → `{terms}` → `WordCloudTerm[]`. ✅
- **Note:** `text-pos`/`text-neg`/`bg-chart` hanno fallback `style={{...}}` se le utility non esistono nel mapping Tailwind D1.
