# Correzioni dal controllo d'uso (uxaudit, giro 4) — Piano di realizzazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Applicare i 15 interventi del cruscotto uxaudit (giro 4), raggruppati in 6 pacchetti, senza perdere funzioni e senza spendere denaro.

**Architecture:** Quasi tutto frontend (`frontend/src/lib/lens`, `frontend/src/components/lens`, `App.tsx`); un solo campo nuovo nel server (`undated` in `GET /projects/{id}/lens/rows`). Un formattatore di date italiano condiviso, una barra filtri su una riga, la pagina Temi dentro lo spazio di lavoro delle altre sezioni.

**Tech Stack:** React + TypeScript + Vite + Tailwind, vitest (`renderToStaticMarkup` per i componenti, niente jsdom); FastAPI + pytest per il campo `undated`.

**Spec:** nessun documento separato: l'elenco dei 15 interventi incollato dall'utente (verbatim nel messaggio) e il progetto approvato in chat il 2026-10-25 (6 pacchetti, scelte elencate in «Global Constraints»).

## Global Constraints

- Nessuna azione a pagamento e nessuna scrittura di dati nei test o nelle prove dal vivo; «Aggiorna temi» (chiamata AI) **non** compare nel banner della Sintesi.
- Testi dell'interfaccia in italiano; identificatori in inglese. **Una sola parola per contare: «mention»** (intestazioni del pannello «N mention», «vedi mention →», «32% delle mention»); «post» resta solo dove indica un singolo contenuto originale («Apri il post ↗», «Post che generano più conversazione»). Il filtro «Topic» diventa «Tema» e la dicitura «topic» negli altri titoli dell'interfaccia diventa «tema» («Sentiment per tema», «Temi per mese», «… per tema»).
- Date mostrate sempre `gg/mm/aaaa` (campi e testi) o nella forma breve italiana («mer 14 ott», «1-23 ottobre 2026»); mai `AAAA-MM-GG` all'utente.
- Il magenta pieno (pulsante primario) compare su **un solo pulsante di pagina** nella Sintesi: «Report completo →» accanto al titolo (Topbar). Il banner dei temi usa un pulsante con solo il contorno; l'etichetta «INSIGHT» è testo maiuscolo semplice, senza sfondo pieno.
- Progetti RepTech invariati (menu, pagine, componenti `reptech/*`). Permessi invariati.
- «Un carattere con più personalità» **non** si fa (scelta di marca VeraLab).
- **Niente commit** finché l'utente non li chiede. Comandi: frontend `cd frontend && npx vitest run <file>`, `npx tsc --noEmit -p .`, `npm run build`; backend `cd backend && .venv/bin/python -m pytest <file> -q -o addopts=""`; deploy `docker compose -f docker-compose.yml -f docker-compose.local8002.yml up -d --build frontend` (e `backend` se si tocca il server).
- Le funzioni nuove hanno test con valori esatti; ogni pacchetto finisce con `tsc` + `vitest` completo + `build` verdi.

## Review Focus

1. **Tastiera:** ogni drill che oggi si apre col mouse (punti dei grafici, celle delle tabelle, bolle dei Temi) resta raggiungibile da tastiera dopo il pacchetto 4 (elenco/pulsanti, link «Picchi»).
2. **Date digitate male** (vuote, parziali «1/1», «31/02/2026», lettere): nessun crash, il valore precedente resta, messaggio «Data non valida (gg/mm/aaaa)».
3. **Larghezza stretta:** barra filtri e intestazioni senza sovrapposizioni a 1440, 1024 e 800 px (script `layout_audit.py`).
4. **Temi con filtri:** il periodo/canale scelti arrivano all'endpoint dei temi; cambiando sezione i filtri restano.
5. **Mention senza data:** il conteggio `undated` rispetta gli stessi filtri spam/duplicati delle righe; con zero non compare alcuna nota.
6. **Riduci movimento:** con `prefers-reduced-motion` il conteggio animato non parte.
7. **Parole residue:** nessun «Topic», «vedi post →», «N post · » o data ISO rimasti nelle schermate delle sezioni a lente.

---

## File Structure

