import { ReactNode } from "react";

/** One row: title + one-line subtitle on the left, at most one action on the right (account, AI and help live in the sidebar). */
export function Topbar({ title, subtitle, children }: { title: string; subtitle?: string; children?: ReactNode }) {
  return (
    <header className="sticky top-0 z-10 flex min-h-[72px] items-center gap-3 border-b border-border bg-background/80 px-6 py-3 backdrop-blur">
      <div className="min-w-0 flex-1">
        <h1 className="truncate font-display text-[26px] font-semibold leading-tight tracking-tight">{title}</h1>
        {subtitle && <p className="truncate text-sm text-muted-foreground" title={subtitle}>{subtitle}</p>}
      </div>
      {children && <div className="flex shrink-0 items-center gap-2">{children}</div>}
    </header>
  );
}
