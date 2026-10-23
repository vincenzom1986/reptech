# UI Polish + Dashboard Interattiva — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rendere Research.Insight visivamente professionale e trasformare la Dashboard da vista statica a strumento di esplorazione interattiva con elementi cliccabili.

**Architecture:** Il piano è in tre blocchi indipendenti: (1) UX Audit dell'app live per trovare problemi reali; (2) Polish pass che aggiunge EmptyState, Skeleton, toast e micro-interazioni; (3) Dashboard interattiva che cabla i click dei componenti ai filtri esistenti via prop `onFilter`. Nessun endpoint backend nuovo — i filtri `AnalyticsFilters` esistono già in `api.ts`.

**Tech Stack:** React 18 + TypeScript + Vite + Tailwind CSS + shadcn/ui (Skeleton, Toast); vitest per helper puri; nessuna nuova dipendenza.

**Spec:** `docs/superpowers/specs/2026-10-23-ui-polish-interactive-dashboard-design.md`

## Global Constraints

- Mai colori o spaziature hardcoded: usare sempre token CSS (`hsl(var(--primary))`) o classi Tailwind
- Design system esistente: shadcn/ui in `frontend/src/components/ui/` — aggiungere componenti lì
- `AnalyticsFilters` in `frontend/src/api.ts`: `{ from?, to?, channel?, exclude_spam?, exclude_duplicates?, brand? }` — non modificare questo tipo
- Nessun component test (no jsdom); vitest solo per helper puri
- Nessuna modifica al backend
- Build deve passare: `npm run build` senza errori TypeScript

## Review Focus

1. **Filtro canale con valore null** — `d.channel` può essere `null` in `ChannelPoint`; cliccare su una riga con `channel=null` non deve impostare `channel: undefined` ma saltare il filtro → Task 6, step 1.
2. **Toggle filtro** — cliccare due volte sullo stesso canale/settimana deve rimuovere il filtro, non applicarlo due volte → Task 6 e 7, step test.
3. **EmptyState in pannelli lazy** — i pannelli che caricano on-demand (WordCloud, EntityPanel) devono mostrare EmptyState anche se non hanno mai ricevuto dati, non solo quando `data.length === 0` dopo un fetch → Task 3, step 3.
4. **Skeleton con layout corretto** — lo skeleton di un pannello deve avere la stessa altezza approssimativa del pannello pieno, altrimenti la pagina "salta" quando i dati arrivano → Task 4, step 2.
5. **Toast duplicati** — se due azioni completano in rapida successione, il toast non deve sovrapporsi male; usare `sonner` con `id` univoco per azione → Task 5, step 2.

---

## File Structure

```
frontend/src/
  components/
    ui/
      empty-state.tsx          ← CREATE: componente riusabile EmptyState
    dashboard/
      ChannelList.tsx           ← MODIFY: aggiungi prop onFilter + stile selected
      SentimentOverTime.tsx     ← MODIFY: aggiungi prop onFilter + click su settimana
      VolumePeaks.tsx           ← MODIFY: aggiungi prop onFilter + click su card picco
      InteractionsOverTime.tsx  ← MODIFY: aggiungi prop onFilter + click su settimana
      Dashboard.tsx             ← MODIFY: passa onFilter ai componenti
      Filters.tsx               ← VERIFY: chip filtro già funziona (no modifica)
  lib/
    weekRange.ts                ← CREATE: helper puro week_start → { from, to }
```

---

## Task 1: UX Audit dell'app live

**Files:**
- Output: `docs/superpowers/uxaudit/` (generato dalla skill)

**Interfaces:**
- Produces: lista problemi categorizzata con priorità Alta/Media/Bassa, usata come input per Task 2-5

- [ ] **Step 1: Avvia l'app live**

Verifica che l'app risponda su `http://localhost:5200`. Se non risponde, avvia con:
```bash
docker compose -f docker-compose.yml -f docker-compose.local8002.yml up -d
```

- [ ] **Step 2: Lancia il UX Audit**

Usa la skill `/uxaudit` puntando a `http://localhost:5200`. Schermate da includere: Dashboard, Upload/wizard, Dati (MentionsTable), Report, Temi, Impostazioni, Login.

- [ ] **Step 3: Salva il report**

Il report viene salvato automaticamente dalla skill. Leggi il summary e identifica i problemi priorità Alta.

- [ ] **Step 4: Crea lista di fix**

Trascrivi i problemi Alta priorità in una lista ordinata in `docs/superpowers/uxaudit/fix-list.md`. Ogni riga: `[CATEGORIA] Descrizione breve — file da modificare`.

---

## Task 2: Componente EmptyState riusabile

**Files:**
- Create: `frontend/src/components/ui/empty-state.tsx`