- Create `frontend/src/lib/dateIt.ts` (+ `dateIt.test.ts`), `frontend/src/components/lens/DateFieldIt.tsx` (+ test), `frontend/src/components/lens/sections/TemiSection.tsx`, `frontend/src/lib/lens/themeFilters.ts` (+ test), `frontend/src/components/lens/useCountUp.ts` (+ test).
- Modify `frontend/src/components/lens/{LensFiltersBar,filtersState,InsightBox,LensCard,KpiGrid,DataTable,LineChart,Donut,Bars,PostDrawer,UntaggedNotice,LensWorkspace,ctx,colors}.tsx|ts`, `sections/{Sintesi,Trend,Traffico,Impatto,Report}Section.tsx`, `frontend/src/lib/lens/{insights,types}.ts`, `frontend/src/App.tsx`, `frontend/src/components/report/{InsightPanel,ExportPanel}.tsx`, `frontend/src/components/themes/ThemesPanel.tsx`, `backend/app/api/lens.py` (+ `backend/tests/test_lens.py`), docs `CLAUDE.md`, `AGENTS.md`.

---

### Task 1: Date e parole (interventi 7, 15; parte di 8 e 10)

**Files:** create `lib/dateIt.ts`, `lib/dateIt.test.ts`, `components/lens/DateFieldIt.tsx`, `components/lens/DateFieldIt.test.tsx`; modify `components/lens/{LensFiltersBar,InsightBox,LineChart,Donut,Bars,DataTable,KpiGrid,PostDrawer,UntaggedNotice}.tsx`, `lib/lens/insights.ts` (+ tests), `components/lens/sections/*` per le diciture.

**Interfaces — Produces:**
- `formatDay(iso: string): string` → `"14/10/2026"` per `"2026-10-14"` (accetta anche stringhe con orario, usa i primi 10 caratteri; `""` → `""`).
- `formatDayShort(iso: string): string` → `"mer 14 ott"` per `"2026-10-14"` (giorni `dom lun mar mer gio ven sab`, mesi `gen feb mar apr mag giu lug ago set ott nov dic`).
- `formatRangeIt(from: string, to: string): string` → `"1-23 ottobre 2026"` per `("2026-10-01","2026-10-23")`; stesso giorno → `"14 ottobre 2026"`; mesi diversi stesso anno → `"1 ott - 23 nov 2026"`; anni diversi → `"01/10/2025 - 23/10/2026"`.
- `parseDayIt(text: string): string | null` → `"2026-10-14"` per `"14/10/2026"` (accetta `1/1/2026`, spazi attorno); `null` per vuoto, parziale, lettere, giorni inesistenti (`"31/02/2026"`, `"00/01/2026"`).
- `DateFieldIt({ label, value, onChange, ...}: { label: string; value: string; onChange: (iso: string) => void })`: input di testo (`inputMode="numeric"`, `placeholder="gg/mm/aaaa"`), mostra `formatDay(value)`; alla perdita del focus o con Invio fa `parseDayIt`: valido → `onChange(iso)`; non valido → ripristina il testo precedente, `aria-invalid="true"` e messaggio `role="alert"` «Data non valida (gg/mm/aaaa)». Associato a una `label` visibile.

- [ ] **Step 1: test (falliscono)** `dateIt.test.ts` con i valori esatti sopra (più `parseDayIt` su `"29/02/2026"` → null, `"29/02/2028"` → `"2028-02-29"`); `DateFieldIt.test.tsx` (static render): mostra `14/10/2026` per valore `2026-10-14`, ha il placeholder e la label.
- [ ] **Step 2:** FAIL. **Step 3: implementa** `dateIt.ts` e `DateFieldIt.tsx` (nessuna dipendenza nuova; usa il fuso UTC per non spostare il giorno). **Step 4:** PASS.
- [ ] **Step 5: sostituisci i campi data nativi** di `LensFiltersBar` con `DateFieldIt` (stessi `dispatch({type:"from"|"to"})`, nessun cambio di layout in questo pacchetto) e rinomina l'etichetta «Topic» in «Tema».
- [ ] **Step 6: date nei testi.** In `lib/lens/insights.ts` e nei componenti: giorni di picco `«2026-10-14 (533)»` → `«mer 14 ott (533)»`; riga «Calcolati sui filtri attivi · 2026-10-01 → 2026-10-23» (InsightBox) → `«Calcolati sui filtri attivi · 1-23 ottobre 2026»`; confronto «(AAAA-MM-GG → AAAA-MM-GG)» → `formatRangeIt`; titoli del pannello e dei drill (`«Negative per giorno · 2026-10-01»` → `«Negative per giorno · 01/10/2026»`); etichette dell'asse del grafico e riga «Picchi» di `LineChart` (`10-01` → `01/10`, `2026-10-14 (102)` → `mer 14 ott (102)`); `aria-label`/`title` dei punti. Aggiorna i test esistenti che pinnano le vecchie stringhe.
- [ ] **Step 7: parole.** Applica le regole di «Global Constraints» (mention/post, topic/tema) in tutto `components/lens/**`, `lib/lens/insights.ts`, `PostDrawer.tsx` e `UntaggedNotice.tsx` («32% delle mention (2.767)»); `grep -rn "vedi post\|Topic\|topic" frontend/src/components/lens frontend/src/lib/lens` non deve lasciare testi utente con le vecchie forme (gli identificatori nel codice restano). Aggiorna i test.
- [ ] **Step 8:** `npx tsc --noEmit -p . && npx vitest run && npm run build` verdi.

