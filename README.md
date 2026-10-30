# Research.Insight

**Trasforma gli export di web & social listening in analisi pronte all'uso.**

Carichi i file che scarichi da Brandwatch, Sprinklr o Apify — così come sono, senza pulirli a mano — oppure colleghi le API di Brandwatch, e ottieni uno spazio di lavoro interrogabile (sintesi, sentiment, conversazioni, temi e brand), indici di sintesi, insight e report esportabili in PowerPoint/Excel. **L'AI è opzionale**: il tool funziona anche senza.

---

## Il problema che risolve

Chi fa listening vive con lo stesso attrito: gli strumenti di raccolta (Brandwatch, Sprinklr, scraper) producono **fogli enormi con colonne diverse a ogni export**, preamboli, file `.csv` che in realtà sono `.xlsx`, campi mezzi vuoti. Il lavoro vero — capire *cosa* sta succedendo e *perché* — inizia solo dopo ore di normalizzazione manuale, e va rifatto a ogni ondata di dati.

Research.Insight si prende quella parte. Il motore di ingest riconosce la struttura dei file, propone la mappatura delle colonne sullo schema canonico, deduplica, e da lì in poi ogni analisi è a portata di click.

**Cosa NON è:** non è uno strumento di scraping dei social. Parte dagli export che hai già o dalle fonti conformi che colleghi (API Brandwatch, feed RSS, GDELT).

---

## Cosa sa fare

### 1. Ingest che si adatta ai tuoi file

