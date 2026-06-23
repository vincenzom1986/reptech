import { WordCloudTerm } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const COLOR: Record<string, string> = {
  positive: "hsl(var(--pos))", negative: "hsl(var(--neg))",
  neutral: "hsl(var(--muted-foreground))", unknown: "hsl(var(--muted-foreground))",
};

export function WordCloud({ terms, loading }: { terms: WordCloudTerm[]; loading: boolean }) {
  const max = Math.max(1, ...terms.map((t) => t.count));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Word cloud</CardTitle></CardHeader>
      <CardContent>
        {loading ? (
          <p className="text-sm text-muted-foreground">Caricamento termini…</p>
        ) : terms.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun termine nel periodo.</p>
        ) : (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {terms.map((t) => (
              <span key={t.term} title={`${t.count}`} style={{ color: COLOR[t.sentiment], fontSize: `${0.8 + (t.count / max) * 1.8}rem`, lineHeight: 1.1 }} className="font-medium">
                {t.term}
              </span>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
