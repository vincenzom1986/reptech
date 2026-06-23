# Research.Insight — Redesign UX/UI (1° taglio): Design system + App shell + Dashboard

- **Data:** 2026-06-23
- **Stato:** Approvato (direzione validata in brainstorming con companion visivo)
- **Milestone:** Redesign D1 — fondamenta visive + shell + restyle Dashboard (vetrina)
- **Base di partenza:** M1–M4 su `main`. **Solo frontend — nessuna modifica al backend/API/dati.**

---

## 1. Obiettivo e confini

### 1.1 Obiettivo
L'app oggi è uno scheletro funzionale (Tailwind base, bottoni neri, tabelle spoglie). Per essere **vendibile** deve diventare un prodotto **moderno, professionale e facile da capire**. Questo primo taglio posa le **fondamenta visive** (design system + libreria componenti), introduce un **app shell** credibile e **restyla la Dashboard** (la schermata vetrina), portando subito l'app a un livello "SaaS moderno".

### 1.2 Direzione di design (decisa)
- **Estetica:** SaaS moderno **data-focused**, tema **chiaro**, pulito, molto respiro (riferimenti Linear/Vercel/Stripe).
- **Identità "Violet premium":** neutri caldi, **accento viola** `#7c3aed`, ombre soffuse colorate, angoli generosi. L'accento è una CSS variable → cambiabile in una riga (alternativa valutata: Blue `#2563eb`).
- **Colori dato costanti** (non brand): sentiment **positivo verde / neutro grigio / negativo rosso**; gli accenti dei grafici usano il viola.
- **Componenti:** **shadcn/ui** (Radix + Tailwind, copiati nel repo, accessibili, temabili via CSS variables — "possiedi il codice").
- **Shell "B":** sidebar sinistra con **brand + selettore progetto + navigazione verticale** (Dati · Dashboard · Report); area contenuti con **barra contesto** (titolo sezione + filtri/azioni) e contenuto.
- **Brand:** identità fresca; nome **"Research.Insight"** mantenuto con wordmark + mark semplice (rinominare resta un cambio banale futuro).

### 1.3 In scope (1° taglio)
- **Design tokens** (palette/tipografia/spaziature/raggi/ombre) come CSS variables + mapping Tailwind; **font Inter**.
- **Setup shadcn/ui** + i componenti usati (`button, card, input, select, tabs, badge, tooltip, separator, skeleton, dropdown-menu`).
- **App shell** (`AppShell`, `Sidebar` con `ProjectSwitcher`, `Topbar`) che sostituisce la griglia a 3 colonne + tab inline attuali.
- **Restyle Dashboard** con i nuovi primitivi: card indici curate (numero grande + sparkline + delta), KPI, grafici Recharts ri-tematizzati, top liste, pannello impostazioni; **empty state** e **loading (skeleton)**.

### 1.4 Rimandato (2° taglio e oltre)
- **Restyle completo** dei tab **Dati** (upload + wizard mapping) e **Report** (insight + export): in questo taglio vivono già dentro lo shell e adottano i primitivi condivisi dove banale (bottoni/card), ma la cura di dettaglio è cut 2.
- Dark mode, responsive mobile spinto, animazioni/micro-interazioni avanzate, illustrazioni custom, onboarding.

### 1.5 Direzione di prodotto
Rende l'app **vendibile/professionale**; resta **interno single-user** e **scoped per `project_id`**. Nessuna logica di business cambia: redesign **puramente di presentazione**.

---

## 2. Design tokens

In `frontend/src/index.css`, sotto `:root`, in convenzione shadcn (valori HSL senza `hsl()`), p.es.:
```
--background: 250 33% 99%;     --foreground: 252 28% 14%;
--card: 0 0% 100%;            --card-foreground: 252 28% 14%;
--muted: 250 20% 96%;        --muted-foreground: 250 8% 45%;
--primary: 262 83% 58%;      --primary-foreground: 0 0% 100%;   /* violet #7c3aed */
--accent: 262 83% 96%;       --accent-foreground: 262 83% 45%;
--border: 255 25% 92%;       --input: 255 25% 92%;   --ring: 262 83% 58%;
--radius: 0.75rem;
/* data-viz (costanti) */
--pos: 160 84% 39%;  --neu: 252 10% 80%;  --neg: 347 89% 61%;  --chart: 262 83% 58%;
```
Mappati in `tailwind.config.js` (`theme.extend.colors` con `hsl(var(--…))`, `borderRadius` da `--radius`). Font **Inter** via `@fontsource/inter` (dipendenza) o `<link>` Google Fonts, impostato come `font-sans`. `tailwindcss-animate` per le transizioni dei componenti Radix.

---

## 3. shadcn/ui — setup

- Dipendenze: `class-variance-authority`, `clsx`, `tailwind-merge`, `tailwindcss-animate`, `lucide-react`, e i pacchetti Radix usati (`@radix-ui/react-slot`, `react-tabs`, `react-select`/`react-dropdown-menu`, `react-tooltip`, `react-separator`).
- `frontend/src/lib/utils.ts` → `cn()` (clsx + tailwind-merge). `components.json` per la convenzione.
- Componenti in `frontend/src/components/ui/`: `button.tsx`, `card.tsx`, `input.tsx`, `select.tsx`, `tabs.tsx`, `badge.tsx`, `tooltip.tsx`, `separator.tsx`, `skeleton.tsx`, `dropdown-menu.tsx`. Solo quelli effettivamente usati (YAGNI).

---

## 4. App shell

