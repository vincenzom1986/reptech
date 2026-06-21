# Research.Insight — Design / Spec

- **Data:** 2026-06-21
- **Stato:** Draft (in attesa di review utente)
- **Percorso progetto:** `/Users/vincenzoalbertomarrari/AppAI/Research.Insight/`
- **Autore decisioni:** Vincenzo (prodotto) + Claude (design)

---

## 1. Obiettivo

Research.Insight è un tool interno per **velocizzare le analisi di web & social listening**. Aiuta a passare da export grezzi ed eterogenei (e, in futuro, da scraping e OSINT) a **insight consolidati** — dashboard, report, slide — in una frazione del tempo attuale.

Il principio cardine: tutte le fonti confluiscono in un **modello dati unico** (`mention schema`). Così dashboard, metriche, export e insight AI funzionano allo stesso modo indipendentemente dalla provenienza del dato.

### Obiettivi (in scope)
- **Fase 1 (backbone):** ingestione e **normalizzazione** di export eterogenei (Excel/CSV/zip, tanti file insieme) verso lo schema unico, con motore di mapping auto-adattivo.
- Analisi e output: **dashboard interattiva**, **export Excel/CSV consolidato**, **slide PPTX**, **sintesi AI** (insight testuali).
- **Ask your data**: interrogazione del dataset in linguaggio naturale.
- **Benchmarking / competitor**: viste di confronto.
- Due metriche proprietarie: **Indice di Visibilità** e **Indice di Impatto Reputazionale** (formule default, pesi configurabili).
- **Fase 2 (roadmap):** social scraping (IG/TikTok/FB/YouTube/X) via mix API ufficiali + provider gestiti, con output normalizzato nello stesso schema.
- **Fase 3 (roadmap):** OSINT enrichment su brand/autori/domini/topic, solo fonti pubbliche e lecite.

### Non-obiettivi (esclusi, almeno per ora)
- Monitoraggio continuo / always-on con alert di crisi (cron + soglie). *Escluso esplicitamente.*
- Auto-tagging di contenuti media (video/audio). *Rimandato.*
- Scraper DIY su piattaforme con login wall / anti-bot (contro ToS, fragili).
- Profilazione invasiva di persone fisiche private (limite etico/legale).
- Multi-tenant / autenticazione complessa: per ora uso locale single-user.

---

## 2. Stack & convenzioni

Coerente con gli altri progetti in `AppAI/`:

