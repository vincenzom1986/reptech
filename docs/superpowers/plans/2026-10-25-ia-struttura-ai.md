# Struttura dell'informazione dell'AI (proposte A, C, D, E) e Temi senza AI (B)

> **Per chi esegue:** usare superpowers:subagent-driven-development; un agente per compito, un controllo dopo ciascuno, revisione finale. Niente commit finché non lo chiede l'utente (l'utente ha già dato il via a commit e rilascio **dopo** questi compiti).

**Obiettivo:** dare ai messaggi sull'AI una presenza visibile (A: etichetta nella barra in alto; D: spesa sulla scheda in Collegamenti), dare una casa a «Chiedi ai dati» (C), fissare il vocabolario (E) e chiudere il vicolo cieco dei Temi con AI spenta (B = fase F3: temi creati a mano + suggerimento di parole chiave senza AI).

**Spec:** analisi di architettura dell'informazione della sessione 2026-10-25 (pubblico: analisti di reputazione, anche clienti esterni; tesi: «Capisci cosa si dice del tuo brand, perché e dove intervenire partendo dai tuoi dati; l'AI è un extra che accendi tu, sapendo quanto costa»); regole del proprietario in `docs/superpowers/specs/2026-10-25-ai-opzionale-design.md` §7.

## Global Constraints
- Interfaccia in italiano; identificatori in inglese; una sola parola per contare («mention»).
- **Vocabolario fisso (E):** «AI» = la famiglia di funzioni; «modello» = la scelta di un singolo modello; «chiave» = la chiave di accesso; «stima» = il costo mostrato prima; «consumi» = il registro. Mai «LLM», «intelligenza artificiale» o «provider» nel testo visibile (i nomi interni del codice restano).
- Un solo pulsante magenta pieno per pagina; nessun colore nuovo; accessibilità come il resto dell'app (axe 0, titoli h2, niente interattivi annidati).
- Nessuna chiamata AI reale, nessun deploy, nessun commit; progetti RepTech: solo le stringhe condivise cambiano, nessuna funzione.
- Il lavoro tocca solo il frontend nei compiti 1-2.

## Review Focus
- Un'etichetta/AI che appare diversa per ruolo (membro, admin, owner) senza esporre dati che il ruolo non può vedere.
- Stato AI vecchio dopo logout o dopo l'accensione (cache del modulo `aiStatus`).
- Testi cambiati che compaiono in test, in `connections.ts`, in `auditFormat.ts` e nelle schermate RepTech.
- «Chiedi ai dati» raggiungibile **solo** passando dalla finestra di stima (AiAction).

### Task 1: Etichetta AI nella barra in alto (A), spesa nella scheda (D), vocabolario (E)

**Files:** `frontend/src/components/layout/Topbar.tsx` (+ test), nuovo `frontend/src/components/ai/AiStatusChip.tsx` (+ test), `frontend/src/lib/aiStatus.ts`, `frontend/src/lib/connections.ts` (+ test), `frontend/src/App.tsx` (aggancio e navigazione), e le stringhe visibili da uniformare (grep).

**Interfaces — Produces:**
- `aiChipModel(status: AiStatus | null): { label: string; tone: "off" | "on" | "warn"; href?: boolean } | null` (pura, testata): `null` → nessuna etichetta; spenta → «AI spenta»; accesa → «AI accesa»; accesa con `spent_month_eur` noto → «AI accesa · 1,20 € questo mese» (euro con 2 decimali, `formatEur`/`formatInt` esistenti); con `unpriced_calls_month > 0` aggiunge « · N chiamate senza prezzo»; `cap_exceeded` → tone `warn`, «AI accesa · tetto del mese raggiunto». Cliccabile solo se `can_manage` (porta a Collegamenti con la scheda «Chiavi dei modelli AI» aperta: riusa la navigazione esistente verso Collegamenti con `focus`); per i membri è solo testo.
- `<AiStatusChip />` usa `useAiStatus()`; mostrata nella Topbar dei progetti di ascolto accanto ad «Aiuto» (anche RepTech? **no**: solo `listening`); `role="status"`, non si ripete in altre pagine; nessun nuovo colore (usa le pillole esistenti `ui/` e i token `muted/accent/amber` già usati dall'avviso del Report).
- D: la scheda `aiKeys` in `buildConnections` mostra, quando l'AI è accesa e `spent_month_eur` è noto, «… · speso questo mese: 1,20 €» (con tetto: «… su 20,00 €»); input `aiStatus` opzionale; senza dato non cambia nulla.
- E: elenco dei testi cambiati nel report (prima/dopo) e test aggiornati senza indebolirli; grep di «LLM|intelligenza artificiale|provider|Chiavi LLM» nelle stringhe visibili di `frontend/src` (esclusi nomi di variabili e commenti).

- [ ] **Step 1:** test che falliscono (`aiChipModel` sui casi sopra e per ruolo; `buildConnections` con e senza spesa/tetto; stringhe fisse).
- [ ] **Step 2:** FAIL. **Step 3:** implementa. **Step 4:** `tsc` + `vitest` + `build` verdi; nessuna chiamata di rete in più (la chip usa lo stato AI già in cache).

### Task 2: «Chiedi ai dati» ha una casa (C)

**Files:** `frontend/src/components/lens/sections/ReportSection.tsx` (+ test), `frontend/src/App.tsx` (sottotitolo di «Report»), eventuale test.

**Interfaces:** nel «Report completo», dopo «Analisi dell'analista», una scheda «Chiedi ai dati» che riusa `AskPanel` con `projectId` e `toAnalyticsFilters(filters)` dello spazio di lavoro. Con AI spenta: i membri non vedono la scheda; admin/owner vedono il titolo e il suggerimento «Disponibile con l'AI accesa (Collegamenti → Chiavi dei modelli AI)»; con AI accesa la domanda passa **sempre** dalla finestra di stima (già garantito da `AiAction`). Il sottotitolo di Report diventa «Insight automatici del periodo, analisi dell'analista e domande ai dati».

- [ ] **Step 1:** test statico: scheda assente per `hidden`, titolo+hint per `hint`, `AskPanel` per `ready`. **Step 2:** FAIL. **Step 3:** implementa. **Step 4:** verdi.

### Task 3 e seguenti: Temi senza AI (B = fase F3)
Da dettagliare nel piano `docs/superpowers/plans/2026-10-25-temi-manuali-f3.md` (scritto da un agente prima dell'esecuzione).
