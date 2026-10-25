# Collegamenti, Dati, Impostazioni — Piano di realizzazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dare a ogni pagina uno scopo solo: i collegamenti (Brandwatch API, feed, chiavi AI) si gestiscono solo in Collegamenti; Dati mostra cosa c'è nel progetto; Temi entra nel gruppo Social web listening; il grafico giornaliero compare in tutte le sezioni sentiment con scala leggibile.

**Architecture:** Solo frontend. I componenti esistenti (`BrandwatchTokenSection`, `BrandwatchUploadTab`, `BwSyncCard`, `SourcesPanel`, `ProviderKeyRow`) si montano in Collegamenti dentro pannelli «Gestisci» e si tolgono dalle pagine d'origine per i progetti di ascolto; il menu diventa dati (`lib/nav.ts`) testabile; la scala del grafico è una funzione pura.

**Tech Stack:** React 18 + TypeScript + Vite + Tailwind, vitest (`renderToStaticMarkup` per i componenti, niente jsdom), lucide-react.

**Spec:** `docs/superpowers/specs/2026-10-25-collegamenti-dati-impostazioni-design.md` (sezioni 1-11).

## Global Constraints

- Nessuna modifica a backend, database, API o migrazioni.
- Progetti **RepTech invariati**: stesso menu, stesso Dati (con `SourcesPanel` e scheda «Da Brandwatch»), stesse Impostazioni (token e chiavi).
- Permessi invariati: accesso/scarico Brandwatch per utente; fonti automatiche e chiavi AI solo `admin`/`owner`.
- Testi dell'interfaccia in italiano; identificatori e messaggi di commit in inglese.
- Nessuna funzione tolta o riscritta: si sposta il componente. Nessuna chiamata a pagamento (scarico Brandwatch su periodi larghi, «Aggiorna temi», generazione AI) durante la verifica.
- Nessuna password o chiave in file, comandi o output: credenziali di prova da variabili d'ambiente.
- **Niente commit finché l'utente non li chiede** (regola globale): ogni task finisce con test e build verdi; il commit lo propone il controller.
- Comandi: test `cd frontend && npx vitest run <file>`; tipi `npx tsc --noEmit -p .`; build `npm run build`; deploy `docker compose -f docker-compose.yml -f docker-compose.local8002.yml up -d --build frontend`.
- Valori fissati dalla spec §11 per il grafico: linea 1,8; riempimento 0,05; altezza 200; scala propria della sezione con tacche tonde; nota «scala di questa sezione».

## Review Focus

1. Utente **non admin** in Collegamenti: vede Gestisci per Brandwatch ma non per Feed e Chiavi AI → test in Task 3.
2. **Stato non leggibile** (chiamata fallita): la scheda dice «Stato non disponibile» e Gestisci resta disponibile → test in Task 3.
3. **Nessun dato** nel grafico (0 mention nel periodo): niente `NaN`, scala 0-4 → test in Task 1.
4. Apertura di **una scheda dal rimando** (Dati, Impostazioni) e doppio clic su Gestisci (apre/chiude, mai due aperte) → test in Task 4.
5. **RepTech**: `UploadPanel` mantiene la scheda Brandwatch di default; il menu RepTech è invariato → test in Task 2 e Task 5.
6. **Progetto vuoto**: Dati mostra sia l'import da file sia il rimando a Collegamenti → test in Task 5.

---

## File Structure

- Create `frontend/src/lib/lens/scale.ts` (+ `scale.test.ts`): `niceScale`.
- Create `frontend/src/lib/nav.ts` (+ `nav.test.ts`): tipo `Section`, `NavItem`, `navGroups`.
- Create `frontend/src/components/connections/BrandwatchManager.tsx`, `AiKeysManager.tsx`, `ConnectBanner.tsx` (+ `ConnectBanner.test.tsx`), `connectionsState.ts` (+ test): pannelli e stato di apertura.
- Modify `frontend/src/components/lens/LineChart.tsx` (+ `LineChart.test.tsx`), `sections/PositivoSection.tsx`, `NeutroSection.tsx`, `NegativoSection.tsx`, `SintesiSection.tsx`.
- Modify `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/lib/connections.ts` (+ test), `connections/ConnectionsPage.tsx`, `UploadPanel.tsx` (+ test), `settings/SettingsPanel.tsx`, `BrandwatchUploadTab.tsx`, `frontend/src/App.tsx`.
- Create `scripts/click_audit.py` (dal controllo già usato in sessione). Modify `scripts/layout_audit.py`, `CLAUDE.md`, `AGENTS.md`.