- **Backend:** Python + **FastAPI**, **alembic** per migrazioni, **pytest**.
- **Frontend:** **React + TypeScript + Vite + Tailwind**; grafici con Recharts (o ECharts).
- **DB applicativo:** **PostgreSQL**.
- **Processing dati:** **Polars** (parsing/normalizzazione, gestione file grandi, lazy).
- **AI:** **Claude API** (Anthropic) — mapping assistito, insight, ask-your-data, narrativa slide.
- **Orchestrazione:** **docker-compose** (db + backend + frontend).
- **Testing app:** **pytest** (backend) + unit test frontend opzionali (**Vitest**). La verifica e2e nel browser è fatta da Claude tramite la **skill Playwright** (strumento di verifica, **non** una dipendenza dell'app).
- **Docs:** `CLAUDE.md`, `README.md`, `docs/`.

---

## 3. Architettura a strati & ordine di costruzione

```
   FASE 1 (ora)   INGEST & NORMALIZE
                  upload Excel/CSV/zip eterogenei
                  → motore di mapping (auto-adattivo)
                  → MENTION SCHEMA unico
                          │  (stesso schema)
   FASE 2         SOCIAL SCRAPING (roadmap)
                  IG/TikTok/FB/YT/X → API ufficiali + provider gestiti
                          │
   FASE 3         OSINT ENRICHMENT (roadmap)
                  contesto su brand/autori/domini/topic
                          │
   TRASVERSALE    ANALYTICS + OUTPUT
                  dashboard · Excel/CSV · slide · AI insight ·
                  ask-your-data · benchmarking · indici proprietari
```

Scraping (Fase 2) e OSINT (Fase 3) **scrivono nello stesso `mention schema`**: questo è ciò che rende il sistema componibile.

---

## 4. Modello dati unico (`mention schema`)

### 4.1 `mentions` — livello mention (una riga per post/commento)
- **Identità:** `id`, `project_id`, `source_tool`, `channel` (instagram/tiktok/facebook/youtube/x/web/…), `external_id`, `url`
- **Contenuto:** `text`, `language`, `published_at`, `media_type` (post/comment/video/article/…)
- **Autore:** `author_handle`, `author_name`, `author_followers`
- **Metriche:** `likes`, `comments`, `shares`, `views`, `reach`, `engagement`
- **Analisi:** `sentiment` (float −1..+1), `emotions` (json), `topics` (text[]), `keywords` (text[]), `tags` (text[])
- **Geo/raw:** `country`, `raw` (JSONB con la riga originale completa — nessuna perdita di informazione)

### 4.2 `metrics_daily` — livello aggregato (per export già sintetizzati)
- `project_id`, `date`, `channel`, `volume`, `sentiment_pos`, `sentiment_neu`, `sentiment_neg`, `reach`, `share_of_voice`

### 4.3 Tabelle di supporto
- `projects` — l'analisi / cliente (nome, descrizione, brand di interesse, competitor, periodo).
- `datasets` — ogni file caricato + esito ingestione (righe ok / scartate / warning, tool rilevato, mapping usato).
- `mapping_templates` — template riusabili del motore di normalizzazione (fingerprint → mapping colonne).
- `jobs` — stato dei processi async (ingest, scraping, enrichment, export): pending/running/done/failed + log.
- `index_config` — pesi e parametri configurabili degli indici proprietari (vedi §7).

### 4.4 Scaling (volumi variabili)
- Parsing con Polars (lazy, chunked) per non caricare tutto in RAM.
- Store canonico in Postgres con indici su `(project_id, published_at, channel)`.
- Aggregazioni pesanti calcolate on-the-fly e **metriche cache-ate** per la dashboard: a schermo non si leggono mai milioni di righe grezze.

---

## 5. Motore di normalizzazione (cuore della Fase 1) — Approccio "B"

Problema: export da Brandwatch, Talkwalker, Meltwater, Sprout, Hootsuite, Sprinklr, Brand24, Mention, YouScan, Determ, Google Trends/Alerts, SEO/news… hanno colonne tutte diverse e granularità mista.

Pipeline del motore:

1. **Estrazione & sniffing.** Apre zip multipli, rileva formato/encoding/delimitatore di ogni file.
2. **Classificazione granularità.** Determina se il file è *mention-level* o *aggregato* → instrada verso `mentions` o `metrics_daily`.
3. **Fingerprint del tool.** Hash della struttura (set di header normalizzati) → se già visto, riconosce il `source_tool`.
4. **Mapping colonne:**
   - Se esiste un **template** per quel fingerprint → applica auto.
   - Altrimenti → **Claude suggerisce il mapping** delle colonne verso lo schema unico (es. `Author` → `author_handle`, `Sentiment` → `sentiment`).
   - **UI di conferma/correzione** → l'utente valida → il mapping viene **salvato come template** e riusato.
5. **Normalizzazione (Polars):** type-casting, parsing date, scale di sentiment uniformate (es. label → −1..+1), pulizia testo.
6. **Validazione & dedup:** scarto righe non valide (loggate, non bloccanti), dedup per `url`/`external_id`.
7. **Scrittura** nel mention schema + `raw` preservato.
8. **Enrichment opzionale:** language detection e sentiment **solo se mancante** nell'export (via Claude o libreria), non sovrascrive ciò che il tool ha già fornito.

Ogni step scrive l'esito nel record `dataset`: l'utente vede subito se un file è stato letto bene (righe ok/scartate/warning).

---

## 6. Flusso end-to-end (Fase 1)

```
Upload (xlsx/csv/zip multipli)
  → Estrazione zip + sniffing formato/encoding/delimitatore
  → Classificazione (mention vs aggregato) + fingerprint tool
  → Mapping: template? sì→auto · no→suggerimento Claude → conferma utente
  → Normalizzazione (Polars) → validazione → dedup
  → Scrittura nel mention schema → enrichment opzionale (lingua/sentiment se manca)
  → Calcolo metriche & indici → Dashboard / Export / Slide / AI insight / Ask-your-data
```

I processi lunghi girano come `jobs` async con stato e ripresa; il frontend fa polling sullo stato.

---

## 7. Metriche proprietarie (default configurabili)

Calcolate per progetto / brand / periodo / canale. I pesi vivono in `index_config` e sono **modificabili** senza toccare il codice.

### 7.1 Indice di Visibilità (0–100) — quanto un brand/tema è *visto*
Componenti, ciascuna normalizzata 0–1 (log1p + min-max rispetto al **comparison set** selezionato: competitor o periodi a confronto):
- **Reach** = reach/impression totali — peso default **0.40**
- **Volume** = numero menzioni — peso default **0.25**
- **Audience** = somma follower autori (audience potenziale) — peso default **0.20**
- **Amplificazione** = share/repost/retweet totali — peso default **0.15**

```
VisibilityIndex = 100 × Σ_i ( w_i × normalize(component_i) )
```
Nessuna componente di sentiment (la visibilità è neutra rispetto al tono).

### 7.2 Indice di Impatto Reputazionale (−100…+100) — la visibilità *pesata dal tono*
Per ogni menzione `m`:
- `sentiment_m` ∈ [−1, +1]
- `weight_m = reach_m × authority_m` (fallback: `engagement_m` se `reach` manca)
- `authority_m` = scaling di `author_followers` (es. `log1p(followers)` normalizzato in [0.5, 1.5])

```
ReputationalImpactIndex = 100 × ( Σ_m sentiment_m × weight_m ) / ( Σ_m weight_m )
```
Una menzione negativa ad alta reach **abbassa** l'indice; una positiva ad alta reach lo **alza**.

**Parametri configurabili:** pesi del Visibility Index; uso di reach vs engagement come peso; on/off authority weighting; mapping della scala di sentiment; scelta del comparison set per la normalizzazione. Tutte le scelte di normalizzazione vengono documentate nell'output (trasparenza del numero).

---

## 8. Analytics & Output (trasversale)

- **Dashboard (React):** volumi/trend nel tempo, sentiment, share of voice, top post/autori, breakdown per canale, **i due indici proprietari**, filtri per progetto/periodo/canale. Legge metriche pre-aggregate dall'API.
- **Benchmarking / competitor:** confronto affiancato tra brand/competitor su SoV, sentiment, volumi, indici.
- **Export Excel/CSV:** dataset normalizzato pulito + fogli pivot/summary (openpyxl/Polars).
- **Slide PPTX:** grafici + key findings + indici (python-pptx). *(Opzione futura: export su Canva, già collegato via MCP.)*
- **AI insight (Claude):** temi ricorrenti, anomalie, narrazioni, raccomandazioni — sempre con i numeri a supporto, output JSON strutturato.
- **Ask your data (NL query):** l'utente interroga il dataset a parole (es. *"qual è il post negativo con più reach a maggio?"*). Claude traduce in query strutturata sul mention schema e risponde sui dati reali (no allucinazioni: la risposta cita righe/numeri).

---

## 9. Fase 2 — Social scraping (roadmap)

Interfaccia comune `Collector` con adapter intercambiabili; **output normalizzato nello stesso mention schema**.
- **YouTube** → YouTube Data API (ufficiale).
- **X** → X API (tier a pagamento) o provider gestito.
- **Instagram / TikTok / Facebook** → provider gestiti (**Apify** actor / **Bright Data**) per assorbire anti-bot e rischio.
- Input: handle, hashtag, keyword, URL, periodo → job async → righe `mentions`.
- Gestione: rate-limit, retry/backoff, **costi tracciati per job**, credenziali in `.env`/secrets.
- Niente scraper DIY su IG/TikTok/FB/X.

---

## 10. Fase 3 — OSINT enrichment (roadmap)

Moduli che **aggiungono contesto** alle entità già presenti, **solo fonti pubbliche e lecite**:
- **Dominio/brand:** whois, sito, presenza social cross-canale, news recenti (web search).
- **Autore/handle:** profili pubblici su altri canali, follower, bio, eventuale affiliazione.
- **Topic:** articoli/news correlati, contesto di settore.
- Output: scheda di contesto allegata all'entità + eventuali `mentions` aggiuntive.
- **Limite:** orientato a brand, aziende, account pubblici e temi — non profilazione invasiva di privati. Vincolo esplicito nei moduli.

---

## 11. Gestione errori

- Ingestione **fault-tolerant:** un file rotto non blocca gli altri; ogni scarto è loggato e mostrato nel record `dataset`.
- Job async con stato (pending/running/done/failed), log e ripresa.
- Mapping incerto → si chiede conferma all'utente invece di indovinare silenziosamente.
- Provider esterni (Fase 2/3): retry/backoff, timeout, errori tracciati per job.

---

## 12. Testing

- **pytest (backend):** parser/normalizzazione con **file di esempio reali per tool**, classificazione granularità, fingerprint, dedup, calcolo indici (con dataset noti → valori attesi).
- **Unit frontend (opzionale):** Vitest sui componenti chiave.
- **Verifica e2e:** fatta da Claude con la **skill Playwright** (guida il browser sul flusso `upload → mapping → dashboard`). È tooling di verifica, **non** una dipendenza né una test-suite committata nell'app.
- TDD dove sensato (motore di normalizzazione e indici sono ottimi candidati: input → output deterministico).

---

## 13. Struttura repository (proposta)

```
Research.Insight/
├── backend/
│   ├── app/
│   │   ├── api/                # endpoint FastAPI
│   │   ├── ingest/             # motore normalizzazione (sniffing, fingerprint, mapping, Polars)
│   │   ├── models/             # ORM + mention schema
│   │   ├── metrics/            # indici proprietari + aggregazioni
│   │   ├── ai/                 # Claude: mapping, insight, ask-your-data
│   │   ├── exports/            # Excel/CSV, PPTX
│   │   ├── collectors/         # (Fase 2) adapter scraping
│   │   └── osint/              # (Fase 3) moduli enrichment
│   ├── alembic/
│   ├── tests/
│   └── requirements.txt
├── frontend/                   # React + TS + Vite + Tailwind
├── docs/
├── docker-compose.yml
├── CLAUDE.md
└── README.md
```

---

## 14. Setup & note operative

- Progetto creato in `AppAI/Research.Insight/` (git inizializzato, branch `main`).
- **Da confermare:** rimozione delle due cartelle vuote create il 2026-06-21 — `Research_Insight ` (con trailing space) e `Social_Web`. Sono vuote; le rimuovo **solo dopo ok esplicito** (in particolare `Social_Web`, nel caso ti servisse).
- Uso locale single-user; nessuna auth complessa per ora.

---

## 15. Decisioni aperte / future

- Definizione fine degli indici: si parte dai default §7, da **tarare con dati reali**.
- Eventuale storage analitico dedicato (DuckDB) se i volumi reali lo richiederanno.
- Set preciso di tool da supportare per primi: il motore è generico, ma i primi template verranno creati sui file reali che caricherai per primo.
- Provider scraping (Apify vs Bright Data) e tier X API: decisione alla Fase 2.
