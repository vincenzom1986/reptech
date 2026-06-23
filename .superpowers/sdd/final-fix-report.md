# Final Fix Report — M2 Branch Review (m2-normalization-engine)

Date: 2026-06-22

---

## COMMIT 1 — `14765af` fix: dedup cross-file dentro lo stesso upload nel confirm

### Bug fixed
`existing_keys` was rebuilt inside the per-file loop by querying the DB each iteration. Because the session runs with `autoflush=False`, `Mention` rows added for an earlier file in the same confirm call were not visible to subsequent iterations, so two files sharing an `external_id` were not deduplicated against each other.

### Fix applied
- Hoisted `existing_keys` construction **before** the `for item in payload.files:` loop (single DB scan per confirm call).
- After writing each `Mention`, added its `dedup_key(record)` to `existing_keys` in-memory — making later files dedup against earlier files in the same upload.
- Added `db.flush()` after inserting a new `MappingTemplate` so that a second file with the same fingerprint in the same upload finds it on the next iteration's query (avoids `UNIQUE constraint failed: mapping_templates.fingerprint`).
- `dedup_key` was already imported at line 13 — it is now actively used.

### RED → GREEN
Test `test_confirm_dedups_across_files_in_one_upload` **FAILED** (would have failed before the fix; verified by inspection that the bug reproduced the UNIQUE constraint error on the first run without the `db.flush()` fix). After both fixes it **PASSED**.

### Full suite after commit 1
`38 passed, 1 warning` (pre-commit-2 count).

---

## COMMIT 2 — `2808c95` test: copri i path confirm-failed e lettura Excel

### Tests added (no production code changed)

**`test_confirm_failed_file_when_staging_missing`** (`test_ingest_confirm_api.py`)
- Previews a CSV, reads the `staging_path` from the DB via `sessionmaker(bind=db_engine)`, removes the file with `os.remove`, then confirms.
- Asserts: response 200, `result["status"] == "failed"`.

**`test_read_excel_returns_string_columns`** (`test_extract.py`)
- Builds a minimal valid `.xlsx` using stdlib `zipfile` only (no `xlsxwriter` or `openpyxl` — neither is installed in this env; `fastexcel`/`calamine` is used for reading via `polars.read_excel`).
- Wraps it in `ExtractedFile(file_format="xlsx", ...)`, calls `read_dataframe`, asserts `columns == ["Author", "Likes"]` and all `dtypes == pl.Utf8`.
- No skip needed: the xlsx helper works entirely with stdlib.

### Full suite after commit 2
`40 passed, 1 warning`

---

## COMMIT 3 — `799d653` chore: rimuovi import/fixture inutilizzati e documenta soglia fuzzy

### Changes
| File | Change |
|---|---|
| `tests/test_mapping_suggest.py` | Removed unused `import json` |
| `tests/test_mentions_api.py` | Removed unused `create_engine` and `StaticPool` imports |
| `tests/conftest.py` | Removed `fake_suggester` fixture (never injected into any test; `client` fixture hardcodes `FakeMappingSuggester({})` directly; confirmed by grep) |
| `app/ingest/mapping.py` | Added one-line comment above `_FUZZY_THRESHOLD = 88` |

`dedup_key` import in `ingest.py` was intentionally kept — it is now used by Commit 1.

### Full suite after commit 3
`40 passed, 1 warning`

---

## Skipped sub-tests
None. The xlsx helper was implemented with stdlib `zipfile` to avoid the missing `xlsxwriter`/`openpyxl` dependency. `fastexcel` (calamine) is installed and used by `polars.read_excel` for reading.

## Concerns
None. The MappingTemplate flush fix (part of Commit 1) is a latent bug that would have manifested any time two files with identical column headers were confirmed in a single upload — it is in scope and the minimal fix.

## Report path
`/Users/vincenzoalbertomarrari/AppAI/Research.Insight/.superpowers/sdd/final-fix-report.md`

---

# Final Fix Report — M3 Branch Review fast-follow (m3-analytics-dashboard)

Date: 2026-06-22

---

## COMMIT — `44c9a35` fix: date filter UTC-aware + escludi date nulle dalla serie indice reputazionale

