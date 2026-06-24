# Onda 3 — Tipo di conversazione · Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Classificare ogni mention per tipo (post / reply / repost / news / unknown) con un classificatore universale tool-agnostic, e mostrare la struttura della conversazione (volume + sentiment per tipo) in un pannello Dashboard.

**Architecture:** Colonna canonica `Mention.post_type` **derivata all'ingest** da `classify_post_type` (funzione pura, alias nomi-colonna + vocabolario valori + fuzzy, stile motore di mapping M2). Backfill dei dati esistenti nella migrazione Alembic. Analytics on-the-fly su `post_type` (cheap, no `raw` a query-time). Pannello Dashboard nuovo.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + rapidfuzz (backend); React + TS + Vite + vitest (frontend). Test backend `pytest` (SQLite in-memory; le migrazioni NON girano nei test — `create_all` crea la colonna dal modello).

## Global Constraints

- `post_type` è un campo **DERIVATO, non mappabile**: NON va in `FIELD_TYPES` (quel registro alimenta il wizard di mapping via `GET /schema/fields` e la validità delle righe in `ingest.py` — `canonical_keys = set(FIELD_TYPES)`). Va gestito esplicitamente.
- Valori `post_type`: esattamente uno di `"post"`, `"reply"`, `"repost"`, `"news"`, `"unknown"`. Mai None dopo la derivazione (i dati pre-feature sono nullable finché non backfillati).
- `classify_post_type` è **deterministica e pura** (no I/O, no LLM). Precedenza valori: **repost → reply → news → post**. Tool-agnostic: nomi-colonna via alias + fuzzy (soglia 88, come `mapping.py`); valori via vocabolario di token. Ignoti → `unknown`.
- Analytics resta on-the-fly e **non legge `raw`** (principio perf D2): `post_type` aggiunto a `_MENTION_COLUMNS`.
- Backend language-agnostic: ritorna `post_type` + numeri; le etichette IT vivono nel frontend.
- Nessuna nuova dipendenza (rapidfuzz già presente). Funzioni metrica pure stile `insights.py`. Riuso `_bucket_sentiment` (`aggregate.py`).
- Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`. Spec: `docs/superpowers/specs/2026-06-24-onda3-tipo-conversazione-design.md`.

---

## File Structure

**Backend (create):**
- `backend/app/ingest/classify_post_type.py` — `classify_post_type(row, channel=None)` + costanti alias/token.
- `backend/alembic/versions/f6a7b8c9d0e1_onda3_post_type.py` — colonna + backfill.
- Test: `backend/tests/test_classify_post_type.py`, `backend/tests/test_post_type_breakdown.py`.

**Backend (modify):**
- `backend/app/models/mention.py` — colonna `post_type`.
- `backend/app/ingest/normalize.py` — `normalize_dataframe` setta `record["post_type"]`.
- `backend/app/api/ingest.py` — passa `post_type` a `Mention(...)`.
- `backend/app/api/analytics.py` — `post_type` in `_MENTION_COLUMNS`; `conversation_types` in `analytics_summary`.
- `backend/app/metrics/insights.py` — `post_type_breakdown`.

**Frontend (create):**
- `frontend/src/lib/postTypeLabel.ts` (+ `.test.ts`) — etichette IT + ordine.
- `frontend/src/components/dashboard/ConversationTypes.tsx`.

**Frontend (modify):**
- `frontend/src/api.ts` (+ `api.test.ts` non necessario qui) — `ConversationType` + `conversation_types` in `AnalyticsSummary`.
- `frontend/src/components/dashboard/Dashboard.tsx` — render del pannello.

---

## Task 1: Classificatore universale `classify_post_type`

**Files:**
- Create: `backend/app/ingest/classify_post_type.py`
- Test: `backend/tests/test_classify_post_type.py`

**Interfaces:**
- Consumes: `rapidfuzz.fuzz` (già dipendenza).
- Produces: `classify_post_type(row: dict, channel: str | None = None) -> str` → uno di `post|reply|repost|news|unknown`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/test_classify_post_type.py`:
```python
import pytest

from app.ingest.classify_post_type import classify_post_type


@pytest.mark.parametrize("mt,expected", [
    ("X Reply", "reply"),
    ("X Repost", "repost"),
    ("X Update", "post"),
    ("News", "news"),
    ("Facebook Comment", "reply"),
    ("YouTube Video Comment", "reply"),
    ("Instagram Post", "post"),
    ("Reviews Type", "news"),
])
def test_brandwatch_messagetype(mt, expected):
    # "MessageType" (camelCase, no space) deve matchare via fuzzy l'alias "message type"
    assert classify_post_type({"MessageType": mt}) == expected


@pytest.mark.parametrize("mt,expected", [
    ("RETWEET", "repost"),
    ("REPLY", "reply"),
    ("COMMENT", "reply"),
    ("TWEET", "post"),
    ("POST", "post"),
    ("REVIEW", "news"),
])
def test_sprinklr_message_type(mt, expected):
    assert classify_post_type({"Message Type": mt}) == expected


def test_rt_prefix_is_repost():
    assert classify_post_type({"Type": "RT @foo bar"}) == "repost"


def test_parent_id_fallback_is_reply():
    # nessuna colonna-tipo, ma presenza di un parent id non vuoto
    assert classify_post_type({"ParentUniversalMessageId": "abc123", "Foo": "bar"}) == "reply"


def test_channel_fallback_is_news():
    assert classify_post_type({"Foo": "bar"}, channel="WEB") == "news"


def test_unknown_when_no_signal():
    assert classify_post_type({"Foo": "bar"}, channel="TWITTER") == "unknown"


def test_empty_type_value_ignored_then_fallback():
    # colonna-tipo presente ma vuota → non conta; cade nel fallback
    assert classify_post_type({"Message Type": "", "ParentPostId": "x"}) == "reply"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_classify_post_type.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.ingest.classify_post_type'`.