### Task 2: Barra filtri su una riga e Sintesi con un solo magenta (interventi 3, 4, 8, 11)

**Files:** modify `components/lens/{LensFiltersBar,filtersState,InsightBox,UntaggedNotice}.tsx`, `lib/lens/filters.ts` (solo se serve), `components/lens/sections/SintesiSection.tsx`, `frontend/src/App.tsx` (Topbar della Sintesi), test relativi.

**Interfaces — Consumes:** `DateFieldIt`, `formatDay` (Task 1); `quickRange(n, days)`, `rangeForPeriod`, `defaultFilters`, reducer `filtersReducer` (azioni `period|from|to|quick|channel|theme|brand|reset`).

- [ ] **Step 1: test (falliscono)** per la logica pura nuova in `filtersState.ts`/`filters.ts`: `activeQuick(filters, days): 7|14|30|90|"all"|"custom"` (confronta l'intervallo attuale con `quickRange(n)` e con l'intero intervallo dei dati; qualsiasi altro intervallo → `"custom"`); `datasetStartNote(filters, days): string | null` → `«Dati disponibili dal 01/10/2026»` quando l'intervallo scelto con 30 o 90 gg parte prima dell'inizio dei dati (cioè coincide con tutto il dataset), altrimenti `null`.
- [ ] **Step 2:** FAIL. **Step 3: implementa.** **Step 4:** PASS.
- [ ] **Step 5: `LensFiltersBar` su una riga:** pulsanti rapidi `7 gg · 14 gg · 30 gg · 90 gg · Tutto · Personalizzato` (gruppo `role="group"`, pulsante attivo con `aria-pressed="true"`); `Personalizzato` mostra i due `DateFieldIt` (Dal/Al) nella stessa riga; selezione **Canale**, **Tema**, **Prodotto** (come oggi, solo se presenti) e **Reset** sulla stessa riga (a larghezze strette può andare a capo, senza sovrapporsi); **elimina il menu «Periodo»** (la funzione `periodOptions` resta in `lib/lens` con i suoi test). Il contatore «N mention su N» resta a destra. Sotto la riga, se `datasetStartNote` non è `null`, una nota discreta (testo piccolo, colore attenuato).
- [ ] **Step 6: Sintesi con un solo magenta.** `InsightBox`: l'etichetta «INSIGHT» diventa testo piccolo maiuscolo con `letter-spacing`, **senza sfondo pieno né aspetto da pulsante**; i link «vedi mention →» usano il colore secondario `--primary-2` (non il magenta). `UntaggedNotice`: il pulsante «Vai a Temi» passa a `variant="outline"`. In `App.tsx` il Topbar della sezione `sintesi` riceve un `Button` pieno (magenta) **«Report completo →»** che apre la sezione `report`; nessun altro pulsante pieno nella pagina.
- [ ] **Step 7:** controllo visivo non automatizzabile → test statici dove possibile (es. `renderToStaticMarkup(<LensFiltersBar …/>)` contiene i 6 pulsanti e non contiene «Periodo»); `tsc` + `vitest` + `build` verdi.

### Task 3: Numeri coerenti, Temi dentro lo spazio di lavoro, pagine vuote (interventi 5, 12)

