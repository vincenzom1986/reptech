# Research.Insight — Redesign cut-2 (Dati/Report) + soglia picchi configurabile

- **Data:** 2026-06-23
- **Stato:** Approvato (brainstorming con l'utente)
- **Milestone:** Redesign cut-2 — restyle di dettaglio di Dati/Report + wizard di mapping guidato; piccolo tuning: soglia picchi configurabile.
- **Base di partenza:** branch `redesign-cut2` (off `main` @5c6352f, che include M1–M4 + Redesign D1 + Dashboard Analytics D2).

---

## 1. Obiettivo e confini

### 1.1 Obiettivo
In D1 i tab **Dati** e **Report** hanno ricevuto solo un "light pass" (Card/Button). Questo taglio porta la **cura di dettaglio**, con al centro un **wizard di mapping guidato** che rende l'import comprensibile anche a un non-tecnico (il pezzo più rivedibile dell'app). Aggiunge inoltre un piccolo tuning: **soglia dei picchi configurabile** per progetto.

### 1.2 In scope
1. **Wizard di mapping guidato** (riscrittura di `MappingReview`): stepper, card per file con stato, valori d'esempio per colonna, confidence come chip colorato, copertura dei campi chiave, riepilogo pre-conferma, esito restilizzato.
2. **Restyle dettaglio Dati:** `UploadPanel` (drag-&-drop nativo + lista file scelti), `MentionsTable` (sentiment come chip, leggibilità, header sticky, empty state).
3. **Restyle dettaglio Report:** `InsightPanel` (sezioni come blocchi con gerarchia tipografica, citazioni evidenziate, loading/empty curati), `ExportPanel` (card più chiara).
4. **Soglia picchi configurabile:** `peak_sensitivity` nella config indici (default 2.0), controllo in *Impostazioni indici*, `detect_peaks` usa il k dalla config.

### 1.3 Fuori scope (confermato dall'utente)
- Code-split del bundle; guardia anti-doppio-click su ProjectSwitcher; ottimizzazione SQL della summary (refactor backend dedicato, rimandato).
- Analytics 2ª ondata (ruota topic, engagement-earned). Dark mode, mobile spinto.
- **Nessuna nuova dipendenza pesante**: drag-&-drop con API HTML5 native, nessuna libreria di upload/wizard.

### 1.4 Vincoli
- Quasi tutto **frontend** (il payload del preview basta già: vedi §3). Unico tocco backend = soglia picchi (§6).
- **Niente cambi al flusso/dati di ingest**: stesse API `preview`/`confirm`, stessi `ConfirmFileItem` (`{dataset_id, mapping, source_tool}`). Il wizard cambia solo presentazione e UX della stessa mappatura.
- Primitivi del design system D1 (shadcn/ui, token Violet, `@/` alias). TypeScript strict; vitest verde + build pulita; backend pytest invariato salvo i nuovi test sul k.

---

