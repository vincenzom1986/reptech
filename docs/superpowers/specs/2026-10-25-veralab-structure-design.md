# Struttura VeraLab per Research.Insight — progetto

Data: 2026-10-25 · Richiesta dell'utente: «vorrei proprio la struttura VeraLab, con organizzazione delle sezioni e contenuto, per ora; da lì in caso modificare e aggiungere. Esattamente quelle funzionalità e basta per ora.»

Riferimento: `~/Downloads/VeraLab_dashboard.html` (file singolo, 5.747 mention, calcolo nel browser). Estratti per lavoro in `…/scratchpad/veralab-ref/` (`veralab_logic.js`, `veralab_body.html`, `veralab.css`).

## 1. Cosa si costruisce

Il tool apre su **9 sezioni numerate** identiche a VeraLab, ognuna con: titolo + sottotitolo, **filtri globali** in alto, riquadro **Insight** automatico (frasi ricalcolate sui filtri, ognuna con «vedi post →»), numeri chiave, widget. **Ogni numero, barra, cella e punto del grafico apre a destra un pannello con i post** che lo compongono (ricerca, ordine per impatto/reach/data, filtro sentiment, primi 300).

Fuori dalle 9 sezioni restano solo le pagine di servizio senza le quali il tool non funziona: **Dati** (importazione), **Temi** (generazione dei temi: alimentano il filtro e i widget «Topic»), **Impostazioni**. «Chiedi ai dati» e tutti gli altri pannelli della vecchia Dashboard (influencer, domini, tipo media, entità, word cloud, età/genere, confronto brand, momentum, grafo dei temi) **escono dalla navigazione ma il codice resta nel repo** («da riaggiungere in un secondo momento»).

## 2. Architettura

- **Un solo endpoint di righe compatte** `GET /projects/{id}/lens/rows` (contratto in `frontend/src/lib/lens/types.ts`): una riga per mention, senza testo, con data, canale, sentiment a 3 classi, temi, brand tracciati, autore, reach, interazioni, dominio, flag reply/media, link. Spam e duplicati esclusi di default (come oggi). Cache lato server con la stessa chiave dei pannelli.
- **Tutto il calcolo nel browser**, come VeraLab, con funzioni pure in `frontend/src/lib/lens/` (un solo oracolo, testato con vitest; nessuna doppia implementazione pura/SQL da tenere allineata).
- **Pannello post** `POST /projects/{id}/lens/posts` `{ids:[…≤300]}` → post con testo (≤600 caratteri), temi, brand, post padre per le risposte.
- Frontend: `components/lens/` (workspace con stato dei filtri, primitive grafiche SVG, pannello), `components/lens/sections/*` (le 9 sezioni). `App.tsx`/`Sidebar.tsx` instradano le nuove sezioni.
- Stile: già portato (palette, carattere, schede, KPI, barra laterale).

## 3. Mappa sezione per sezione

Legenda: ✅ identico · 🔁 sostituito da un equivalente con i dati che abbiamo · ⏳ ondata 2 · ❌ non disponibile (serve un dato che non abbiamo)

