import { useBranding } from "@/lib/branding";
import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { CircleHelp } from "lucide-react";
import { AnalyticsFilters, IngestPreview, Project, ReptechFilters, listProjects } from "@/api";
import { AppShell } from "@/components/layout/AppShell";
import { Sidebar, Section } from "@/components/layout/Sidebar";
import type { LensSection } from "@/components/lens/ctx";
import { Topbar } from "@/components/layout/Topbar";
import { AiStatusChip } from "@/components/ai/AiStatusChip";
import { DatasetList } from "@/components/DatasetList";
import { EnrichDataPanel } from "@/components/EnrichDataPanel";
import { ConnectBanner } from "@/components/connections/ConnectBanner";
import type { ConnectionManage } from "@/lib/connections";
import { UploadPanel } from "@/components/UploadPanel";
import { MappingReview } from "@/components/MappingReview";
import { MentionsTable } from "@/components/MentionsTable";
import { AuthGate } from "@/components/auth/AuthGate";
import { useAuthContext } from "@/auth";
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
const SUBTITLES: Partial<Record<Section, string>> = {
  dati: "Cosa c'è nel progetto: file importati, mention e arricchimenti",
  collegamenti: "Da dove arrivano i dati e l'AI, e lo stato di ogni collegamento",
  dashboard: "Il quadro del periodo: volumi, sentiment e temi principali",
  sintesi: "Il quadro del periodo: volumi, sentiment e temi principali",
  positivo: "Cosa genera apprezzamento e chi lo esprime",
  neutro: "Cosa c'è dietro il sentiment neutro: canali, temi e contenuti",
  negativo: "Aree critiche, cause e momenti in cui emergono",
  conversazioni: "Post, contenuti e media che hanno guidato la conversazione",
  community: "Promoter e detractor: chi parla bene e chi parla male",
  trend: "Evoluzione nel tempo di volumi, temi e brand: chi si cita di più e come cambia",
  impatto: "Picchi di conversazione social e traffico del sito, a confronto",
  traffico: "Sessioni, utenti, canali di acquisizione e pagine del sito",
  temi: "Di cosa si parla e come i temi si collegano tra loro",
  ask: "Fai una domanda in italiano sui dati filtrati",
  report: "Insight automatici del periodo, analisi dell'analista e domande ai dati",
  settings: "Chiavi dei modelli, membri e preferenze",
};

const TITLES: Record<Section, string> = {
  dati: "Dati",
  collegamenti: "Collegamenti",
  dashboard: "Dashboard",
  sintesi: "Sintesi",
  positivo: "Positivo",
  neutro: "Neutro",
  negativo: "Negativo",
  conversazioni: "Conversazioni rilevanti",
  community: "Community",
  trend: "Trend e brand",
  impatto: "Social e sito a confronto",
  traffico: "Traffico del sito",
  temi: "Temi",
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

const LENS_SECTIONS: Section[] = ["sintesi", "positivo", "neutro", "negativo", "conversazioni", "community", "trend", "temi", "impatto", "traffico", "report"];

function SectionFallback() {
  return <div className="rounded-lg border border-border p-6 text-sm text-muted-foreground">Caricamento sezione...</div>;
}

function AppInner() {
  const { me, logout } = useAuthContext();
  const brand = useBranding();
  const [, setNamesTick] = useState(0);        // ridisegna le sezioni RepTech quando arrivano i nomi dei topic
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState<number | null>(null);
  const [section, setSectionRaw] = useState<Section>("dati");
  const [connectionsFocus, setConnectionsFocus] = useState<ConnectionManage | null>(null);
  // Any ordinary section change clears the Collegamenti focus, so the sidebar never auto-opens a card.
  const setSection = useCallback((s: Section) => { setConnectionsFocus(null); setSectionRaw(s); }, []);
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
    />
  );

  const topbarTitle = section === "settings" ? "Impostazioni" : projectId === null ? brand.name : TITLES[section];

  return (
    <AppShell sidebar={sidebar}>
      <Topbar title={topbarTitle} subtitle={section === "settings" ? (projectId !== null && !isReptech ? "Membri e preferenze dell'organizzazione" : SUBTITLES.settings) : projectId === null ? undefined : SUBTITLES[section]}>
        {section === "sintesi" && projectId !== null && !isReptech && (
          <Button size="sm" onClick={() => setSection("report")}>Report completo →</Button>
        )}
        {projectId !== null && !isReptech && <AiStatusChip onOpen={() => goConnections("ai-keys")} />}
        <Button variant="outline" size="sm" onClick={() => setHelpOpen(true)} aria-haspopup="dialog">
          <CircleHelp className="mr-1 h-4 w-4" /> Aiuto
        </Button>
        {me && (
          <div className="flex items-center gap-3 text-sm">
            <span className="text-muted-foreground hidden sm:inline">{me.org.name}</span>
            <span className="font-medium">{me.user.name ?? me.user.email}</span>
            <Button variant="ghost" size="sm" onClick={logout}>
              Esci
            </Button>
          </div>
        )}
      </Topbar>
      <div className="flex-1 overflow-y-auto p-6">
        <Suspense fallback={<SectionFallback />}>
          {section === "settings" ? (
            <SettingsPanel kind={projectId === null ? undefined : projectKind} onGo={(f) => goConnections(f)} />
          ) : projectId === null ? (
            <div className="grid h-full place-items-center text-center">
              <div>
                <p className="text-lg font-medium">Nessun progetto selezionato</p>
                <p className="mt-1 text-sm text-muted-foreground">Crea o scegli un progetto dalla sidebar per iniziare.</p>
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