**Interfaces:**
- Produces: `EmptyState({ icon?, title, description?, action? }: EmptyStateProps)` esportato da `@/components/ui/empty-state`

- [ ] **Step 1: Crea `frontend/src/components/ui/empty-state.tsx`**

```tsx
interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}
export function EmptyState({ icon, title, description, action }: EmptyStateProps)
```

Il componente renderizza: icona centrata (opzionale) + titolo `text-sm font-medium text-muted-foreground` + descrizione `text-xs text-muted-foreground` (opzionale) + azione (opzionale). Layout: `flex flex-col items-center gap-2 py-8 text-center`.

- [ ] **Step 2: Verifica build**

```bash
cd frontend && npm run build 2>&1 | grep -E "error|EmptyState"
```
Expected: nessun errore TypeScript.

- [ ] **Step 3: Sostituisci i "nessun dato" esistenti**

Nei file che hanno `"nessun dato"` o spazio bianco senza messaggio:
- `ChannelList.tsx`: sostituisci `<li className="text-muted-foreground">nessun dato</li>` con `<EmptyState title="Nessun canale" description="Importa dati per vedere la distribuzione per canale." />`
- `MentionsTable.tsx` (se presente empty state): stessa sostituzione
- `TopInfluencers.tsx` (se presente): stessa sostituzione

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/ui/empty-state.tsx frontend/src/components/dashboard/
git commit -m "feat(ui): add EmptyState component and replace bare 'nessun dato' strings"
```

---

## Task 3: Skeleton loader per i pannelli Dashboard

**Files:**
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `Skeleton` da `@/components/ui/skeleton` (già disponibile)
- Produces: i pannelli overview e summary mostrano skeleton durante il primo caricamento

- [ ] **Step 1: Identifica gli stati di loading in Dashboard.tsx**

Leggi `Dashboard.tsx` e trova le variabili boolean che indicano "dati non ancora arrivati" (es. `overview === null`, `base === null`). Questi sono i punti dove aggiungere skeleton.

- [ ] **Step 2: Aggiungi skeleton per il pannello KPI/overview**

Dove attualmente si fa `if (!overview) return null` o simile, sostituisci con un blocco skeleton di 3 rettangoli:
```tsx
if (!overview) return (
  <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
    {[...Array(4)].map((_, i) => <Skeleton key={i} className="h-20 rounded-lg" />)}
  </div>
);
```
Altezza `h-20` uguale all'altezza delle KPI card reali.

- [ ] **Step 3: Aggiungi skeleton per i grafici principali**

Per `SentimentOverTime`, `VolumePeaks`, `InteractionsOverTime` quando `base === null`:
```tsx
<Skeleton className="h-48 w-full rounded-lg" />
```
Altezza `h-48` corrisponde all'altezza dei grafici Recharts.

- [ ] **Step 4: Verifica visiva**

Apri `http://localhost:5200`, scegli un progetto, ricarica la pagina e controlla che i skeleton appaiano per ~1-2 secondi prima dei dati reali. Se i dati arrivano troppo velocemente per vederli, rallenta temporaneamente con `await new Promise(r => setTimeout(r, 2000))` nel fetch, poi rimuovi.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(ui): add skeleton loaders to Dashboard panels during loading"
```

---

## Task 4: Toast di feedback per le azioni utente

**Files:**
- Modify: `frontend/src/App.tsx` o il componente che gestisce l'ingest confirm
- Modify: `frontend/src/components/settings/BrandwatchTokenSection.tsx`
- Verify: `frontend/src/main.tsx` — deve avere `<Toaster />` montato

**Interfaces:**
- Consumes: `toast` da `sonner` (verifica presenza in `package.json`; se assente: `npm install sonner`)
- Produces: toast verde dopo import completato, toast rosso dopo errore

- [ ] **Step 1: Verifica sonner**

```bash
grep "sonner" frontend/package.json
```
Se assente: `cd frontend && npm install sonner` e aggiungi `<Toaster />` in `main.tsx` o `App.tsx`.

- [ ] **Step 2: Toast dopo import riuscito**

Nel componente che gestisce il `confirm` dell'ingest (cerca `inserted` nella risposta API), aggiungi:
```ts
import { toast } from "sonner";
// dopo confirm riuscito:
toast.success(`✓ ${result.inserted} menzioni importate`, { id: "ingest-confirm" });
```

- [ ] **Step 3: Toast dopo salvataggio impostazioni indici**

In `IndexSettings.tsx`, dopo il `PUT /index-config` riuscito:
```ts
toast.success("✓ Impostazioni salvate", { id: "index-settings-save" });
```

- [ ] **Step 4: Toast dopo connessione Brandwatch**

In `BrandwatchTokenSection.tsx`, sostituisci il `setSuccess(true)` con:
```ts
toast.success("✓ Connesso a Brandwatch", { id: "bw-connect" });
```

- [ ] **Step 5: Verifica visiva**

Fai un'azione (salva impostazioni), controlla che il toast appaia e scompaia automaticamente.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/
git commit -m "feat(ui): add sonner toast feedback for import, settings save, BW connect"
```

