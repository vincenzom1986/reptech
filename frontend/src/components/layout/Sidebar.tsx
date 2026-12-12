import { useEffect, useState } from "react";
import { BrainCircuit, ChevronDown, ClipboardCheck, Settings, Users } from "lucide-react";
import { Project } from "@/api";
import { cn } from "@/lib/utils";
import { Brand } from "./Brand";
import { ProjectSwitcher } from "./ProjectSwitcher";
import { useAuthContext } from "@/auth";
import { Icon, NAV_LISTENING, NavGroupDef, Section, groupOf, visibleGroups } from "./nav";

export type { Section } from "./nav";

function OrgNavButton({ id, label, icon: Icon, section, onSection, disabled }: {
  id: Section; label: string; icon: Icon; section: Section; onSection: (s: Section) => void; disabled?: boolean;
}) {
  return (
    <button
      onClick={() => onSection(id)}
      disabled={disabled}
      aria-current={section === id ? "page" : undefined}
      className={cn(
        "flex items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm transition-colors",
        "disabled:cursor-not-allowed disabled:opacity-40",
        section === id ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground",
      )}
    >
      <Icon className="h-4 w-4 shrink-0" /> {label}
    </button>
  );
}

/** Un gruppo del menu RepTech: intestazione che apre e chiude, voci con eventuale sottogruppo («Analisi»). */
function NavGroup({ group, expanded, onToggle, section, onSection, hasProject }: {
  group: NavGroupDef; expanded: boolean; onToggle: () => void;
  section: Section; onSection: (s: Section) => void; hasProject: boolean;
}) {
  const inside = group.items.some((i) => i.id === section);
  const panel = `nav-${group.id}`;
  return (
    <div className="flex flex-col gap-1">
      <button
        onClick={onToggle}
        aria-expanded={expanded}
        aria-controls={panel}
        className={cn(
          "flex items-center gap-2 rounded-md px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide transition-colors",
          inside ? "text-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground",
        )}
      >
        {group.label}
        <ChevronDown className={cn("ml-auto h-4 w-4 shrink-0 transition-transform", expanded ? "rotate-180" : "")} aria-hidden="true" />
      </button>
      {expanded && (
        <div id={panel} className="flex flex-col gap-1">
          {group.items.map((item, k) => (
            <div key={item.id} className="flex flex-col gap-1">
              {item.sub && group.items[k - 1]?.sub !== item.sub && (
                <div className="px-3 pt-1 text-[11px] font-medium text-muted-foreground">{item.sub}</div>
              )}
              <div className={cn("flex flex-col", item.sub ? "ml-4 border-l border-border pl-2" : "")}>
                <OrgNavButton id={item.id} label={item.label} icon={item.icon} section={section} onSection={onSection}
                  disabled={!hasProject && !item.org} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** Menu RepTech: Dashboard per tutti; Monitoraggio dei modelli, Interscambio Flussi e Amministrazione solo
 *  per il Supervisor. Il gruppo della voce attiva è sempre aperto; Dashboard è aperto all'ingresso. */
export function RepTechNav({ section, onSection, supervisor, hasProject }: {
  section: Section; onSection: (s: Section) => void; supervisor: boolean; hasProject: boolean;
}) {
  const active = groupOf(section)?.id;
  const [open, setOpen] = useState<Record<string, boolean>>({ dashboard: true });
  useEffect(() => {
    if (active) setOpen((o) => (o[active] ? o : { ...o, [active]: true }));
  }, [active]);
  return (
    <nav aria-label="Menu principale" className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
      {visibleGroups(supervisor).map((g) => {
        const expanded = open[g.id] ?? g.id === active;
        return (
          <NavGroup key={g.id} group={g} expanded={expanded} onToggle={() => setOpen((o) => ({ ...o, [g.id]: !expanded }))}
            section={section} onSection={onSection} hasProject={hasProject} />
        );
      })}
    </nav>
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
  listening,
  onSelectProject,
  onCreated,
  onChanged,
}: {
  section: Section;
  onSection: (s: Section) => void;
  projectId: number | null;
  projects: Project[];
  /** FEATURE_LISTENING: mostra il selettore dei progetti e il vecchio menu dei progetti listening */
  listening: boolean;
  onSelectProject: (id: number) => void;
  onCreated: (p: Project) => void;
  onChanged: () => void;
}) {
  const kind = projects.find((p) => p.id === projectId)?.kind ?? "listening";
  const { me } = useAuthContext();
  const supervisor = me?.user.role === "admin" || me?.user.role === "owner";
  const reptech = !listening || kind === "reptech";
  const workspaces = projects.filter((p) => p.kind === "reptech");
  return (
    <aside className="flex w-64 shrink-0 flex-col gap-4 border-r border-border bg-card/60 p-3">
      <div className="pt-1">
        <Brand />
      </div>
      {listening ? (
        <ProjectSwitcher projectId={projectId} projects={projects} onSelect={onSelectProject} onCreated={onCreated} onChanged={onChanged} />
      ) : workspaces.length > 1 && (
        <label className="flex flex-col gap-1 px-1 text-xs text-muted-foreground">Spazio di lavoro
          <select className="h-9 rounded-md border bg-background px-2 text-sm text-foreground" value={projectId ?? ""}
            onChange={(e) => onSelectProject(Number(e.target.value))}>
            {workspaces.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
      )}
      {reptech ? (
        <RepTechNav section={section} onSection={onSection} supervisor={supervisor} hasProject={projectId !== null} />
      ) : (
        <>
          <nav aria-label="Menu principale" className="flex flex-col gap-1">
            {NAV_LISTENING.map(({ id, label, icon }) => (
              <OrgNavButton key={id} id={id} label={label} icon={icon} section={section} onSection={onSection} disabled={projectId === null} />
            ))}
          </nav>
          {/* Voci dell'organizzazione, non di un progetto: sempre raggiungibili. */}
          <div className="mt-auto flex flex-col gap-1">
            {supervisor && <OrgNavButton id="rt-rdi" label="Classificazione testi" icon={ClipboardCheck} section={section} onSection={onSection} />}
            <SettingsGroup section={section} onSection={onSection} supervisor={supervisor} />
          </div>
        </>
      )}
      <OrgWatermark />
    </aside>
  );
}
