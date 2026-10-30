import { ChevronDown } from "lucide-react";
import { AnalyticsFilters, Theme, ThemeExample } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { deltaLabel } from "@/lib/deltaFormat";
import { formatInt } from "@/lib/formatNumber";
import { overlapText, shareText, visibleKeywords } from "@/lib/themeExplain";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { ThemeExamples } from "./ThemeExamples";
import { ThemeMentions } from "./ThemeMentions";

const DELTA_TONE: Record<string, string> = {
  up: "bg-pos/15 text-pos",
  down: "bg-neg/15 text-neg",
  flat: "bg-muted text-muted-foreground",
};

export function ThemeCard({ theme, projectId, filters, open, onToggle, examples, examplesLoading = false }: {
  theme: Theme; projectId: number; filters: AnalyticsFilters; open: boolean; onToggle: () => void;
  examples?: ThemeExample[]; examplesLoading?: boolean;
}) {
  const kw = visibleKeywords(theme.keywords);
  const share = shareText(theme.share_of_total);
  const overlap = overlapText(theme.overlap);
  const d = deltaLabel(theme.delta_volume_pct);
  const total = theme.sentiment.pos + theme.sentiment.neu + theme.sentiment.neg || 1;
  const pct = (n: number) => `${Math.round((n / total) * 100)}%`;
  return (
    <Card className={`${open ? "ring-2 ring-primary/40" : ""}${theme.low_diversity ? " opacity-70" : ""}`}>
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-1.5 text-sm font-semibold">
              {theme.name}
              {theme.low_diversity && (
                <TooltipProvider delayDuration={150}><Tooltip>
                  <TooltipTrigger asChild>
                    <button type="button" aria-label="Perché questo avviso"
                      className="rounded-full bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                      ⚠ ricorrenza/promo
                    </button>
                  </TooltipTrigger>
                  <TooltipContent className="max-w-xs text-xs">
                    Molte mention di questo tema sono testi quasi identici o promozionali, quindi il volume pesa meno di quanto sembra.
                    {theme.diversity_reason && <> Criterio: {theme.diversity_reason}.</>}
                  </TooltipContent>
                </Tooltip></TooltipProvider>
              )}
            </div>
            {theme.description && <p className="text-xs text-muted-foreground">{theme.description}</p>}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-right">
              <span className="block text-sm font-bold tabular-nums">{formatInt(theme.volume)}</span>
              {share && <span className="block text-[11px] text-muted-foreground">{share}</span>}
            </span>
            {d && <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${DELTA_TONE[d.tone]}`} title="crescita vs periodo precedente">{d.text}</span>}
          </div>
        </div>
        {kw.shown.length > 0 && (
          <ul aria-label="Parole chiave del tema" className="mt-2 flex flex-wrap gap-1">
            {kw.shown.map((k) => <li key={k} className="rounded-full border border-border bg-muted/60 px-2 py-0.5 text-[11px] text-foreground">{k}</li>)}
            {kw.hidden > 0 && <li className="px-1 py-0.5 text-[11px] text-muted-foreground">+{kw.hidden}</li>}
          </ul>
        )}
        <div className="mt-3 flex h-2 overflow-hidden rounded-full bg-muted">
          <span className="bg-pos" style={{ width: pct(theme.sentiment.pos) }} />
          <span className="bg-neu" style={{ width: pct(theme.sentiment.neu) }} />
          <span className="bg-neg" style={{ width: pct(theme.sentiment.neg) }} />
        </div>
        <div className="mt-2 flex items-center justify-between text-[11px] text-muted-foreground">
          <span>{theme.top_channel ?? "—"}</span>
          <span>{pct(theme.sentiment.pos)} pos · {pct(theme.sentiment.neg)} neg</span>
        </div>
        {overlap && <p className="mt-1 text-[11px] text-muted-foreground">{overlap}</p>}
        <ThemeExamples examples={examples} loading={examplesLoading} />
        <button type="button" onClick={onToggle} aria-expanded={open} className="mt-3 flex items-center gap-1 text-xs font-medium text-[hsl(var(--primary-2))] hover:underline">
          <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} />
          {open ? "Nascondi conversazioni" : "Mostra conversazioni"}<span className="sr-only"> del tema {theme.name}</span>
        </button>
        {open && <ThemeMentions projectId={projectId} themeId={theme.id} filters={filters} />}
      </CardContent>
    </Card>
  );
}