**Files:** create `components/lens/sections/TemiSection.tsx`, `lib/lens/themeFilters.ts` (+ test); modify `components/lens/{ctx,LensWorkspace,LensFiltersBar}.tsx`, `components/lens/sections/{index,TrendSection,TrafficoSection,ImpattoSection}.tsx`, `components/themes/ThemesPanel.tsx`, `lib/lens/types.ts`, `frontend/src/App.tsx`, `frontend/src/components/layout/Sidebar.tsx` (solo tipi se serve), `backend/app/api/lens.py` (+ `backend/tests/test_lens.py`).

**Interfaces — Produces:**
- `toAnalyticsFilters(f: LensFilters): AnalyticsFilters` (`from`, `to`, `channel`, `brand`; stringhe vuote → assenti) in `lib/lens/themeFilters.ts`.
- `LensSection` guadagna `"temi"`; `SectionCtx.go` accetta anche `"collegamenti"`.
- `LensPayload.undated: number` e, nel server, `undated` nel JSON di `GET /projects/{id}/lens/rows` = numero di mention del progetto con `published_at IS NULL` che passano gli stessi filtri spam/duplicati usati per le righe (0 se nessuna).

- [ ] **Step 1: test (falliscono).** Backend: nel progetto di prova con 3 mention datate e 2 senza data (una delle due duplicata, con `exclude_duplicates=true` di default) `undated == 1`; con `exclude_duplicates=false` `undated == 2`; senza mention senza data `undated == 0`. Frontend: `toAnalyticsFilters` con valori pieni e vuoti.
- [ ] **Step 2:** FAIL. **Step 3: implementa** `undated` (stessa query base delle righe, filtro `published_at IS NULL`; la chiave di cache non cambia) e la funzione frontend; aggiorna `LensPayload`.
- [ ] **Step 4: Temi nello spazio di lavoro.** `temi` diventa una `LensSection` (`ctx.ts`, registro `sections/index.tsx`, `LENS_SECTIONS` in `App.tsx`; rimuovi il ramo separato di App per `temi`): `TemiSection` mostra `<ThemesPanel projectId filters={toAnalyticsFilters(ctx.filters)} coverage={…} />` sotto la **stessa barra filtri** delle altre sezioni (periodo e canale scelti arrivano all'endpoint dei temi; cambiando sezione restano). Nessuna regressione: generazione/«Aggiorna temi» con conferma di costo restano dentro `ThemesPanel` come oggi.
- [ ] **Step 5: una sola cifra di copertura.** `untaggedThemes(rows, themeCount)` (esistente) è la sola fonte: `ThemesPanel` guadagna la prop opzionale `coverage?: { untagged: number; total: number }`; quando c'è, l'intestazione sostituisce la riga «N temi coprono il X% delle menzioni · Y% non classificate … Z di W menzioni classificate» con **«{pct}% delle mention con data senza nessun tema ({untagged} di {total})»** e ripete la stessa percentuale del banner. Senza la prop il comportamento resta quello di oggi.
- [ ] **Step 6: nota sulle mention senza data.** Il contatore di `LensFiltersBar` mostra «N mention con data su T»; se `payload.undated > 0` aggiunge «· altre U senza data (escluse dai grafici)» con `title` che spiega perché. Con `undated == 0` il testo è quello di oggi.
- [ ] **Step 7: stati vuoti.** `TrendSection`: la nota «Clicca una barra per i post» della scheda «Brand più citati» compare solo nello stato `ready`. `TrafficoSection` e `ImpattoSection`: testo chiaro «Il collegamento diretto a Google Analytics 4 e Adobe Analytics è in arrivo; per ora si può preparare un export giornaliero delle sessioni» + `Button` «Vai a Collegamenti» (`go("collegamenti")`); il banner dei temi (`UntaggedNotice`) **non** compare in queste due sezioni né in `report`.
- [ ] **Step 8:** `python -m pytest tests/test_lens.py -q -o addopts=""` (backend) e `tsc` + `vitest` + `build` verdi; esegui anche l'intera suite backend `python -m pytest -q -o addopts=""` e riporta l'esito.

### Task 4: Accessibilità (interventi 1, 2, 6, 14)

**Files:** modify `components/lens/{LensCard,LineChart,Donut,Bars,DataTable,KpiGrid,clickable}.tsx|ts` e i loro test; `components/ui/card.tsx` solo se il titolo condiviso è lì; test.

- [ ] **Step 1: titoli.** `LensCard` rende il titolo come `h2` (non `h3`), con lo stesso aspetto attuale (12 px, maiuscolo, spaziatura); il test statico verifica `<h2`. Nessun altro cambio di aspetto.
- [ ] **Step 2: grafici.** In `LineChart` e `Donut` i punti/aree cliccabili **non hanno più `role="button"`/`tabindex`** dentro un `svg role="img"` (restano `onClick`, `title` e cursore); il percorso da tastiera resta e viene verificato: `LineChart` conserva la tabella `sr-only` e i link «Picchi» come pulsanti; `Donut` ha già i pulsanti nella legenda (verifica che coprano ogni segmento). Il test statico controlla che dentro l'`svg` non compaia `role="button"` e che i pulsanti di fallback esistano.
- [ ] **Step 3: tabelle.** `DataTable`: quando una riga ha un `rowDrill` **e** celle con `drill`, la riga **non** prende `role="button"`/`tabindex` (le celle restano i bersagli); una riga con solo `rowDrill` resta cliccabile e raggiungibile da tastiera come oggi. Nessun elemento interattivo annidato in un altro (verifica con un test statico che conta le occorrenze di `role="button"` annidate in una tabella di prova).
- [ ] **Step 4: `KpiGrid`:** le tessere cliccabili non contengono altri elementi interattivi; resta un solo `role="button"` per tessera.
- [ ] **Step 5:** riesegui l'audit di accessibilità sul progetto di prova dopo il pacchetto (nel Task finale); qui `tsc` + `vitest` + `build` verdi. Annota nel report se `accessibility/font-hierarchy` (errore dello strumento: «unsupported format string passed to NoneType») si possa spiegare con la struttura dei titoli (un `h1` e nessun `h2`) e se i nuovi `h2` lo risolvono.

### Task 5: Aspetto e piccoli piaceri (interventi 8, 9, 10)

**Files:** create `components/lens/useCountUp.ts` (+ test); modify `components/lens/{KpiGrid,LensCard,colors,Donut,LineChart,InsightBox}.tsx|ts`, `lib/lens/insights.ts` (+ test), `components/lens/sections/kpis.ts`, test.

**Interfaces — Produces:**
- `countUpValue(target: number, progress: number): number` → `Math.round(target * clamp(progress, 0, 1))`; `useCountUp(target: number, durationMs = 700): number` (usa `requestAnimationFrame`; con `prefers-reduced-motion: reduce` o target ≤ 0 restituisce subito `target`; parte solo al primo montaggio della tessera).
- `KpiItem.count?: number` (valore intero da animare; `value` resta la stringa formattata per le tessere senza `count`).

- [ ] **Step 1: test (falliscono)** `countUpValue(1432, 0)=0`, `(1432, 0.5)=716`, `(1432, 1)=1432`, `(1432, 2)=1432`, `(1432, -1)=0`; test di `autoInsights` per la frase di apertura (sotto).
- [ ] **Step 2:** FAIL. **Step 3: implementa.**
- [ ] **Step 4: stessa dimensione** dei sei numeri: `KpiGrid` calcola la dimensione con `kpiValueFontSize(valore più lungo della riga)` e la applica a **tutte** le tessere della riga (le tessere corte non diventano più piccole del necessario: stessa misura per tutte).
- [ ] **Step 5: ombre.** Via `shadow-sm` e simili da `LensCard` e `KpiGrid` (anche gli stati `hover:shadow-*`): solo bordo; l'hover cambia il colore del bordo. Nessun'altra ombra di default sulle schede della sezioni a lente.
- [ ] **Step 6: colori.** In `colors.ts` il neutro diventa una tinta chiara (circa `#c9cdd8`; verifica il contrasto dove il colore è usato come testo: se serve, usa un token più scuro per il testo e quello chiaro solo per riempimenti/linee); positivo e negativo restano saturi; `Donut`, `LineChart`, `StackBars`, legende e barre usano lo stesso schema.
- [ ] **Step 7: frase di apertura dell'Insight (Sintesi).** Prima voce di `autoInsights(...).sintesi`, calcolata dai dati con questi modelli esatti (percentuali intere sui post con sentiment, `ratio` = negative/positive con una cifra decimale e la virgola): se `negative ≥ 2·positive` e `positive > 0`: «Le negative superano le positive di circa {ratio} a 1 ({neg}% contro {pos}%)»; se `negative > positive`: «Le negative superano le positive ({neg}% contro {pos}%)»; se `positive > negative`: «Le positive superano le negative ({pos}% contro {neg}%)»; se uguali e non zero: «Positive e negative sono in equilibrio ({pos}% e {neg}%)»; se non ci sono né positive né negative la frase non compare. Se esistono temi, aggiungi «; il tema più citato è {tema}». Apre il drawer con le mention coinvolte come le altre voci. Test con numeri esatti (es. 478 positive, 1.432 negative su 8.589 → «Le negative superano le positive di circa 3,0 a 1 (17% contro 6%); il tema più citato è …»).
- [ ] **Step 8: conteggio animato** nelle tessere con `count` (Mention, Positive, Negative, Reach, Interazioni nella Sintesi e nelle altre sezioni); mai per percentuali o testi. Con `prefers-reduced-motion` nessuna animazione.
- [ ] **Step 9:** `tsc` + `vitest` + `build` verdi.

### Task 6: Sintesi AI etichettata (intervento 13)

**Files:** modify `components/report/{InsightPanel,ExportPanel}.tsx` (se l'intestazione sta lì), `components/lens/sections/ReportSection.tsx`, `lib/insightScope.ts` (+ test), eventualmente `backend/app/api/output.py` (+ test) se l'API non restituisce data di generazione e filtri.

- [ ] **Step 1: verifica cosa restituisce l'API** del riassunto salvato (`GET /projects/{id}/insight`): se manca la data di generazione o i filtri con cui è stato generato, aggiungili alla risposta (campi additivi, test) — altrimenti usa quelli esistenti (`describeScope`, `sameScope`).
- [ ] **Step 2: test (falliscono)** per le funzioni pure: `describeScope` con date → «dal 01/10/2026 al 23/10/2026» (formato `gg/mm/aaaa`), senza filtri → «tutto il periodo dei dati»; `sameScope` come oggi; una nuova `staleNotice(saved, active): string | null` → `«Generata per un altro periodo ({scope salvato}): premi Rigenera per aggiornarla»` quando i filtri differiscono, `null` quando coincidono.
- [ ] **Step 3: interfaccia.** L'intestazione della scheda «Analisi dell'analista» mostra «Generata il {data} · {scope}» e, se `staleNotice` non è `null`, l'avviso ben visibile (testo attenuato con icona o bordo, non un pulsante). In `ReportSection` la scheda «Esportazioni» viene **prima** della scheda dell'analista.
- [ ] **Step 4:** `tsc` + `vitest` + `build` verdi (e backend `-q` se toccato).

### Task 7: Verifica dal vivo e documentazione

- [ ] **Step 1:** deploy frontend (e backend se toccato); attendi `http://localhost:8002/ready` = 200.
- [ ] **Step 2:** `scripts/click_audit.py`, `scripts/layout_audit.py --widths 1440,1024,800` (le sezioni ora includono Temi con la barra filtri) con credenziali di sviluppo prese dalle variabili del container senza stamparle; verifica a schermo: barra filtri su una riga, nessun «Periodo», «Tema», date `gg/mm/aaaa`, pulsante «Report completo →» nella Sintesi, numeri chiave della stessa dimensione, nota «Dati disponibili dal …» con 90 gg, contatore con «altre N senza data», Temi con la stessa barra e la stessa percentuale del banner, Report con esportazioni in alto e avviso sulla sintesi AI.
- [ ] **Step 3:** documentazione: un punto «**Correzioni uxaudit (2026-10-25, giro 4):**» in `CLAUDE.md` e `AGENTS.md` dopo il punto «Trend e brand» (formattatore `dateIt`, barra filtri su una riga, Temi dentro lo spazio di lavoro, `undated` nel payload, titoli `h2`, colori neutri, conteggio animato, sintesi AI etichettata; cosa NON è stato fatto: carattere con più personalità; da fare: mention di X senza data).
- [ ] **Step 4:** riepilogo con prove fatte e non fatte; **proporre** il commit (non farlo) e il rilancio di `uxaudit`.
