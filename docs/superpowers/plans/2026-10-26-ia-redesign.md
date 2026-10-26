# Riordino dell'architettura informativa e redesign — piano di realizzazione

> Per chi esegue: usare superpowers:subagent-driven-development. Una fase alla volta (toccano file condivisi). **Nessun commit** finché Vincenzo non lo chiede: si lavora sull'albero di lavoro.

**Goal:** menu da 11 a 8 voci, nessuna pagina ripetuta, barra in alto snella, testi più chiari.
**Spec:** `docs/superpowers/specs/2026-10-26-ia-redesign-design.md` (approvata).
**Stack:** React + TS + Vite + Tailwind; test `vitest` (niente jsdom: i componenti si provano con `renderToStaticMarkup` e funzioni pure); build `npm run build`; verifiche dal vivo con `scripts/layout_audit.py` / `scripts/click_audit.py`.

## Vincoli globali
- Solo frontend. Nessun cambiamento a calcoli, filtri, API o funzioni AI. RepTech invariato (`navGroups("reptech", …)` e le sue pagine non si toccano).
- Parole fisse: «mention» (mai «menzioni»/«post» per il conteggio), «Tema» (mai «Topic»). Date `gg/mm/aaaa` via `lib/dateIt`. Numeri via `lib/formatNumber`.
- Una sola azione primaria piena per pagina (magenta). Stile VeraLab invariato: colori, `font-display` (Newsreader) per titoli e numeri chiave.
- Accessibilità: ruoli e `aria-*` corretti (le schede = `role="tablist"/"tab"/"tabpanel"`, il comando della bilancia = pulsanti con `aria-pressed`), nessun elemento interattivo annidato, focus visibile.
- I vecchi id di sezione (`positivo`, `neutro`, `negativo`, `community`, `trend`) restano validi come **scorciatoie** che aprono la scheda giusta; ogni `go(...)`/link esistente deve continuare a funzionare.
- Ogni fase finisce con: `npx tsc --noEmit`, `npx vitest run` verdi, `npm run build` ok, e una prova dal vivo (schermata) descritta nel report.

## Fase A — Barra in alto, barra laterale, riga dei filtri
**File:** `components/layout/{Topbar,Sidebar}.tsx`, `App.tsx` (`SUBTITLES`, figli di `Topbar`), `components/ai/AiStatusChip.tsx` (+ `lib/aiChipModel`), `components/lens/{LensFiltersBar,UntaggedNotice,LensWorkspace}.tsx`, `lib/lens/themesState.ts`.
- Topbar: titolo + sottotitolo su **una riga** (sottotitoli ≤ 60 caratteri, `truncate`) + al massimo un pulsante («Report completo →» solo in Sintesi). Via dalla Topbar: pillola AI, «Aiuto», organizzazione, nome utente, «Esci».
- Fondo della barra laterale (sopra «Impostazioni»/`OrgWatermark`): blocco con `AiStatusChip` in versione compatta (`compact`: «AI accesa»/«AI spenta», importi e consumi solo nel `title` e in testo per screen reader; non per RepTech), pulsante «Aiuto» (apre il pannello esistente), nome utente + organizzazione + «Esci».
- `LensFiltersBar`: una sola riga; il contatore appare **solo se** le mention mostrate ≠ totale («N su T mention»); «Reset» → «Azzera filtri».
- `UntaggedNotice` a tutta larghezza → piccola etichetta nella riga dei filtri («68% senza tema · Vai a Temi», pulsante per chiuderla). Testo in `themesState.untaggedNoticeText`; nuovo testo breve, durante il ricalcolo «Aggiorno i temi…».
- Test: `aiChipModel` compatto, `untaggedNoticeText`, contatore condizionale (`filtersState`), `LensFiltersBar` con `renderToStaticMarkup`.

