import { loadBranding, useBranding } from "@/lib/branding";
import { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { CircleHelp } from "lucide-react";
import { AnalyticsFilters, IngestPreview, Project, ReptechFilters, createProject, listProjects } from "@/api";
import { AppShell } from "@/components/layout/AppShell";
import { Sidebar } from "@/components/layout/Sidebar";
import { Mode, Section, allowed, helpKey, isOrgSection, landing, nextWorkspace, roleLabel, sectionTitle } from "@/components/layout/nav";
import { Topbar } from "@/components/layout/Topbar";
import { DatasetList } from "@/components/DatasetList";
import { SentimentEnrichCard } from "@/components/SentimentEnrichCard";
import { AgeEstimateCard } from "@/components/AgeEstimateCard";
import { AgeRefineCard } from "@/components/AgeRefineCard";
import { UploadPanel } from "@/components/UploadPanel";
import { MappingReview } from "@/components/MappingReview";
import { MentionsTable } from "@/components/MentionsTable";
import { AuthGate } from "@/components/auth/AuthGate";
import { useAuthContext } from "@/auth";
import { Button } from "@/components/ui/button";
import { setNavIntent } from "@/lib/navIntent";
import { MaintenanceBanner } from "@/components/service/MaintenanceBanner";
import { expiryText } from "@/lib/service";

const Dashboard = lazy(() => import("@/components/dashboard/Dashboard").then((m) => ({ default: m.Dashboard })));
const ThemesPanel = lazy(() => import("@/components/themes/ThemesPanel").then((m) => ({ default: m.ThemesPanel })));
const AskPanel = lazy(() => import("@/components/ask/AskPanel").then((m) => ({ default: m.AskPanel })));
const Report = lazy(() => import("@/components/report/Report").then((m) => ({ default: m.Report })));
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
const EngineParamsCard = lazy(() => import("@/components/reptech/EngineParamsCard").then((m) => ({ default: m.EngineParamsCard })));
const NonPrivateAccountsCard = lazy(() => import("@/components/reptech/NonPrivateAccountsCard").then((m) => ({ default: m.NonPrivateAccountsCard })));
const RdiSection = lazy(() => import("@/components/reptech/rdi/RdiSection").then((m) => ({ default: m.RdiSection })));
const ReptechConfig = lazy(() => import("@/components/reptech/ReptechConfig").then((m) => ({ default: m.ReptechConfig })));
const HelpPanel = lazy(() => import("@/components/help/HelpPanel").then((m) => ({ default: m.HelpPanel })));
const AiSettings = lazy(() => import("@/components/settings/ai/AiSettings").then((m) => ({ default: m.AiSettings })));
const SettingsPanel = lazy(() => import("@/components/settings/SettingsPanel").then((m) => ({ default: m.SettingsPanel })));

const SupportPage = lazy(() => import("@/components/service/SupportPage").then((m) => ({ default: m.SupportPage })));
const NoticesAdmin = lazy(() => import("@/components/service/NoticesAdmin").then((m) => ({ default: m.NoticesAdmin })));
const HelpdeskAdmin = lazy(() => import("@/components/service/HelpdeskAdmin").then((m) => ({ default: m.HelpdeskAdmin })));
const MailAdmin = lazy(() => import("@/components/service/MailAdmin").then((m) => ({ default: m.MailAdmin })));
const DirectoryAdmin = lazy(() => import("@/components/service/DirectoryAdmin").then((m) => ({ default: m.DirectoryAdmin })));

const MONITOR_TAB = { "rt-mon-play": "playground", "rt-mon-bias": "bias", "rt-mon-models": "models" } as const;
const CONFIG_TAB = { "rt-cfg-help": "help", "rt-cfg-rules": "rules", "rt-cfg-audit": "audit", "rt-cfg-retention": "retention" } as const;

function SectionFallback() {
  return <div className="rounded-lg border border-border p-6 text-sm text-muted-foreground">Caricamento sezione...</div>;
}

function AppInner() {
  const { me, logout } = useAuthContext();
  const brand = useBranding();
  const [, setNamesTick] = useState(0);        // ridisegna le sezioni RepTech quando arrivano i nomi dei topic
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState<number | null>(null);
  const [wanted, setSection] = useState<Section>("rt-home");
  const [loaded, setLoaded] = useState(false);
  const [preview, setPreview] = useState<IngestPreview | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  // fine di un «Ricalcola»: il riquadro dei parametri del motore rilegge quali valori sono in uso
  const [enrichDoneKey, setEnrichDoneKey] = useState(0);
  const onEnrichDone = useCallback(() => setEnrichDoneKey((k) => k + 1), []);
  const [filters, setFilters] = useState<AnalyticsFilters>({});
  const [rtFilters, setRtFilters] = useState<ReptechFilters>({});
  const [noticesKey, setNoticesKey] = useState(0);
  const [helpOpen, setHelpOpen] = useState(false);
  const [helpTarget, setHelpTarget] = useState<string | undefined>(undefined);
  const closeHelp = useCallback(() => setHelpOpen(false), []);
  /** Navigazione fra sezioni con una scheda preselezionata (es. Modelli AI). */
  const navigate = useCallback((target: Section, tab?: string) => {
    if (tab) setNavIntent(target, tab);
    setSection(target);
  }, []);
  const isReptech = projects.find((p) => p.id === projectId)?.kind === "reptech";
  // Listening nascosto (FEATURE_LISTENING spento): esiste solo lo spazio di lavoro RepTech, anche quando è vuoto.
  const mode: Mode = !brand.listening || isReptech ? "reptech" : "listening";
  const canManage = me?.user.role === "admin" || me?.user.role === "owner";
  // una sezione non ammessa per il ruolo o per lo spazio aperto ripiega sulla pagina d'arrivo
  const section: Section = allowed(wanted, canManage, mode) ? wanted : landing(mode);

  async function refreshProjects() {
    const [list, b] = await Promise.all([listProjects(), loadBranding()]);
    setProjects(list);
    setProjectId((cur) => nextWorkspace(cur, list, b.listening));
    setLoaded(true);
  }
  useEffect(() => {
    refreshProjects();
  }, []);

  function selectProject(id: number, list: Project[] = projects) {
    setProjectId(id);
    setSection(list.find((p) => p.id === id)?.kind === "reptech" ? "rt-home" : "dati");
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
      listening={brand.listening}
      onSelectProject={(id) => selectProject(id)}
      onCreated={(p) => {
        setProjects((prev) => [p, ...prev]);
        selectProject(p.id, [p, ...projects]);
      }}
      onChanged={refreshProjects}
    />
  );

  const topbarTitle = isOrgSection(section) || projectId !== null ? sectionTitle(section, mode) : brand.name;
  const [creating, setCreating] = useState(false);
  async function createWorkspace() {
    setCreating(true);
    try {
      const p = await createProject("RepTech", undefined, "reptech");
      setProjects((prev) => [p, ...prev]);
      selectProject(p.id, [p, ...projects]);
    } finally {
      setCreating(false);
    }
  }

  return (
    <AppShell sidebar={sidebar}>
      <Topbar title={topbarTitle}>
        <Button variant="outline" size="sm" onClick={() => setHelpOpen(true)} aria-haspopup="dialog">
          <CircleHelp className="mr-1 h-4 w-4" /> Aiuto
        </Button>
        {me && (
          <div className="flex items-center gap-3 text-sm">
            <span className="text-muted-foreground hidden sm:inline">{me.org.name}</span>
            <span className="flex flex-col items-end leading-tight">
              <span className="font-medium">{me.user.name ?? me.user.email}</span>
              {mode === "reptech" && <span className="text-xs text-muted-foreground">{roleLabel(me.user.role)}</span>}
            </span>
            <Button variant="ghost" size="sm" onClick={logout}>
              Esci
            </Button>
          </div>
        )}
      </Topbar>
      <MaintenanceBanner reloadKey={noticesKey} />
      {me?.password?.warn && (
        <div role="status" className="flex flex-wrap items-center gap-3 border-b border-border bg-muted px-6 py-2 text-sm">
          <span>{expiryText(me.password)} Cambiala prima della scadenza per non restare bloccato.</span>
          <Button size="sm" variant="outline" onClick={() => setSection("rt-support")}>Cambia password</Button>
        </div>
      )}
      {(section === "ai" && canManage) || section === "rt-rdi" ? (
        // pagine a tutta altezza: scorre solo il contenuto, le barre dei pulsanti restano fuori
        <div className="flex min-h-0 flex-1 flex-col">
          <Suspense fallback={<div className="p-6"><SectionFallback /></div>}>
            {section === "ai"
              ? <AiSettings onGoRehearsal={() => navigate("rt-rdi", "new")} />
              : <RdiSection onNavigate={navigate}
                  production={mode !== "reptech" ? undefined : projectId !== null
                    ? <ReptechMonitor projectId={projectId} tab="evaluation" />
                    : <p className="text-sm text-muted-foreground">Per valutare il modello in produzione serve lo spazio di lavoro.</p>} />}
          </Suspense>
        </div>
      ) : (
      <div className="flex-1 overflow-y-auto p-6">
        <Suspense fallback={<SectionFallback />}>
          {section === "settings" || section === "ai" ? (
            <SettingsPanel title={mode === "reptech" ? "Utenti e ruoli" : undefined} />
          ) : section === "rt-support" ? (
            <SupportPage section={wanted} />
          ) : section === "rt-cfg-notices" ? (
            <NoticesAdmin onChanged={() => setNoticesKey((k) => k + 1)} />
          ) : section === "rt-cfg-helpdesk" ? (
            <HelpdeskAdmin />
          ) : section === "rt-cfg-mail" ? (
            <MailAdmin />
          ) : section === "rt-cfg-directory" ? (
            <DirectoryAdmin />
          ) : !loaded ? (
            <SectionFallback />
          ) : projectId === null ? (
            <div className="grid h-full place-items-center text-center">
              {brand.listening ? (
                <div>
                  <p className="text-lg font-medium">Nessun progetto selezionato</p>
                  <p className="mt-1 text-sm text-muted-foreground">Crea o scegli un progetto dalla sidebar per iniziare.</p>
                </div>
              ) : (
                <div>
                  <p className="text-lg font-medium">Lo spazio di lavoro non è ancora pronto</p>
                  <p className="mt-1 text-sm text-muted-foreground">
                    {canManage ? "Crealo per caricare i dizionari e i dati." : "Lo crea il RepTech Supervisor: riprova più tardi."}
                  </p>
                  {canManage && <Button className="mt-4" onClick={createWorkspace} disabled={creating}>Crea lo spazio di lavoro</Button>}
                </div>
              )}
            </div>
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
                {isReptech && <EnrichCard projectId={projectId} reloadKey={reloadKey} onDone={onEnrichDone} />}
                {isReptech && <EngineParamsCard projectId={projectId} reloadKey={reloadKey + enrichDoneKey} />}
                {isReptech && <NonPrivateAccountsCard projectId={projectId} reloadKey={reloadKey + enrichDoneKey} />}
                <UploadPanel projectId={projectId} onPreview={setPreview} />
                <SourcesPanel projectId={projectId} onCollected={() => setReloadKey((k) => k + 1)} />
                <DatasetList projectId={projectId} reloadKey={reloadKey} onChanged={() => setReloadKey((k) => k + 1)} />
                {!isReptech && <SentimentEnrichCard projectId={projectId} reloadKey={reloadKey} />}
                {!isReptech && <AgeEstimateCard projectId={projectId} reloadKey={reloadKey} />}
                {!isReptech && <AgeRefineCard projectId={projectId} reloadKey={reloadKey} />}
                <MentionsTable projectId={projectId} reloadKey={reloadKey}
                  title={isReptech ? "Righe importate" : undefined}
                  hint={isReptech ? "Controllo dell'import: tutte le righe caricate, anche quelle escluse dall'analisi. I contenuti analizzati si leggono in Dashboard › Social e interazioni e News." : undefined} />
              </div>
            )
          ) : section in MONITOR_TAB ? (
            <ReptechMonitor projectId={projectId} tab={MONITOR_TAB[section as keyof typeof MONITOR_TAB]} onOpenAi={() => setSection("ai")} />
          ) : section in CONFIG_TAB ? (
            <ReptechConfig key={helpTarget} projectId={projectId} tab={CONFIG_TAB[section as keyof typeof CONFIG_TAB]} initialSection={helpTarget} />
          ) : section === "rt-inter-up" || section === "rt-inter-down" ? (
            <ReptechInterchange projectId={projectId} part={section === "rt-inter-up" ? "upload" : "download"} onChanged={() => setReloadKey((k) => k + 1)} />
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
          ) : section === "dashboard" ? (
            <Dashboard projectId={projectId} filters={filters} onFilters={setFilters} />
          ) : section === "temi" ? (
            <ThemesPanel projectId={projectId} filters={filters} />
          ) : section === "ask" ? (
            <AskPanel projectId={projectId} filters={filters} />
          ) : (
            <Report projectId={projectId} filters={filters} onFilters={setFilters} channels={[]} />
          )}
        </Suspense>
      </div>
      )}
      {helpOpen && (
        <Suspense fallback={null}>
          <HelpPanel section={helpKey(section)} onClose={closeHelp}
            onConfigure={isReptech && canManage ? () => { setHelpTarget(helpKey(section)); setSection("rt-cfg-help"); setHelpOpen(false); } : undefined} />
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
