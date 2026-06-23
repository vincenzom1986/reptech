# Research.Insight

Tool per velocizzare le analisi di web & social listening.

- **M1** (walking skeleton): crea progetto → carica un CSV → vedi le mentions normalizzate.
- **M2** (motore auto-adattivo): carica **più file** insieme (CSV/Excel/**zip**) → il motore rileva struttura/encoding e **propone il mapping** (template → euristica → LLM) → **conferma/correggi** in un wizard a due fasi → mentions normalizzate e deduplicate. Il mapping confermato viene salvato come template e riusato.
- **M3** (dashboard + indici): tab **Dashboard** con trend volume, sentiment, breakdown per canale, top autori/post e i due **indici proprietari** — **Visibilità** (0–100) e **Impatto Reputazionale** (−100…+100) — calcolati al volo, filtrabili per data/canale, con **pesi configurabili** dal pannello impostazioni.
- **M4** (output, 1° taglio): tab **Report** con **AI insight** (report narrativo generato da Claude — temi, anomalie, raccomandazioni — ancorato ai numeri e a citazioni reali) ed **export Excel** (Mentions + Summary) e **CSV**, entrambi sui filtri correnti. L'insight richiede una chiave provider LLM nel `.env`; l'export funziona sempre.
- **Redesign D1** (look & feel): interfaccia **SaaS moderna** — design system "Violet premium" (shadcn/ui), **app shell** con sidebar (brand, selettore progetto, navigazione Dati/Dashboard/Report) e **Dashboard** restilizzata (KPI, card indici con sparkline, grafici tematizzati, stati empty/loading). Solo presentazione: dati e API invariati.
- **Dashboard Analytics D2** (social listening): la Dashboard aggiunge pannelli stile listening — **Volume nel tempo con rilevamento picchi** (settimane sopra-soglia con % e canale trainante), **Sentiment nel tempo** (linee pos/neg/neu), **Top autori arricchita** (split positivi/negativi/neutri + reach/engagement medio, ordinata per negativi), **Word cloud** (termini più frequenti colorati per sentiment) e **lista canali**. Tutto calcolato al volo, senza LLM. Include un fix di performance che rende utilizzabili anche i progetti molto grandi (decine di migliaia di mention).

### Modelli LLM (mapping assistito)
Il layer è **provider-agnostico** (LiteLLM): imposta il modello con `LLM_MODEL` (es. `anthropic/claude-sonnet-4-6`, `openai/...`, `openrouter/...`) e la relativa chiave provider (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, …) nel `.env`. Senza chiave, il mapping resta sull'euristica (le colonne non risolte si impostano a mano).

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
