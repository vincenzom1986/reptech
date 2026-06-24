import { Theme } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { sortByFocus, weakSignalLabel, weakSignals } from "@/lib/themesView";

const REASON_TONE: Record<string, string> = {
  emerging: "bg-primary/15 text-primary",
  very_negative: "bg-neg/15 text-neg",
  high_engagement: "bg-amber-500/15 text-amber-700",
};

export function WeakSignals({ themes, focus }: { themes: Theme[]; focus: string }) {
  const flagged = sortByFocus(weakSignals(themes), focus).slice(0, 5);
  if (flagged.length === 0) return null;
  return (
    <Card>
      <CardContent className="p-4">
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Segnali deboli</div>
        <div className="mt-3 grid gap-2 md:grid-cols-2">
          {flagged.map((t) => (
            <div key={t.id} className="rounded-lg border border-border p-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold">{t.name}</span>
                <span className="text-xs text-muted-foreground tabular-nums">{t.volume} menzioni</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {t.weak_signal.reasons.map((r) => (
                  <span key={r} className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${REASON_TONE[r] ?? "bg-muted text-muted-foreground"}`}>
                    {weakSignalLabel(r)}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
