import { useBranding } from "@/lib/branding";
import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { AnalyticsFilters, IngestPreview, Project, ReptechFilters, listProjects } from "@/api";
import { AppShell } from "@/components/layout/AppShell";
import { Sidebar, Section } from "@/components/layout/Sidebar";
import { FIRST_TABS, resolveSection, withTab, type PageSection, type PageTabs, type TabbedSection } from "@/lib/nav";
import type { LensSection } from "@/components/lens/ctx";
import { Topbar } from "@/components/layout/Topbar";
import { DatasetList } from "@/components/DatasetList";
import { EnrichDataPanel } from "@/components/EnrichDataPanel";
import { ConnectBanner } from "@/components/connections/ConnectBanner";
import type { ConnectionManage } from "@/lib/connections";
import { UploadPanel } from "@/components/UploadPanel";
import { MappingReview } from "@/components/MappingReview";
import { MentionsTable } from "@/components/MentionsTable";
import { AuthGate } from "@/components/auth/AuthGate";
import { Button } from "@/components/ui/button";
import { nextProjectIdAfterRefresh } from "@/appState";

const Dashboard = lazy(() => import("@/components/dashboard/Dashboard").then((m) => ({ default: m.Dashboard })));
const AskPanel = lazy(() => import("@/components/ask/AskPanel").then((m) => ({ default: m.AskPanel })));
const LensWorkspace = lazy(() => import("@/components/lens").then((m) => ({ default: m.LensWorkspace })));
const ReptechHome = lazy(() => import("@/components/reptech/ReptechHome").then((m) => ({ default: m.ReptechHome })));
const ReptechSocial = lazy(() => import("@/components/reptech/ReptechSocial").then((m) => ({ default: m.ReptechSocial })));
const ReptechNews = lazy(() => import("@/components/reptech/ReptechNews").then((m) => ({ default: m.ReptechNews })));
const ReptechComparison = lazy(() => import("@/components/reptech/ReptechComparison").then((m) => ({ default: m.ReptechComparison })));
const ReptechAnnual = lazy(() => import("@/components/reptech/ReptechAnnual").then((m) => ({ default: m.ReptechAnnual })));
const ReptechReports = lazy(() => import("@/components/reptech/ReptechReports").then((m) => ({ default: m.ReptechReports })));
const SourcesPanel = lazy(() => import("@/components/sources/SourcesPanel").then((m) => ({ default: m.SourcesPanel })));
const ReptechMonitor = lazy(() => import("@/components/reptech/ReptechMonitor").then((m) => ({ default: m.ReptechMonitor })));
const ReptechInterchange = lazy(() => import("@/components/reptech/ReptechInterchange").then((m) => ({ default: m.ReptechInterchange })));
const ReptechEntities = lazy(() => import("@/components/reptech/ReptechEntities").then((m) => ({ default: m.ReptechEntities })));
const ReptechFiltersBar = lazy(() => import("@/components/reptech/ReptechFiltersBar").then((m) => ({ default: m.ReptechFiltersBar })));
const EnrichCard = lazy(() => import("@/components/reptech/EnrichCard").then((m) => ({ default: m.EnrichCard })));
const ReptechConfig = lazy(() => import("@/components/reptech/ReptechConfig").then((m) => ({ default: m.ReptechConfig })));
const HelpPanel = lazy(() => import("@/components/help/HelpPanel").then((m) => ({ default: m.HelpPanel })));
const ConnectionsPage = lazy(() => import("@/components/connections/ConnectionsPage").then((m) => ({ default: m.ConnectionsPage })));
const SettingsPanel = lazy(() => import("@/components/settings/SettingsPanel").then((m) => ({ default: m.SettingsPanel })));

// One line under each page title, in VeraLab's spirit: what question this page answers.
const SUBTITLES: Partial<Record<PageSection, string>> = {
  dati: "Cosa c'è nel progetto: file, mention e arricchimenti",
  collegamenti: "Da dove arrivano dati e AI, e lo stato di ogni collegamento",
  dashboard: "Volumi, sentiment e temi principali del periodo",
  sintesi: "Volumi, sentiment e temi principali del periodo",
  sentiment: "Cosa si dice in negativo, neutro e positivo, e perché",
  conversazioni: "Post, risposte, media e chi parla bene o male",
  impatto: "Picchi dei social e del traffico del sito, a confronto",
  traffico: "Sessioni, utenti, canali e pagine del sito",
  temi: "Di cosa si parla e come cambiano temi e brand nel tempo",
  ask: "Fai una domanda in italiano sui dati filtrati",
  report: "Insight del periodo, analisi dell'analista e domande",
  settings: "Chiavi dei modelli, membri e preferenze",
};

