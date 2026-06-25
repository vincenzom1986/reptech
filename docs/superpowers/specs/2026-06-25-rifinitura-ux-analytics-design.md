# Rifinitura UX/analytics (feedback test utente)

**Data:** 2026-06-25
**Branch previsto:** `rifinitura-ux-analytics` (off `main` @ `f602583`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Dopo un test dell'app, l'utente ha dato 7 feedback. Questa onda li raccoglie in una **rifinitura UX/analytics** coerente: più chiarezza in-app + due ritocchi analitici. Tutto incrementale, nessun ridisegno strutturale.

**In scope (i 7 punti):**
1. "Conferma e importa" **in alto** nello step Mappatura (oggi è in fondo).
2. Word cloud **a forma di nuvola** (layout reale, libreria `d3-cloud`).
3. Etichetta **"Altro"** del selettore modello resa chiara.
4. Testo d'aiuto su **come scegliere il modello**.
5. Su Volume/Visibilità/Impatto Reputazionale: evidenziare **max/min** + per ogni **picco** il **tema** che lo ha guidato.
6. KPI sentiment: oltre a **Positivi** anche **Neutri** e **Negativi**.
7. Spiegare in-app **come si deriva "Interazioni"** (tooltip).

**Fuori scope:** ridisegni più ampi della Dashboard; M5 (auth/multi-tenant/billing); modifiche al motore temi/indici oltre a quanto serve per il tema-del-picco.

**Decisioni (brainstorm):** word cloud con **d3-cloud**; tema del picco da **tassonomia se presente, altrimenti parola-chiave**; #6 come **tre KPI separati** (Pos/Neu/Neg); #5 il tema mostrato **accanto al picco** (non sul grafico).

## 2. Gruppo A — Chiarezza in-app (solo frontend)

- **#1 — Conferma in alto** (`components/MappingReview.tsx`): la barra con conteggio file + bottone **"Conferma e importa"** si sposta **in cima** allo step Mappatura (sopra le card dei file). Nessun cambio di logica (`handleConfirm` invariato).
- **#6 — KPI Pos/Neu/Neg** (`components/dashboard/Dashboard.tsx`): al posto del solo KPI "Positivi" → tre KPI **Positivi / Neutri / Negativi** (da `summary.sentiment_breakdown.positive/neutral/negative`), colorati con i token `--pos`/`--muted-foreground`/`--neg`. Riga KPI finale: Mentions · Reach totale · Interazioni · Positivi · Neutri · Negativi.
- **#3 — Etichetta "Altro"** (`components/ai/ModelSelect.tsx`): l'`<option value={OTHER}>` diventa **"Altro (id modello personalizzato)…"**; il placeholder del campo libero resta esplicito.
- **#4 — Aiuto scelta modello** (`components/ai/ModelSelect.tsx`): una riga d'aiuto (caption `text-xs text-muted-foreground`) sotto il selettore: *"Più in alto = qualità migliore, più in basso = più economico. La chiave del provider si imposta in Impostazioni."* Esposta da `ModelSelect` (o da un piccolo componente affiancato) così appare ovunque si scelga il modello (Insight, Temi, Chiedi-ai-dati).
- **#7 — Tooltip Interazioni** (`components/dashboard/Dashboard.tsx` + caption nel pannello Tipi): icona "ⓘ" con tooltip (primitivo `components/ui/tooltip` esistente) sul KPI **Interazioni**: *"Somma di like + commenti + condivisioni quando presenti nei dati; altrimenti il campo «engagement» dell'export."*

## 3. Gruppo B — Word cloud a nuvola (#2)

- Nuova dipendenza frontend **`d3-cloud`** (+ `@types/d3-cloud` se serve). Solo il layout (non tutto d3).
- Riscrittura di `components/dashboard/WordCloud.tsx`: il layout a spirale di `d3-cloud` calcola posizione/rotazione di ogni termine (dimensione font proporzionale a `count`, come oggi); render in un **`<svg>`** con i termini come `<text>` (selezionabili/accessibili), **colore per sentiment** invariato (token `--pos/--neg/--muted-foreground`). Il calcolo del layout avviene in `useMemo`/effetto sui `terms` (dimensioni del contenitore fisse/responsive). Resta **lazy** come ora (la word cloud è caricata on-demand).
- Empty/loading state invariati.

## 4. Gruppo C — Max/min + tema del picco (#5)

### 4.1 Max/min (solo frontend, dai dati già presenti)
- **Volume nel tempo** (`components/dashboard/VolumePeaks.tsx`): evidenzia la settimana di **massimo** e **minimo** volume (pallino + etichetta data/valore) calcolati da `weekly_trend` lato client.
- **Indice di Visibilità** e **Impatto Reputazionale** (`components/dashboard/IndexCard.tsx`): evidenzia i punti **max/min** della rispettiva `series` (già fornita da `/analytics/indices`), con pallino + etichetta. Helper puro condiviso `lib/extrema.ts` (`minMax(points, key) -> {min, max}`), testato.

### 4.2 Tema del picco (backend, deterministico, no LLM)
- Ogni elemento di `peaks` (oggi `{label, week_start, week_end, volume, pct_vs_baseline, top_channel}`) guadagna **`top_theme: str | None`**.
- Calcolo (nuovo helper in **`app/metrics/sql_summary.py`**, perché serve l'accesso al DB; le funzioni pure `assign_themes`/`word_cloud` restano pure e vengono solo richiamate): per le **≤3 settimane di picco** già individuate, si recuperano le righe di quella settimana (colonne minime: `published_at`, `text`, `sentiment`) con **una query mirata** (filtro `published_at` sui soli intervalli `[week_start, week_start+6]` delle settimane di picco → costo trascurabile) e:
  - se il progetto ha una **tassonomia** (`_latest_taxonomy(db, project_id).themes`): `assign_themes(week_rows, taxonomy)` → il **tema con più mention assegnate** quella settimana → `top_theme` = nome del tema;
  - **altrimenti** (nessuna tassonomia): `word_cloud(week_rows, top_n=1)` → il **termine** più rilevante → `top_theme` = quella parola;
  - se nessuno dei due produce nulla → `top_theme = None`.
- Integrazione: `sql_summary` (che già produce `peaks` via `temporal`) arricchisce i picchi con `top_theme` dopo averli calcolati. Il resto del path summary resta invariato (e veloce: l'arricchimento tocca solo le settimane di picco).
- Frontend (`VolumePeaks.tsx`): accanto a ogni picco mostro il `top_theme` (chip/testo), quando presente.

## 5. Testing

- **Frontend vitest:** `Dashboard` KPI pos/neu/neg (3 valori da `sentiment_breakdown`); `lib/extrema` (min/max su serie, casi 0/1 punto); URL/label "Altro" non rompe i test esistenti del ModelSelect; build pulita (incl. nuova dep d3-cloud che deve compilare con tsc strict).
- **Backend pytest:** `top_theme` del picco — (a) con tassonomia → tema dominante della settimana di picco; (b) senza tassonomia → fallback parola-chiave; (c) settimana senza match → `None`. Parità: i campi esistenti dei picchi (`label/week_start/week_end/volume/pct_vs_baseline/top_channel`) restano invariati (i test esistenti su `detect_peaks`/summary restano verdi); `top_theme` è puramente additivo.
- **e2e Playwright (manuale):** word cloud renderizzata a nuvola (svg, termini ruotati, colori sentiment); KPI Positivi/Neutri/Negativi visibili; tooltip Interazioni; "Conferma e importa" in alto nel wizard; sui grafici Volume/Visibilità/Impatto i marker max/min; picchi con il tema accanto (su project 3 con tassonomia generata).

## 6. Note di metodo / rischi

- **#5 backend**: l'arricchimento del tema rilegge le righe delle sole settimane di picco (≤3) → non compromette il guadagno di performance dell'onda #4 (la summary resta ~pochi secondi). Deterministico, nessun LLM.
- **`top_theme` additivo**: nessun campo esistente cambia → nessuna regressione sull'output JSON salvo l'aggiunta della chiave; il frontend lo usa difensivamente (mostra il tema solo se presente).
- **d3-cloud**: aumenta il bundle (già >500KB, warning noto); accettato per il valore richiesto. La word cloud resta lazy.
- **Accessibilità**: i termini della nuvola restano testo `<text>` in SVG (selezionabili), non immagine/canvas.
- **Coerenza colori**: i KPI sentiment e la nuvola usano i token esistenti `--pos/--neg/--muted-foreground` (nessun nuovo colore).

## 7. Riuso esistente

- `assign_themes`/`theme_breakdown` (`app/metrics/themes.py`), `word_cloud` (`app/metrics/insights.py`), `_latest_taxonomy` (`app/api/themes.py`) → tema del picco.
- `sql_summary`/`temporal`/peaks (`app/metrics/sql_summary.py`) → punto d'integrazione di `top_theme`.
- `ModelSelect`/`useModelSelect` (`components/ai/`), KPI/`Dashboard`, `WordCloud`, `VolumePeaks`, `IndexCard`, `MappingReview`, primitivo `tooltip` → modifiche frontend.
- token CSS `--pos/--neg/--muted-foreground` → colori sentiment.
