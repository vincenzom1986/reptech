import { formatDay } from "@/lib/dateIt";
import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { AnalyticsFilters, ThemeMentionsResult, getThemeMentions } from "@/api";
import { Skeleton } from "@/components/ui/skeleton";
import { sentimentTone } from "@/lib/sentimentTone";
import { safeHttpUrl } from "@/lib/safeUrl";

const TONE: Record<string, string> = {
  pos: "bg-pos/15 text-pos", neg: "bg-neg/15 text-neg",
  neu: "bg-muted text-muted-foreground", na: "text-muted-foreground",
};

export function ThemeMentions({ projectId, themeId, filters }: { projectId: number; themeId: string; filters: AnalyticsFilters }) {
  const [data, setData] = useState<ThemeMentionsResult | null>(null);
  useEffect(() => {
    setData(null);
    getThemeMentions(projectId, themeId, filters).then(setData).catch(() => setData(null));
  }, [projectId, themeId, filters]);

  if (!data) return (
    <div className="mt-3 space-y-2 border-t border-border pt-3">
      {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-12 w-full rounded-md" />)}
    </div>
  );
  if (data.mentions.length === 0) return <p className="mt-3 border-t border-border pt-3 text-xs text-muted-foreground">Nessuna conversazione per questo tema.</p>;
  return (
    <div className="mt-3 space-y-2 border-t border-border pt-3">
      <div className="text-[11px] font-medium text-muted-foreground">{data.mentions.length} di {data.total} conversazioni</div>
      <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
        {data.mentions.map((m) => {
          const t = sentimentTone(m.sentiment);
          return (
            <div key={m.id} className="rounded-md border border-border/60 p-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">{m.author_handle ?? "(n/d)"}</span>
                <span className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
                  {m.channel ?? "—"}{m.published_at ? ` · ${formatDay(m.published_at)}` : ""}
                  <span className={`rounded-full px-1.5 py-0.5 ${TONE[t.tone]}`}>{t.label}</span>
                  {safeHttpUrl(m.url) && (
                    <a href={safeHttpUrl(m.url) ?? undefined} target="_blank" rel="noopener noreferrer" title="Apri il post originale" className="text-primary hover:text-primary/80">
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </span>
              </div>
              <p className="mt-1 line-clamp-3 text-muted-foreground">{m.text ?? ""}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
