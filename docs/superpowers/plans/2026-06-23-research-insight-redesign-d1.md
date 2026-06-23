# Research.Insight — Redesign D1 (design system + shell + Dashboard) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trasformare l'app da scheletro funzionale a SaaS moderno: design system (token + shadcn/ui), app shell con sidebar/brand/selettore progetto/nav, e Dashboard restilizzata — solo frontend, nessuna modifica al backend.

**Architecture:** Fondamenta CSS-variable + Tailwind + `cn()`; primitivi shadcn/ui in `components/ui/`; layout in `components/layout/` (AppShell/Sidebar/ProjectSwitcher/Topbar/Brand); `App.tsx` diventa orchestratore di sezioni dentro lo shell; Dashboard ricostruita sui primitivi con grafici Recharts tematizzati e stati empty/loading.

**Tech Stack:** React 18 + TS + Vite + Tailwind + **shadcn/ui** (Radix) + **lucide-react** + **Recharts** + **Inter**. Vitest (gate), Playwright (verifica visiva).

## Global Constraints

- **Node 20+, TypeScript strict** (`tsc -b` fallisce su unused/typing). Ogni task: **`npm run test` (vitest, 6 verdi) e `npm run build` (pulito)** prima del commit. **Backend invariato (77 test) — non toccare `backend/`.**
- **Niente cambi di comportamento/dati:** redesign puramente di presentazione. `api.ts`, endpoint, flussi dati invariati nelle firme.
- **Direzione visiva:** SaaS moderno chiaro, **"Violet premium"** — accento `#7c3aed` **centralizzato in una CSS variable** `--primary`. Sentiment costante: pos verde / neu grigio / neg rosso.
- **shadcn/ui** copiato nel repo (no lock-in); import via alias `@/…`. Nome prodotto **"Research.Insight"**.
- **TDD adattato:** per un redesign visivo non ci sono failing-test unitari significativi; il gate è build pulito + vitest esistente verde (no regressioni) + verifica e2e/screenshot finale. Dove introduciamo logica pura (es. un helper di formato) si scrive un test.
- **Conventional Commits**; ogni commit termina con il trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

## File Structure

**Frontend — creati:** `src/lib/utils.ts`, `components.json`, `src/components/ui/*` (shadcn), `src/components/layout/{AppShell,Sidebar,ProjectSwitcher,Topbar,Brand}.tsx`.
**Frontend — modificati:** `package.json`, `tsconfig.json`, `vite.config.ts`, `tailwind.config.js`, `postcss.config.js` (se serve), `src/index.css`, `src/App.tsx`, `src/components/dashboard/*`, `src/components/{UploadPanel,MappingReview,MentionsTable}.tsx`, `src/components/report/*`.

---

## Task 1: Fondamenta — alias, dipendenze, token, Tailwind, cn()

**Files:**
- Modify: `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/package.json`, `frontend/tailwind.config.js`, `frontend/src/index.css`
- Create: `frontend/src/lib/utils.ts`, `frontend/components.json`

**Interfaces:**
- Produces: alias `@/*` → `src/*`; `cn(...inputs)`; CSS variables di tema; Tailwind colors `bg-background/text-foreground/border-border/bg-card/text-primary/...`; classi `rounded-lg` da `--radius`.

- [ ] **Step 1: Installa le dipendenze**
```bash
cd frontend && npm install class-variance-authority clsx tailwind-merge tailwindcss-animate lucide-react @fontsource/inter
```

- [ ] **Step 2: Aggiungi l'alias `@` in `frontend/tsconfig.json`**

Aggiungi a `compilerOptions` (mantieni le opzioni esistenti):
```json
"baseUrl": ".",
"paths": { "@/*": ["./src/*"] }
```

- [ ] **Step 3: Aggiungi l'alias in `frontend/vite.config.ts`**
```typescript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
});
```
> Nota: questo è il `vite.config.ts` committato (build/test). Il dev helper `vite.config.dev8001.mjs` resta separato (untracked).

- [ ] **Step 4: Crea `frontend/src/lib/utils.ts`**
```typescript
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
```

- [ ] **Step 5: Crea `frontend/components.json`** (config shadcn, stile new-york, CSS variables)
```json
{
  "$schema": "https://ui.shadcn.com/schema.json",
  "style": "new-york",
  "rsc": false,
  "tsx": true,
  "tailwind": {
    "config": "tailwind.config.js",
    "css": "src/index.css",
    "baseColor": "violet",
    "cssVariables": true
  },
  "aliases": { "components": "@/components", "utils": "@/lib/utils", "ui": "@/components/ui" }
}
```

