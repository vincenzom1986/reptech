import { TonePoint } from "@/api";
import { formatPct, formatScore, TONE_COLOR } from "@/lib/reptechFormat";
import { n } from "./widgets";

/** Ripartizione per tono (RF-SOCIAL-QUAL-001): quota, score medio e % negativi per tono. */
export function ToneBreakdown({ items }: { items: TonePoint[] }) {
  if (!items.length) return <p className="text-sm text-muted-foreground">Nessun contenuto con tono nel perimetro selezionato.</p>;
  const max = Math.max(...items.map((t) => t.count));
  return (
    <ul className="space-y-2 text-sm">
      {items.map((t) => (
        <li key={t.tone}>
          <div className="flex items-baseline justify-between gap-2">
            <span>{t.label}</span>
            <span className="tabular-nums text-xs text-muted-foreground">
              {n(t.count)} · {formatPct(t.pct)} · score {formatScore(t.avg_score)} · negativi {formatPct(t.negative_pct)}
            </span>
          </div>
          <div className="mt-0.5 h-2 rounded bg-muted">
            <div className="h-2 rounded" style={{ width: `${(100 * t.count) / max}%`, background: TONE_COLOR[t.tone] ?? "hsl(var(--neu))" }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
