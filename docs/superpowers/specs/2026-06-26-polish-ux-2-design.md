# Polish UX (onda ② di 5 feedback test)

**Data:** 2026-06-26
**Branch previsto:** `polish-ux-2` (off `main` @ `798335b`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Seconda onda dei 5 gruppi di feedback dal test utente. **Tutto polish frontend** (nessun backend): quattro ritocchi di leggibilità/chiarezza sulla Dashboard + una verifica.

**In scope:**
- **#1** Impostazioni indici: spiegazione breve degli **effetti dei pesi** (e della sensibilità picchi).
- **#2a** Etichetta **"min" non più tagliata** nel grafico "Volume nel tempo".
- **#2b** **Percentuali del sentiment** nei KPI Positivi/Neutri/Negativi.
- **#3** Tabella **Top autori a larghezza piena** (più leggibile).
- **#8** *Verifica* (nessun codice): il "tema del picco" usa già la tassonomia quando presente.

**Fuori scope (onde successive):** ③ drill-down sui cluster + perf Temi; ④ spiegazione picchi indici; ⑤ confronto brand in "Chiedi ai dati". Nessuna modifica backend, nessuna nuova dipendenza.

**Decisioni (brainstorm):** sentiment % **nei KPI** (non sulla torta); #8 è solo verifica (la logica `_top_theme` usa già la tassonomia).

## 2. #1 — Effetti dei pesi (IndexSettings)

In `components/dashboard/IndexSettings.tsx`, sotto i 4 input dei pesi (e prima/accanto a "Sensibilità picchi"), aggiungo una caption `text-xs text-muted-foreground`:
> «I pesi definiscono quanto ogni fattore conta nell'**Indice di Visibilità**: *reach* (persone raggiunte), *volume* (n° di mention), *audience* (follower degli autori), *amplification* (condivisioni). Più alto il peso, più quel fattore pesa (la somma deve fare 1).»

E una riga breve accanto a "Sensibilità picchi":
> «Bassa = solo picchi molto marcati · Alta = più picchi rilevati.»

Nessun cambio di logica (i pesi/salvataggio restano identici).

## 3. #2a — Etichetta "min" non tagliata (VolumePeaks)

In `components/dashboard/VolumePeaks.tsx`, i due `ReferenceDot` max/min hanno `label={{ value: "max N"/"min N", position: "top"/"bottom" }}`. Il minimo cade spesso sull'**ultimo punto** (bordo destro) → l'etichetta sfora e si legge "min 25…". Fix: rendere la posizione dell'etichetta **consapevole del bordo** — quando il punto estremo è il primo o l'ultimo della serie, ancorare l'etichetta verso l'interno (es. `position: "insideBottomRight"`/`"left"` per l'ultimo, default altrimenti), oppure aumentare il `margin.right` dell'`AreaChart` quel tanto che basta. Si applica a **entrambi** i marker (max e min) per coerenza. Resta solo un ritocco di posizionamento; valori e logica invariati.

## 4. #2b — Percentuali sentiment nei KPI (Dashboard)

In `components/dashboard/Dashboard.tsx`, i tre KPI Positivi/Neutri/Negativi mostrano il conteggio (`sentiment_breakdown.positive/neutral/negative`). Aggiungo la **percentuale sul totale mention** accanto/sotto al conteggio, es. *"12.079 · 21%"*.
- Helper puro testato `lib/pct.ts` → `pct(part: number, total: number) -> string` che ritorna la stringa percentuale (es. `"21%"`; `"0%"` se total 0). Arrotondamento intero (`Math.round`).
- La % è calcolata su `total_mentions` (denominatore coerente per i tre); se esiste sentiment "unknown", pos+neu+neg può non sommare a 100% — corretto, perché la quota è sul totale.
- Il KPI mostra il conteggio (grande, colorato com'è ora) + la % piccola (`text-xs text-muted-foreground`).

## 5. #3 — Tabella Top autori a larghezza piena (Dashboard)

Oggi `<TopAuthorsTable>` è il 5° elemento della griglia `<div className="grid gap-4 md:grid-cols-2">` (con SentimentChart/SentimentOverTime/ChannelList/ConversationTypes) → finisce in una mezza colonna e le 6 colonne si accavallano. La **sposto fuori** da quella griglia, in una **riga a larghezza piena** dopo il blocco a 2 colonne (come già fa `VolumePeaks`/`WordCloud`). Così la tabella ha tutta la larghezza; `overflow-x-auto` resta per gli schermi stretti. Nessun cambio alla `TopAuthorsTable` stessa (solo la sua posizione in `Dashboard.tsx`).

## 6. #8 — Verifica (nessun codice)

Il "tema del picco" (`_enrich_peaks_with_theme`/`_top_theme` in `app/metrics/sql_summary.py`, onda rifinitura) usa **già** la tassonomia del progetto se presente (`assign_themes` → nome del tema), altrimenti la parola-chiave. Ora che l'utente ha generato una tassonomia per il progetto di test, un picco mostra il **tema** (es. "Energia e petrolio") e non più "eni". **Nessuna modifica**: lo si conferma nell'e2e abbassando la "Sensibilità picchi" così emerge un picco e se ne vede il tema dalla tassonomia.

## 7. Testing

- **Frontend vitest:** `lib/pct` (casi: 12079/57433→"21%", 0/0→"0%", arrotondamento). Le altre modifiche sono markup/copy/posizione → verificate via build pulita (tsc strict); i componenti Dashboard/IndexSettings/VolumePeaks non hanno harness unit.
- **e2e Playwright (manuale, quando Docker torna su):** Impostazioni indici mostra la caption sugli effetti dei pesi; il grafico Volume mostra "min N" **per intero** (non tagliato); i KPI sentiment mostrano conteggio **+ %**; la tabella **Top autori è a larghezza piena** e leggibile; abbassando la sensibilità picchi, il picco mostra il **tema** dalla tassonomia (#8).

## 8. Note di metodo / rischi

- Tutto frontend, nessun backend/migrazione/dipendenza; rischio basso.
- `#2a` è un ritocco visivo (posizionamento etichetta Recharts): da verificare a occhio nell'e2e che "min" e "max" non sforino su nessun bordo.
- `#2b`: la % sul totale (non su pos+neu+neg) è intenzionale e va spiegata implicitamente dal fatto che è "sul totale mention".
- `#3`: spostare la tabella cambia l'ordine visivo della Dashboard (la tabella va in fondo, a tutta larghezza, prima della word cloud/impostazioni) — coerente con gli altri blocchi full-width.

## 9. Riuso esistente

- `IndexSettings`/`VolumePeaks`/`SentimentChart`(non toccata)/`TopAuthorsTable`/`Dashboard` → modifiche frontend.
- token `--pos/--neg/--muted-foreground` → colori (invariati).
- pattern dei blocchi full-width esistenti (`VolumePeaks`, `WordCloud`) → riferimento per #3.