- [ ] **Step 6: Sostituisci `frontend/src/index.css`** con i design token + Inter
```css
@import "@fontsource/inter/400.css";
@import "@fontsource/inter/500.css";
@import "@fontsource/inter/600.css";
@import "@fontsource/inter/700.css";

@tailwind base;
@tailwind components;
@tailwind utilities;

@layer base {
  :root {
    --background: 250 33% 99%;
    --foreground: 252 28% 14%;
    --card: 0 0% 100%;
    --card-foreground: 252 28% 14%;
    --popover: 0 0% 100%;
    --popover-foreground: 252 28% 14%;
    --primary: 262 83% 58%;
    --primary-foreground: 0 0% 100%;
    --secondary: 250 20% 96%;
    --secondary-foreground: 252 28% 20%;
    --muted: 250 20% 96%;
    --muted-foreground: 250 8% 45%;
    --accent: 262 83% 96%;
    --accent-foreground: 262 60% 40%;
    --destructive: 347 89% 61%;
    --destructive-foreground: 0 0% 100%;
    --border: 255 25% 92%;
    --input: 255 25% 92%;
    --ring: 262 83% 58%;
    --radius: 0.75rem;
    --pos: 160 84% 39%;
    --neu: 252 10% 80%;
    --neg: 347 89% 61%;
    --chart: 262 83% 58%;
  }
  * { @apply border-border; }
  body { @apply bg-background text-foreground antialiased; font-feature-settings: "cv02","cv03","cv04","cv11"; }
}
```

- [ ] **Step 7: Sostituisci `frontend/tailwind.config.js`**
```javascript
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"] },
      colors: {
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        primary: { DEFAULT: "hsl(var(--primary))", foreground: "hsl(var(--primary-foreground))" },
        secondary: { DEFAULT: "hsl(var(--secondary))", foreground: "hsl(var(--secondary-foreground))" },
        muted: { DEFAULT: "hsl(var(--muted))", foreground: "hsl(var(--muted-foreground))" },
        accent: { DEFAULT: "hsl(var(--accent))", foreground: "hsl(var(--accent-foreground))" },
        destructive: { DEFAULT: "hsl(var(--destructive))", foreground: "hsl(var(--destructive-foreground))" },
        card: { DEFAULT: "hsl(var(--card))", foreground: "hsl(var(--card-foreground))" },
        popover: { DEFAULT: "hsl(var(--popover))", foreground: "hsl(var(--popover-foreground))" },
        pos: "hsl(var(--pos))", neu: "hsl(var(--neu))", neg: "hsl(var(--neg))", chart: "hsl(var(--chart))",
      },
      borderRadius: { lg: "var(--radius)", md: "calc(var(--radius) - 2px)", sm: "calc(var(--radius) - 4px)" },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
```

- [ ] **Step 8: Verifica build + test**
```bash
cd frontend && npm run test && npm run build
```
Expected: vitest 6/6 PASS; build pulita. (Nessun cambiamento visivo ancora, ma le fondamenta compilano.)

- [ ] **Step 9: Commit**
```bash
git add frontend/package.json frontend/package-lock.json frontend/tsconfig.json frontend/vite.config.ts frontend/tailwind.config.js frontend/src/index.css frontend/src/lib/utils.ts frontend/components.json
git commit -m "feat(ui): design tokens, alias @, Inter, cn() — fondamenta design system"
```

---

## Task 2: Primitivi shadcn/ui

**Files:**
- Create: `frontend/src/components/ui/{button,card,input,label,select,tabs,badge,tooltip,separator,skeleton,dropdown-menu}.tsx` (+ relative dipendenze Radix)

**Interfaces:**
- Produces: i componenti shadcn standard importabili da `@/components/ui/<name>` (`Button`, `Card`/`CardHeader`/`CardTitle`/`CardContent`, `Input`, `Label`, `Select…`, `Tabs…`, `Badge`, `Tooltip…`, `Separator`, `Skeleton`, `DropdownMenu…`).

- [ ] **Step 1: Genera i componenti con la CLI shadcn (non interattiva)**
```bash
cd frontend
npx shadcn@latest add button card input label select tabs badge tooltip separator skeleton dropdown-menu --yes --overwrite
```
Questo crea i file in `src/components/ui/` e installa le dipendenze Radix necessarie (`@radix-ui/react-slot`, `react-select`, `react-tabs`, `react-tooltip`, `react-separator`, `react-dropdown-menu`, `react-label`).

> **Se la CLI fallisce** (rete/prompt): riportalo come BLOCKED indicando l'errore — il controller fornirà i componenti manualmente. Non inventare implementazioni parziali.

