import { useEffect, useRef, useState } from "react";
import { AnalyticsFilters, getWordCloud, WordCloudTerm } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { usePostsDrawer } from "./PostsDrawer";

const COLOR: Record<string, string> = {
  positive: "hsl(var(--pos))", negative: "hsl(var(--neg))",
  neutral: "hsl(var(--muted-foreground))", unknown: "hsl(var(--muted-foreground))",
};

interface Placed { text: string; size: number; x: number; y: number; rotate: number; sentiment: string }

const W = 720, H = 320;

export function WordCloud({ projectId, filters, autoLoad = false }: { projectId: number; filters: AnalyticsFilters; autoLoad?: boolean }) {
  const posts = usePostsDrawer();
  const [terms, setTerms] = useState<WordCloudTerm[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const [placed, setPlaced] = useState<Placed[]>([]);
  const sentByTerm = useRef<Record<string, string>>({});

  useEffect(() => {
    setTerms(null);
    setPlaced([]);
    setError(false);
    if (!autoLoad) { setLoading(false); return; }
    let cancelled = false;
    setLoading(true);
    getWordCloud(projectId, filters)
      .then((t) => { if (!cancelled) setTerms(t); })
      .catch(() => { if (!cancelled) { setError(true); setTerms([]); } })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, filters, autoLoad]);

  function load() {
    if (loading || terms !== null) return;
    setLoading(true);
    setError(false);
    getWordCloud(projectId, filters)
      .then((data) => setTerms(data))
      .catch(() => {
        setTerms([]);
        setError(true);
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    if (!terms || terms.length === 0) { setPlaced([]); return; }
    const max = Math.max(1, ...terms.map((t) => t.count));
    sentByTerm.current = Object.fromEntries(terms.map((t) => [t.term, t.sentiment]));
    type Word = { text: string; size: number; x?: number; y?: number; rotate?: number };
    const words: Word[] = terms.map((t) => ({ text: t.term, size: 12 + (t.count / max) * 52 }));
    let cancelled = false;
    let layout: { start: () => void; stop: () => void } | null = null;
    import("d3-cloud").then(({ default: cloud }) => {
      if (cancelled) return;
      layout = cloud<Word>()
        .size([W, H])
        .words(words)
        .padding(2)
        .rotate(() => (Math.random() < 0.5 ? 0 : 90))
        .font("sans-serif")
        .fontSize((d) => d.size)
        .on("end", (out) => {
          if (cancelled) return;
          setPlaced(out.map((d) => ({
            text: d.text!, size: d.size!, x: d.x!, y: d.y!, rotate: d.rotate!,
            sentiment: sentByTerm.current[d.text!] ?? "unknown",
          })));
        });
      layout.start();
    }).catch(() => {
      if (!cancelled) setPlaced([]);
    });
    return () => { cancelled = true; layout?.stop(); };
  }, [terms]);

  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-base font-medium">Word cloud</CardTitle></CardHeader>
      <CardContent>
        {loading ? (
          <Skeleton className="h-48 w-full rounded-lg" />
        ) : terms === null ? (
          <button type="button" onClick={load}
            className="text-xs font-medium text-primary hover:underline">
            Mostra word cloud
          </button>
        ) : error ? (
          <p className="text-sm text-muted-foreground">Word cloud non disponibile.</p>
        ) : terms.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun termine nel periodo.</p>
        ) : (
          <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Word cloud dei termini ricorrenti">
            <g transform={`translate(${W / 2},${H / 2})`}>
              {placed.map((p) => (
                <text key={p.text} textAnchor="middle"
                  transform={`translate(${p.x},${p.y}) rotate(${p.rotate})`}
                  style={{ fontSize: p.size, fill: COLOR[p.sentiment], fontWeight: 600, fontFamily: "sans-serif" }}
                  {...(posts ? {
                    role: "button", tabIndex: 0, "aria-label": `Vedi i post che contengono ${p.text}`,
                    className: "cursor-pointer outline-none hover:underline focus-visible:underline",
                    onClick: () => posts.openPosts({ filter: { q: p.text } }),
                    onKeyDown: (e: React.KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); posts.openPosts({ filter: { q: p.text } }); } },
                  } : {})}>
                  {p.text}
                </text>
              ))}
            </g>
          </svg>
        )}
        {posts && terms !== null && terms.length > 0 && !error && (
          <p className="mt-1 text-[11px] text-muted-foreground">Clicca una parola per vedere i post che la contengono.</p>
        )}
      </CardContent>
    </Card>
  );
}