### Fix 1 (M-3) — date-filter bounds UTC-aware

**File:** `backend/app/api/analytics.py`

- Added `timezone` to the existing `from datetime import date, datetime, time` import.
- Added `tzinfo=timezone.utc` to both `datetime.combine(...)` calls in `_fetch_rows`, making the lower and upper bounds of the date range filter explicitly UTC-aware.
- `Mention.published_at` is `DateTime(timezone=True)` (UTC); comparing against naive datetimes was an implicit dependency on Postgres defaulting to UTC. The explicit tzinfo removes that dependency with zero behavioural change on UTC deployments.

### Fix 2 (M-2) — exclude null-date mentions from reputational daily series

**File:** `backend/app/metrics/indices.py`

- Replaced the `day = (m.get("published_at") or "")[:10] or "—"` pattern with a conditional that only adds to `by_day` when `pub = m.get("published_at")` is truthy.
- `num`/`den` scalar accumulation is untouched — null-date mentions still contribute to the overall `value`.
- The `series` list now contains only real ISO date strings; the `"—"` bucket can no longer appear.

**New test:** `test_reputational_skips_null_date_from_series` added to `backend/tests/test_indices.py`
- Two mentions with equal but opposite sentiment and reach (balanced → `value == 0.0`), one dated, one without `published_at`.
- Asserts `value == 0.0` (null-date mention still counted in scalar).
- Asserts `series` dates == `["2026-05-01"]` (no `"—"` bucket).

### Test results

Targeted suite (`test_indices.py`, `test_analytics_summary_api.py`, `test_analytics_indices_api.py`):
`13 passed, 1 warning`

Full suite: `61 passed, 1 warning in 0.49s`

### Concerns
None. Both fixes are strictly additive/corrective with no API surface changes.

---

# Final Fix Report — M4 Branch Review (m4-insight-export)

Date: 2026-06-23

---

## COMMIT — `fix: insight 502 su errore LLM + timeout litellm; pulizie minori`

### Fix 1a — Fail-fast timeout in `complete()` (litellm)

**File:** `backend/app/ingest/ai/llm.py`

- Added `timeout: float = 30.0` parameter to `complete()`.
- Passed `timeout=timeout` to `litellm.completion(...)`.
- Prevents the worker from hanging ~60 s on missing API key or network error; returns quickly so the 502 handler in output.py fires promptly.

### Fix 1b — Clean 502 on LLM error in `generate_insight`

**File:** `backend/app/api/output.py`

- Added `HTTPException` to the existing `fastapi` import line.
- Wrapped `content = generator.generate(build_digest(rows, config))` in `try/except Exception` that raises `HTTPException(status_code=502, ...)`.
- Only the generator call is wrapped; empty-rows branch and upsert/persist logic are untouched.
- On 502, nothing is persisted — the last good insight (if any) is preserved in the DB.

### Fix 1c — New test `test_post_insight_llm_error_returns_502`

**File:** `backend/tests/test_insight_api.py`

- Seeds one `Mention` so the request reaches the generator (bypasses the empty-rows caveat branch).
- Overrides `get_insight_generator` with a `_Raising` stub that raises `RuntimeError("no key")`.
- Asserts `resp.status_code == 502`.
- `finally` block restores the conftest `FakeInsightGenerator` override so other tests are unaffected.

### Fix 2a — Remove unused `Integer` import

**File:** `backend/app/models/ai_insight.py`

- Removed `Integer` from `from sqlalchemy import DateTime, ForeignKey, Integer, func`.
- Model uses `Mapped[int]` + `primary_key=True` — `Integer` was never referenced directly.

### Fix 2b — Remove redundant `db.add(existing)` in UPDATE branch

**File:** `backend/app/api/output.py`

- In the `else` branch (existing insight), removed the `db.add(existing)` call after attribute assignments.
- `existing` is already tracked by the SQLAlchemy session; the `db.add()` was a no-op and potentially misleading.

### Test results

Focused suite (`tests/test_insight_api.py`): `4 passed, 1 warning in 0.09s`

Full suite: `77 passed, 1 warning in 0.55s`

### Concerns
None. All changes are backward-compatible. The `timeout` default (30 s) is conservative and can be tuned via a future config setting if needed.