const TITLES: Record<PageSection, string> = {
  dati: "Dati",
  collegamenti: "Collegamenti",
  dashboard: "Dashboard",
  sintesi: "Sintesi",
  sentiment: "Sentiment",
  conversazioni: "Conversazioni",
  impatto: "Social e sito a confronto",
  traffico: "Traffico del sito",
  temi: "Temi e brand",
  ask: "Chiedi ai dati",
  report: "Report completo",
  settings: "Impostazioni",
  "rt-home": "Home",
  "rt-social": "Social media e altre interazioni digitali",
  "rt-news": "News database",
  "rt-comp": "Comparativa social e news",
  "rt-enti": "Enti vigilati",
  "rt-annual": "Vista annuale",
  "rt-report": "Reportistica",
  "rt-monitor": "Monitoraggio dei modelli",
  "rt-inter": "Interscambio flussi",
  "rt-config": "Configurazione",
};

// positivo/neutro/negativo/community/trend never reach the state: resolveSection turns them into a page + tab
const LENS_SECTIONS: PageSection[] = ["sintesi", "sentiment", "conversazioni", "temi", "impatto", "traffico", "report"];

function SectionFallback() {
  return <div className="rounded-lg border border-border p-6 text-sm text-muted-foreground">Caricamento sezione...</div>;
}

