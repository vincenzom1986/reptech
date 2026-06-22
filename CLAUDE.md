# Research.Insight — note per Claude

- **Stack:** FastAPI + SQLAlchemy 2.0 + Postgres (backend), React + TS + Vite + Tailwind (frontend), Polars per la normalizzazione.
- **Schema canonico:** vedi `backend/app/ingest/normalize.py` (`FIELD_TYPES`) e `backend/app/models/mention.py`.
- **Motore ingest (M2):** `backend/app/ingest/` — `extract` (zip/sniffing/lettura Polars CSV/Excel), `classify` (granularità), `fingerprint` (hash struttura header), `mapping` (template→euristica→LLM, alias+fuzzy), `dedup`. Flusso a due fasi `POST /projects/{id}/ingest/preview` → `/confirm`, con staging per `upload_id`. Mapping LLM dietro `MappingSuggester` (mockato nei test). Aggregati rilevati e saltati (metrics_daily è M3).
- **Layer LLM:** provider-agnostico via **LiteLLM** (`app/ingest/ai/llm.py`); modello da `settings.llm_model` (env `LLM_MODEL`, default `anthropic/claude-sonnet-4-6`), chiavi per-provider in `.env`. Nessuna chiamata reale nei test.
- **Test:** backend con `pytest` (SQLite in-memory via `tests/conftest.py`, suggester sovrascritto con `FakeMappingSuggester`); frontend con `vitest`.
- **Verifica e2e:** usare la skill/MCP Playwright (non è una dipendenza dell'app). Avvio dev: porte alternative (backend 8001/db 5433 via `docker-compose.verify.yml`, frontend su porta libera ≠ 5173).
- **Roadmap:** M2 ✅ (motore auto-adattivo: sniffing/fingerprint/mapping AI/zip). M3 analytics+indici (+ `metrics_daily`, enrichment lingua/sentiment, job async). M4 output. Vedi `docs/superpowers/specs/2026-06-21-research-insight-design.md` e `docs/superpowers/specs/2026-06-22-research-insight-m2-design.md`.
