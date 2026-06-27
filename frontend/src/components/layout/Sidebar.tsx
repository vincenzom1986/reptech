import { BarChart3, Database, FileText, MessageCircleQuestion, Settings, Tags } from "lucide-react";
import { Project } from "@/api";
import { cn } from "@/lib/utils";
import { Brand } from "./Brand";
import { ProjectSwitcher } from "./ProjectSwitcher";
import { useAuthContext } from "@/auth";

export type Section = "dati" | "dashboard" | "temi" | "ask" | "report" | "settings";

const NAV: { id: Section; label: string; icon: typeof Database }[] = [
  { id: "dati", label: "Dati", icon: Database },
  { id: "dashboard", label: "Dashboard", icon: BarChart3 },
  { id: "temi", label: "Temi", icon: Tags },
  { id: "ask", label: "Chiedi ai dati", icon: MessageCircleQuestion },
  { id: "report", label: "Report", icon: FileText },
];

function OrgWatermark() {
  const { me } = useAuthContext();
  return <div className="px-2 text-[10px] text-muted-foreground">{me?.org.name ?? "Research.Insight"}</div>;
}

export function Sidebar({
  section,
  onSection,
  projectId,
  projects,
  onSelectProject,
  onCreated,
  onChanged,
}: {
  section: Section;
  onSection: (s: Section) => void;
  projectId: number | null;
  projects: Project[];
  onSelectProject: (id: number) => void;
  onCreated: (p: Project) => void;
  onChanged: () => void;
}) {
  return (
    <aside className="flex w-64 shrink-0 flex-col gap-4 border-r border-border bg-card/60 p-3">
      <div className="pt-1">
        <Brand />
      </div>
      <ProjectSwitcher projectId={projectId} projects={projects} onSelect={onSelectProject} onCreated={onCreated} onChanged={onChanged} />
      <nav className="flex flex-col gap-1">
        {NAV.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            disabled={projectId === null}
            onClick={() => onSection(id)}
            className={cn(
              "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
              "disabled:opacity-40 disabled:cursor-not-allowed",
              section === id ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            <Icon className="h-4 w-4" /> {label}
          </button>
        ))}
      </nav>
      <button
        onClick={() => onSection("settings")}
        className={cn(
          "mt-auto flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
          section === "settings" ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground",
        )}
      >
        <Settings className="h-4 w-4" /> Impostazioni
      </button>
      <OrgWatermark />
    </aside>
  );
}
