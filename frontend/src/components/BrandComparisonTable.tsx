import { BrandComparisonRow } from "@/api";
import { formatInt } from "@/lib/formatNumber";

export function BrandComparisonTable({ rows }: { rows: BrandComparisonRow[] }) {
  return (
    <div className="space-y-2">
      {rows.map((b) => {
        const tot = b.sentiment.positive + b.sentiment.neutral + b.sentiment.negative || 1;
        const pct = (n: number) => `${Math.round((n / tot) * 100)}%`;
        return (
          <div key={b.brand} className="rounded-md border border-border/60 p-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-semibold">{b.brand}</span>
              <span className="tabular-nums text-muted-foreground">{formatInt(b.volume)} menzioni · {b.share_of_voice}% SoV</span>
            </div>
            <div className="mt-2 flex h-2 overflow-hidden rounded-full bg-muted">
              <span className="bg-pos" style={{ width: pct(b.sentiment.positive) }} />
              <span className="bg-neu" style={{ width: pct(b.sentiment.neutral) }} />
              <span className="bg-neg" style={{ width: pct(b.sentiment.negative) }} />
            </div>
            {(b.drivers.negative.length > 0 || b.examples.negative) && (
              <p className="mt-1.5 text-[11px] text-muted-foreground">
                {b.drivers.negative.length > 0 && <><span className="font-medium text-neg">negativi:</span> {b.drivers.negative.join(" · ")}</>}
                {b.examples.negative && <span className="mt-0.5 block italic">«{b.examples.negative}»</span>}
              </p>
            )}
            {(b.drivers.positive.length > 0 || b.examples.positive) && (
              <p className="mt-1 text-[11px] text-muted-foreground">
                {b.drivers.positive.length > 0 && <><span className="font-medium text-pos">positivi:</span> {b.drivers.positive.join(" · ")}</>}
                {b.examples.positive && <span className="mt-0.5 block italic">«{b.examples.positive}»</span>}
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}