function AppInner() {
  const brand = useBranding();
  const [, setNamesTick] = useState(0);        // ridisegna le sezioni RepTech quando arrivano i nomi dei topic
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState<number | null>(null);
  const [section, setSectionRaw] = useState<PageSection>("dati");
  const [connectionsFocus, setConnectionsFocus] = useState<ConnectionManage | null>(null);
  // Tabs of Sentiment, Conversazioni and Temi e brand: a menu entry always opens the first tab; a balance segment,
  // a tab click or an old id (positivo/neutro/negativo/community/trend) picks another. Filters are kept by LensWorkspace.
  const [tabs, setTabs] = useState<PageTabs>(FIRST_TABS);
  const setTab = useCallback(<K extends TabbedSection>(k: K, t: PageTabs[K]) => setTabs((cur) => ({ ...cur, [k]: t })), []);
  // Any ordinary section change clears the Collegamenti focus, so the sidebar never auto-opens a card.
  const setSection = useCallback((id: Section) => {
    const r = resolveSection(id);
    setConnectionsFocus(null);
    setSectionRaw(r.section);
    setTabs((cur) => withTab(cur, r));
  }, []);
  const goConnections = useCallback((focus: ConnectionManage | null) => { setSectionRaw("collegamenti"); setConnectionsFocus(focus); }, []);
  const [preview, setPreview] = useState<IngestPreview | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [filters, setFilters] = useState<AnalyticsFilters>({});
  const [rtFilters, setRtFilters] = useState<ReptechFilters>({});
  const [helpOpen, setHelpOpen] = useState(false);
  const [helpTarget, setHelpTarget] = useState<string | undefined>(undefined);
  const closeHelp = useCallback(() => setHelpOpen(false), []);
  const projectKind = projects.find((p) => p.id === projectId)?.kind ?? "listening";
  const isReptech = projectKind === "reptech";

  async function refreshProjects() {
    const list = await listProjects();
    setProjects(list);
    setProjectId((cur) => nextProjectIdAfterRefresh(cur, list));
  }
  useEffect(() => {
    refreshProjects();
  }, []);
  // First load: listening projects open on the first VeraLab section; RepTech keeps its own entry page.
  const openedOnce = useRef(false);
  useEffect(() => {
    if (openedOnce.current || projectId === null || projects.length === 0) return;
    openedOnce.current = true;
    if (projects.find((p) => p.id === projectId)?.kind !== "reptech") setSection("sintesi");
  }, [projectId, projects]);

  function selectProject(id: number) {
    setProjectId(id);
    setSection(projects.find((p) => p.id === id)?.kind === "reptech" ? "dati" : "sintesi");
    setPreview(null);
    setFilters({});
    setRtFilters({});
  }

  const sidebar = (
    <Sidebar
      section={section}
      onSection={setSection}
      projectId={projectId}
      projects={projects}
      onSelectProject={selectProject}
      onCreated={(p) => {
        setProjects((prev) => [p, ...prev]);
        selectProject(p.id);
      }}
      onChanged={refreshProjects}
      onOpenAi={() => goConnections("ai-keys")}
      onHelp={() => setHelpOpen(true)}
    />
  );

  const topbarTitle = section === "settings" ? "Impostazioni" : projectId === null ? brand.name : TITLES[section];

  return (
    <AppShell sidebar={sidebar}>
      <Topbar title={topbarTitle} subtitle={section === "settings" ? (projectId !== null && !isReptech ? "Membri e preferenze dell'organizzazione" : SUBTITLES.settings) : projectId === null ? undefined : SUBTITLES[section]}>
        {section === "sintesi" && projectId !== null && !isReptech && (
          <Button size="sm" onClick={() => setSection("report")}>Report completo →</Button>
        )}
      </Topbar>
      <div className="flex-1 overflow-y-auto p-6">
        <Suspense fallback={<SectionFallback />}>
          {section === "settings" ? (
            <SettingsPanel kind={projectId === null ? undefined : projectKind} onGo={(f) => goConnections(f)} />
          ) : projectId === null ? (
            <div className="grid h-full place-items-center text-center">
              <div>
                <p className="text-lg font-medium">Nessun progetto scelto</p>
                <p className="mt-1 text-sm text-muted-foreground">Crea o scegli un progetto dal menu a sinistra.</p>
              </div>
            </div>
          ) : section === "collegamenti" ? (
            <ConnectionsPage projectId={projectId} onGo={(t) => setSection(t)} focus={connectionsFocus}
              onCollected={() => setReloadKey((k) => k + 1)} />
          ) : section === "dati" ? (
            preview ? (
              <MappingReview
                projectId={projectId}
                preview={preview}
                onDone={() => {
                  setPreview(null);
                  setReloadKey((k) => k + 1);
                }}
              />
            ) : (
              <div className="space-y-4">
                {!isReptech && <ConnectBanner onGo={() => goConnections(null)} />}
                {isReptech && <EnrichCard projectId={projectId} reloadKey={reloadKey} />}
                <UploadPanel projectId={projectId} onPreview={setPreview} allowBrandwatch={isReptech} />
                {isReptech && <SourcesPanel projectId={projectId} collapsible={false} onCollected={() => setReloadKey((k) => k + 1)} />}
                <DatasetList projectId={projectId} reloadKey={reloadKey} onChanged={() => setReloadKey((k) => k + 1)} />
                {!isReptech && <EnrichDataPanel projectId={projectId} reloadKey={reloadKey} />}
                <MentionsTable projectId={projectId} reloadKey={reloadKey} />
              </div>
            )
          ) : section === "rt-monitor" ? (
            <ReptechMonitor projectId={projectId} />
          ) : section === "rt-config" ? (
            <ReptechConfig key={helpTarget} projectId={projectId} initialSection={helpTarget} />
          ) : section === "rt-inter" ? (
            <ReptechInterchange projectId={projectId} onChanged={() => setReloadKey((k) => k + 1)} />
          ) : section.startsWith("rt-") ? (
            <div className="space-y-4">
              <ReptechFiltersBar projectId={projectId} value={rtFilters} onChange={setRtFilters} reloadKey={reloadKey}
                onNames={() => setNamesTick((t) => t + 1)}
                annualOnly={section === "rt-annual"} />
              {section === "rt-home" ? <ReptechHome projectId={projectId} filters={rtFilters} onFilters={setRtFilters} />
                : section === "rt-social" ? <ReptechSocial projectId={projectId} filters={rtFilters} onFilters={setRtFilters} />
                : section === "rt-news" ? <ReptechNews projectId={projectId} filters={rtFilters} />
                : section === "rt-comp" ? <ReptechComparison projectId={projectId} filters={rtFilters} />
                : section === "rt-annual" ? <ReptechAnnual projectId={projectId} filters={rtFilters} />
                : section === "rt-report" ? <ReptechReports projectId={projectId} filters={rtFilters} />
                : <ReptechEntities projectId={projectId} filters={rtFilters} onFilters={setRtFilters} />}
            </div>
          ) : LENS_SECTIONS.includes(section) ? (
            <LensWorkspace key={projectId} projectId={projectId} section={section as LensSection}
              tabs={tabs} onTab={setTab}
              onGo={(t) => (t === "brands" ? goConnections("brands") : t === "collegamenti" ? goConnections(null) : setSection(t as Section))} />
          ) : section === "dashboard" ? (
            <Dashboard projectId={projectId} filters={filters} onFilters={setFilters} />
          ) : section === "ask" ? (
            <AskPanel projectId={projectId} filters={filters} onFilters={setFilters} />
          ) : null}
        </Suspense>
      </div>
      {helpOpen && (
        <Suspense fallback={null}>
          <HelpPanel section={section} onClose={closeHelp}
            onConfigure={isReptech ? () => { setHelpTarget(section); setSection("rt-config"); setHelpOpen(false); } : undefined} />
        </Suspense>
      )}
    </AppShell>
  );
}

export default function App() {
  return (
    <AuthGate>
      <AppInner />
    </AuthGate>
  );
}
