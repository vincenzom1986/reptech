# Research.Insight — note per Claude

- **Stack:** FastAPI + SQLAlchemy 2.0 + Postgres (backend), React + TS + Vite + Tailwind (frontend), Polars per la normalizzazione.
- **Schema canonico:** vedi `backend/app/ingest/normalize.py` (`FIELD_TYPES`) e `backend/app/models/mention.py`.
- **Test:** backend con `pytest` (SQLite in-memory via `tests/conftest.py`); frontend con `vitest`.
- **Verifica e2e:** usare la skill Playwright (non è una dipendenza dell'app).
- **Roadmap:** M2 motore auto-adattivo (sniffing/fingerprint/mapping AI/zip), M3 analytics+indici, M4 output. Vedi `docs/superpowers/specs/2026-06-21-research-insight-design.md`.
