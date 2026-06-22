# Research.Insight

Tool per velocizzare le analisi di web & social listening. M1 = walking skeleton:
crea progetto → carica un CSV con mapping → vedi le mentions normalizzate.

## Avvio (locale)

Backend + DB:
```bash
docker compose up db backend
```

Frontend (host):
```bash
cd frontend && npm install && npm run dev
```

App su http://localhost:5173 — API su http://localhost:8000 (`/health`, `/docs`).

> **Porte occupate?** Se 8000, 5173 o 5432 sono già in uso, crea un file `docker-compose.override.yml` che rimappa le porte (es. `"8001:8000"` per il backend) e passalo con `-f docker-compose.yml -f docker-compose.override.yml`.

## Test
```bash
cd backend && pytest          # backend
cd frontend && npm run test   # frontend
```
