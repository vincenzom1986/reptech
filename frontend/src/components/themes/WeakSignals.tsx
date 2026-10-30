import { ChevronDown } from "lucide-react";
import { AnalyticsFilters, Theme } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { sortByFocus, weakSignalLabel, weakSignals } from "@/lib/themesView";
import { ThemeMentions } from "./ThemeMentions";

const REASON_TONE: Record<string, string> = {
  emerging: "bg-muted text-foreground",
  very_negative: "bg-neg/15 text-neg",
  high_engagement: "bg-amber-500/15 text-amber-700",
};

export function WeakSignals({ themes, focus, projectId, filters, openId, onToggle }: {
  themes: Theme[]; focus: string; projectId: number; filters: AnalyticsFilters; openId: string | null; onToggle: (id: string) => void;
}) {
  const flagged = sortByFocus(weakSignals(themes), focus).slice(0, 5);
  if (flagged.length === 0) return null;
  return (
    <Card>
      <CardContent className="p-4">
        <h2 className="font-display text-base font-semibold leading-tight text-foreground">Segnali deboli</h2>
        <div className="mt-3 grid gap-2 md:grid-cols-2">
          {flagged.map((t) => (
            <div key={t.id} className={`rounded-lg border p-3 ${openId === t.id ? "border-primary/50 ring-2 ring-primary/30" : "border-border"}`}>
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold">{t.name}</span>
                <span className="text-xs text-muted-foreground tabular-nums">{t.volume} mention</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {t.weak_signal.reasons.map((r) => (
                  <span key={r} className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${REASON_TONE[r] ?? "bg-muted text-muted-foreground"}`}>
                    {weakSignalLabel(r)}
                  </span>
                ))}
              </div>
              <button type="button" onClick={() => onToggle(t.id)} aria-expanded={openId === t.id} className="mt-2 flex items-center gap-1 text-xs font-medium text-[hsl(var(--primary-2))] hover:underline">
                <ChevronDown className={`h-3.5 w-3.5 transition-transform ${openId === t.id ? "rotate-180" : ""}`} />
                {openId === t.id ? "Nascondi conversazioni" : "Mostra conversazioni"}<span className="sr-only"> del tema {t.name}</span>
              </button>
              {openId === t.id && <ThemeMentions projectId={projectId} themeId={t.id} filters={filters} />}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
