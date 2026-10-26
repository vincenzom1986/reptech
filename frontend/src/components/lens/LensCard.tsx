import type { ReactNode } from "react";

/** Usage: <LensCard title="Sentiment per canale" note="Clicca una barra per le mention">…children…</LensCard>
 *  VeraLab card: h2 title in the display face, sentence case, optional muted note under the content. */
export function LensCard({ title, note, className = "", children }: { title?: string; note?: string; className?: string; children: ReactNode }) {
  return (
    <section className={`min-w-0 rounded-2xl border border-border bg-card p-5 ${className}`}>
      {title && <h2 className="mb-3.5 font-display text-base font-semibold leading-tight text-foreground">{title}</h2>}
      {children}
      {note && <p className="mt-2 text-xs text-muted-foreground">{note}</p>}
    </section>
  );
}
