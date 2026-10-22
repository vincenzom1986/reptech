import { Suspense, lazy, useEffect, useState } from "react";
import { AnalyticsFilters, IngestPreview, Project, listProjects } from "@/api";
import { AppShell } from "@/components/layout/AppShell";
import { Sidebar, Section } from "@/components/layout/Sidebar";
import { Topbar } from "@/components/layout/Topbar";
import { DatasetList } from "@/components/DatasetList";
import { SentimentEnrichCard } from "@/components/SentimentEnrichCard";
import { AgeEstimateCard } from "@/components/AgeEstimateCard";
import { AgeRefineCard } from "@/components/AgeRefineCard";
import { BwSyncCard } from "@/components/BwSyncCard";
import { UploadPanel } from "@/components/UploadPanel";
import { MappingReview } from "@/components/MappingReview";
import { MentionsTable } from "@/components/MentionsTable";
import { AuthGate } from "@/components/auth/AuthGate";
import { useAuthContext } from "@/auth";
import { Button } from "@/components/ui/button";
import { nextProjectIdAfterRefresh } from "@/appState";

const Dashboard = lazy(() => import("@/components/dashboard/Dashboard").then((m) => ({ default: m.Dashboard })));
const ThemesPanel = lazy(() => import("@/components/themes/ThemesPanel").then((m) => ({ default: m.ThemesPanel })));
const AskPanel = lazy(() => import("@/components/ask/AskPanel").then((m) => ({ default: m.AskPanel })));
const Report = lazy(() => import("@/components/report/Report").then((m) => ({ default: m.Report })));
const SettingsPanel = lazy(() => import("@/components/settings/SettingsPanel").then((m) => ({ default: m.SettingsPanel })));

const TITLES: Record<Section, string> = {
  dati: "Dati",
  dashboard: "Dashboard",
  temi: "Temi",
  ask: "Chiedi ai dati",
  report: "Report",
  settings: "Impostazioni",
};

function SectionFallback() {
  return <div className="rounded-lg border border-border p-6 text-sm text-muted-foreground">Caricamento sezione...</div>;
}

function AppInner() {
  const { me, logout } = useAuthContext();
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState<number | null>(null);
  const [section, setSection] = useState<Section>("dati");
  const [preview, setPreview] = useState<IngestPreview | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [filters, setFilters] = useState<AnalyticsFilters>({});

  async function refreshProjects() {
    const list = await listProjects();
    setProjects(list);
    setProjectId((cur) => nextProjectIdAfterRefresh(cur, list));
  }
  useEffect(() => {
    refreshProjects();
  }, []);

  function selectProject(id: number) {
    setProjectId(id);
    setSection("dati");
    setPreview(null);
    setFilters({});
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

  const topbarTitle = section === "settings" ? "Impostazioni" : projectId === null ? "Research.Insight" : TITLES[section];

  return (
    <AppShell sidebar={sidebar}>
      <Topbar title={topbarTitle}>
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
            <SettingsPanel />
          ) : projectId === null ? (
            <div className="grid h-full place-items-center text-center">
              <div>
                <p className="text-lg font-medium">Nessun progetto selezionato</p>
                <p className="mt-1 text-sm text-muted-foreground">Crea o scegli un progetto dalla sidebar per iniziare.</p>
              </div>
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
                <UploadPanel projectId={projectId} onPreview={setPreview} />
                <DatasetList projectId={projectId} reloadKey={reloadKey} onChanged={() => setReloadKey((k) => k + 1)} />
                <BwSyncCard projectId={projectId} />
                <SentimentEnrichCard projectId={projectId} reloadKey={reloadKey} />
                <AgeEstimateCard projectId={projectId} reloadKey={reloadKey} />
                <AgeRefineCard projectId={projectId} reloadKey={reloadKey} />
                <MentionsTable projectId={projectId} reloadKey={reloadKey} />
              </div>
            )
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