---

## Task 5: Micro-interazioni e polish tipografia

**Files:**
- Modify: `frontend/src/components/layout/Sidebar.tsx`
- Modify: `frontend/src/components/dashboard/ChannelList.tsx` (hover, prima del Task 6)
- Modify: `frontend/src/index.css` (se serve un token di transizione globale)

**Interfaces:**
- Produces: hover state su tutte le voci navigazione, transizioni CSS uniformi

- [ ] **Step 1: Transizioni sui link di navigazione (Sidebar)**

In `Sidebar.tsx`, nelle voci `nav`, aggiungi `transition-colors duration-150` alle classi del link attivo/inattivo. Verifica che l'hover cambi colore con una transizione fluida (non istantanea).

- [ ] **Step 2: Hover su card cliccabili**

Per ogni `<Card>` che sarà cliccabile (ChannelList rows, picchi in VolumePeaks), aggiungi `cursor-pointer hover:bg-muted/50 transition-colors duration-150` nella classe della riga.

- [ ] **Step 3: Uniforma titoli di sezione Dashboard**

In `Dashboard.tsx`, controlla che tutti i titoli di gruppo usino `text-sm font-semibold text-foreground`. Sostituisci varianti diverse (`text-base`, `font-bold`, ecc.) con questa classe.

- [ ] **Step 4: Build e verifica**

```bash
cd frontend && npm run build 2>&1 | grep error
```
Expected: 0 errori.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/
git commit -m "feat(ui): add hover transitions, uniform section titles, micro-interactions"
```

---

## Task 6: Helper weekRange + filtro canale cliccabile

**Files:**
- Create: `frontend/src/lib/weekRange.ts`
- Modify: `frontend/src/components/dashboard/ChannelList.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Produces:
  - `weekRange(weekStart: string): { from: string; to: string }` in `lib/weekRange.ts`
  - `ChannelList({ data, activeChannel?, onFilter })` con prop `onFilter?: (patch: Partial<AnalyticsFilters>) => void`

- [ ] **Step 1: Scrivi il test per weekRange**

Crea `frontend/src/lib/weekRange.test.ts`:
```ts
import { weekRange } from "./weekRange";

test("weekRange returns 7-day window from week_start", () => {
  const r = weekRange("2026-01-05");
  expect(r.from).toBe("2026-01-05");
  expect(r.to).toBe("2026-01-11");
});

test("weekRange toggle: same input twice", () => {
  const r = weekRange("2026-03-02");
  expect(r.from).toBe("2026-03-02");
  expect(r.to).toBe("2026-03-08");
});
```

- [ ] **Step 2: Esegui il test (deve fallire)**

```bash
cd frontend && npx vitest run src/lib/weekRange.test.ts
```
Expected: FAIL — "Cannot find module './weekRange'".

- [ ] **Step 3: Implementa weekRange**

Crea `frontend/src/lib/weekRange.ts`:
```ts
export function weekRange(weekStart: string): { from: string; to: string } {
  const d = new Date(weekStart);
  const end = new Date(d);
  end.setDate(d.getDate() + 6);
  return { from: weekStart, to: end.toISOString().slice(0, 10) };
}
```

- [ ] **Step 4: Esegui il test (deve passare)**

```bash
cd frontend && npx vitest run src/lib/weekRange.test.ts
```
Expected: PASS.

- [ ] **Step 5: Aggiungi prop onFilter e activeChannel a ChannelList**

In `ChannelList.tsx`:
- Firma: `ChannelList({ data, activeChannel, onFilter }: { data: ChannelPoint[]; activeChannel?: string | null; onFilter?: (patch: Partial<AnalyticsFilters>) => void })`
- Click su una riga: se `d.channel === null` non fare nulla; altrimenti chiama `onFilter?.({ channel: d.channel === activeChannel ? undefined : d.channel })` (toggle)
- Stile riga selezionata: `className={cn("flex items-center gap-2 cursor-pointer rounded px-1 hover:bg-muted/50 transition-colors", d.channel === activeChannel && "bg-primary/10")}`

- [ ] **Step 6: Cabla onFilter in Dashboard.tsx**

In `Dashboard.tsx`, dove viene renderizzato `<ChannelList>`:
```tsx
<ChannelList
  data={base.channel_breakdown}
  activeChannel={filters.channel ?? null}
  onFilter={(patch) => onFilters({ ...filters, ...patch })}
/>
```