- `components/layout/AppShell.tsx` — layout a due colonne: `Sidebar` fissa a sinistra (≈260px) + area principale scrollabile con `Topbar` sticky e contenuto in container con padding.
- `components/layout/Sidebar.tsx` — **brand** (mark SVG + wordmark "Research.Insight"), `ProjectSwitcher`, **nav verticale** (Dati/Dashboard/Report con icone lucide; voce attiva evidenziata in viola), footer discreto (versione/stato).
- `components/layout/ProjectSwitcher.tsx` — `dropdown-menu` shadcn: progetto corrente + elenco progetti + "＋ Nuovo progetto" (riusa `createProject`/`listProjects`). Sostituisce l'attuale `ProjectsPanel`.
- `components/layout/Topbar.tsx` — titolo della sezione attiva + slot azioni/filtri a destra.
- `App.tsx` — diventa un orchestratore leggero: stato `projectId`, `section` (dati|dashboard|report), `filters`, `preview`, `reloadKey`; rende `AppShell` con la sezione attiva. La logica/dati resta identica; cambia solo l'involucro.
- Stato "nessun progetto selezionato" → empty state curato nell'area principale.

---

## 5. Restyle Dashboard

- I componenti `components/dashboard/*` adottano i primitivi shadcn: `IndexCard` → `Card` con numero grande, **sparkline** (Recharts) e badge delta; KPI strip; `TrendChart`/`SentimentChart`/`ChannelChart` ri-tematizzati (linee/barre in `--chart` viola; donut sentiment con `--pos/--neu/--neg`); top autori/post come liste curate dentro `Card`; pannello **Impostazioni indici** in una `Card` con `input`/`switch`/`button` shadcn.
- **Stati:** `Skeleton` durante il caricamento; **empty state** chiaro quando non ci sono mention nel range; gli indici "dati insufficienti" restano gestiti.
- I dati e gli endpoint (`/analytics/summary|indices`, `index-config`) **non cambiano**.

---

## 6. Coerenza tab Dati/Report (in questo taglio)
Vivono dentro lo shell; `UploadPanel`, `MappingReview`, `MentionsTable`, `Report/InsightPanel/ExportPanel` mantengono la **funzionalità** e adottano i **primitivi condivisi** dove immediato (bottoni → `Button`, contenitori → `Card`), senza redesign di dettaglio (cut 2). Niente regressioni funzionali.

---

## 7. Gestione errori / edge
Nessun cambiamento di comportamento dati. Empty/loading curati su Dashboard. Il tab Report già gestisce l'errore insight (502/no-key) — invariato. Accessibilità migliora (Radix: focus, ARIA, tastiera).

---

## 8. Testing
- **Vitest:** la suite frontend esistente resta verde (i test toccano `api.ts`/`dashboardData` puri, non lo styling). Aggiungere al più un test puro se introduciamo un helper (es. formattazione delta).
- **Build:** `tsc -b` pulito (shadcn è TS strict-friendly) + `vite build`.
- **Backend:** invariato — la suite backend resta 77/77, nessuna modifica.
- **e2e Playwright** (porte ≠ 5173): lo shell renderizza (sidebar+brand+switch+nav), il **ProjectSwitcher** cambia progetto, la **Dashboard** mostra il nuovo look (card indici + grafici tematizzati), la nav tra sezioni funziona. Screenshot di evidenza (prima/dopo).

---

## 9. Struttura file (delta, solo frontend)
```
frontend/
├── package.json                      # + shadcn deps, lucide-react, @fontsource/inter, tailwindcss-animate
├── tailwind.config.js                # colors/radius da CSS variables, plugin animate
├── src/
│   ├── index.css                     # design tokens (CSS variables) + Inter
│   ├── lib/utils.ts                  # cn()
│   ├── components/ui/                # shadcn: button, card, input, select, tabs, badge, tooltip, separator, skeleton, dropdown-menu
│   ├── components/layout/            # AppShell, Sidebar, ProjectSwitcher, Topbar, Brand
│   ├── components/dashboard/*        # restyle con i primitivi
│   ├── components/{UploadPanel,MappingReview,MentionsTable}.tsx  # primitivi condivisi (light pass)
│   ├── components/report/*           # primitivi condivisi (light pass)
│   └── App.tsx                       # orchestratore con AppShell
```

---

## 10. Criteri di completamento (Definition of Done)
1. Design tokens + Inter + Tailwind mapping attivi; `cn()` e i componenti shadcn in `components/ui/`.
2. App shell "B" funzionante: sidebar con brand, **ProjectSwitcher**, nav Dati/Dashboard/Report; topbar con titolo/azioni; empty state senza progetto.
3. **Dashboard** completamente restilizzata (card indici, KPI, grafici tematizzati, top liste, impostazioni) con empty/loading curati.
4. Dati e Report **funzionanti** dentro lo shell (light pass dei primitivi), nessuna regressione.
5. **Vitest** + **build** verdi; **backend invariato (77)**; **e2e Playwright** del nuovo shell+Dashboard verificato con screenshot.
6. Look coerente con la direzione "Violet premium / SaaS moderno", accento centralizzato in una CSS variable.

---

## 11. Self-review (in fase di design)
- **Scope:** singolo piano coerente (tokens + shadcn + shell + Dashboard). Restyle completo Dati/Report = cut 2 esplicito. ✅
- **Solo frontend:** nessuna modifica a backend/API/dati; suite backend invariata. ✅
- **Direzione validata** col companion visivo (shell B, Violet premium). Accento parametrizzato (Blue alternativa). ✅
- **Ambiguità risolte:** componenti = shadcn/ui; nome = "Research.Insight" mantenuto (rinominabile dopo); Dati/Report = light pass ora, dettaglio dopo.
- **Rischi:** bundle cresce (Radix/recharts già ~560kB) — accettabile per ora, code-splitting come follow-up. Caricamento font Inter — self-host via @fontsource per evitare FOUT.
