import { CircleHelp, LogOut, Settings } from "lucide-react";
import { Project } from "@/api";
import { cn } from "@/lib/utils";
import { navGroups, type Section } from "@/lib/nav";
import { Brand } from "./Brand";
import { ProjectSwitcher } from "./ProjectSwitcher";
import { useAuthContext } from "@/auth";
import { AiStatusChip } from "@/components/ai/AiStatusChip";

export type { Section } from "@/lib/nav";

const FOOT_BTN = "flex items-center gap-2 rounded-[10px] px-3 py-1.5 text-[12.5px] text-white/60 transition-colors hover:bg-white/5 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";

/** Bottom block: AI state (compact), help, who is signed in (name + organization) and sign-out. */
export function AccountBlockView({ showAi, onOpenAi, onHelp, me, logout }: {
  showAi: boolean; onOpenAi: () => void; onHelp: () => void;
  me: { user: { name?: string | null; email: string }; org: { name: string } } | null | undefined; logout: () => void;
}) {
  return (
    <div className="flex shrink-0 flex-col gap-1 border-t border-white/10 pt-3">
      {showAi && <div className="px-3 pb-1"><AiStatusChip compact onOpen={onOpenAi} /></div>}
      <button type="button" onClick={onHelp} aria-haspopup="dialog" className={FOOT_BTN}>
        <CircleHelp className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>Aiuto</span>
      </button>
      {me && (
        <div className="flex items-center gap-1">
          <div className="min-w-0 flex-1 px-3 leading-tight">
            <div className="truncate text-[12.5px] font-medium text-white/80" title={me.user.name ?? me.user.email}>{me.user.name ?? me.user.email}</div>
            <div className="truncate text-[10.5px] text-white/60">{me.org.name}</div>
          </div>
          <button type="button" onClick={logout} className={FOOT_BTN}>
            <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Esci</span>
          </button>
        </div>
      )}
    </div>
  );
}

function AccountBlock(props: { showAi: boolean; onOpenAi: () => void; onHelp: () => void }) {
  const { me, logout } = useAuthContext();
  return <AccountBlockView {...props} me={me} logout={logout} />;
}

export function Sidebar({
  section,
  onSection,
  projectId,
  projects,
  onSelectProject,
  onCreated,
  onChanged,
  onOpenAi,
  onHelp,
}: {
  section: Section;
  onSection: (s: Section) => void;
  projectId: number | null;
  projects: Project[];
  onSelectProject: (id: number) => void;
  onCreated: (p: Project) => void;
  onChanged: () => void;
  onOpenAi: () => void;
  onHelp: () => void;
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
      <nav className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto" aria-label="Sezioni">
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
                  <span aria-hidden="true" className={cn("w-5 shrink-0 text-[11px] tabular-nums", section === id ? "text-[#ff7cc4]" : "opacity-50")}>
                    {String(i + 1).padStart(2, "0")}
                  </span>
                )}
                {Icon && <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />}
                <span className="truncate">{label}</span>
              </button>
            ))}
          </div>
        ))}
      </nav>
      <AccountBlock showAi={projectId !== null && kind !== "reptech"} onOpenAi={onOpenAi} onHelp={onHelp} />
      <button
        onClick={() => onSection("settings")}
        aria-current={section === "settings" ? "page" : undefined}
        className={cn(
          "flex shrink-0 items-center gap-2.5 rounded-[10px] px-3 py-2 text-[13.5px] transition-colors",
          section === "settings"
            ? "bg-gradient-to-r from-primary/30 to-[hsl(var(--primary-2))]/10 font-medium text-white shadow-[inset_3px_0_0_hsl(var(--primary))]"
            : "text-white/60 hover:bg-white/5 hover:text-white",
        )}
      >
        <span className="w-5 shrink-0 text-[11px] tabular-nums opacity-50" aria-hidden="true" />
        <Settings className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>Impostazioni</span>
      </button>
    </aside>
  );
}
