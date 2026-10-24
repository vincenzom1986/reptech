import { ThemesSummary } from "@/api";
import { summaryText } from "@/lib/themeExplain";

export function ThemeSummaryBar({ summary }: { summary: ThemesSummary }) {
  const covered = Math.max(0, Math.min(100, summary.covered_pct));
  return (
    <section aria-label="Riepilogo dei temi" className="rounded-lg border border-border bg-card px-4 py-3">
      <p className="text-sm font-medium">{summaryText(summary)}</p>
      <div className="mt-2 flex h-2 overflow-hidden rounded-full bg-muted" role="img"
        aria-label={`${covered}% delle menzioni classificate in almeno un tema`}>
        <span className="bg-primary" style={{ width: `${covered}%` }} />
      </div>
    </section>
  );
}