---

### Task 1: Grafico giornaliero in tutte le sezioni, scala leggibile

**Files:**
- Create: `frontend/src/lib/lens/scale.ts`, `frontend/src/lib/lens/scale.test.ts`, `frontend/src/components/lens/LineChart.test.tsx`
- Modify: `frontend/src/components/lens/LineChart.tsx`, `frontend/src/components/lens/sections/{Positivo,Neutro,Negativo,Sintesi}Section.tsx`, `frontend/src/lib/lens/index.ts`

**Interfaces:**
- Produces: `export function niceScale(max: number): { max: number; ticks: number[] }` (esportata da `@/lib/lens`).
- `LineChart` props: `{ rows, filters, days, series, title, drill }` (si **toglie** `scaleRows`).

- [ ] **Step 1: Test `niceScale` che fallisce** in `scale.test.ts`: `niceScale(419)` → `{max:500,ticks:[100,200,300,400,500]}`; `niceScale(102)` → `{max:150,ticks:[50,100,150]}`; `niceScale(7)` → `{max:8,ticks:[2,4,6,8]}`; `niceScale(100)` → `{max:100,ticks:[20,40,60,80,100]}`; `niceScale(0)` e `niceScale(-3)` → `{max:4,ticks:[1,2,3,4]}`.
- [ ] **Step 2:** `npx vitest run src/lib/lens/scale.test.ts` → FAIL (modulo mancante).
- [ ] **Step 3: Implementa `niceScale` in `scale.ts`.** Passo = il più piccolo tra `{1,2,5}×10^k` (k ≥ 0) tale che `ceil(max/passo) ≤ 5`; tacche = multipli del passo fino a `ceil(max/passo)*passo`. Esporta da `lib/lens/index.ts`.
- [ ] **Step 4:** stesso comando → PASS.
- [ ] **Step 5: Test `LineChart.test.tsx`** (`renderToStaticMarkup`, fixture `row` di `@/lib/lens/fixtures`): con righe negative di massimo 102 in un giorno, l'HTML contiene le etichette `50`, `100`, `150` e il testo `scala di questa sezione`; con `rows=[]` e `days={first:"2026-10-01",last:"2026-10-03"}` non contiene `NaN`.
- [ ] **Step 6:** esegui → FAIL.
- [ ] **Step 7: Modifica `LineChart.tsx`:** asse Y da `niceScale(massimo dei giorni delle serie disegnate)`, tacche e griglia sulle tacche; costanti `H=200`, `strokeWidth=1.8`, `fillOpacity=0.05`; rimuovi `scaleRows` e `ALL`; la riga sotto il grafico finisce con «· scala di questa sezione (0–{max})». Rimuovi dalle `LensCard` che contengono `LineChart` (Sintesi, Negativo) la `note="Clicca un giorno per i post"` (il testo è già nella riga del grafico).
- [ ] **Step 8:** PASS. **Step 9: Aggiungi il grafico** a `PositivoSection` («Positive per giorno», `series={["positive"]}`, righe `pos`) e `NeutroSection` («Neutre per giorno», `series={["neutral"]}`, righe neutre già filtrate), nella stessa posizione di Negativo (dopo le barre, prima della tabella); in `NegativoSection` togli `scaleRows`.
- [ ] **Step 10:** `npx tsc --noEmit -p . && npx vitest run && npm run build` → tutto verde.

### Task 2: Menu come dati, Temi dentro Social web listening

**Files:**
- Create: `frontend/src/lib/nav.ts`, `frontend/src/lib/nav.test.ts`
- Modify: `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/App.tsx` (import del tipo `Section`)

