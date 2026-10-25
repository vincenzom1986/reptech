import { ArrowLeftRight, SlidersHorizontal, Building2, CalendarRange, Database, FileText, FlaskConical, GitCompare, Home, MessagesSquare, Newspaper, Settings, Tags } from "lucide-react";
import { Project } from "@/api";
import { cn } from "@/lib/utils";
import { Brand } from "./Brand";
import { ProjectSwitcher } from "./ProjectSwitcher";
import { useAuthContext } from "@/auth";

export type Section = "dati" | "dashboard" | "temi" | "ask" | "report" | "settings" | "sintesi" | "positivo" | "neutro" | "negativo" | "conversazioni" | "community" | "trend" | "impatto" | "traffico" | "rt-home" | "rt-social" | "rt-news" | "rt-comp" | "rt-enti" | "rt-annual" | "rt-report" | "rt-monitor" | "rt-inter" | "rt-config";

type NavItem = { id: Section; label: string; icon?: typeof Database };

// "Social web listening": the numbered sections of the VeraLab structure (no icons, like VeraLab).
const LENS_NAV: NavItem[] = [
  { id: "sintesi", label: "Sintesi" },
  { id: "positivo", label: "Positivo" },
  { id: "neutro", label: "Neutro" },
  { id: "negativo", label: "Negativo" },
  { id: "conversazioni", label: "Conversazioni rilevanti" },
  { id: "community", label: "Community" },
  { id: "trend", label: "Trend" },
  { id: "report", label: "Report completo" },
];
// "Web analytics": traffic data of the site (GA4 / Adobe connection or an imported export, to come).
const WEB_NAV: NavItem[] = [
  { id: "traffico", label: "Traffico del sito" },
  { id: "impatto", label: "Social e sito a confronto" },
];
// Service pages the dashboard needs to work: import the data and generate the themes.
// (The old Dashboard, "Chiedi ai dati" and the other panels are out of the menu for now but still in the code.)
const TOOLS_NAV: NavItem[] = [
  { id: "dati", label: "Dati", icon: Database },
  { id: "temi", label: "Temi", icon: Tags },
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
  const groups: { label?: string; numbered: boolean; items: NavItem[] }[] =
    kind === "reptech"
      ? [{ numbered: true, items: [...NAV_REPTECH, ...(supervisor ? NAV_REPTECH_SUPERVISOR : [])] }]
      : [
          { label: "Social web listening", numbered: true, items: LENS_NAV },
          { label: "Web analytics", numbered: true, items: WEB_NAV },
          { label: "Strumenti", numbered: false, items: TOOLS_NAV },
        ];
  return (
    <aside className="sidebar-dark flex w-64 shrink-0 flex-col gap-4 border-r border-white/10 p-3 text-white">
      <div className="pt-1">
        <Brand />
      </div>
      <ProjectSwitcher projectId={projectId} projects={projects} onSelect={onSelectProject} onCreated={onCreated} onChanged={onChanged} />
      <nav className="flex flex-col gap-0.5">
        {groups.map((g, gi) => (
          <div key={gi} className="flex flex-col gap-0.5">
            {g.label && <div className="mt-3 px-3 pb-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-white/35">{g.label}</div>}
            {g.items.map(({ id, label, icon: Icon }, i) => (
              <button
                key={id}
                disabled={projectId === null}
                onClick={() => onSection(id)}
                aria-current={section === id ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-[10px] px-3 py-2 text-[13.5px] transition-colors",
                  "disabled:opacity-40 disabled:cursor-not-allowed",
                  section === id
                    ? "bg-gradient-to-r from-primary/30 to-[hsl(var(--primary-2))]/10 font-medium text-white shadow-[inset_3px_0_0_hsl(var(--primary))]"
                    : "text-white/60 hover:bg-white/5 hover:text-white",
                )}
              >
                {g.numbered && (
                  <span className={cn("w-5 shrink-0 text-[11px] tabular-nums", section === id ? "text-[#ff7cc4]" : "opacity-50")}>
                    {String(i + 1).padStart(2, "0")}
                  </span>
                )}
                {Icon && <Icon className="h-4 w-4 shrink-0" />}
                <span className="truncate">{label}</span>
              </button>
            ))}
          </div>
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