- **Multi-formato**: CSV, Excel, ZIP (anche multi-file), JSON/NDJSON (export Apify TikTok/LinkedIn).
- **Robusto sui file reali**: riconosce gli `.xlsx` travestiti da `.csv`, salta i preamboli di Brandwatch (7-9 righe prima dell'header), gestisce lo schema drift tra scarichi dello stesso attore.
- **Mappatura automatica a cascata**: template salvato → euristica (alias + fuzzy match) → LLM (invocato **solo** se il template manca e restano campi chiave scoperti — niente costi inutili).
- **Wizard di conferma**: per ogni colonna vedi valori d'esempio, confidence e copertura dei campi chiave, con avvisi mirati quando qualcosa va rivisto. Correggi a mano quello che serve.
- **Template riusabili**: il mapping confermato viene salvato per fingerprint dell'header e riusato al prossimo file dello stesso formato.
- **Pulizia automatica**: deduplica le righe identiche, marca i cluster promozionali (stesso autore + stesso testo ≥5 volte), riconosce lo spam. Entrambi filtrabili con un toggle.
- **Veloce**: un batch di 10 file da 22MB si processa in ~19 secondi (anteprima parallela + insert bulk).
- **Pull dalle API Brandwatch**: token personale cifrato, scarico per query e periodo direttamente nel progetto, con reach stimata, follower per piattaforma e interazioni (like, commenti, condivisioni, viste) letti dai campi specifici di ogni social.

### 2. Spazio di lavoro analitico

Il menu segue le domande di chi legge i dati: **Sintesi** · **Sentiment** (una pagina sola con la «bilancia» Negativo/Neutro/Positivo che fa da interruttore) · **Conversazioni** (post rilevanti, risposte, media, promoter e detractor, «Chi parla») · **Temi e brand** · **Report completo**, più **Dati**, **Collegamenti** e **Impostazioni**. La barra dei filtri (periodo, canale, contenuto, account del post) resta la stessa mentre cambi pagina.

Il calcolo avviene **nel browser** da un unico elenco compatto di righe (`GET /projects/{id}/lens/rows`: senza testo, con temi e brand già assegnati dal server): un solo oracolo, cambio di filtro in ~0,3 s. I testi dei post si caricano solo quando apri un pannello.

- **Commenti e account del brand**: i thread di Brandwatch distinguono post e risposte; indichi i tuoi account e puoi mostrare solo i commenti di un post o escludere i tuoi account. La scheda «Risposte» collega ogni commento al post.
- **Chi parla**: età (stima di gruppo) e genere degli autori, solo quando la copertura supera il 15%.
- **Insight deterministici**: al massimo tre frasi per pagina, calcolate dai dati (senza AI), con il link «vedi mention».

Pannelli e calcoli disponibili (alcuni nelle pagine nuove, altri nel codice e nell'API), tutti sui filtri correnti, senza LLM:

- **Volume nel tempo** con **rilevamento picchi** (settimane sopra soglia, sensibilità configurabile, canale trainante).
- **Sentiment nel tempo** ad aree impilate, con evidenza della settimana più critica.
- **Interazioni nel tempo** e **spaccato like/commenti/condivisioni**.
- **Canali** con barra sentiment impilata, **tipi di conversazione**, **top autori** (split positivi/negativi/neutri).
- **Influencer per impatto reale**: punteggio composito 0-100 su follower + interazioni, con pesi regolabili da UI (l'`influencer_score` dei tool commerciali è quasi sempre vuoto).
- **Domini citati**, **tipo di media** (foto/video/carosello/misto/link), **word cloud** colorata per sentiment, **entità** (#hashtag e @menzioni ricorrenti).
- **Geografia e demografia** con gate di copertura: sotto il 15% di dati valorizzati il pannello si nasconde invece di mentire.
- **Fasce d'età degli autori**: stima di cluster inferita (euristica per-canale + voto keyword, costo zero) con affinamento LLM opzionale sui top autori per interazioni.
- **Momentum "Cosa sta cambiando"**: KPI e temi in crescita/calo confrontando la finestra corrente con la precedente.
- **Picchi spiegati**: ogni picco (volume, interazioni, sentiment estremo) mostra il post rappresentativo con link esterno, tema/sottotema, formato e concentrazione ("1 di 2.225 post").

### 3. Indici proprietari

Due numeri di sintesi, calcolati sulle righe filtrate e **completamente configurabili**:

- **Visibilità (0-100)** — media pesata di reach, volume, audience e amplificazione, normalizzate log+min-max per smorzare gli outlier. Se la reach è presente in meno del 15% dei post, il suo peso viene ridistribuito sulle altre componenti e la card lo dichiara.
- **Impatto Reputazionale (−100…+100)** — media del sentiment pesata per risonanza: reach × autorevolezza dell'autore × engagement.

Entrambi mostrano il **delta rispetto al periodo precedente** e un grafico di trend. Dal pannello impostazioni regoli pesi, fallback e sensibilità dei picchi, poi ricalcoli.

### 4. Intelligenza tematica

- **Temi a mano, senza AI**: scrivi i temi con le loro parole chiave, vedi l'anteprima su un campione e salvi; oppure usa **«Scopri temi dai dati»**, che propone temi e sottotemi dalle parole che compaiono insieme (statistica su un campione, ~1 s, mai salvati da soli). Con l'AI accesa puoi anche **generare la tassonomia** sul campione. In entrambi i casi la tassonomia è poi applicata in modo deterministico a tutto il dataset.
- **Breakdown per tema** con volume, sentiment, reach, delta rispetto al periodo precedente, e segnalazione dei temi a bassa diversità (ricorrenza/promo).
- **Drill-down**: dal tema alle mention che lo compongono.
- **Priorità dei temi** (volume × % negative × reach, in quattro quadranti: da presidiare, da monitorare, punti di forza, di nicchia) e **«Temi che viaggiano insieme»** (elenco e matrice di co-occorrenza con il sentiment). Il vecchio grafo a forze dei temi è stato rimosso il 2026-10-30 (componente, endpoint e dipendenza `d3-force`).

### 5. Brand tracciati

Configuri i brand del progetto (nome + keyword) e ottieni:

- un **filtro globale** che riscopre pannelli, temi, "chiedi ai dati" ed export dal punto di vista di un brand;
- un **confronto deterministico** tra brand (share of voice, sentiment, volume) senza passare da un LLM;
- **«Brand più citati»** e un **radar per ogni brand** sui temi (dove parla, dove è positivo, dove è criticato);
- **«Suggerisci dai dati»**: propone i brand dai nomi propri ricorrenti (verificati sulle mention reali, senza AI), accanto a «Suggerisci con AI» che chiede prima conferma di costo.

### 6. Il layer AI (opzionale)

**L'AI è spenta di default per ogni organizzazione** e il tool vive senza: ogni funzione ha un'alternativa deterministica o a basso costo (sentiment a regole, temi e brand dai dati, insight calcolati). Si accende da *Collegamenti → Chiavi dei modelli AI*.

- **Solo chiavi dell'organizzazione**, cifrate; le chiavi in `.env` non valgono mai per un'org. La chiave si **verifica davvero** con gli endpoint gratuiti di elenco dei servizi (esito, credito residuo, errori in italiano) e non si usa se è rifiutata.
- **Provider-agnostico** via **LiteLLM** — Anthropic, OpenAI, Gemini, OpenRouter — con modello selezionabile per funzione; il default si risolve dal servizio con chiave valida.
- **Stima prima di ogni azione**: ogni bottone AI mostra chiamate, token e costo (esatti dove l'input è deterministico, «stima prudente» altrove). **Prezzi inseriti dal proprietario** (con listino indicativo e cambio per precompilare), registro dei **consumi** e **tetto mensile** (avviso o blocco).
- **Funzioni**: insight narrativo (lo stesso testo di Report e PowerPoint, con avviso se i dati sono cambiati dopo la generazione) · *Chiedi ai dati* · «Cosa si dice nel picco» · generazione dei temi · suggerimento brand · mappatura delle colonne dopo l'import · sentiment e stima dell'età.
- **Sentiment gratuito e «maestro e allievo»**: un voto di base a regole (dizionario IT/EN, negazioni, emoji) senza AI; oppure l'AI vota un campione e un piccolo modello lo estende al resto, solo se batte la base di almeno 5 punti.

Con l'AI spenta nessuna chiamata parte e nessun consumo viene registrato: è un invariante coperto da test.

### 7. Output

- **Export CSV / Excel** (Mentions + Summary) sui filtri correnti.
- **Deck PowerPoint** generato con i grafici: sentiment nel tempo, interazioni, canali, domini, tipo media, top influencer, geo/demografia (incluse solo se la copertura è sufficiente). Deterministico, senza LLM.

### 8. Piattaforma

- **Multi-organizzazione** a livello applicativo: ogni progetto appartiene a un'org, con isolamento verificato su ogni endpoint.
- **Autenticazione** email/password con sessioni server-side, verifica, reset password, inviti, ruoli (owner/admin/member).
- **Chiavi LLM per organizzazione**, cifrate, con precedenza sulle variabili d'ambiente.
- **Performance come requisito**: cache LRU su tutti i pannelli, tabelle materializzate (assegnazioni tema, match brand, aggregati giornalieri), indici covering, warmer in background dopo l'import. Su un dataset da 77k mention la riapertura della dashboard costa ~0,07s (da 16,6s) e la sezione Dati ~0,02s.
- **Ops**: fail-fast in produzione se manca configurazione critica, logging JSON strutturato con request-id, endpoint `/health` e `/ready`, CI su GitHub Actions che gira l'intera suite su Postgres reale + migrazioni su DB vergine.

---

## Architettura

### Vista d'insieme

```mermaid
flowchart LR
    U["Utente (browser)"] -->|HTTPS| N["Nginx :5200<br/>SPA + proxy /api"]
    N --> B["Backend FastAPI<br/>ingest, metriche, export, RepTech"]
    S1["File: export Brandwatch,<br/>Sprinklr, Apify (CSV, XLSX, JSON)"] --> B
    S2["Fonti collegate:<br/>API Brandwatch, RSS, GDELT"] --> B
    B -->|SQL| P[("PostgreSQL<br/>mention + tabelle materializzate")]
    B <--> C["Cache LRU in memoria<br/>+ warmer in background"]
    B -.->|solo se l'AI è accesa| L["LiteLLM"]
    L -.-> M["Anthropic, OpenAI,<br/>Gemini, OpenRouter"]
    B --> R["Report: CSV, XLSX,<br/>PPTX, PDF"]
    W["ml-worker (opzionale)<br/>topic model BERTopic"] <-->|coda sul DB| P
```

### Dal file al risultato

```mermaid
flowchart TD
    A["File o fonte"] --> B["Riconoscimento formato<br/>xlsx travestiti, preamboli, JSON"]
    B --> C["Mappatura colonne:<br/>template, euristica, AI su richiesta"]
    C --> D["Wizard di conferma"]
    D --> E["Normalizzazione e pulizia<br/>duplicati, promo, spam"]
    E --> F[("PostgreSQL")]
    F --> G["Tabelle materializzate<br/>temi, brand, aggregati giornalieri"]
    G --> H["Cache e warmer"]
    H --> I["Spazio di lavoro nel browser"]
    I --> J["Report e esportazioni"]
```

### Come si decide se l'AI può partire

```mermaid
flowchart TD
    A["Azione AI richiesta"] --> B{"AI accesa<br/>per l'organizzazione?"}
    B -->|no| X["409: AI spenta<br/>nessuna chiamata"]
    B -->|sì| C{"Chiave valida<br/>dell'organizzazione?"}
    C -->|no| Y["409: nessuna chiave"]
    C -->|sì| D["Stima: chiamate, token, costo"]
    D --> E{"L'utente conferma?"}
    E -->|no| Z["Niente parte"]
    E -->|sì| F{"Tetto mensile<br/>in modalità blocco superato?"}
    F -->|sì| W["409: tetto raggiunto"]
    F -->|no| G["Chiamata al modello"]
    G --> H["Registro dei consumi"]
```

### Spazio di lavoro nel browser

```mermaid
flowchart LR
    A["GET /lens/rows<br/>righe compatte senza testo"] --> B["Filtri e serie<br/>funzioni pure nel browser"]
    B --> C["Sintesi"]
    B --> D["Sentiment"]
    B --> E["Conversazioni"]
    B --> F["Temi e brand"]
    B --> G["Report completo"]
    C & D & E & F --> H["Pannello dei post<br/>POST /lens/posts, testi su richiesta"]
```

Il diagramma modificabile dell'architettura è in [`docs/prodotto/architettura.excalidraw`](docs/prodotto/architettura.excalidraw) (da aprire su excalidraw.com).

### Backend

**Backend** — FastAPI + SQLAlchemy 2.0 + Postgres, Polars per la normalizzazione.

```
backend/app/
├── api/         # route HTTP (progetti, ingest, analytics, temi, ask, auth, org, export…)
├── ingest/      # extract · classify · fingerprint · mapping · normalize · dedup · jsonsrc
├── metrics/     # indici, aggregazioni pure + mirror SQL, temi, brand, scoperta senza AI, sentiment a regole, cache, warmer
├── ai/          # policy, stima e consumi, chiavi, insight · ask · temi · brand · sentiment · età
├── exports/     # csv · excel · pptx
├── security/    # password, token, chiavi cifrate
└── models/      # schema canonico (Mention, Project, Org, …)
```

Principio guida: **le metriche sono funzioni pure** su righe, con un **mirror SQL** verificato byte-identico per i dataset grandi. Il path puro resta l'oracolo, il SQL è l'ottimizzazione.

**Frontend** — React + TypeScript + Vite + Tailwind + shadcn/ui, grafici SVG disegnati a mano (linee, barre, radar, quadranti) e Recharts per i pannelli più vecchi. Sezioni: **Sintesi**, **Sentiment**, **Conversazioni**, **Temi e brand**, **Report completo**, **Dati** (file, mention, arricchimenti), **Collegamenti** (Brandwatch, RSS/GDELT, chiavi AI, brand, account), **Impostazioni**. Titoli in Newsreader, testo con il carattere di sistema.

---

## Avvio

Tutto containerizzato: database, backend e frontend.

```bash
cp .env.example .env      # poi inserisci le chiavi LLM che vuoi usare
docker compose up -d --build
```

- **App** → http://localhost:5200
- **API** → http://localhost:8000 (`/docs` per la reference interattiva, `/health`, `/ready`)

Le migrazioni si applicano da sole all'avvio del backend. Al primo boot serve `ADMIN_EMAIL` e `ADMIN_PASSWORD` in env per creare l'organizzazione iniziale e il suo owner.

> **Porte occupate?** Crea un `docker-compose.override.yml` che rimappa le porte e passalo con `-f docker-compose.yml -f docker-compose.override.yml`.

Dopo modifiche al frontend serve il rebuild del container:
```bash
docker compose up -d --build frontend
```

---

## Configurazione

| Variabile | Cosa fa |
|---|---|
| `DATABASE_URL` | Connessione Postgres |
| `APP_ENV` | `dev` (default) o `prod`. In `prod` l'avvio fallisce se manca configurazione critica |
| `LLM_MODEL` | Modello di default (es. `anthropic/claude-sonnet-4-6`) |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / … | Chiavi provider (fallback: le chiavi per-org configurate da UI hanno precedenza) |
| `APP_ENCRYPTION_KEY` | Cifratura delle chiavi per-org (obbligatoria in prod) |
| `SMTP_HOST` | Invio email reale (in dev: console) |
| `LOG_LEVEL` | Verbosità log |

Le chiavi dei modelli AI si gestiscono da **Collegamenti → Chiavi dei modelli AI**: valgono per l'organizzazione, sono cifrate a riposo, si verificano da sole e l'AI resta spenta finché un amministratore non la accende.

---

## API principali

Tutte le route di progetto sono isolate per organizzazione (un progetto di un'altra org risponde 404, non 403).

| Area | Endpoint |
|---|---|
| Ingest | `POST /projects/{id}/ingest/preview` → `/confirm` |
| Dati | `GET /projects/{id}/mentions` (paginato, `X-Total-Count`) |
| Dashboard | `GET /projects/{id}/analytics/overview` · `summary` · `indices` · `audience` |
| Spazio di lavoro | `GET /projects/{id}/lens/rows` · `POST /lens/posts` · `GET /lens/owners` |
| Pannelli lazy | `wordcloud` · `entities` · `momentum` |
| Picchi | `interaction-peak` · `sentiment-peak` · `peak-summary` |
| Temi | `GET /themes` · `PUT /themes/manual` · `POST /themes/discover` (senza AI) · `POST /themes/generate` (AI) · `GET /themes/{id}/mentions` |
| Brand | `GET /analytics/brand-comparison` · `POST /brands/discover` (senza AI) · `POST /brands/suggest` (AI) · filtro `?brand=` sui pannelli |
| AI | `GET /ai/status` · `PUT /ai/settings` · `POST /projects/{id}/ai/estimate` · `GET/POST /projects/{id}/insight` · `POST /projects/{id}/ask` · `GET /ai/usage/summary` · `GET/PUT /ai/prices` |
| Brandwatch API | `PUT/GET/DELETE /me/brandwatch-token` · `POST /projects/{id}/sources/brandwatch/pull` |
| Arricchimento | `POST /sentiment/rules` (gratis) · `/sentiment/student` · `/sentiment/enrich` · `POST /age/estimate` · `POST /age/refine` (+ `/status`) |
| Export | `GET /projects/{id}/export.csv` · `.xlsx` · `.pptx` |
| Config | `GET/PUT /projects/{id}/index-config` |

---

## Test

```bash
cd backend && pip install -r requirements-dev.txt   # dipendenze di test (l'immagine prod usa solo requirements.txt)
cd backend && pytest -o addopts=""   # ~1.400 test, SQLite in-memory (nessuna chiamata LLM reale)
cd frontend && npx vitest run

# stessa suite su un Postgres usa-e-getta (mai il DB reale)
docker run -d --rm --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
TEST_DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5544/citest pytest -o addopts=""
```

La CI gira l'intera suite **su Postgres** più le migrazioni su un DB vergine: SQLite è permissivo dove Postgres non lo è (GROUP BY, letterali booleani, timezone), quindi lo smoke su Postgres è parte del processo, non un extra.

---

## Note oneste sui dati reali

Osservazioni ricorrenti sugli export veri, che spiegano diverse scelte di design:

- **`reach`, `engagement` e `views` arrivano quasi sempre a zero** dagli export Sprinklr/Brandwatch. Per questo l'impatto si costruisce su **interazioni** (like+commenti+condivisioni) e **follower**, che sono valorizzati molto più spesso; sotto il 15% di copertura l'indice di Visibilità ridistribuisce da solo il peso della reach. Dalle **API Brandwatch**, invece, reach stimata, follower e interazioni arrivano (su un progetto di prova: ~49%, ~81%, ~18% dei post).
- **Geo, genere e lingua hanno copertura parziale** → i pannelli mostrano la "% con dato" e si nascondono sotto il 15%, invece di presentare un campione non rappresentativo come verità.
- **L'età è una stima di cluster**, non un dato anagrafico: il tool lo dichiara nell'interfaccia e distingue visivamente le stime euristiche da quelle affinate con AI.
- I dataset sono **eterogenei**: un export news ha testi da 4-5KB, uno social da 300 caratteri. Le scelte di performance tengono conto di entrambi.

---

## Stato

Interno, in preparazione per l'uso esterno. Il grosso delle funzionalità di analisi è completo (ingest, spazio di lavoro, indici, temi e brand anche senza AI, AI opzionale con stime e consumi, export, multi-tenancy, ops hardening, performance). Sul tavolo restano la fatturazione (billing) e altri connettori di raccolta dati conformi, oltre ad affinamenti continui. La documentazione di prodotto (PRD, SRS, requisiti, audit, percorso di realizzazione) è in `docs/prodotto/`.