- [ ] **Step 3: Implement the classifier**

`backend/app/ingest/classify_post_type.py`:
```python
from __future__ import annotations

import re

from rapidfuzz import fuzz

# Nomi-colonna che indicano il "tipo" del contenuto, in ordine di priorità (più
# specifici prima). Tool-agnostic: i nomi variano tra tool ma cadono qui via alias/fuzzy.
_TYPE_COLUMN_ALIASES = [
    "message type", "post type", "content type", "page type",
    "entry type", "status type", "media type", "type",
]
# Nomi-colonna che indicano strutturalmente una reply (presenza di un parent).
_PARENT_COLUMN_ALIASES = [
    "parent universal message id", "parent post id", "parent id",
    "in reply to status id", "in reply to", "reply to id", "thread parent",
]
# Vocabolario di valori (substring, lowercase). Precedenza: repost > reply > news > post.
_VALUE_TOKENS: list[tuple[str, tuple[str, ...]]] = [
    ("repost", ("repost", "retweet", "share", "condivisione")),
    ("reply", ("reply", "comment", "commento", "risposta", "response")),
    ("news", ("news", "article", "articolo", "blog", "forum", "review", "press")),
    ("post", ("post", "update", "tweet", "status", "video", "photo", "story", "original")),
]
_NEWS_CHANNELS = {"web", "print", "wordpress"}
_FUZZY_THRESHOLD = 88  # come mapping.py


def _norm(text: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def _find_value(row: dict, aliases: list[str]) -> str | None:
    """Valore della prima colonna (in ordine di priorità degli alias) il cui nome
    normalizzato matcha un alias, esatto prima poi fuzzy. Salta valori vuoti."""
    norm_row = {_norm(k): v for k, v in row.items()}
    for a in aliases:  # exact pass, priorità alias
        v = norm_row.get(_norm(a))
        if v is not None and str(v).strip() != "":
            return str(v)
    for a in aliases:  # fuzzy pass, priorità alias
        na = _norm(a)
        for nk, v in norm_row.items():
            if v is None or str(v).strip() == "":
                continue
            if fuzz.ratio(nk, na) >= _FUZZY_THRESHOLD:
                return str(v)
    return None


def classify_post_type(row: dict, channel: str | None = None) -> str:
    type_value = _find_value(row, _TYPE_COLUMN_ALIASES)
    if type_value is not None:
        v = type_value.lower()
        if re.search(r"\brt\b", v):  # "RT @..." → repost (token corto, con confine)
            return "repost"
        for bucket, tokens in _VALUE_TOKENS:
            if any(tok in v for tok in tokens):
                return bucket
    if _find_value(row, _PARENT_COLUMN_ALIASES) is not None:
        return "reply"
    if channel and channel.strip().lower() in _NEWS_CHANNELS:
        return "news"
    return "unknown"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_classify_post_type.py -v`