### Filtri globali
Periodo (trimestre / mese / personalizzato) ✅ · Dal/Al ✅ · 7/14/30/90 gg (relativi all'ultimo giorno dei dati) ✅ · Canale ✅ · **Topic** = temi del progetto ✅ (nascosto se i temi non sono generati) · **Prodotto** = brand tracciati 🔁 (nascosto se non configurati) · Autori (utenti/brand) ❌ · Classificazione (AI/regole) ❌ · Reset ✅ · contatore «N mention su N» ✅.

### 01 Sintesi — «Il quadro del periodo: volumi, sentiment e temi principali»
Insight ✅ · KPI: Mention con variazione ✅, Sentiment netto con variazione ✅, Positive ✅, Negative con variazione ✅; «Conversazioni utenti» ❌ e «Accordo con Brandwatch» ❌ → 🔁 **Reach** e **Interazioni** (già nel tool) · Andamento giornaliero per sentiment ✅ · Distribuzione (ciambella con sentiment netto) ✅ · Sentiment per prodotto 🔁 (brand tracciati) · Sentiment per topic ✅ · Mention per canale ✅.

### 02 Positivo — «Cosa genera apprezzamento e chi lo esprime»
Insight ✅ · KPI: mention positive ✅, reach del positivo ✅, «da utenti non brand» ❌ → 🔁 interazioni del positivo · «Driver positivi» ❌ → 🔁 **Temi nel positivo** · Prodotti nel positivo 🔁 · «Perché si esprimono (intento)» ❌ → 🔁 **Canali nel positivo** · Tabella «Mention positive a maggiore impatto» ✅.

### 03 Neutro — «Domande, richieste e interazioni dietro il sentiment neutro»
Insight ✅ · KPI: neutre ✅; «Domande/richieste» ⏳ (serve il flag «contiene un punto interrogativo», colonna da materializzare); «Risposte a call-to-action» ❌ · «Cosa c'è nel neutro (intento)» ❌ → 🔁 Canali nel neutro · «Temi delle domande» ❌ (regole specifiche del brand VeraLab) · Prodotti nel neutro 🔁 · Tabella «Domande e richieste di informazioni» ⏳ → in ondata 1 tabella «Mention neutre a maggiore impatto» 🔁.

### 04 Negativo — «Aree critiche, cause e momenti in cui emergono»
Insight ✅ · KPI: negative ✅, «negative da media» ✅ (canali news/blog/forum), «Brandwatch riclassificate» ❌ · «Driver negativi» ❌ → 🔁 **Temi nel negativo** (un solo widget: VeraLab ne ha due) · Prodotti nel negativo 🔁 · Negative per giorno ✅ · Matrice «Brandwatch vs contesto» ❌ · Tabella «Tutte le mention negative» con ricerca ✅.

### 05 Conversazioni rilevanti — «Post, contenuti e media che hanno guidato la conversazione»
Insight ✅ · «Post che generano più conversazione» ✅ se i dati hanno il post padre (`parent_external_id`), altrimenti stato vuoto che lo spiega · «Contenuti con più reach» ✅ (senza esclusione degli account brand) · «Copertura media» ✅ (canali media) · «Scorecard prodotti» 🔁 (brand tracciati).

### 06 Community — «Promoter, detractor e creator»
Insight ✅ · Promoter ✅ e Detractor ✅ (autori con più mention positive/negative; nessuna esclusione degli account brand) · Creator adv/gifted ❌.

### 07 Trend — «Evoluzione nel tempo di volumi, temi e prodotti»
Insight (confronto con il periodo precedente + una riga per mese) ✅ · Andamento per mese (tabella) ✅ ma senza la colonna «accordo Brandwatch» ❌ · Topic per mese ✅ · Prodotti per mese 🔁.

### 08 Impatto business — «Social e sito a confronto: traffico GA4…»
❌ **Dato non disponibile** (servono le sessioni GA4). La voce c'è nel menu per mantenere la struttura, con uno stato vuoto che spiega cosa serve. Nessun dato inventato.

### 09 Report completo — «Insight automatici del periodo selezionato e analisi dell'analista»
Insight automatici di tutte le sezioni ✅ · «Recap dell'analista» → 🔁 **Sintesi AI salvata** del progetto (già esistente, stessa dei report/PPTX) con «Rigenera» · esportazioni CSV/Excel/PPTX già esistenti 🔁 (restano: sono parte del report).

## 4. Differenze volute rispetto a VeraLab (da dichiarare all'utente)
1. Il sentiment è quello della fonte (Brandwatch/Sprinklr/AI del tool): manca la seconda classificazione «con contesto» → niente confronti tra le due.
2. Mancano intento, driver, emozioni e flag «account del brand»: vengono sostituiti da temi e canali, o tolti.
3. «Prodotto» = brand tracciati (Impostazioni → Brand tracciati).
4. GA4 non c'è: la sezione 08 è uno stato vuoto.
5. Un mention può stare in più temi (VeraLab: un solo topic): i conteggi per topic sommano oltre il totale, come già nel tab Temi.

## 5. Ondate
- **Ondata 1** (questa): backend righe+post, libreria di calcolo, componenti, sezioni 01-07 e 09, 08 come stato vuoto, navigazione. Vecchi pannelli fuori dal menu.
- **Ondata 2**: flag «domande» (colonna + backfill) → KPI e tabella domande del Neutro; marcatura account del brand (configurazione) → KPI «conversazioni utenti», esclusioni in Promoter/Detractor; importazione GA4 (CSV) per la sezione 08.
- **Ondata 3**: ciò che l'utente vorrà riaggiungere (influencer, domini, grafo temi…).

## 6. Rischi e scelte
- Dimensione: 77k righe ≈ 10-12 MB JSON (gzip ~1 MB). Si abilita la compressione e si misura; se serve, forma colonnare.
- Calcolo nel browser su 77k righe: ogni cambio filtro ricalcola ~10 aggregazioni; da misurare (obiettivo < 300 ms).
- I temi sono multi-etichetta: le barre per topic contano una mention in più temi.
- Nulla viene cancellato: i vecchi componenti restano nel repo e nei test.
