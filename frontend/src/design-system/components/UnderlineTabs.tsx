import type { ElementType, KeyboardEvent, ReactNode } from "react";
import { cn } from "@/lib/utils";

/** Schede sottolineate: riga di pulsanti con bordo inferiore di 2px; la scheda attiva è viola.
 *  Il contenuto lo rende chi usa il componente, dentro `UnderlineTabPanel` con lo stesso `idPrefix`. */
export interface UnderlineTabItem<K extends string = string> {
  key: K;
  label: string;
  icon?: ElementType;
  /** contenuto dopo l'etichetta, tipicamente un conteggio */
  badge?: ReactNode;
}

export interface UnderlineTabsProps<K extends string = string> {
  value: K;
  onChange: (key: K) => void;
  tabs: ReadonlyArray<UnderlineTabItem<K>>;
  ariaLabel: string;
  idPrefix: string;
  className?: string;
}

export const tabId = (prefix: string, key: string) => `${prefix}-tab-${key}`;
export const panelId = (prefix: string, key: string) => `${prefix}-panel-${key}`;

export function UnderlineTabs<K extends string = string>({ value, onChange, tabs, ariaLabel, idPrefix, className }: UnderlineTabsProps<K>) {
  const onKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    const target = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : d ? (i + d + tabs.length) % tabs.length : -1;
    if (target < 0) return;
    e.preventDefault();
    onChange(tabs[target].key);
    document.getElementById(tabId(idPrefix, tabs[target].key))?.focus();
  };
  return (
    <div role="tablist" aria-label={ariaLabel} className={cn("flex flex-wrap gap-0 border-b border-border", className)}>
      {tabs.map(({ key, label, icon: Icon, badge }, i) => {
        const active = value === key;
        return (
          <button key={key} type="button" role="tab" id={tabId(idPrefix, key)} data-tab={key}
            aria-selected={active} aria-controls={active ? panelId(idPrefix, key) : undefined} tabIndex={active ? 0 : -1}
            onClick={() => onChange(key)} onKeyDown={(e) => onKey(e, i)}
            className={cn("-mb-px flex items-center gap-1.5 border-b-2 px-4 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              active ? "border-primary text-primary" : "border-transparent text-muted-foreground hover:text-foreground")}>
            {Icon && <Icon className="h-3.5 w-3.5" aria-hidden="true" />}
            {label}
            {badge}
          </button>
        );
      })}
    </div>
  );
}

export function UnderlineTabPanel({ idPrefix, value, children, className }: {
  idPrefix: string; value: string; children: ReactNode; className?: string;
}) {
  return (
    <div role="tabpanel" id={panelId(idPrefix, value)} aria-labelledby={tabId(idPrefix, value)} className={className}>
      {children}
    </div>
  );
}