Expected: PASS (all parametrized cases).

- [ ] **Step 5: Commit**

```bash
git add backend/app/ingest/classify_post_type.py backend/tests/test_classify_post_type.py
git commit -m "feat(post_type): classificatore universale classify_post_type (alias+token+fuzzy)"
```

---

## Task 2: Colonna `post_type` (modello + migrazione + backfill)

**Files:**
- Modify: `backend/app/models/mention.py`
- Create: `backend/alembic/versions/f6a7b8c9d0e1_onda3_post_type.py`
- Test: `backend/tests/test_post_type_breakdown.py` (un test di round-trip qui; il resto arriva in Task 4)

**Interfaces:**
- Consumes: `classify_post_type` (Task 1).
- Produces: `Mention.post_type: Mapped[str | None]` (Text, nullable, default None).

- [ ] **Step 1: Write the failing test**

`backend/tests/test_post_type_breakdown.py`:
```python
from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def test_post_type_column_roundtrip(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="ciao", post_type="reply"))
        s.commit()
        row = s.query(Mention).filter_by(project_id=p.id).one()
        assert row.post_type == "reply"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_post_type_breakdown.py::test_post_type_column_roundtrip -v`
Expected: FAIL — `TypeError: 'post_type' is an invalid keyword argument for Mention`.

- [ ] **Step 3: Add the column to the model**

In `backend/app/models/mention.py`, add after the `country` column (near line 44):
```python
    country: Mapped[str | None] = mapped_column(Text, default=None)
    # Derivato all'ingest da classify_post_type (post/reply/repost/news/unknown). NON mappabile.
    post_type: Mapped[str | None] = mapped_column(Text, default=None)
    raw: Mapped[dict | None] = mapped_column(JSON, default=None)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_post_type_breakdown.py::test_post_type_column_roundtrip -v`
Expected: PASS (conftest `create_all` crea la colonna dal modello).

- [ ] **Step 5: Write the Alembic migration with backfill**

`backend/alembic/versions/f6a7b8c9d0e1_onda3_post_type.py`:
```python
"""onda3: mentions.post_type + backfill

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
"""
import json

from alembic import op
import sqlalchemy as sa

revision = "f6a7b8c9d0e1"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mentions", sa.Column("post_type", sa.Text(), nullable=True))
    # Backfill dei dati esistenti: riusa la funzione pura (niente logica duplicata in SQL).
    from app.ingest.classify_post_type import classify_post_type

    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, raw, channel FROM mentions WHERE post_type IS NULL")
    ).fetchall()
    updates = []
    for r in rows:
        raw = r.raw if isinstance(r.raw, dict) else (json.loads(r.raw) if r.raw else {})
        updates.append({"pt": classify_post_type(raw or {}, channel=r.channel), "id": r.id})
    if updates:
        conn.execute(sa.text("UPDATE mentions SET post_type = :pt WHERE id = :id"), updates)


def downgrade() -> None:
    op.drop_column("mentions", "post_type")
```

> Nota: le migrazioni NON girano nei test SQLite (conftest usa `create_all`), quindi il backfill è verificato in e2e (Task 8), non da pytest. La funzione `classify_post_type` che il backfill riusa è già coperta dai test di Task 1.

- [ ] **Step 6: Commit**

```bash
git add backend/app/models/mention.py backend/alembic/versions/f6a7b8c9d0e1_onda3_post_type.py backend/tests/test_post_type_breakdown.py
git commit -m "feat(post_type): colonna Mention.post_type + migrazione con backfill"
```

---

## Task 3: Derivazione all'ingest (normalize + costruzione Mention)