**Interfaces:**
- Produces: `export type Section` (stessa unione di oggi, spostata da `Sidebar.tsx`, che la riesporta con `export type { Section } from "@/lib/nav"`); `export type NavItem = { id: Section; label: string; icon?: LucideIcon }`; `export type NavGroup = { id: string; label?: string; numbered: boolean; items: NavItem[] }`; `export function navGroups(kind: "listening" | "reptech", supervisor: boolean): NavGroup[]`.

- [ ] **Step 1: Test `nav.test.ts`:** `navGroups("listening", false)` → ids dei gruppi `["listening","web","tools"]`; gli id delle voci di `listening` sono `["sintesi","positivo","neutro","negativo","conversazioni","community","trend","temi","report"]`; `web` = `["traffico","impatto"]`; `tools` = `["dati","collegamenti"]`; `navGroups("reptech", false)` ha un solo gruppo con gli id `["rt-home","rt-social","rt-news","rt-comp","rt-enti","rt-annual","rt-report","dati"]`; con `supervisor=true` aggiunge `["rt-monitor","rt-inter","rt-config"]` in coda.
- [ ] **Step 2:** FAIL. **Step 3: Implementa** `nav.ts` portando le liste da `Sidebar.tsx` (etichette identiche; `Temi` senza icona nel gruppo listening, voce `{ id: "temi", label: "Temi" }`; `tools` = Dati e Collegamenti con le icone attuali).
- [ ] **Step 4: Sidebar usa `navGroups(kind, supervisor)`** al posto delle costanti; stile e `aria-current` invariati. Importa `Section` da `@/lib/nav` dove serve.
- [ ] **Step 5:** `npx vitest run && npm run build` → verde.

### Task 3: Modello delle schede con «Gestisci» e permessi

**Files:**
- Modify: `frontend/src/lib/connections.ts`, `frontend/src/lib/connections.test.ts`

**Interfaces:**
- Consumes: `buildConnections(i: ConnectionInputs)` di oggi.
- Produces: `export type ConnectionManage = "brandwatch" | "feeds" | "ai-keys"`; `ConnectionItem` guadagna `manage?: ConnectionManage`; `export function buildConnections(i: ConnectionInputs, isAdmin = false): ConnectionGroup[]`.

- [ ] **Step 1: Test:** (a) la scheda `brandwatch` ha `manage:"brandwatch"` con `isAdmin` falso e vero, e **nessun** `go`; (b) `feeds` e `ai-keys` hanno `manage` solo se `isAdmin` è vero, altrimenti `undefined` e nessun `go`; (c) la scheda `ai-default` («Modello predefinito») non ha più `go`: è sola lettura e non rimanda a Impostazioni; (d) con `bwToken:null` (stato ignoto) la scheda `brandwatch` ha comunque `manage`; (e) le schede `sprinklr`, `apify` (`go:"dati"`) e `export` (`go:"report"`) restano invariate; il tipo `ConnectionTarget` perde `"settings"`.
- [ ] **Step 2:** FAIL. **Step 3:** implementa (campo `manage`, parametro `isAdmin`, tolti i `go` degli elementi spostati).
- [ ] **Step 4:** PASS (`npx vitest run src/lib/connections.test.ts`).

### Task 4: Pagina Collegamenti con pannelli «Gestisci»

**Files:**
- Create: `frontend/src/components/connections/{BrandwatchManager,AiKeysManager}.tsx`, `connectionsState.ts`, `connectionsState.test.ts`
- Modify: `frontend/src/components/connections/ConnectionsPage.tsx`, `frontend/src/components/BrandwatchUploadTab.tsx`

