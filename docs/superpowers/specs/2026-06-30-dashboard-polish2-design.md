# Dashboard polish round 2 + copy chiavi LLM — Design

**Data:** 2026-06-30
**Branch:** `dashboard-polish2` (off `main` @ ed91089)

## Goal
Batch di rifiniture Dashboard richieste dall'utente: spaccato sentiment per canale, tema negativo evidente sul "Sentiment nel tempo", pulizia barre ridondanti, tooltip "?" sul grafico Temi, e correzione del testo "Chiavi LLM" (impreciso dopo M5.1).

## Contesto (stato attuale)
- `aggregate.summarize` (PURO) costruisce `channel_breakdown` = `[{channel, volume}]` (~`aggregate.py:60`); `_bucket_sentiment(v)`: `>0.33`→positive, `<-0.33`→negative, in mezzo→neutral, None→unknown (`aggregate.py:6`).
- `sql_summary.channel_breakdown` (SQL, `:91`) = solo volume; parità testata in `test_sql_summary.py::test_channels_authors_posts_parity` (`channel_breakdown(db,conds) == summarize(rows)["channel_breakdown"]`).
- `sql_summary.conversation_types` (`:234`) già fa lo split sentiment con `case(Mention.sentiment>0.33→pos / <-0.33→neg / [-0.33,0.33]&not null→neu)` — **stesso schema di soglie** di `_bucket_sentiment` → pattern da riusare per i canali (parità garantita).
- Frontend: `SentimentOverTime.tsx` (AreaChart stacked pos/neu/neg, 2 ReferenceDot estremi, tooltip già mostra `extremes.{positive,negative}.theme`); `ChannelList.tsx` (barra monocolore `bg-chart` + volume); `ConversationTypes.tsx` (barra monocolore `bg-chart` + barra sentiment + % + totale + interazioni); `themes/ThemeBubble.tsx` (ScatterChart: X=`volume`, Y=`sentiment_score` −1..1, Z=`reach_sum` size 40-400; titolo "Temi: volume × sentiment × reach"); `settings/SettingsPanel.tsx:46` (copy chiavi LLM).
- `InfoHint` ("?" + shadcn Tooltip) già creato nell'ondata dashboard-blocks.

## Decisioni (brainstorming)
1. Sentiment nel tempo: migliora resa + **tema del picco negativo ben visibile** (dato già disponibile, niente LLM).
2. Mention per canale: barra **sentiment impilata** pos/neu/neg + totale, via **canali con split sentiment dal backend**.
3. Tipo conversazione: rimuovi **solo** la barra monocolore volume.
4. ThemeBubble: aggiungi **InfoHint "?"**.
5. Copy chiavi LLM: testo **accurato per-org**.

---

## Componenti

### 1. Backend — sentiment per canale (parità pure==SQL)
- **Pura** (`aggregate.py`, `channel_breakdown` ~`:60`): per ogni canale accumula i bucket via `_bucket_sentiment`: `positive`→pos, `neutral`→neu, `negative`→neg, `unknown`→**saltato**. Shape: `{channel, volume, sentiment: {pos, neu, neg}}` (ints). Ordinamento invariato (`-volume, channel`).
- **SQL** (`sql_summary.channel_breakdown`, `:91`): aggiungi `pos/neg/neu` con lo **stesso `case`** di `conversation_types` (`>0.33`/`<-0.33`/in-mezzo-non-null), `GROUP BY Mention.channel`; assembla in Python `{channel, volume, sentiment:{pos,neu,neg}}`, stesso sort. **Parità byte-identica** garantita dalle soglie condivise.
- **Test**: `test_channels_authors_posts_parity` continua a passare (confronto pure==SQL); aggiungere un'asserzione esplicita che le chiavi `sentiment.{pos,neu,neg}` esistano e i totali pos+neu+neg ≤ volume (gli `unknown` non contano). **Smoke Postgres** (GROUP BY su colonna piana `channel`, `case` su `sentiment` → Postgres-safe).