- [ ] **Step 2: Smoke d'uso** — crea `frontend/src/components/ui/_smoke.tsx` temporaneo che importa e usa `Button`, `Card`, `Tabs`, `DropdownMenu` per forzare il type-check, poi verifica la build, poi **elimina** il file:
```typescript
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
export function _Smoke() {
  return <Card><CardContent><Button>ok</Button></CardContent></Card>;
}
```

- [ ] **Step 3: Verifica build + test, poi rimuovi lo smoke**
```bash
cd frontend && npm run build && rm src/components/ui/_smoke.tsx && npm run test && npm run build
```
Expected: build pulita (i componenti compilano), vitest 6/6.

- [ ] **Step 4: Commit**
```bash
git add frontend/src/components/ui/ frontend/package.json frontend/package-lock.json
git commit -m "feat(ui): primitivi shadcn/ui (button, card, input, select, tabs, badge, tooltip, separator, skeleton, dropdown-menu)"
```

---

## Task 3: Brand + Sidebar + ProjectSwitcher

**Files:**
- Create: `frontend/src/components/layout/Brand.tsx`, `frontend/src/components/layout/ProjectSwitcher.tsx`, `frontend/src/components/layout/Sidebar.tsx`

**Interfaces:**
- Consumes: `@/components/ui/*`, `listProjects`/`createProject` (`@/api`), `lucide-react`.
- Produces:
  - `Brand()` — mark SVG + wordmark.
  - `ProjectSwitcher({ projectId, projects, onSelect, onCreate })`.
  - `Sidebar({ section, onSection, projectId, projects, onSelectProject, onCreateProject })` con `Section = "dati"|"dashboard"|"report"`.

- [ ] **Step 1: Crea `frontend/src/components/layout/Brand.tsx`**
```typescript
export function Brand() {
  return (
    <div className="flex items-center gap-2.5 px-1">
      <div className="grid h-8 w-8 place-items-center rounded-lg bg-primary text-primary-foreground shadow-sm">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
          <path d="M4 14c3-1 5-4 8-9 1 4 3 6 8 7-4 1-6 3-8 8-1-4-4-6-8-6Z" fill="currentColor" />
        </svg>
      </div>
      <div className="leading-tight">
        <div className="text-sm font-semibold tracking-tight">Research<span className="text-primary">.Insight</span></div>
        <div className="text-[10px] text-muted-foreground">social & web listening</div>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Crea `frontend/src/components/layout/ProjectSwitcher.tsx`**
```typescript
import { Check, ChevronsUpDown, Plus } from "lucide-react";
import { useState } from "react";
import { Project, createProject } from "@/api";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";