**Interfaces:**
- Consumes: `buildConnections(i, isAdmin)`, `ConnectionManage` (Task 3); `BrandwatchTokenSection()`, `BrandwatchUploadTab({projectId})`, `BwSyncCard({projectId})`, `SourcesPanel({projectId, onCollected?, collapsible?})`, `ProviderKeyRow({status, onChanged})`, `listLlmKeys()`.
- Produces: `export function toggleOpen(current: ConnectionManage | null, clicked: ConnectionManage): ConnectionManage | null` (stesso id → `null`, altro id → il nuovo); `ConnectionsPage({ projectId, onGo, focus?: ConnectionManage | null, onCollected?: () => void })`; `BrandwatchManager({ projectId })` = tre sezioni numerate «1 Accesso» (`BrandwatchTokenSection`), «2 Scarica dati» (`BrandwatchUploadTab`), «3 Sincronizzazione automatica» (`BwSyncCard`); `AiKeysManager()` = elenco delle chiavi con `ProviderKeyRow` e il testo esplicativo oggi in `SettingsPanel` («Le chiavi sono cifrate…»).

- [ ] **Step 1: Test `connectionsState.test.ts`** per `toggleOpen`: `(null,"brandwatch")→"brandwatch"`; `("brandwatch","brandwatch")→null`; `("brandwatch","feeds")→"feeds"`.
- [ ] **Step 2:** FAIL. **Step 3:** implementa `toggleOpen`. **Step 4:** PASS.
- [ ] **Step 5: Implementa `BrandwatchManager` e `AiKeysManager`** montando i componenti esistenti senza cambiarne la logica; `AiKeysManager` carica `listLlmKeys()` e ricarica dopo `onChanged`.
- [ ] **Step 6: `BrandwatchUploadTab`:** il testo senza accesso diventa «Salva prima l'accesso al passo 1» (non più «in Impostazioni»). Non togliere altri controlli: se la frequenza della sincronizzazione compare sia qui sia in `BwSyncCard`, lasciali entrambi (la spec vieta di toglierne uno senza prova di ridondanza).
- [ ] **Step 7: `ConnectionsPage`:** stato `open: ConnectionManage | null` (con `toggleOpen`); `isAdmin` da `useAuthContext()` (`role` `owner`/`admin`); ogni scheda con `manage` mostra il pulsante **Gestisci** (`aria-expanded`, `aria-controls`) e, se aperta, il pannello sotto la scheda a tutta larghezza: `brandwatch` → `BrandwatchManager`, `feeds` → `SourcesPanel` con `collapsible={false}` e `onCollected`, `ai-keys` → `AiKeysManager`. La prop `focus` apre quella scheda all'arrivo e fa `scrollIntoView` (con controllo che il metodo esista). Quando un pannello si chiude, rilegge lo stato delle schede. Per i `go` rimasti (`dati`, `report`) il pulsante resta «Apri Dati»/«Apri Report». Togli `settings` da `GO_LABEL` (il tipo `ConnectionTarget` non lo contiene più).
- [ ] **Step 8:** `npx tsc --noEmit -p . && npx vitest run && npm run build` → verde.

### Task 5: Dati e Impostazioni senza duplicati, rimandi, collegamento in `App.tsx`

**Files:**
- Create: `frontend/src/components/connections/ConnectBanner.tsx`, `ConnectBanner.test.tsx`, `frontend/src/components/UploadPanel.test.tsx`
- Modify: `frontend/src/components/UploadPanel.tsx`, `frontend/src/components/settings/SettingsPanel.tsx`, `frontend/src/App.tsx`

**Interfaces:**
- Produces: `ConnectBanner({ onGo }: { onGo: () => void })` (testo «Vuoi collegare una fonte (Brandwatch, feed, API)? Collegamenti» + pulsante «Vai a Collegamenti»); `UploadPanel` guadagna la prop `allowBrandwatch?: boolean` (default `true`; `false` = nessuna barra di schede, solo «Da file»); `SettingsPanel({ kind?: "listening" | "reptech"; onGo?: () => void })`.

