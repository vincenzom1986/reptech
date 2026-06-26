import { useEffect, useRef, useState } from "react";
import cloud from "d3-cloud";
import { WordCloudTerm } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const COLOR: Record<string, string> = {
  positive: "hsl(var(--pos))", negative: "hsl(var(--neg))",
  neutral: "hsl(var(--muted-foreground))", unknown: "hsl(var(--muted-foreground))",
};

interface Placed { text: string; size: number; x: number; y: number; rotate: number; sentiment: string }

const W = 720, H = 320;

export function WordCloud({ terms, loading }: { terms: WordCloudTerm[]; loading: boolean }) {
  const [placed, setPlaced] = useState<Placed[]>([]);
  const sentByTerm = useRef<Record<string, string>>({});

  useEffect(() => {
    if (terms.length === 0) { setPlaced([]); return; }
    const max = Math.max(1, ...terms.map((t) => t.count));
    sentByTerm.current = Object.fromEntries(terms.map((t) => [t.term, t.sentiment]));
    type Word = { text: string; size: number; x?: number; y?: number; rotate?: number };
    const words: Word[] = terms.map((t) => ({ text: t.term, size: 12 + (t.count / max) * 52 }));
    let cancelled = false;
    const layout = cloud<Word>()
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
    return () => { cancelled = true; layout.stop(); };
  }, [terms]);

  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Word cloud</CardTitle></CardHeader>
      <CardContent>
        {loading ? (
          <p className="text-sm text-muted-foreground">Caricamento termini…</p>
        ) : terms.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun termine nel periodo.</p>
        ) : (
          <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Word cloud dei termini ricorrenti">
            <g transform={`translate(${W / 2},${H / 2})`}>
              {placed.map((p) => (
                <text key={p.text} textAnchor="middle"
                  transform={`translate(${p.x},${p.y}) rotate(${p.rotate})`}
                  style={{ fontSize: p.size, fill: COLOR[p.sentiment], fontWeight: 600, fontFamily: "sans-serif" }}>
                  {p.text}
                </text>
              ))}
            </g>
          </svg>
        )}
      </CardContent>
    </Card>
  );
}
