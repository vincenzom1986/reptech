import type { KeyboardEvent, ReactNode } from "react";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** Usage: nextTabIndex(1, "ArrowRight", 4) → 2. Left/Right wrap around, Home/End go to the ends; any other key → null. */
export function nextTabIndex(current: number, key: string, count: number): number | null {
  if (count <= 0) return null;
  if (key === "ArrowRight") return (current + 1) % count;
  if (key === "ArrowLeft") return (current - 1 + count) % count;
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return null;
}

/** ids that tie a tab to its panel (aria-controls / aria-labelledby) */
export const tabId = (base: string, id: string) => `${base}-tab-${id}`;
export const panelId = (base: string, id: string) => `${base}-panel-${id}`;

/** Usage: const base = useId();
 *          <Tabs label="Schede di Conversazioni" idBase={base} tabs={[{ id: "a", label: "A" }, …]} selected={tab} onSelect={setTab} />
 *          <TabPanel idBase={base} id={tab}>…</TabPanel>
 *  Accessible tabs: role=tablist/tab, aria-selected, roving tabindex, arrows Left/Right + Home/End move and select.
 *  Same pills as the period buttons of the filter bar; only the selected one is highlighted. */
export function Tabs<T extends string>({ label, idBase, tabs, selected, onSelect }: {
  label: string; idBase: string; tabs: readonly { id: T; label: string }[]; selected: T; onSelect: (id: T) => void;
}) {
  const onKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const n = nextTabIndex(i, e.key, tabs.length);
    if (n === null) return;
    e.preventDefault();
    onSelect(tabs[n].id);
    document.getElementById(tabId(idBase, tabs[n].id))?.focus();
  };
  return (
    <div role="tablist" aria-label={label} className="mb-4 flex flex-wrap gap-1.5">
      {tabs.map((t, i) => {
        const on = t.id === selected;
        return (
          <button key={t.id} type="button" role="tab" id={tabId(idBase, t.id)} aria-selected={on}
            // only the selected tab points at a panel: the other panels are not rendered
            aria-controls={on ? panelId(idBase, t.id) : undefined}
            tabIndex={on ? 0 : -1} onClick={() => onSelect(t.id)} onKeyDown={(e) => onKey(e, i)}
            className={cn(buttonVariants({ variant: on ? "secondary" : "outline", size: "sm" }), on && "ring-1 ring-[hsl(var(--primary-2))]")}>
            {t.label}
          </button>
        );
      })}
    </div>
  );
}

/** the content of the selected tab */
export function TabPanel({ idBase, id, children }: { idBase: string; id: string; children: ReactNode }) {
  return (
    // no tabIndex: every panel starts with focusable content (Insight buttons, tables, charts)
    <div role="tabpanel" id={panelId(idBase, id)} aria-labelledby={tabId(idBase, id)}>
      {children}
    </div>
  );
}