**Files:**
- Modify: `backend/app/ingest/normalize.py`
- Modify: `backend/app/api/ingest.py`
- Test: `backend/tests/test_normalize_post_type.py`

**Interfaces:**
- Consumes: `classify_post_type` (Task 1); `Mention.post_type` (Task 2).
- Produces: ogni record di `normalize_dataframe` ha la chiave `post_type`; ogni `Mention` creata in `confirm` ha `post_type` valorizzato. **`post_type` NON è in `FIELD_TYPES`/`canonical_keys`** (la validità delle righe vuote resta invariata).

- [ ] **Step 1: Write the failing test**

`backend/tests/test_normalize_post_type.py`:
```python
import polars as pl

from app.ingest.normalize import normalize_dataframe


def test_normalize_sets_post_type_from_source_row():
    df = pl.DataFrame({"Message": ["ciao"], "MessageType": ["X Reply"], "Canale": ["TWITTER"]})
    mapping = {"Message": "text", "Canale": "channel"}
    records = normalize_dataframe(df, mapping)
    assert records[0]["post_type"] == "reply"
    assert records[0]["text"] == "ciao"


def test_normalize_post_type_unknown_without_signal():
    df = pl.DataFrame({"Message": ["ciao"], "Canale": ["TWITTER"]})
    records = normalize_dataframe(df, {"Message": "text", "Canale": "channel"})
    assert records[0]["post_type"] == "unknown"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_normalize_post_type.py -v`
Expected: FAIL — `KeyError: 'post_type'` (la chiave non è nel record).

- [ ] **Step 3: Wire derivation into `normalize_dataframe`**

In `backend/app/ingest/normalize.py`, add the import at the top (after the existing imports):
```python
from app.ingest.classify_post_type import classify_post_type
```
and in `normalize_dataframe`, after the mapping loop, before `result.append(record)`:
```python
        for source_col, canonical_field in mapping.items():
            if canonical_field not in FIELD_TYPES:
                continue
            record[canonical_field] = coerce_value(canonical_field, row.get(source_col))
        record["post_type"] = classify_post_type(row, channel=record.get("channel"))
        result.append(record)
```

- [ ] **Step 4: Pass `post_type` to the Mention constructor**