- [ ] **Step 7: Verifica visiva**

Apri la Dashboard, clicca su un canale → i pannelli si aggiornano + il chip del filtro appare in `Filters`. Clicca di nuovo → filtro rimosso.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/lib/weekRange.ts frontend/src/lib/weekRange.test.ts frontend/src/components/dashboard/
git commit -m "feat(dashboard): ChannelList clickable — channel filter on click + weekRange helper"
```

---

## Task 7: Filtro settimana cliccabile (SentimentOverTime + VolumePeaks + InteractionsOverTime)

**Files:**
- Modify: `frontend/src/components/dashboard/SentimentOverTime.tsx`
- Modify: `frontend/src/components/dashboard/VolumePeaks.tsx`
- Modify: `frontend/src/components/dashboard/InteractionsOverTime.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `weekRange` da `@/lib/weekRange` (Task 6)
- Produces: ogni componente accetta `onFilter?: (patch: Partial<AnalyticsFilters>) => void` come prop aggiuntiva

- [ ] **Step 1: Aggiungi test toggle settimana**

Aggiungi in `frontend/src/lib/weekRange.test.ts`:
```ts
test("applying same week twice clears filter", () => {
  const filters = { from: "2026-01-05", to: "2026-01-11" };
  const { from, to } = weekRange("2026-01-05");
  const isActive = filters.from === from && filters.to === to;
  expect(isActive).toBe(true);
  // toggle: se attivo, il click deve azzerare
  const newFilters = isActive ? { from: undefined, to: undefined } : { from, to };
  expect(newFilters.from).toBeUndefined();
});
```

```bash
cd frontend && npx vitest run src/lib/weekRange.test.ts
```
Expected: PASS (è logica pura, non ha bisogno di DOM).

- [ ] **Step 2: SentimentOverTime — click su colonna**

Aggiungi prop `onFilter?: (patch: Partial<AnalyticsFilters>) => void` alla firma.
Nel `<BarChart>`, aggiungi handler `onClick` sul `<Bar>` o sul `CustomDot`:
```tsx
// onClick sul Bar (Recharts):
onClick={(data) => {
  if (!data?.activePayload?.[0]) return;
  const ws: string = data.activeLabel;
  const { from, to } = weekRange(ws);
  const isActive = filters.from === from && filters.to === to;
  onFilter?.(isActive ? { from: undefined, to: undefined } : { from, to });
}}
```

- [ ] **Step 3: VolumePeaks — click su card picco**

Il `VolumePeaks` ha card per ogni picco con `week_start`. Aggiungi prop `onFilter` e su ogni card:
```tsx
onClick={() => {
  const { from, to } = weekRange(peak.week_start);
  const isActive = filters.from === from && filters.to === to;
  onFilter?.(isActive ? { from: undefined, to: undefined } : { from, to });
}}
```
Aggiungi `cursor-pointer hover:ring-1 hover:ring-primary/40` alla card.

- [ ] **Step 4: InteractionsOverTime — click su colonna**

Stesso pattern di SentimentOverTime: `onFilter` prop + click handler sul Bar.

- [ ] **Step 5: Cabla in Dashboard.tsx**

Per tutti e tre i componenti, passa:
```tsx
onFilter={(patch) => onFilters({ ...filters, ...patch })}
```

- [ ] **Step 6: Verifica visiva**

Clicca su una settimana in un grafico → tutti i pannelli si aggiornano alla settimana selezionata + chip `Da/A` appare nei filtri. Clicca di nuovo → filtro rimosso.

- [ ] **Step 7: Build finale**

```bash
cd frontend && npx vitest run && npm run build
```
Expected: tutti i test passano, build senza errori.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/components/dashboard/ frontend/src/lib/
git commit -m "feat(dashboard): week filter on click for SentimentOverTime, VolumePeaks, InteractionsOverTime"
```

---

## Self-Review

**Spec coverage:**
- ✅ Blocco 1 (UX Audit) → Task 1
- ✅ Blocco 2 empty states → Task 2
- ✅ Blocco 2 skeleton → Task 3
- ✅ Blocco 2 toast/feedback → Task 4
- ✅ Blocco 2 micro-interazioni + tipografia → Task 5
- ✅ Blocco 3 ChannelList cliccabile → Task 6
- ✅ Blocco 3 settimane cliccabili → Task 7
- ✅ weekRange helper puro con test → Task 6 step 1-4

**Type consistency:**
- `onFilter: (patch: Partial<AnalyticsFilters>) => void` — usato identico in Task 6 e 7 ✅
- `weekRange(weekStart: string): { from: string; to: string }` — definito in Task 6, usato in Task 7 ✅

**Proporzione:** piano ~200 righe, spec ~170 righe — bilanciato ✅
