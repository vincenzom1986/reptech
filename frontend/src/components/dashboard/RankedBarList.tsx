import { useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "./InfoHint";
import { formatInt } from "@/lib/formatNumber";

export function RankedBarList({ title, hint, items, caption, onSelect, variant = "card" }: {
  title: string; hint: string; items: { label: string; volume: number }[]; caption?: string;
  /** Se presente, la riga diventa un pulsante (es. apre i post di quel dominio). */
  onSelect?: (label: string) => void;
  /** "lens" = dentro una LensCard: niente Card, titolo h3, niente "?" (la nota della scheda spiega). */
  variant?: "card" | "lens";
}) {
  const [expanded, setExpanded] = useState(false);
  const max = Math.max(1, ...items.map((i) => i.volume));
  const shown = expanded ? items : items.slice(0, 5);
  const rest = items.length - 5;
  const body = (
    <>
      <ul className="space-y-1.5 text-sm">
        {items.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
        {shown.map((it, i) => (
          <li key={i} className="flex items-center gap-2">
            {onSelect ? (
              <button type="button" onClick={() => onSelect(it.label)} aria-label={`Vedi i post di ${it.label}`}
                className="w-36 shrink-0 truncate rounded text-left hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                {it.label}
              </button>
            ) : <span className="w-36 shrink-0 truncate">{it.label}</span>}
            <span aria-hidden="true" className="h-2 rounded-full bg-chart" style={{ width: `${(it.volume / max) * 100}%`, minWidth: 4 }} />
            <span className="ml-auto shrink-0 text-xs text-muted-foreground">{formatInt(it.volume)}</span>
          </li>
        ))}
      </ul>
      {rest > 0 && (
        <button type="button" onClick={() => setExpanded((v) => !v)}
          className="mt-2 text-xs font-medium text-primary hover:underline">
          {expanded ? "Mostra meno ▴" : `Mostra altri (${rest}) ▾`}
        </button>
      )}
      {caption && <p className="mt-2 text-xs text-muted-foreground">{caption}</p>}
    </>
  );
  if (variant === "lens") {
    return (
      <div className="min-w-0">
        <h3 className="mb-2 text-sm font-semibold text-foreground">{title}</h3>
        {body}
      </div>
    );
  }
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5">
          {title}
          <InfoHint text={hint} />
        </CardTitle>
      </CardHeader>
      <CardContent>{body}</CardContent>
    </Card>
  );
}
