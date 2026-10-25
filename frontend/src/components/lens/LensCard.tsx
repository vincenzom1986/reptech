import type { ReactNode } from "react";

/** Usage: <LensCard title="Sentiment per canale" note="Clicca una barra per i post">…children…</LensCard>
 *  VeraLab card: small uppercase h3 title, optional muted note under the content. */
export function LensCard({ title, note, className = "", children }: { title?: string; note?: string; className?: string; children: ReactNode }) {
  return (
    <section className={`min-w-0 rounded-2xl border border-border bg-card p-5 shadow-sm ${className}`}>
      {title && <h3 className="mb-3.5 text-xs font-bold uppercase tracking-[0.07em] text-muted-foreground">{title}</h3>}
      {children}
      {note && <p className="mt-2 text-xs text-muted-foreground">{note}</p>}
    </section>
  );
}