### 2. Frontend — `api.ts`
- `ChannelPoint` guadagna `sentiment: { pos: number; neu: number; neg: number }`.

### 3. Frontend — `SentimentOverTime.tsx`
- Resa: `<defs>` con 3 `linearGradient` (pos/neu/neg) usati come `fill` delle Area (gradiente verticale, opacità che sfuma); curve `monotone` (già) con `strokeWidth` leggermente maggiore; ReferenceDot estremi più evidenti (raggio + bordo). 
- Tooltip: quando `ws === extremes.negative.week_start`, evidenzia il blocco "▼ Picco negativi · Tema: {extremes.negative.theme}" col colore `text-neg`; per il positivo "▲ Picco positivi · Tema: …" col `text-pos`. (Dati già presenti; nessun nuovo fetch/LLM.)

### 4. Frontend — `ChannelList.tsx`
- Sostituisci la barra monocolore `bg-chart` con una **barra sentiment impilata** (pos/neu/neg) identica nello stile a quella di `ConversationTypes` (`flex h-2 rounded-full bg-muted` con 3 segmenti `bg-pos/bg-neu/bg-neg` proporzionati su `pos+neu+neg`). Tieni a fine riga il **totale** `d.volume`. (La larghezza della barra può restare proporzionale al volume max per dare il colpo d'occhio del volume relativo, riempita con i colori sentiment.)

### 5. Frontend — `ConversationTypes.tsx`
- Rimuovi **solo** la prima barra monocolore (`<span className="h-2 rounded-full bg-chart" .../>`). Lascia invariati: label, totale+share a fine riga, barra sentiment, riga %, riga interazioni.

### 6. Frontend — `themes/ThemeBubble.tsx`
- Header: `<CardTitle className="flex items-center gap-1.5 …">Temi: volume × sentiment × reach <InfoHint text="…" /></CardTitle>`.
- Testo InfoHint: *"Ogni bolla è un tema. Orizzontale = volume (n. menzioni); verticale = sentiment medio (−1 negativo … +1 positivo); dimensione = reach totale. In alto a destra: temi molto discussi e positivi; in basso: negativi."*

### 7. Frontend — `settings/SettingsPanel.tsx`
- Sostituisci il testo a riga 46 con: *"Le chiavi sono cifrate e valgono per la tua organizzazione; hanno precedenza su quelle in `.env`. Possono gestirle solo admin/owner. Il modello si sceglie per funzione (Report/Temi/Ask)."*

## Data flow
`GET /analytics/summary` → `channel_breakdown` ora con `sentiment` → `ChannelList` (barra sentiment). Gli altri punti sono frontend-only (dati già presenti).

## Error handling / edge cases
- Canale con sentiment tutti `unknown` → `sentiment:{0,0,0}` → barra vuota su `bg-muted` (nessuna divisione per zero: usare `pos+neu+neg || 1`).
- Parità pure==SQL preservata (stesse soglie). `unknown` (sentiment None) escluso da entrambi.
- ThemeBubble/copy/SentimentOverTime: nessun dato nuovo, solo presentazione.

## Testing
- Backend: parità `channel_breakdown` pure==SQL (test esistente) + asserzione chiavi `sentiment` + smoke Postgres reale (throwaway :5544, MAI il DB reale).
- Frontend: niente component-test (no jsdom). Verifica = `npm run build` (tsc: nuova prop `ChannelPoint.sentiment`, nuovi componenti/testi) + e2e live. Nessuna nuova logica pura separata da testare (le barre/gradienti sono presentazione).

## Scope
**In:** sentiment per canale (backend pura+SQL+parità+smoke); SentimentOverTime (gradiente + tema negativo evidente); ChannelList (barra sentiment + totale); ConversationTypes (rimuovi barra monocolore); ThemeBubble (InfoHint); SettingsPanel (copy per-org).
**Fuori:** GAP default-model (separato); nuovi grafici/drill-down; "cosa si dice" LLM sul sentiment; cambi alle metriche esistenti.

## Open questions
Nessuna (risolte in brainstorming).
