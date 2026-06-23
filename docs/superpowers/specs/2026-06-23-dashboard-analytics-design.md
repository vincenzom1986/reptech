# Research.Insight — Dashboard Analytics "stile Brandwatch" (prima ondata)

- **Data:** 2026-06-23
- **Stato:** Approvato (direzione validata in brainstorming a partire da screenshot Brandwatch forniti dall'utente)
- **Milestone:** Dashboard Analytics D2 — arricchimento della Dashboard con pannelli analitici da social listening
- **Base di partenza:** branch `dashboard-analytics` (off `redesign-d1` @372bfbb, che include M1–M4 + Redesign D1). Backend **+** frontend.

---

## 1. Obiettivo e confini

### 1.1 Obiettivo
L'utente vuole che la Dashboard offra, come **output principale**, gli stessi tipi di analisi di un tool maturo di social listening (riferimento: Brandwatch). Questa milestone aggiunge una **prima ondata** di pannelli ad alta fattibilità sui dati già presenti, più un **fix di performance** abilitante.

### 1.2 In scope (prima ondata)
1. **Fix performance `_fetch_rows`** (abilitante): caricare solo le colonne servite, non l'intera entità ORM (oggi carica anche `raw` JSON → timeout/500 sui dataset 32–57k mention).
2. **Volume + Rilevamento picchi** ("Iris-like"): volume settimanale con i picchi annotati (intervallo, % sopra baseline, canale trainante).
3. **Sentiment nel tempo**: conteggi settimanali pos/neg(/neu) a linee (la torta sentiment resta).
4. **Top autori arricchita**: split POS/NEG/NEU per autore + reach medio + engagement medio.
5. **Word cloud**: termini più frequenti dal testo, colorati per sentiment medio, emoji incluse (endpoint separato, caricamento lazy).
6. **Canali**: lista classificata stile Brandwatch (i dati esistono già in `channel_breakdown`).

### 1.3 Rimandato (seconda ondata)
- **Ruota dei topic** (sunburst gerarchico): richiede query/categorie o topic modeling/LLM — non disponibile dai dati attuali.
- **Engagement: Earned** (Post originale vs Commento/Reply): manca un campo "tipo post" nello schema canonico; da recuperare dal `raw` o con un nuovo campo + re-ingest.

### 1.4 Confini
- **Nessuna nuova tabella/migrazione**: tutto on-the-fly sulle righe filtrate, come M3.
- **Nessuna chiamata LLM**: tutte le nuove analisi sono funzioni pure deterministiche.
- Scoped per `project_id`; filtri `from/to/channel` riusano il flusso esistente.
- Layer LLM, ingest, export: invariati.

---

## 2. Architettura

- **Backend** — nuovo modulo `backend/app/metrics/insights.py` con funzioni **pure** (input: `rows: list[dict]`, output: dict/list serializzabili), testabili in isolamento:
  - `detect_peaks(weekly: list[dict], k: float = 2.0, top_n: int = 3) -> list[dict]`
  - `sentiment_over_time(rows: list[dict], bucket: str = "week") -> list[dict]`
  - `weekly_volume(rows: list[dict]) -> list[dict]` (bucketing settimanale riusato da volume e picchi)
  - `word_cloud(rows: list[dict], top_n: int = 80) -> list[dict]`
  - estensione dell'aggregazione autori (in `aggregate.py` o `insights.py`): `enriched_top_authors(rows, top_n) -> list[dict]`
- **API** (`backend/app/api/analytics.py`):
  - `GET /projects/{id}/analytics/summary` **esteso**: aggiunge `weekly_trend`, `peaks`, `sentiment_over_time`, e arricchisce `top_authors`. Un solo fetch di righe.
  - **Nuovo** `GET /projects/{id}/analytics/wordcloud` (stessi filtri): la word cloud è la parte più pesante (tokenizza tutto il testo) → endpoint separato così la Dashboard renderizza il resto subito e la nuvola arriva in lazy.
  - `_fetch_rows` ottimizzato (vedi §3).
- **Frontend** (`frontend/src/components/dashboard/`): nuovi componenti sui primitivi del redesign (`Card`, Recharts tematizzati): `VolumePeaks`, `SentimentOverTime`, `TopAuthorsTable`, `ChannelList`, `WordCloud`. La `Dashboard` riorganizza il layout (indici + KPI in cima, poi i pannelli ricchi). `api.ts` aggiunge i nuovi tipi e la funzione `getWordCloud`.

---

## 3. Fix performance `_fetch_rows`

Oggi: `select(Mention)` materializza l'intera entità (incluso `raw` JSON, spesso enorme) per ogni riga, poi ne estrae `_MENTION_COLUMNS`. Su ~57k mention questo causa il 500/timeout osservato.

Cambio: select esplicito delle sole colonne in `_MENTION_COLUMNS` (Core row select), mappato a dict — `raw` non viene mai caricato. Stessa firma e stesso output (`list[dict]`), quindi `summarize`/`indices` e i nuovi calcoli non cambiano contratto. Aggiungere un test che verifica il parity dell'output del fetch ottimizzato su un set noto e che `raw` non è tra le chiavi.

---

## 4. Definizione dei pannelli

### 4.1 Volume + Picchi (hero)
- **Bucketing**: settimanale (lunedì–domenica, ISO week). `weekly_volume` produce `[{week_start, volume}]` ordinato.
- **Picchi** (`detect_peaks`): baseline = **mediana** dei volumi settimanali; una settimana è picco se `volume ≥ baseline × k` (default `k=2.0`) **ed** è massimo locale (≥ vicini). Si selezionano i **top `top_n`=3** per ampiezza (% sopra baseline), etichettati A/B/C in ordine cronologico.
  - Per ogni picco: `{label, week_start, week_end, volume, pct_vs_baseline, top_channel}` dove `pct_vs_baseline = round((volume - baseline)/baseline * 100)` e `top_channel` = canale con più mention in quella settimana.
  - Edge: <3 settimane di dati → nessun picco (lista vuota); baseline 0 → nessun picco.
- **Frontend** `VolumePeaks`: line/area chart Recharts (`hsl(var(--chart))`) con marker A/B/C sui picchi + card laterali (intervallo, freccia ↑% , canale trainante).

### 4.2 Sentiment + Sentiment nel tempo
- La torta sentiment resta (riusa `sentiment_breakdown`).
- `sentiment_over_time`: per settimana, conteggi `{week_start, positive, negative, neutral}`. La classificazione pos/neu/neg **riusa esattamente** le soglie di `_bucket_sentiment` (`>0.33` / `<-0.33`) già usate da `summarize`, per coerenza con la torta. Frontend: linee pos (`--pos`) / neg (`--neg`); neutro (`--neu`) opzionale, attivo di default.

### 4.3 Top autori arricchita
- `enriched_top_authors`: per autore (`author_handle` non nullo) → `{author_handle, channel, mentions, pos, neg, neu, reach_avg, engagement_avg}`.
  - `channel` = canale prevalente dell'autore; `reach_avg`/`engagement_avg` = medie sulle mention dell'autore (arrotondate).
  - Ordinamento di default: per `neg` decrescente (come Brandwatch), poi `mentions`. `top_n` default 10.
- **Frontend** `TopAuthorsTable`: tabella nei primitivi; colonne Autore · Canale · Mentions (con sotto-conteggi POS/NEG/NEU colorati) · Reach medio · Engagement medio. Ordinabile per colonna lato client.

### 4.4 Word cloud
- `word_cloud`: tokenizza `text` (lowercase; rimuove URL, menzioni `@`, `#` iniziale degli hashtag mantenendo la parola, punteggiatura), scarta stopword **IT + EN** (lista curata nel modulo) e token < 3 caratteri, conta le frequenze, prende i **top `top_n`=80**. Per ogni termine: `{term, count, sentiment}` con `sentiment` = media del sentiment delle mention che lo contengono, bucketizzata a `positive|neutral|negative` per il colore **con le stesse soglie di `_bucket_sentiment`**. Le **emoji** sono incluse come token a sé (non filtrate).
- **Frontend** `WordCloud`: layout a nuvola **custom leggero** (flex/inline, `font-size` ∝ frequenza, colore = sentiment via `--pos/--neu/--neg`) — default **senza nuove dipendenze**; una libreria si introduce solo se il layout custom non basta, e in tal caso va documentata. Caricamento lazy via `getWordCloud` (stati skeleton/empty).

### 4.5 Canali
- Lista classificata da `channel_breakdown` (canale + volume, ordinati). Frontend `ChannelList` in una `Card`. Il grafico a barre attuale può restare o essere sostituito dalla lista (decisione di layout in implementazione).

---

## 5. Layout della Dashboard (riorganizzazione)
Un'unica schermata coerente:
1. **KPI strip** + **2 card indici proprietari** (Visibilità, Impatto Reputazionale) — restano in cima (differenziatore).
2. **Volume + Picchi** a tutta larghezza (hero).
3. **Sentiment** (torta) + **Sentiment nel tempo** (linee).
4. **Canali** (lista) + **Top autori** (tabella arricchita).
5. **Word cloud** (lazy).
6. **Impostazioni indici** resta accessibile (in fondo o invariata).
Stati empty/loading curati (Skeleton) come nel redesign D1.

---

## 6. Performance
- Il fix §3 è il prerequisito: dopo, `summary` esteso resta on-the-fly su righe leggere.
- La word cloud è l'operazione più costosa (tokenizzazione di tutto il testo): endpoint separato + lazy load; `top_n` limitato; nessun caricamento di `raw`.
- Nessuna regressione attesa sui dataset piccoli; sui grandi (32–57k) la Dashboard diventa utilizzabile per la prima volta.

---

## 7. Testing
- **Backend `pytest`** (SQLite in-memory, nessun LLM): unit test puri per `detect_peaks` (serie sintetica con/ senza picchi, soglia, <3 settimane), `sentiment_over_time` (bucketing e conteggi), `weekly_volume`, `word_cloud` (stopword IT/EN, min length, sentiment coloring, emoji), `enriched_top_authors` (split pos/neg/neu, medie, ordinamento). Test di parity per `_fetch_rows` ottimizzato (stesso output, niente `raw`). Test API: `summary` esteso espone i nuovi campi; `wordcloud` risponde e rispetta i filtri.
- **Frontend `vitest`**: la suite esistente resta verde; eventuali helper puri (es. formattazione % picco, ordinamento tabella) ottengono un test.
- **e2e Playwright** (porte ≠ 5173): la Dashboard mostra i nuovi pannelli con dati reali; verifica su un dataset grande che non vada in timeout (fix §3). Screenshot.

---

## 8. Criteri di completamento (Definition of Done)
1. `_fetch_rows` ottimizzato; `/analytics/summary` non va più in 500/timeout sul progetto ~57k.
2. `summary` esteso con `weekly_trend`, `peaks`, `sentiment_over_time`, `top_authors` arricchiti; nuovo `/analytics/wordcloud`.
3. Dashboard riorganizzata: indici+KPI in cima, poi Volume+Picchi, Sentiment+Sentiment-nel-tempo, Canali+Top autori, Word cloud — con empty/loading.
4. Funzioni pure coperte da unit test; backend e frontend verdi; nessuna nuova tabella/migrazione; nessuna chiamata LLM.
5. e2e verificata su dataset grande con screenshot.

---

## 9. Default decisi (modificabili)
- Picchi: bucket **settimanale**, soglia **k=2.0**, **top 3**, etichette A/B/C.
- Word cloud: **emoji incluse**, stopword IT+EN, top ~80.
- Colonna autori: **"Engagement medio"** (etichetta onesta) invece di "Impatto" alla Brandwatch.

## 10. Self-review (in fase di design)
- **Scope:** prima ondata coerente (pannelli ad alta fattibilità + fix perf). Ruota topic / engagement-earned esplicitamente rimandati. ✅
- **Niente nuove tabelle / niente LLM:** tutto on-the-fly e deterministico. ✅
- **Rischi:** word cloud costosa → mitigata da endpoint separato/lazy + top_n; eventuale dipendenza frontend per il layout nuvola da documentare. Qualità tokenizzazione IT/EN (stopword) → lista curata e testata. Definizione "picco" semplice e trasparente (mediana×k) anziché statistica complessa: accettabile e spiegabile.