In `backend/app/api/ingest.py`, change the `Mention(...)` construction (line ~172) to pass `post_type` explicitly (it is NOT in `canonical_keys`, so it won't come through `**fields`):
```python
        for record in kept:
            fields = {k: v for k, v in record.items() if k in canonical_keys}
            db.add(Mention(
                project_id=project_id, dataset_id=ds.id, raw=record["raw"],
                post_type=record.get("post_type"), **fields,
            ))
```

- [ ] **Step 5: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_normalize_post_type.py -v`
Expected: PASS.

- [ ] **Step 6: Run the ingest test suite (no regression on empty-row validity)**

Run: `cd backend && .venv/bin/python -m pytest tests/ -k "ingest or normalize" -q`
Expected: PASS — empty rows are still skipped (post_type is not in `canonical_keys`, so it does not make empty rows valid).

- [ ] **Step 7: Commit**

```bash
git add backend/app/ingest/normalize.py backend/app/api/ingest.py backend/tests/test_normalize_post_type.py
git commit -m "feat(post_type): derivazione all'ingest (normalize_dataframe + Mention)"
```

---

## Task 4: `post_type_breakdown` (pura) + wiring analytics

**Files:**
- Modify: `backend/app/metrics/insights.py`
- Modify: `backend/app/api/analytics.py`
- Test: `backend/tests/test_post_type_breakdown.py` (aggiunge test alla funzione), `backend/tests/test_analytics_summary_conversation.py`

**Interfaces:**
- Consumes: `_bucket_sentiment` (`app.metrics.aggregate`); `Mention.post_type` (Task 2).
- Produces: `post_type_breakdown(rows: list[dict]) -> list[dict]` → lista (ordine canonico post→reply→repost→news→unknown, solo tipi presenti) di `{post_type, volume, share, sentiment{pos,neu,neg}}`. `analytics_summary` ritorna `conversation_types`. `_MENTION_COLUMNS` include `post_type`.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_post_type_breakdown.py`:
```python
from app.metrics.insights import post_type_breakdown


def test_post_type_breakdown_counts_share_sentiment_and_order():
    rows = [
        {"post_type": "reply", "sentiment": -1.0},
        {"post_type": "reply", "sentiment": 0.0},
        {"post_type": "post", "sentiment": 1.0},
        {"post_type": None, "sentiment": None},  # → unknown
    ]
    out = post_type_breakdown(rows)
    assert [t["post_type"] for t in out] == ["post", "reply", "unknown"]  # ordine canonico, solo presenti
    reply = next(t for t in out if t["post_type"] == "reply")
    assert reply["volume"] == 2
    assert reply["share"] == 0.5
    assert reply["sentiment"] == {"pos": 0, "neu": 1, "neg": 1}
    unknown = next(t for t in out if t["post_type"] == "unknown")
    assert unknown["volume"] == 1


def test_post_type_breakdown_empty():
    assert post_type_breakdown([]) == []
```

`backend/tests/test_analytics_summary_conversation.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def test_summary_includes_conversation_types(client, db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, text="a", sentiment=1.0, post_type="post",
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="b", sentiment=-1.0, post_type="reply",
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
        ])
        s.commit(); pid = p.id
    body = client.get(f"/projects/{pid}/analytics/summary").json()
    types = {t["post_type"]: t for t in body["conversation_types"]}
    assert types["post"]["volume"] == 1
    assert types["reply"]["volume"] == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_post_type_breakdown.py tests/test_analytics_summary_conversation.py -v`
Expected: FAIL — `ImportError: cannot import name 'post_type_breakdown'` / `KeyError: 'conversation_types'`.

- [ ] **Step 3: Implement `post_type_breakdown`**

In `backend/app/metrics/insights.py`, add (near the other pure functions):
```python
_POST_TYPE_ORDER = ["post", "reply", "repost", "news", "unknown"]


def post_type_breakdown(rows: list[dict]) -> list[dict]:
    acc: dict[str, dict] = {}
    for r in rows:
        pt = r.get("post_type") or "unknown"
        b = acc.setdefault(pt, {"volume": 0, "pos": 0, "neu": 0, "neg": 0})
        b["volume"] += 1
        bucket = _bucket_sentiment(r.get("sentiment"))
        if bucket == "positive":
            b["pos"] += 1
        elif bucket == "negative":
            b["neg"] += 1
        elif bucket == "neutral":
            b["neu"] += 1
    total = len(rows)
    out = []
    for pt in _POST_TYPE_ORDER:
        if pt not in acc:
            continue
        b = acc[pt]
        out.append({
            "post_type": pt,
            "volume": b["volume"],
            "share": round(b["volume"] / total, 4) if total else 0.0,
            "sentiment": {"pos": b["pos"], "neu": b["neu"], "neg": b["neg"]},
        })
    return out
```
Confirm `_bucket_sentiment` is already imported at the top of `insights.py` (it is: `from app.metrics.aggregate import _bucket_sentiment, _num`).

- [ ] **Step 4: Wire into analytics**

In `backend/app/api/analytics.py`:
1. Add `post_type` to `_MENTION_COLUMNS` (the tuple near the top), e.g. after `"media_type"`:
```python
    "author_followers", "published_at", "language", "media_type", "post_type", "country", "url",
```
2. Import `post_type_breakdown` in the `from app.metrics.insights import (...)` block.
3. In `analytics_summary`, after `summary["top_authors_enriched"] = enriched_top_authors(rows)`:
```python
    summary["conversation_types"] = post_type_breakdown(rows)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_post_type_breakdown.py tests/test_analytics_summary_conversation.py -v`
Expected: PASS.

- [ ] **Step 6: Run the full backend suite (no regressions)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 7: Commit**

```bash
git add backend/app/metrics/insights.py backend/app/api/analytics.py backend/tests/test_post_type_breakdown.py backend/tests/test_analytics_summary_conversation.py
git commit -m "feat(post_type): post_type_breakdown + conversation_types in analytics/summary"
```

---

## Task 5: Frontend — tipi api.ts + helper etichette (puro)

**Files:**
- Modify: `frontend/src/api.ts`
- Create: `frontend/src/lib/postTypeLabel.ts`
- Test: `frontend/src/lib/postTypeLabel.test.ts`

**Interfaces:**
- Produces: `interface ConversationType { post_type: string; volume: number; share: number; sentiment: { pos: number; neu: number; neg: number } }`; `AnalyticsSummary.conversation_types: ConversationType[]`; `postTypeLabel(t: string) -> string`.

- [ ] **Step 1: Write the failing test**

`frontend/src/lib/postTypeLabel.test.ts`:
```typescript
import { describe, it, expect } from "vitest";
import { postTypeLabel } from "./postTypeLabel";

describe("postTypeLabel", () => {
  it("maps known post types to Italian labels", () => {
    expect(postTypeLabel("post")).toBe("Post originale");
    expect(postTypeLabel("reply")).toBe("Reply/commento");
    expect(postTypeLabel("repost")).toBe("Repost/share");
    expect(postTypeLabel("news")).toBe("News/articolo");
    expect(postTypeLabel("unknown")).toBe("Altro");
  });
  it("echoes an unmapped type", () => {
    expect(postTypeLabel("xyz")).toBe("xyz");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/lib/postTypeLabel.test.ts`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement the helper**

`frontend/src/lib/postTypeLabel.ts`:
```typescript
const LABELS: Record<string, string> = {
  post: "Post originale",
  reply: "Reply/commento",
  repost: "Repost/share",
  news: "News/articolo",
  unknown: "Altro",
};

export function postTypeLabel(t: string): string {
  return LABELS[t] ?? t;
}
```

- [ ] **Step 4: Add the types to `api.ts`**

In `frontend/src/api.ts`, add the interface (near the other analytics interfaces) and the field in `AnalyticsSummary`:
```typescript
export interface ConversationType {
  post_type: string;
  volume: number;
  share: number;
  sentiment: { pos: number; neu: number; neg: number };
}
```
and inside `interface AnalyticsSummary { ... }`, after `top_authors_enriched: EnrichedAuthorRow[];`:
```typescript
  conversation_types: ConversationType[];
```

- [ ] **Step 5: Run test + typecheck**

Run: `cd frontend && npx vitest run src/lib/postTypeLabel.test.ts && npm run build`
Expected: test PASS; build clean (strict tsc).

- [ ] **Step 6: Commit**

```bash
git add frontend/src/lib/postTypeLabel.ts frontend/src/lib/postTypeLabel.test.ts frontend/src/api.ts
git commit -m "feat(post_type): tipi ConversationType + helper postTypeLabel"
```

---

## Task 6: Frontend — pannello `ConversationTypes` + Dashboard

**Files:**
- Create: `frontend/src/components/dashboard/ConversationTypes.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `ConversationType`, `AnalyticsSummary` (Task 5 / api.ts); `postTypeLabel` (Task 5); `Card`/`CardContent`/`CardHeader`/`CardTitle` (`components/ui/card`).
- Produces: `ConversationTypes({ data }: { data: ConversationType[] })`.

- [ ] **Step 1: Create the component**

`frontend/src/components/dashboard/ConversationTypes.tsx`:
```tsx
import { ConversationType } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { postTypeLabel } from "@/lib/postTypeLabel";

export function ConversationTypes({ data }: { data: ConversationType[] }) {
  const max = Math.max(1, ...data.map((d) => d.volume));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Tipo di conversazione</CardTitle></CardHeader>
      <CardContent>
        <ul className="space-y-2.5 text-sm">
          {data.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
          {data.map((d) => {
            const tot = d.sentiment.pos + d.sentiment.neu + d.sentiment.neg || 1;
            const pct = (n: number) => `${(n / tot) * 100}%`;
            return (
              <li key={d.post_type} className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="w-32 shrink-0 truncate">{postTypeLabel(d.post_type)}</span>
                  <span className="h-2 rounded-full bg-chart" style={{ width: `${(d.volume / max) * 100}%`, minWidth: 4 }} />
                  <span className="ml-auto shrink-0 text-xs text-muted-foreground">
                    {d.volume.toLocaleString("it-IT")} · {Math.round(d.share * 100)}%
                  </span>
                </div>
                <div className="ml-32 flex h-1.5 max-w-[220px] overflow-hidden rounded-full bg-muted">
                  <span className="bg-pos" style={{ width: pct(d.sentiment.pos) }} />
                  <span className="bg-neu" style={{ width: pct(d.sentiment.neu) }} />
                  <span className="bg-neg" style={{ width: pct(d.sentiment.neg) }} />
                </div>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 2: Wire into the Dashboard**

In `frontend/src/components/dashboard/Dashboard.tsx`:
1. Add the import:
```typescript
import { ConversationTypes } from "./ConversationTypes";
```
2. In the `md:grid-cols-2` block that holds `SentimentChart`/`SentimentOverTime`/`ChannelList`/`TopAuthorsTable`, add the panel after `<ChannelList .../>`:
```tsx
        <ChannelList data={summary.channel_breakdown} />
        <ConversationTypes data={summary.conversation_types} />
        <TopAuthorsTable rows={summary.top_authors_enriched} />
```

- [ ] **Step 3: Typecheck + build + full frontend tests**

Run: `cd frontend && npm run build && npm test`
Expected: build clean (strict tsc); all vitest tests pass.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/dashboard/ConversationTypes.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(post_type): pannello Dashboard 'Tipo di conversazione'"
```

---

## Task 7 (verifica): full-suite + build sanity

**Files:** nessuno.

- [ ] **Step 1: Backend full suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all green (esistenti + ~Task 1/2/3/4).

- [ ] **Step 2: Frontend tests + build**

Run: `cd frontend && npm test && npm run build`
Expected: all vitest pass; build clean.

---

## Task 8 (verifica e2e, manuale)

**Files:** nessuno.

- [ ] **Step 1: Ricostruisci il backend di verifica** (applica la migrazione + backfill all'avvio):
`docker compose -f docker-compose.yml -f docker-compose.verify.yml up -d --build backend`. Conferma nei log `Running upgrade e5f6a7b8c9d0 -> f6a7b8c9d0e1`.

- [ ] **Step 2: Verifica il backfill sui 57k**
`curl -s "http://localhost:8001/projects/3/analytics/summary" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['conversation_types'])"` → ci si aspetta i bucket post/reply/repost/news (e unknown) con volumi plausibili (≈ X Reply 7917 + commenti → reply; X Repost 11785 → repost; News 19430 → news).

- [ ] **Step 3: Browser** (frontend :5199) → progetto "test" → Dashboard → pannello **"Tipo di conversazione"** popolato (barre volume + mini-split sentiment per tipo). Screenshot.

---

## Self-Review (compilata)

**Spec coverage:**
- §2 colonna canonica derivata all'ingest → Task 2 + Task 3. ✓
- §3 classificatore universale (alias+token+fuzzy, precedenza, fallback parent/canale, unknown) → Task 1. ✓
- §4 `conversation_types` in summary + `post_type_breakdown` → Task 4. ✓
- §5 pannello Dashboard + api types + label IT frontend → Task 5 + Task 6. ✓
- §6 migrazione + backfill (riusa classify_post_type) → Task 2. ✓
- §7 testing (classifier Brandwatch+Sprinklr+fuzzy+fallback, breakdown, normalize, summary, e2e) → Task 1/3/4/8. ✓

**Placeholder scan:** nessun TBD/TODO; codice/comandi concreti in ogni step. ✓

**Type consistency:** `classify_post_type(row, channel=None) -> str` (Task 1) usato in Task 2 (backfill) e Task 3 (normalize); `post_type_breakdown(rows) -> list[{post_type,volume,share,sentiment{pos,neu,neg}}]` (Task 4) ↔ `ConversationType` (Task 5) ↔ pannello (Task 6); `post_type` mai in `FIELD_TYPES` (Global Constraints) — coerente tra Task 2/3. ✓

**Nota CSS:** `bg-pos/bg-neu/bg-neg`, `bg-chart`, `bg-muted` sono token già usati (IndexCard/ChannelList); se un token non risolve, usare la classe equivalente del pannello dashboard vicino.