## 2. Architettura (file)
- **Frontend — wizard** (`src/components/ingest/`, nuova cartella): scomporre `MappingReview` (oggi monolitico) in:
  - `MappingWizard.tsx` — orchestratore: stato `maps`, step mappatura/esito, riepilogo, confirm.
  - `FileMappingCard.tsx` — una card per file: header (filename, granularità, chip stato), tabella colonne, copertura campi chiave, warning.
  - `ColumnRow.tsx` — riga colonna: nome + valore d'esempio + Select campo + chip confidence + badge fonte.
  - `coverage.ts` (+ test) — helper puro: dato il mapping di un file → quali campi chiave sono coperti.
  - `confidence.ts` (+ test) — helper puro: `confidence: number → {label, tone}` (alta/media/bassa → verde/ambra/grigio).
  - `MappingReview.tsx` resta come thin wrapper che monta `MappingWizard` (per non rompere l'import in `App.tsx`), oppure `App.tsx` importa direttamente `MappingWizard` (decisione di plan).
- **Frontend — Dati/Report**: restyle di `UploadPanel.tsx`, `MentionsTable.tsx`, `report/InsightPanel.tsx`, `report/ExportPanel.tsx` (stesse props/firme).
- **Frontend — impostazioni**: `dashboard/IndexSettings.tsx` aggiunge il controllo sensibilità; `api.ts` `IndexConfigData` aggiunge `peak_sensitivity`.
- **Backend — soglia picchi**: `app/metrics/indices.py` `DEFAULT_INDEX_CONFIG` += `peak_sensitivity: 2.0`; `app/api/analytics.py` summary legge la config e passa il k a `detect_peaks`; `_validate_config` accetta/valida `peak_sensitivity`.

---

## 3. Dati già disponibili (nessun backend per il wizard)
Il preview (`previewIngest`) ritorna per ogni file un `FilePreview` con:
- `proposed_mapping: ColumnProposal[]` dove `ColumnProposal = {column, canonical_field: string|null, confidence: number, source: string}`,
- `sample_rows: Record<string, unknown>[]` (fino a 5 righe d'esempio, chiavi = nomi colonna),
- `granularity`, `will_skip`, `warnings`, `source_tool`.
I **valori d'esempio per colonna** si leggono da `sample_rows` (es. il primo non-vuoto tra le righe). Quindi il wizard arricchito è **frontend-only**.

---

## 4. Wizard di mapping (dettaglio UX)
- **Stepper** (2 step): *Mappatura* (attivo) → *Esito*. Semplice indicatore in alto, non un router.
- **Per ogni file una `Card`**:
  - Header: `filename` (mono), badge `granularity`, **chip stato**: "✓ pronto" (tutti i campi chiave coperti), "⚠ da rivedere" (manca un campo chiave o ci sono colonne low-confidence non mappate), "saltato" (`will_skip`).
  - Se `will_skip`: mostra i `warnings` e nessuna tabella (come ora), con stato "saltato".
  - Altrimenti, tabella colonne (`ColumnRow`): **colonna** (mono) · **valore d'esempio** (testo troncato dal `sample_rows`) · **Select** shadcn del campo canonico (opzioni da `getSchemaFields`, prima opzione "(ignora)") · **chip confidence** (verde ≥0.8, ambra 0.5–0.8, grigio <0.5 o assente) · **badge fonte**. Colonne mappate a "(ignora)" leggermente attenuate.
  - **Copertura campi chiave** sotto la tabella: per i campi `["published_at","text","channel","author_handle","sentiment"]` mostra coperto/mancante (es. "data ✓ · testo ✓ · canale ✓ · autore ✗ · sentiment ✓"). I mancanti in ambra.
- **Riepilogo globale** prima del bottone: "N file · X saltati · campi chiave coperti su tutti i file: sì/no". Bottone **"Conferma e importa"** (disabilitato durante la chiamata).
- **Step Esito**: per ogni file una riga/card con `status`, `rows_ok/rows_total`, `rows_skipped`; bottone "Chiudi" → `onDone`. Stesso `IngestResultItem` di oggi.
- **Errore**: invariato nel comportamento (mostra `text-destructive`).

I **campi chiave** sono una costante frontend (`RECOMMENDED_FIELDS`), non un cambio di schema. La logica "coperto?" = esiste una colonna mappata a quel campo nel file.

---

## 5. Restyle Dati/Report (dettaglio)
- **UploadPanel:** zona **drag-&-drop** nativa (`onDragOver`/`onDrop`, evidenziazione al hover) che accetta gli stessi formati (`.csv,.tsv,.xlsx,.zip`); il file picker resta come fallback ("oppure sfoglia"). **Lista dei file scelti** con nome + dimensione (`file.size` formattata) + rimozione singola. Stato "Analisi…" sul bottone. Stessa `previewIngest`/`onPreview`.
- **MentionsTable:** **sentiment come chip colorato** — un helper puro frontend `sentimentTone(value: number|null)` con le stesse soglie di `_bucket_sentiment` (`>0.33` → pos verde, `<-0.33` → neg rosso, altrimenti neu grigio; `null` → n/d) restituisce il tono; il chip mostra l'etichetta. Testo troncato con `title` per il full, header con sfondo `bg-muted/40` sticky, **empty state** ("Nessuna mention ancora"). Stessi dati (`listMentions`). (`sentimentTone` ottiene un test vitest.)
- **InsightPanel:** sezioni Temi/Anomalie/Raccomandazioni come **blocchi** con titolo, ognuno con elenco curato; le **citazioni/evidence** in stile quote (bordo sinistro, `text-muted-foreground`); riassunto in evidenza; `caveats` come nota. Loading con testo/disabilitato (già c'è), empty curato. Stesso `generateInsight`/`getInsight`.
- **ExportPanel:** card "Esporta" con icone (lucide), descrizione breve dei due formati, bottoni `Button asChild` come oggi (Excel default, CSV outline). Stesso `exportUrl`.

---

## 6. Soglia picchi configurabile
- **Config:** `DEFAULT_INDEX_CONFIG` aggiunge `"peak_sensitivity": 2.0`. `_validate_config`: se presente, `peak_sensitivity` dev'essere un numero `> 0` (altrimenti 422); se assente, default 2.0 (retro-compatibile con config esistenti).
- **Summary:** `analytics_summary` legge la config del progetto (`_get_or_seed_config`) e chiama `detect_peaks(rows, k=config.get("peak_sensitivity", 2.0))`. (È l'unico punto in cui summary legge la config; `indices` già lo fa.)
- **Frontend:** `IndexConfigData` aggiunge `peak_sensitivity: number`. In **Impostazioni indici** un controllo "Sensibilità picchi" con 3 opzioni → **Bassa = 3.0**, **Media = 2.0**, **Alta = 1.5** (mappa label↔valore; mostra l'opzione corrispondente al valore corrente, con fallback "Media"). Salvataggio tramite l'esistente `updateIndexConfig` + `onSaved` (che già rifà il fetch della Dashboard, ricalcolando i picchi).
- Nessuna nuova tabella/endpoint: si riusa `index-config` GET/PUT.

---

## 7. Testing
- **Frontend `vitest`:** helper puri `coverage` (campi coperti dato un mapping) e `confidence` (numero→tono). La suite esistente resta verde. Niente test di rendering pesanti (gate = build + vitest verdi).
- **Backend `pytest`:** `detect_peaks` con `k` esplicito (già coperto); nuovo test che `analytics_summary` rispetti `peak_sensitivity` dalla config (k basso → più picchi; k alto → meno/zero) e che `_validate_config` rifiuti `peak_sensitivity` non valido. Config retro-compatibile (assente → 2.0).
- **Build:** `npm run build` pulito.
- **e2e Playwright (≠5173):** wizard mostra valori d'esempio + confidence colorata + copertura; drag-&-drop accetta un file; import end-to-end funziona; Report restilizzato; sensibilità picchi cambiabile da Impostazioni. Screenshot.

---

## 8. Criteri di completamento (Definition of Done)
1. Wizard guidato funzionante (stato, valori d'esempio, confidence chip, copertura campi chiave, riepilogo, esito) — stessa API `confirm`, nessuna regressione d'import.
2. Dati (`UploadPanel` drag-&-drop + lista file; `MentionsTable` leggibile) e Report (`InsightPanel`/`ExportPanel`) restilizzati.
3. Soglia picchi configurabile da Impostazioni indici, persistita in config, applicata da `detect_peaks` via summary.
4. vitest + build verdi; backend pytest verde (con i nuovi test k); nessuna nuova dipendenza pesante.
5. e2e verificata con screenshot.

---

## 9. Self-review (in fase di design)
- **Scope:** taglio coerente (cura di dettaglio Dati/Report + wizard) + un tuning piccolo (k). SQL-opt/code-split/guard esplicitamente fuori. ✅
- **Frontend-first:** il wizard arricchito non richiede backend (i `sample_rows` ci sono già). L'unico backend è il k (campo JSON in config, niente migrazioni). ✅
- **Niente regressioni d'import:** `ConfirmFileItem` e le API restano identiche; il wizard cambia solo presentazione. ✅
- **Decisioni confermate:** campi chiave = data/testo/canale/autore/sentiment; Bassa/Media/Alta = k 3/2/1.5; drag-&-drop nativo senza dipendenze.
- **Rischi:** scomposizione di `MappingReview` in più file → mantenere le firme dei dati identiche; copertura "campo chiave" è euristica di comodo (non blocca l'import, solo informa). Accettabile.
