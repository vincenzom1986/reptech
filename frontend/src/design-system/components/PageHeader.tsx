import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { typography } from "../tokens";

export interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  breadcrumb?: ReactNode;
  /** Fascia bianca con bordo inferiore (pagine «editor/dashboard»): il contenuto sotto (es. le schede)
   *  si passa come `children` e resta nella fascia. */
  band?: boolean;
  /** livello del titolo: h1 per la pagina, h2 per un'area interna */
  level?: 1 | 2;
  children?: ReactNode;
  className?: string;
}

export function PageHeader({ title, subtitle, actions, breadcrumb, band, level = 1, children, className }: PageHeaderProps) {
  const H = level === 1 ? "h1" : "h2";
  return (
    <header className={cn(band ? "border-b border-border bg-card px-6 pt-5" : "", band && !children ? "pb-4" : "", className)}>
      {breadcrumb && <div className="mb-2">{breadcrumb}</div>}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <H className={typography.heading}>{title}</H>
          {subtitle && <p className={cn(typography.muted, "mt-1")}>{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children && <div className="mt-4">{children}</div>}
    </header>
  );
}
