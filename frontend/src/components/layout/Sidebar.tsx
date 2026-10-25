import { ArrowLeftRight, SlidersHorizontal, BarChart3, Building2, CalendarRange, Database, FileText, FlaskConical, GitCompare, Home, MessageCircleQuestion, MessagesSquare, Newspaper, Settings, Tags } from "lucide-react";
import { Project } from "@/api";
import { cn } from "@/lib/utils";
import { Brand } from "./Brand";
import { ProjectSwitcher } from "./ProjectSwitcher";
import { useAuthContext } from "@/auth";

export type Section = "dati" | "dashboard" | "temi" | "ask" | "report" | "settings" | "rt-home" | "rt-social" | "rt-news" | "rt-comp" | "rt-enti" | "rt-annual" | "rt-report" | "rt-monitor" | "rt-inter" | "rt-config";

const NAV: { id: Section; label: string; icon: typeof Database }[] = [
  { id: "dati", label: "Dati", icon: Database },
  { id: "dashboard", label: "Dashboard", icon: BarChart3 },
  { id: "temi", label: "Temi", icon: Tags },
  { id: "ask", label: "Chiedi ai dati", icon: MessageCircleQuestion },
  { id: "report", label: "Report", icon: FileText },
];

// RepTech (RF-WEB-DASH): homepage di sintesi, social e interazioni digitali, news, comparativa, enti vigilati
const NAV_REPTECH: { id: Section; label: string; icon: typeof Database }[] = [
  { id: "rt-home", label: "Home", icon: Home },
  { id: "rt-social", label: "Social e interazioni", icon: MessagesSquare },
  { id: "rt-news", label: "News", icon: Newspaper },
  { id: "rt-comp", label: "Comparativa", icon: GitCompare },
  { id: "rt-enti", label: "Enti vigilati", icon: Building2 },
  { id: "rt-annual", label: "Vista annuale", icon: CalendarRange },
  { id: "rt-report", label: "Report", icon: FileText },
  { id: "dati", label: "Dati", icon: Database },
];
// RF-WEB-RUO-OBB-002: monitoraggio modelli e interscambio flussi solo per il RepTech Supervisor
const NAV_REPTECH_SUPERVISOR: typeof NAV_REPTECH = [
  { id: "rt-monitor", label: "Monitoraggio modelli", icon: FlaskConical },
  { id: "rt-inter", label: "Interscambio flussi", icon: ArrowLeftRight },
  { id: "rt-config", label: "Configurazione", icon: SlidersHorizontal },
];

function OrgWatermark() {
  const { me } = useAuthContext();
  return <div className="px-2 text-[10px] text-white/30">{me?.org.name ?? ""}</div>;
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
  const kind = projects.find((p) => p.id === projectId)?.kind ?? "listening";
  const { me } = useAuthContext();
  const supervisor = me?.user.role === "admin" || me?.user.role === "owner";
  const nav = kind === "reptech" ? [...NAV_REPTECH, ...(supervisor ? NAV_REPTECH_SUPERVISOR : [])] : NAV;
  return (
    <aside className="sidebar-dark flex w-64 shrink-0 flex-col gap-4 border-r border-white/10 p-3 text-white">
      <div className="pt-1">
        <Brand />
      </div>
      <ProjectSwitcher projectId={projectId} projects={projects} onSelect={onSelectProject} onCreated={onCreated} onChanged={onChanged} />
      <nav className="flex flex-col gap-0.5">
        {nav.map(({ id, label, icon: Icon }, i) => (
          <button
            key={id}
            disabled={projectId === null}
            onClick={() => onSection(id)}
            className={cn(
              "flex items-center gap-2.5 rounded-[10px] px-3 py-2 text-[13.5px] transition-colors",
              "disabled:opacity-40 disabled:cursor-not-allowed",
              section === id
                ? "bg-gradient-to-r from-primary/30 to-[hsl(var(--primary-2))]/10 font-medium text-white shadow-[inset_3px_0_0_hsl(var(--primary))]"
                : "text-white/60 hover:bg-white/5 hover:text-white",
            )}
          >
            <span className={cn("w-5 shrink-0 text-[11px] tabular-nums", section === id ? "text-[#ff7cc4]" : "opacity-50")}>
              {String(i + 1).padStart(2, "0")}
            </span>
            <Icon className="h-4 w-4 shrink-0" />
            <span className="truncate">{label}</span>
          </button>
        ))}
      </nav>
      <button
        onClick={() => onSection("settings")}
        className={cn(
          "mt-auto flex items-center gap-2.5 rounded-[10px] px-3 py-2 text-[13.5px] transition-colors",
          section === "settings"
            ? "bg-gradient-to-r from-primary/30 to-[hsl(var(--primary-2))]/10 font-medium text-white shadow-[inset_3px_0_0_hsl(var(--primary))]"
            : "text-white/60 hover:bg-white/5 hover:text-white",
        )}
      >
        <span className="w-5 shrink-0 text-[11px] tabular-nums opacity-50" aria-hidden="true" />
        <Settings className="h-4 w-4 shrink-0" />
        <span>Impostazioni</span>
      </button>
      <OrgWatermark />
    </aside>
  );
}
