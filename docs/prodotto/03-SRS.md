# SRS — Software Requirements Specification

**Sistema:** Research.Insight
**Versione documento:** 2026-10-23

---

## 1. Scopo

Questo documento descrive architettura, componenti, dati e interfacce del sistema. I requisiti di dettaglio sono in [Requisiti funzionali](04-requisiti-funzionali.md) e [Requisiti non funzionali](05-requisiti-non-funzionali.md).

## 2. Stack tecnologico

| Livello | Tecnologie |
|---|---|
| Backend | Python · FastAPI · SQLAlchemy 2.0 · Alembic · Polars · LiteLLM · passlib (bcrypt) · Uvicorn |
| Frontend | React · TypeScript · Vite · Tailwind CSS · shadcn/ui · Recharts · d3-force · lucide |
| Database | PostgreSQL 16 in esercizio; SQLite in memoria nei test |
| Infrastruttura | Docker Compose · Nginx (SPA + proxy `/api/` → backend) |
| LLM | LiteLLM, provider-agnostico: Anthropic, OpenAI, Gemini, OpenRouter; chiavi per organizzazione cifrate nel DB |
| CI | GitHub Actions: suite backend su Postgres reale + `alembic upgrade head` su DB vuoto; frontend `vitest` + build |

## 3. Architettura

```
Browser ──► Nginx (:5200) ──► FastAPI (:8000, host :8002) ──► PostgreSQL (:5432)
                                   │
                                   ├── LiteLLM ──► provider LLM dell'organizzazione
                                   ├── warmer (thread) ──► precalcolo cache pannelli
                                   └── ml-worker (profilo "ml", opzionale) ──► BERTopic
```

## 4. Moduli backend

| Modulo | Percorso | Responsabilità |
|---|---|---|
| Ingest | `backend/app/ingest/` | Riconoscimento formato, lettura Polars, mappatura (template → euristica → LLM), normalizzazione, dedup, staging, due fasi preview → confirm |
| Fonti | `backend/app/ingest/sources/` | RSS, GDELT, scheduler, guardia SSRF |
| Metriche | `backend/app/metrics/` | Indici, aggregati (overview, summary, audience), cache LRU, warmer, `metrics_daily`, store temi e brand |
| AI | `backend/app/ai/` | Insight, peak summary, riepilogo esecutivo, sentiment, stima età; ogni generatore ha versione LiteLLM e Fake |
| Export | `backend/app/exports/` | CSV in streaming, XLSX write-only, PPTX |
| Sicurezza | `backend/app/security/`, `backend/app/api/auth.py` | Password, token, sessioni, chiavi, registro audit |
| RepTech | `backend/app/reptech/` | Dizionari, pipeline di arricchimento, classificazione, interlocuzioni, indicatori, vista annuale, report PDF, conservazione dati |
| Osservabilità | `backend/app/observability.py` | Log JSON, request-id, gestore errori, `/ready` |

## 5. Moduli frontend

| Area | Percorso |
|---|---|
| Layout (sidebar, selettore progetti, topbar) | `frontend/src/components/layout/` |
| Componenti UI condivisi | `frontend/src/components/ui/` |
| Dashboard | `frontend/src/components/dashboard/` |
| Temi | `frontend/src/components/themes/` |
| Import | `frontend/src/components/ingest/` |
| RepTech | `frontend/src/components/reptech/` |
| Client API | `frontend/src/api.ts` (`apiFetch` con cookie e gestione 401) |

## 6. Dati

### Schema canonico della mention

Definito in `backend/app/ingest/normalize.py` (`FIELD_TYPES`) e `backend/app/models/mention.py`. Campi chiave: `published_at`, `text`, `channel`, `author_handle`, `sentiment`. Altri: reach, likes, comments, shares, autore e follower, url, dominio, paese, genere, tipo media, spam, `parent_external_id`, `thread_id`, `title`. Il record originale resta in `raw`.

### Tabelle principali

| Tabella | Scopo |
|---|---|
| `organizations`, `users`, `sessions`, `provider_keys` | Organizzazioni, utenti, sessioni, chiavi LLM |
| `projects` | Progetto, con `kind` = `listening` o `reptech` |
| `datasets`, `mentions` | File importati e contenuti normalizzati |
| `index_config` | Pesi degli indici, brand tracciati, soglia picchi |
| `project_themes`, `mention_theme` | Tassonomia temi e assegnazioni materializzate |
| `mention_brand`, `metrics_daily` | Assegnazioni brand e aggregati giornalieri |
| `mapping_templates` | Mappature riusabili per formato di file |
| Tabelle RepTech | `dictionary_upload`, `supervised_entity`, `entity_stats`, `mention_entity`, `mention_enrichment`, `interlocution`, `reptech_model`, `mention_prediction`, `topic_model_run`, `data_source`, `help_entry`, `field_rule`, `audit_event`, `retention_policy` |

Regola: ogni tabella con chiave esterna verso `projects` o `mentions` va aggiunta a `delete_project_cascade`.

## 7. Interfacce (API REST)

| Metodo | Percorso | Funzione |
|---|---|---|
| POST | `/auth/login`, `/auth/register`, `/auth/logout` | Accesso |
| GET | `/auth/me` | Utente e organizzazione correnti |
| GET / POST | `/projects` | Elenco e creazione progetti |
| POST | `/projects/{id}/ingest/preview` | Upload e proposta di mappatura |
| POST | `/projects/{id}/ingest/confirm` | Conferma e salvataggio |
| GET | `/projects/{id}/mentions` | Contenuti paginati (`X-Total-Count`) |
| GET | `/projects/{id}/analytics/overview` | KPI e canali, primo paint |
| GET | `/projects/{id}/analytics/summary` | Aggregati (`lite=true` per il primo paint) |
| GET | `/projects/{id}/analytics/indices` | Indici con delta |
| GET | `/projects/{id}/analytics/momentum` | Cosa sta cambiando |
| GET | `/projects/{id}/analytics/executive-summary` | Riepilogo esecutivo AI |
| GET | `/projects/{id}/themes` | Temi |
| POST | `/projects/{id}/insight` | Insight AI |
| GET | `/projects/{id}/export.csv` · `.xlsx` · `.pptx` | Export |
| GET | `/ai/models` | Modelli disponibili per l'organizzazione |
| GET | `/health`, `/ready` | Vivo / pronto (con controllo DB) |
| — | `/projects/{id}/reptech/...` | API del modulo RepTech |

## 8. Ambienti

| Ambiente | Indirizzi |
|---|---|
| Locale | UI :5200 → backend :8002 → DB :5432 |
| Test | SQLite in memoria; Postgres usa-e-getta su :5544 per gli smoke test |
| Produzione | `APP_ENV=prod`: avvio bloccato se mancano `APP_ENCRYPTION_KEY` o `SMTP_HOST`; cookie `Secure` |

## 9. Vincoli

- Nessuna chiamata LLM reale nei test: si usano i generatori Fake.
- Ogni analisi ha una versione Python pura e una SQL che devono dare lo stesso risultato.
- I segreti stanno solo in variabili d'ambiente e `.env`, mai nel codice o nei commit.
- Le migrazioni sono additive e devono avere identificativi univoci.