## Fase B — Pagina Sentiment unica + «bilancia» + Sintesi a 4 numeri
**File:** nuovo `components/lens/sections/SentimentSection.tsx` (assorbe `Positivo/Neutro/NegativoSection`), nuovo `components/lens/BalanceBar.tsx`, `SintesiSection.tsx`, `sections/index.tsx`, `ctx.ts`, `lib/nav.ts`, `App.tsx` (alias), `LensWorkspace.tsx`.
- `BalanceBar`: tre segmenti proporzionali (Negativo · Neutro · Positivo) con numero e %, ognuno un pulsante; funzione pura `balanceSegments(counts)` (percentuali che sommano 100, segmento minimo visibile) testata. In Sentiment funge da interruttore (`aria-pressed`); in Sintesi porta alla pagina Sentiment sulla scheda scelta.
- `SentimentSection`: UNA pagina; scheda iniziale **Negativo**; stesso contenuto delle tre pagine attuali ma scritto una volta (riquadri numerici del sentiment scelto, «per giorno», «Temi/Prodotti/Canali nel …», tabella dei post a maggior impatto). Elementi specifici mantenuti: «Negative da media» (solo Negativo), «Domande degli utenti» (solo Neutro; verrà spostato in Fase C).
- Nuovo id `sentiment`; `positivo`/`neutro`/`negativo` → stessa pagina con scheda corrispondente (funzione pura `resolveSection(id) → {section, tab}` testata). Menu: una voce «Sentiment» al posto di tre.
- Sintesi: 4 riquadri (Mention, Sentiment netto, Reach, Interazioni) + `BalanceBar`; **via** riquadri «Positive»/«Negative» e ciambella; andamento a tutta larghezza; «Sentiment per tema» e «Mention per canale» in due colonne (larghezza leggibile).

## Fase C — Conversazioni (con Community) e Temi e brand (con Trend)
**File:** `ConversazioniSection.tsx`, `CommunitySection.tsx`, `TrendSection.tsx`, `TemiSection.tsx`, nuovo `components/lens/Tabs.tsx`, `ctx.ts` (`tab`, `setTab`), `LensWorkspace.tsx`, `lib/nav.ts`, `App.tsx` (`TITLES`, `SUBTITLES`).
- `Tabs`: schede accessibili (frecce sinistra/destra, `aria-selected`, pannello associato).
- Conversazioni: «Post rilevanti» (contenuti con più reach + scorecard prodotti) · «Risposte» (post che generano conversazione + «Domande degli utenti» spostata dal Neutro) · «Media» (copertura media) · «Promoter e detractor» (contenuto di Community). `community` → ultima scheda.
- Temi e brand: «Temi» (`ThemesPanel`, riquadro Insight) · «Nel tempo e brand» (contenuto di Trend). `trend` → seconda scheda. La barra filtri nasconde il menu Tema solo nella scheda «Temi».
- Menu finale: Sintesi · Sentiment · Conversazioni · Temi e brand | Web analytics (2 voci invariate, «in arrivo») | Report completo | Dati · Collegamenti | Impostazioni.

## Fase D — Meno ripetizioni negli Insight e nel Report
**File:** `lib/lens/insights.ts` (+ test), `InsightBox.tsx`, `ReportSection.tsx`.
- Regola: al massimo **3 frasi** per pagina. Si tengono quelle che dicono il perché (confronto con il periodo precedente, picco/anomalia, concentrazione, rapporto negativi/positivi, social contro media); si tolgono le semplici elencazioni di ciò che barre e numeri mostrano già («Temi principali: A, B, C», conteggi ripetuti). Ordine di priorità esplicito nel codice; `.slice(0, 3)` finale.
- Report: «In breve» = una frase per sezione (la prima, con link alla sezione) → «Analisi dell'analista» (con l'avviso di dati cambiati) → «Esportazioni» → «Chiedi ai dati». Via l'elenco completo.

## Fase E — Testi, verifica, rilascio
- Passata sui testi (spec §5): stati vuoti con l'azione da fare, «Nessun brand: aggiungine uno per confrontarli», sottotitoli ≤ 60 caratteri.
- `scripts/layout_audit.py` a 1440/1024/800 (0 sovrapposizioni), `scripts/click_audit.py`, `a11y_audit` se disponibile, suite complete (frontend; backend invariato), build, rilascio del frontend sul compose, schermate di ogni pagina.
- Poi (su richiesta di Vincenzo) giro 7 del giudizio uxaudit e commit.
