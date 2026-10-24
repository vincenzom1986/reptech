import { ThemeExample } from "@/api";
import { Skeleton } from "@/components/ui/skeleton";
import { formatInt } from "@/lib/formatNumber";
import { compactText } from "@/lib/themeExplain";
import { safeHttpUrl } from "@/lib/safeUrl";

export function ThemeExamples({ examples, loading }: { examples: ThemeExample[] | undefined; loading: boolean }) {
  if (loading) return <div className="mt-3 space-y-1.5" aria-busy="true"><Skeleton className="h-8 w-full" /><Skeleton className="h-8 w-full" /></div>;
  if (!examples || examples.length === 0) return null;
  return (
    <div className="mt-3">
      <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">Esempi (i più interagiti)</p>
      <ul className="mt-1 space-y-1.5">
        {examples.map((e) => (
          <li key={e.id} className="rounded-md bg-muted/50 px-2.5 py-1.5 text-xs">
            <p className="break-words text-foreground">«{compactText(e.text)}»</p>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[11px] text-muted-foreground">
              <span>{e.author_handle ?? "(autore n/d)"}</span>
              {e.channel && <span>· {e.channel}</span>}
              <span>· {formatInt(e.interactions)} interazioni</span>
              {safeHttpUrl(e.url) && (
                <a href={safeHttpUrl(e.url) ?? undefined} target="_blank" rel="noreferrer noopener" className="font-medium text-primary underline">
                  apri<span className="sr-only"> il post di {e.author_handle ?? "autore sconosciuto"}</span>
                </a>
              )}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}
