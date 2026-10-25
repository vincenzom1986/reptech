import { Settings } from "lucide-react";
import { Project } from "@/api";
import { cn } from "@/lib/utils";
import { navGroups, type Section } from "@/lib/nav";
import { Brand } from "./Brand";
import { ProjectSwitcher } from "./ProjectSwitcher";
import { useAuthContext } from "@/auth";

export type { Section } from "@/lib/nav";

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
  const groups = navGroups(kind, supervisor);
  return (
    <aside className="sidebar-dark flex w-64 shrink-0 flex-col gap-4 border-r border-white/10 p-3 text-white">
      <div className="pt-1">
        <Brand />
      </div>
      <ProjectSwitcher projectId={projectId} projects={projects} onSelect={onSelectProject} onCreated={onCreated} onChanged={onChanged} />
      <nav className="flex flex-col gap-0.5">
        {groups.map((g) => (
          <div key={g.id} className="flex flex-col gap-0.5">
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