- [ ] **Step 1: Test** (`renderToStaticMarkup`): `UploadPanel` con `allowBrandwatch={false}` non contiene «Da Brandwatch» e contiene «Trascina qui i file»; con la prop assente contiene «Da Brandwatch»; `ConnectBanner` contiene «Vai a Collegamenti».
- [ ] **Step 2:** FAIL. **Step 3:** implementa `allowBrandwatch` e `ConnectBanner`. **Step 4:** PASS.
- [ ] **Step 5: `SettingsPanel`:** per `kind === "listening"` (default) nascondi `BrandwatchTokenSection` e la scheda «Chiavi LLM» e mostra al loro posto una scheda «Collegamenti e chiavi AI» con testo e pulsante «Gestisci in Collegamenti» (`onGo`); per `kind === "reptech"` resta tutto com'è oggi. Il ramo non-admin segue la stessa regola.
- [ ] **Step 6: `App.tsx`:** nuovo stato `connectionsFocus: ConnectionManage | null`; funzione `goConnections(focus: ConnectionManage | null)` che imposta sezione `collegamenti` e il focus; `ConnectionsPage` riceve `focus` e `onCollected={() => setReloadKey((k) => k + 1)}`; in Dati per i progetti di ascolto: togli `SourcesPanel` e `BwSyncCard`, aggiungi `ConnectBanner` in cima (`onGo={() => goConnections(null)}`) e passa `allowBrandwatch={isReptech}` a `UploadPanel`; per RepTech Dati resta com'è; `SettingsPanel` riceve `kind` del progetto selezionato (`"listening"` se nessuno) e `onGo={() => goConnections("ai-keys")}`. Il sottotitolo di `dati` diventa «Cosa c'è nel progetto: file importati, mention e arricchimenti»; quello di `collegamenti` resta.
- [ ] **Step 7:** `npx tsc --noEmit -p . && npx vitest run && npm run build` → verde.

### Task 6: Verifica dal vivo, strumenti di controllo e documentazione

**Files:**
- Create: `scripts/click_audit.py`
- Modify: `scripts/layout_audit.py`, `CLAUDE.md`, `AGENTS.md`, `docs/superpowers/specs/2026-10-25-collegamenti-dati-impostazioni-design.md`

- [ ] **Step 1: Deploy** del frontend (comando nei vincoli) e attesa di `/ready` 200 su `http://localhost:8002/ready`.
- [ ] **Step 2: `scripts/click_audit.py`**: porta in repo lo script usato in sessione (apre ogni sezione sentiment, elenca per scheda gli elementi cliccabili, marca `NO` le schede senza); credenziali solo da `LAYOUT_EMAIL`/`LAYOUT_PASSWORD`/`LAYOUT_CHROMIUM`. Aggiungi a `layout_audit.py` la voce «Collegamenti» e sposta «Temi» tra le sezioni del listening.
- [ ] **Step 3: Controlli** su progetto Brandwatch: `click_audit.py` (nessun `NO` oltre «Post che generano più conversazione»); `layout_audit.py` a 1440, 1024, 800 (0 sovrapposizioni, 0 scroll orizzontale) su Sintesi, Positivo, Neutro, Negativo, Temi, Dati, Collegamenti, Impostazioni.
- [ ] **Step 4: Prova dal vivo senza costi:** in Collegamenti → Brandwatch: Gestisci apre i tre passi, il passo 1 mostra lo stato dell'accesso (senza inserire o stampare password), il passo 2 elenca progetti e query Brandwatch (sola lettura) **senza** premere «scarica», il passo 3 mostra frequenza e prossima sincronizzazione; Feed: il modulo accetta/rifiuta un indirizzo non valido (nessuna fonte creata); Chiavi AI: elenco dei provider e stato (nessuna modifica). Dati: banner presente, nessuna scheda «Da Brandwatch», nessuna «Sincronizzazione Brandwatch»; Impostazioni: rimando presente, membri visibili. Un progetto RepTech di prova (se esiste) mostra Dati e Impostazioni come prima.
- [ ] **Step 5: Documentazione:** aggiungi a `CLAUDE.md` e `AGENTS.md` un punto «Collegamenti / Dati / Impostazioni (2026-10-25)» con i ruoli delle pagine, dove vivono Brandwatch, feed e chiavi AI, e che RepTech è invariato; segna la spec come «Fase 1 realizzata».
- [ ] **Step 6: Checkpoint finale:** `npx vitest run && npm run build` verdi; riepilogo all'utente con le prove fatte e le cose non provate; **proporre** il commit (non farlo senza richiesta).
- [ ] **Step 7 (facoltativo, a richiesta):** rilanciare `uxaudit` e confrontare con la serie precedente.