export function ProjectSwitcher({
  projectId, projects, onSelect, onCreated,
}: {
  projectId: number | null;
  projects: Project[];
  onSelect: (id: number) => void;
  onCreated: (p: Project) => void;
}) {
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const current = projects.find((p) => p.id === projectId);

  async function create() {
    if (!name.trim()) return;
    const p = await createProject(name.trim());
    setName(""); setCreating(false); onCreated(p);
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" className="w-full justify-between font-normal">
          <span className="truncate">{current?.name ?? "Seleziona progetto"}</span>
          <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-[230px]" align="start">
        {projects.map((p) => (
          <DropdownMenuItem key={p.id} onSelect={() => onSelect(p.id)}>
            <Check className={`mr-2 h-4 w-4 ${p.id === projectId ? "opacity-100" : "opacity-0"}`} />
            <span className="truncate">{p.name}</span>
          </DropdownMenuItem>
        ))}
        {projects.length > 0 && <DropdownMenuSeparator />}
        {creating ? (
          <div className="flex gap-1 p-1" onKeyDown={(e) => { if (e.key === "Enter") create(); }}>
            <Input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Nome progetto" className="h-8" />
            <Button size="sm" className="h-8" onClick={create}>OK</Button>
          </div>
        ) : (
          <DropdownMenuItem onSelect={(e) => { e.preventDefault(); setCreating(true); }}>
            <Plus className="mr-2 h-4 w-4" /> Nuovo progetto
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
```

- [ ] **Step 3: Crea `frontend/src/components/layout/Sidebar.tsx`**
```typescript
import { BarChart3, Database, FileText } from "lucide-react";
import { Project } from "@/api";
import { cn } from "@/lib/utils";
import { Brand } from "./Brand";
import { ProjectSwitcher } from "./ProjectSwitcher";

export type Section = "dati" | "dashboard" | "report";

const NAV: { id: Section; label: string; icon: typeof Database }[] = [
  { id: "dati", label: "Dati", icon: Database },
  { id: "dashboard", label: "Dashboard", icon: BarChart3 },
  { id: "report", label: "Report", icon: FileText },
];

export function Sidebar({
  section, onSection, projectId, projects, onSelectProject, onCreated,
}: {
  section: Section;
  onSection: (s: Section) => void;
  projectId: number | null;
  projects: Project[];
  onSelectProject: (id: number) => void;
  onCreated: (p: Project) => void;
}) {
  return (
    <aside className="flex w-64 shrink-0 flex-col gap-4 border-r border-border bg-card/60 p-3">
      <div className="pt-1"><Brand /></div>
      <ProjectSwitcher projectId={projectId} projects={projects} onSelect={onSelectProject} onCreated={onCreated} />
      <nav className="flex flex-col gap-1">
        {NAV.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            disabled={projectId === null}
            onClick={() => onSection(id)}
            className={cn(
              "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
              "disabled:opacity-40 disabled:cursor-not-allowed",
              section === id
                ? "bg-accent font-medium text-accent-foreground"
                : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            <Icon className="h-4 w-4" /> {label}
          </button>
        ))}
      </nav>
      <div className="mt-auto px-2 text-[10px] text-muted-foreground">Research.Insight · interno</div>
    </aside>
  );
}
```

- [ ] **Step 4: Verifica build (componenti ancora non montati, ma compilano)**
```bash
cd frontend && npm run build
```
Expected: build pulita.

- [ ] **Step 5: Commit**
```bash
git add frontend/src/components/layout/
git commit -m "feat(ui): Brand, Sidebar e ProjectSwitcher (shell B)"
```

---

## Task 4: AppShell + Topbar + rewire `App.tsx`

**Files:**
- Create: `frontend/src/components/layout/Topbar.tsx`, `frontend/src/components/layout/AppShell.tsx`
- Modify: `frontend/src/App.tsx`

**Interfaces:**
- Consumes: `Sidebar`/`Section`, `@/api` (`Project`, `listProjects`, `AnalyticsFilters`, `IngestPreview`), i pannelli esistenti (`UploadPanel`, `MappingReview`, `MentionsTable`, `Dashboard`, `Report`).
- Produces: `Topbar({ title, children })`; `AppShell({ sidebar, topbar, children })`; nuovo `App` orchestratore.

- [ ] **Step 1: Crea `frontend/src/components/layout/Topbar.tsx`**
```typescript
import { ReactNode } from "react";

export function Topbar({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="sticky top-0 z-10 flex h-14 items-center gap-3 border-b border-border bg-background/80 px-6 backdrop-blur">
      <h1 className="text-base font-semibold tracking-tight">{title}</h1>
      <div className="ml-auto flex items-center gap-2">{children}</div>
    </header>
  );
}
```

- [ ] **Step 2: Crea `frontend/src/components/layout/AppShell.tsx`**
```typescript
import { ReactNode } from "react";

export function AppShell({ sidebar, children }: { sidebar: ReactNode; children: ReactNode }) {
  return (
    <div className="flex h-screen overflow-hidden bg-background text-foreground">
      {sidebar}
      <main className="flex min-w-0 flex-1 flex-col overflow-hidden">{children}</main>
    </div>
  );
}
```

- [ ] **Step 3: Riscrivi `frontend/src/App.tsx`**
```typescript
import { useEffect, useState } from "react";
import { AnalyticsFilters, IngestPreview, Project, listProjects } from "@/api";
import { AppShell } from "@/components/layout/AppShell";
import { Sidebar, Section } from "@/components/layout/Sidebar";
import { Topbar } from "@/components/layout/Topbar";
import { UploadPanel } from "@/components/UploadPanel";
import { MappingReview } from "@/components/MappingReview";
import { MentionsTable } from "@/components/MentionsTable";
import { Dashboard } from "@/components/dashboard/Dashboard";
import { Report } from "@/components/report/Report";

const TITLES: Record<Section, string> = { dati: "Dati", dashboard: "Dashboard", report: "Report" };

export default function App() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState<number | null>(null);
  const [section, setSection] = useState<Section>("dati");
  const [preview, setPreview] = useState<IngestPreview | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [filters, setFilters] = useState<AnalyticsFilters>({});

  async function refreshProjects() { setProjects(await listProjects()); }
  useEffect(() => { refreshProjects(); }, []);

  function selectProject(id: number) { setProjectId(id); setSection("dati"); setPreview(null); setFilters({}); }

  const sidebar = (
    <Sidebar
      section={section} onSection={setSection}
      projectId={projectId} projects={projects}
      onSelectProject={selectProject}
      onCreated={(p) => { setProjects((prev) => [p, ...prev]); selectProject(p.id); }}
    />
  );

  return (
    <AppShell sidebar={sidebar}>
      <Topbar title={projectId === null ? "Research.Insight" : TITLES[section]} />
      <div className="flex-1 overflow-y-auto p-6">
        {projectId === null ? (
          <div className="grid h-full place-items-center text-center">
            <div>
              <p className="text-lg font-medium">Nessun progetto selezionato</p>
              <p className="mt-1 text-sm text-muted-foreground">Crea o scegli un progetto dalla sidebar per iniziare.</p>
            </div>
          </div>
        ) : section === "dati" ? (
          preview ? (
            <MappingReview projectId={projectId} preview={preview}
              onDone={() => { setPreview(null); setReloadKey((k) => k + 1); }} />
          ) : (
            <div className="space-y-4">
              <UploadPanel projectId={projectId} onPreview={setPreview} />
              <MentionsTable projectId={projectId} reloadKey={reloadKey} />
            </div>
          )
        ) : section === "dashboard" ? (
          <Dashboard projectId={projectId} filters={filters} onFilters={setFilters} />
        ) : (
          <Report projectId={projectId} filters={filters} onFilters={setFilters} channels={[]} />
        )}
      </div>
    </AppShell>
  );
}
```
> `ProjectsPanel.tsx` non è più usato (sostituito da `ProjectSwitcher`). Lascialo nel repo per ora (rimozione in cut 2) — non importarlo.

- [ ] **Step 4: Verifica build + test**
```bash
cd frontend && npm run test && npm run build
```
Expected: vitest 6/6, build pulita. L'app ora ha lo shell con sidebar/nav.

- [ ] **Step 5: Commit**
```bash
git add frontend/src/components/layout/ frontend/src/App.tsx
git commit -m "feat(ui): AppShell + Topbar e App orchestratore con sidebar/nav"
```

---

## Task 5: Restyle Dashboard

**Files:**
- Modify: `frontend/src/components/dashboard/{IndexCard,TrendChart,SentimentChart,ChannelChart,TopList,IndexSettings,Filters,Dashboard}.tsx`

**Interfaces:**
- Consumes: `@/components/ui/{card,badge,button,input,skeleton,select}`, Recharts, token colori (`hsl(var(--chart))` ecc.).
- Produces: Dashboard restilizzata (stesse props/dati di M3).

- [ ] **Step 1: `IndexCard.tsx` → Card shadcn con numero grande + sparkline**
```typescript
import { Line, LineChart, ResponsiveContainer } from "recharts";
import { SeriesPoint } from "@/api";
import { Card, CardContent } from "@/components/ui/card";

export function IndexCard({
  title, value, series, subtitle, footnotes,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[];
}) {
  return (
    <Card>
      <CardContent className="p-5">
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{title}</div>
        <div className="mt-1 text-3xl font-bold tracking-tight">{value.toFixed(1)}</div>
        {subtitle && <p className="text-xs text-muted-foreground">{subtitle}</p>}
        <div className="mt-2 h-12">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series}>
              <Line type="monotone" dataKey="value" stroke="hsl(var(--chart))" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        {footnotes?.map((f, i) => <p key={i} className="text-[11px] text-amber-600">{f}</p>)}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 2: `TrendChart.tsx` — Card + linea tematizzata**
```typescript
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { TrendPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function TrendChart({ data }: { data: TrendPoint[] }) {
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Volume nel tempo</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <LineChart data={data} margin={{ left: -20, right: 8, top: 4 }}>
            <XAxis dataKey="date" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
            <Line type="monotone" dataKey="volume" stroke="hsl(var(--chart))" strokeWidth={2.5} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 3: `SentimentChart.tsx` — Card + donut con colori sentiment**
```typescript
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { AnalyticsSummary } from "@/api";
import { sentimentChartData } from "@/dashboardData";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const COLORS: Record<string, string> = {
  Positivo: "hsl(var(--pos))", Neutro: "hsl(var(--neu))", Negativo: "hsl(var(--neg))", "N/D": "hsl(var(--muted))",
};

export function SentimentChart({ summary }: { summary: AnalyticsSummary }) {
  const data = sentimentChartData(summary);
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Sentiment</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius={42} outerRadius={70} paddingAngle={2} label>
              {data.map((d) => <Cell key={d.name} fill={COLORS[d.name] ?? "hsl(var(--muted))"} />)}
            </Pie>
            <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
          </PieChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 4: `ChannelChart.tsx` — Card + barre tematizzate**
```typescript
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChannelPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function ChannelChart({ data }: { data: ChannelPoint[] }) {
  const rows = data.map((d) => ({ channel: d.channel ?? "(n/d)", volume: d.volume }));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Canali</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 8 }}>
            <XAxis type="number" fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <YAxis type="category" dataKey="channel" fontSize={11} width={80} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <Tooltip cursor={{ fill: "hsl(var(--muted))" }} contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
            <Bar dataKey="volume" fill="hsl(var(--chart))" radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 5: `TopList.tsx` — Card con lista pulita**
```typescript
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function TopList({ title, rows }: { title: string; rows: { label: string; value: string }[] }) {
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">{title}</CardTitle></CardHeader>
      <CardContent>
        <ul className="space-y-1.5 text-sm">
          {rows.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
          {rows.map((r, i) => (
            <li key={i} className="flex items-center justify-between gap-2">
              <span className="truncate">{r.label}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{r.value}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 6: `Filters.tsx` — input/select shadcn**
```typescript
import { AnalyticsFilters } from "@/api";
import { Input } from "@/components/ui/input";

export function Filters({
  value, channels, onChange,
}: { value: AnalyticsFilters; channels: string[]; onChange: (f: AnalyticsFilters) => void }) {
  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="text-xs font-medium text-muted-foreground">
        Da
        <Input type="date" className="mt-1 h-9 w-40" value={value.from ?? ""}
          onChange={(e) => onChange({ ...value, from: e.target.value || undefined })} />
      </label>
      <label className="text-xs font-medium text-muted-foreground">
        A
        <Input type="date" className="mt-1 h-9 w-40" value={value.to ?? ""}
          onChange={(e) => onChange({ ...value, to: e.target.value || undefined })} />
      </label>
      <label className="text-xs font-medium text-muted-foreground">
        Canale
        <select className="mt-1 h-9 w-40 rounded-md border border-input bg-background px-3 text-sm"
          value={value.channel ?? ""} onChange={(e) => onChange({ ...value, channel: e.target.value || undefined })}>
          <option value="">Tutti</option>
          {channels.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </label>
    </div>
  );
}
```

- [ ] **Step 7: `IndexSettings.tsx` — Card + input/Button shadcn**

Riusa la logica esistente (get/update `index-config`), ma avvolgi in `Card`/`CardHeader`/`CardContent`, usa `Input` per i pesi e `Button` per "Salva e ricalcola". Mantieni `onSaved`. Il corpo:
```typescript
import { useEffect, useState } from "react";
import { IndexConfigData, getIndexConfig, updateIndexConfig } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

export function IndexSettings({ projectId, onSaved }: { projectId: number; onSaved: () => void }) {
  const [config, setConfig] = useState<IndexConfigData | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { getIndexConfig(projectId).then(setConfig).catch((e) => setError(String(e))); }, [projectId]);
  if (!config) return <Card><CardContent className="p-5 text-sm text-muted-foreground">Caricamento impostazioni…</CardContent></Card>;

  function setWeight(k: keyof IndexConfigData["visibility_weights"], v: number) {
    setConfig((c) => c && ({ ...c, visibility_weights: { ...c.visibility_weights, [k]: v } }));
  }
  async function save() {
    if (!config) return; setError(null);
    try { await updateIndexConfig(projectId, config); onSaved(); }
    catch { setError("Salvataggio fallito: i pesi devono sommare a 1.0"); }
  }
  const total = Object.values(config.visibility_weights).reduce((a, b) => a + b, 0);

  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Impostazioni indici</CardTitle></CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-2 gap-2 text-sm">
          {(["reach", "volume", "audience", "amplification"] as const).map((k) => (
            <label key={k} className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">{k}</span>
              <Input type="number" step="0.05" min="0" max="1" className="h-8 w-20"
                value={config.visibility_weights[k]} onChange={(e) => setWeight(k, Number(e.target.value))} />
            </label>
          ))}
        </div>
        <p className={`text-xs ${Math.abs(total - 1) > 0.01 ? "text-destructive" : "text-muted-foreground"}`}>Somma pesi: {total.toFixed(2)}</p>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={config.authority_weighting}
            onChange={(e) => setConfig((c) => c && ({ ...c, authority_weighting: e.target.checked }))} />
          Pesa per authority (follower)
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={config.use_engagement_fallback}
            onChange={(e) => setConfig((c) => c && ({ ...c, use_engagement_fallback: e.target.checked }))} />
          Usa engagement se reach manca
        </label>
        {error && <p className="text-xs text-destructive">{error}</p>}
        <Button size="sm" onClick={save}>Salva e ricalcola</Button>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 8: `Dashboard.tsx` — griglia + KPI + empty/loading (Skeleton)**
```typescript
import { useEffect, useMemo, useState } from "react";
import {
  AnalyticsFilters, AnalyticsSummary, IndicesResult, getAnalyticsSummary, getIndices,
} from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Filters } from "./Filters";
import { IndexCard } from "./IndexCard";
import { TrendChart } from "./TrendChart";
import { SentimentChart } from "./SentimentChart";
import { ChannelChart } from "./ChannelChart";
import { TopList } from "./TopList";
import { IndexSettings } from "./IndexSettings";

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <Card><CardContent className="p-4">
      <div className="text-xs uppercase tracking-wide text-muted-foreground">{label}</div>
      <div className="mt-1 text-2xl font-bold tracking-tight">{value}</div>
    </CardContent></Card>
  );
}

export function Dashboard({
  projectId, filters, onFilters,
}: { projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void }) {
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [indices, setIndices] = useState<IndicesResult | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    getAnalyticsSummary(projectId, filters).then(setSummary).catch(() => setSummary(null));
    getIndices(projectId, filters).then(setIndices).catch(() => setIndices(null));
  }, [projectId, filters, reloadKey]);

  const channels = useMemo(
    () => (summary?.channel_breakdown ?? []).map((c) => c.channel).filter((c): c is string => !!c),
    [summary],
  );

  if (!summary) return <div className="grid grid-cols-2 gap-4 md:grid-cols-4">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24 rounded-xl" />)}</div>;
  if (summary.total_mentions === 0) {
    return (
      <div className="space-y-4">
        <Filters value={filters} channels={channels} onChange={onFilters} />
        <Card><CardContent className="grid place-items-center p-12 text-center text-sm text-muted-foreground">Nessun dato per i filtri selezionati.</CardContent></Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Filters value={filters} channels={channels} onChange={onFilters} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Kpi label="Mentions" value={String(summary.total_mentions)} />
        <Kpi label="Reach totale" value={summary.total_reach.toLocaleString("it-IT")} />
        <Kpi label="Engagement" value={summary.total_engagement.toLocaleString("it-IT")} />
        <Kpi label="Positivi" value={String(summary.sentiment_breakdown.positive)} />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {indices && !indices.insufficient_data ? (
          <>
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo" />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks} />
          </>
        ) : (
          <Card className="md:col-span-2"><CardContent className="p-8 text-center text-sm text-muted-foreground">Indici: dati insufficienti (serve più di un giorno di dati).</CardContent></Card>
        )}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <TrendChart data={summary.trend} />
        <SentimentChart summary={summary} />
        <ChannelChart data={summary.channel_breakdown} />
        <TopList title="Top autori" rows={summary.top_authors.map((a) => ({ label: a.author_handle ?? "(n/d)", value: `reach ${a.reach}` }))} />
        <TopList title="Top post" rows={summary.top_posts.map((p) => ({ label: p.text ?? "(senza testo)", value: `reach ${p.reach ?? 0}` }))} />
        <IndexSettings projectId={projectId} onSaved={() => setReloadKey((k) => k + 1)} />
      </div>
    </div>
  );
}
```

- [ ] **Step 9: Verifica build + test**
```bash
cd frontend && npm run test && npm run build
```
Expected: vitest 6/6, build pulita.

- [ ] **Step 10: Commit**
```bash
git add frontend/src/components/dashboard/
git commit -m "feat(ui): restyle Dashboard con card/grafici tematizzati, KPI ed empty/loading"
```

---

## Task 6: Light pass Dati/Report (primitivi condivisi)

**Files:**
- Modify: `frontend/src/components/UploadPanel.tsx`, `frontend/src/components/MappingReview.tsx`, `frontend/src/components/MentionsTable.tsx`, `frontend/src/components/report/{InsightPanel,ExportPanel,Report}.tsx`

**Interfaces:** invariate (props/dati identici). Solo sostituzione di contenitori/bottoni con i primitivi shadcn (`Card`, `Button`) e classi token; nessun cambio funzionale.

- [ ] **Step 1: `UploadPanel.tsx`** — avvolgi in `Card`/`CardHeader`/`CardContent`, usa `Button` per "Analizza", `Input` per il file picker non serve (resta `<input type=file>`), messaggi errore con `text-destructive`. Mantieni `onPreview`/`previewIngest`. Esempio del bottone:
```typescript
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
```
e sostituisci `<button className="bg-black ...">` con `<Button onClick={handleUpload} disabled={loading}>{loading ? "Analisi…" : "Analizza"}</Button>`, e il `<div className="p-4 border rounded-lg">` con `<Card><CardHeader><CardTitle className="text-sm">Carica file</CardTitle></CardHeader><CardContent>…</CardContent></Card>`.

- [ ] **Step 2: `MappingReview.tsx`** — avvolgi le card-file in `Card`, sostituisci i `<button>` ("Conferma e importa", "Chiudi") con `Button`, i badge granularità con `Badge` (`@/components/ui/badge`), mantieni `select` nativi per il mapping (molte opzioni). Nessun cambio di logica.

- [ ] **Step 3: `MentionsTable.tsx`** — avvolgi in `Card`; intestazioni tabella con `text-muted-foreground`, righe con `border-border`. Stessa tabella, look pulito.

- [ ] **Step 4: `report/InsightPanel.tsx` + `ExportPanel.tsx`** — `Card` per i pannelli, `Button` per "Genera/Rigenera", i link export come `Button` con `variant="outline"`/default via `asChild` su `<a>`:
```typescript
import { Button } from "@/components/ui/button";
<Button asChild><a href={exportUrl(projectId, "xlsx", filters)}>Esporta Excel</a></Button>
<Button asChild variant="outline"><a href={exportUrl(projectId, "csv", filters)}>Esporta CSV</a></Button>
```
`Report.tsx` resta l'orchestratore (Filters + InsightPanel + ExportPanel) con spaziatura `space-y-4`.

- [ ] **Step 5: Verifica build + test**
```bash
cd frontend && npm run test && npm run build
```
Expected: vitest 6/6, build pulita.

- [ ] **Step 6: Commit**
```bash
git add frontend/src/components/
git commit -m "feat(ui): light pass Dati/Report sui primitivi shadcn (no regressioni)"
```

---

## Task 7: Verifica visiva e2e + docs

**Files:**
- Modify: `CLAUDE.md`, `README.md`

- [ ] **Step 1: Avvia/aggiorna lo stack e il frontend** (porte ≠ 5173) e verifica build runtime
```bash
cd frontend && npm run build
# backend già su 8001; frontend dev su 5199 (vite.config.dev8001.mjs) o `npm run preview`
```

- [ ] **Step 2: Verifica e2e browser (Playwright, ≠ 5173)** — apri l'app: lo **shell** (sidebar con brand, ProjectSwitcher, nav Dati/Dashboard/Report) renderizza; il **ProjectSwitcher** apre l'elenco e cambia progetto; il tab **Dashboard** mostra il nuovo look (KPI + card indici con sparkline + grafici viola + donut sentiment + top liste); la nav tra sezioni funziona; **Dati** e **Report** restano funzionali nel nuovo shell. Cattura screenshot (prima/dopo se disponibile).

- [ ] **Step 3: Aggiorna `CLAUDE.md`** — nota il design system:
```markdown
- **Design system (Redesign D1):** token CSS in `src/index.css` (palette Violet, accento `--primary`), shadcn/ui in `src/components/ui/`, layout in `src/components/layout/` (AppShell/Sidebar/ProjectSwitcher/Topbar/Brand). Alias `@/` → `src/`. Dati/Report avranno restyle di dettaglio nel cut 2.
```

- [ ] **Step 4: Aggiorna `README.md`** — breve nota sul nuovo look (SaaS moderno, sidebar + dashboard).

- [ ] **Step 5: Commit**
```bash
git add CLAUDE.md README.md
git commit -m "chore: docs redesign D1 e verifica visiva"
```

---

## Self-Review (completata in planning)

- **Copertura spec:** design tokens + Inter + Tailwind ✅ (Task 1); shadcn primitivi ✅ (Task 2); shell B (Brand/Sidebar/ProjectSwitcher/Topbar/AppShell) + App rewire ✅ (Task 3, 4); restyle Dashboard + empty/loading ✅ (Task 5); light pass Dati/Report ✅ (Task 6); e2e + docs ✅ (Task 7). Solo frontend, backend invariato. PPTX/ask-your-data e restyle completo Dati/Report = fuori scope (cut 2).
- **Placeholder scan:** nessun TBD; codice completo per config/shell/Dashboard; per i primitivi shadcn si usa la CLI ufficiale (`add --yes`, con fallback BLOCKED esplicito se la rete/CLI fallisce) — generazione canonica, non un placeholder; il light pass (Task 6) descrive le sostituzioni esatte (contenitori→Card, bottoni→Button, link→Button asChild) con esempi.
- **Coerenza tipi/firme:** `Section` ("dati"|"dashboard"|"report") coerente tra Sidebar/App; `ProjectSwitcher` props (`onCreated`) coerenti con App; `Dashboard`/`Report` props (`filters`/`onFilters`) invariate da M3/M4; import via alias `@/` coerente dopo Task 1; i componenti dashboard mantengono le firme esistenti (solo wrapping).

## Note per l'esecuzione
- Branch corrente: `redesign-d1` (off main). Solo frontend; backend invariato (non eseguire pytest se non per conferma 77). Gate per task: `npm run test` (6) + `npm run build`. Verifica visiva e screenshot nel Task 7 (porte ≠ 5173).
- Il risultato è una **v1 visiva** pensata per essere rivista dall'utente dal vivo e iterata (palette/spaziature/densità) in un giro successivo.
