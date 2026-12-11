import { useState } from "react";
import { ArrowLeftRight, BrainCircuit, ChevronDown, ClipboardCheck, Settings, Users, SlidersHorizontal, BarChart3, Building2, CalendarRange, Database, FileText, FlaskConical, GitCompare, Home, MessageCircleQuestion, MessagesSquare, Newspaper, Tags } from "lucide-react";
import { Project } from "@/api";
import { cn } from "@/lib/utils";
import { Brand } from "./Brand";
import { ProjectSwitcher } from "./ProjectSwitcher";
import { useAuthContext } from "@/auth";

export type Section = "dati" | "dashboard" | "temi" | "ask" | "report" | "settings" | "rt-home" | "rt-social" | "rt-news" | "rt-comp" | "rt-enti" | "rt-annual" | "rt-report" | "rt-monitor" | "rt-inter" | "rt-config" | "rt-rdi" | "ai";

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

function OrgNavButton({ id, label, icon: Icon, section, onSection }: {
  id: Section; label: string; icon: typeof Database; section: Section; onSection: (s: Section) => void;
}) {
  return (
    <button
      onClick={() => onSection(id)}
      aria-current={section === id ? "page" : undefined}
      className={cn(
        "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
        section === id ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground",
      )}
    >
      <Icon className="h-4 w-4" /> {label}
    </button>
  );
}

export const SETTINGS_SECTIONS: Section[] = ["settings", "ai"];

/** Impostazioni: gruppo apribile con Organizzazione e Modelli AI (solo admin/owner). Aperto quando
 *  una delle due voci è attiva. */
export function SettingsGroup({ section, onSection, supervisor }: {
  section: Section; onSection: (s: Section) => void; supervisor: boolean;
}) {
  const inside = SETTINGS_SECTIONS.includes(section);
  const [open, setOpen] = useState(inside);
  const expanded = open || inside;
  return (
    <div className="flex flex-col gap-1">
      <button
        onClick={() => setOpen(!expanded)}
        aria-expanded={expanded}
        aria-controls="nav-impostazioni"
        className={cn(
          "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
          inside ? "font-medium text-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground",
        )}
      >
        <Settings className="h-4 w-4" /> Impostazioni
        <ChevronDown className={cn("ml-auto h-4 w-4 transition-transform", expanded ? "rotate-180" : "")} aria-hidden="true" />
      </button>
      {expanded && (
        <div id="nav-impostazioni" className="ml-4 flex flex-col gap-1 border-l border-border pl-2">
          <OrgNavButton id="settings" label="Organizzazione" icon={Users} section={section} onSection={onSection} />
          {supervisor && <OrgNavButton id="ai" label="Modelli AI" icon={BrainCircuit} section={section} onSection={onSection} />}
        </div>
      )}
    </div>
  );
}

function OrgWatermark() {
  const { me } = useAuthContext();
  return <div className="px-2 text-[10px] text-muted-foreground">{me?.org.name ?? ""}</div>;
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
    <aside className="flex w-64 shrink-0 flex-col gap-4 border-r border-border bg-card/60 p-3">
      <div className="pt-1">
        <Brand />
      </div>
      <ProjectSwitcher projectId={projectId} projects={projects} onSelect={onSelectProject} onCreated={onCreated} onChanged={onChanged} />
      <nav className="flex flex-col gap-1">
        {nav.map(({ id, label, icon: Icon }) => (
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
      {/* Voci dell'organizzazione, non di un progetto: sempre raggiungibili. */}
      <div className="mt-auto flex flex-col gap-1">
        {supervisor && <OrgNavButton id="rt-rdi" label="Valutazione su dataset" icon={ClipboardCheck} section={section} onSection={onSection} />}
        <SettingsGroup section={section} onSection={onSection} supervisor={supervisor} />
      </div>
      <OrgWatermark />
    </aside>
  );
}
