import { useEffect, useState } from "react";
import { AnalyticsFilters, Insight, generateInsight, getInsight } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { describeScope, sameScope } from "@/lib/insightScope";

export function ExecutiveSummary({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [insight, setInsight] = useState<Insight | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    setInsight(null);
    setError(false);
    getInsight(projectId).then(setInsight).catch(() => setInsight(null));
  }, [projectId]);

  async function generate() {
    setLoading(true);
    setError(false);
    try {
      setInsight(await generateInsight(projectId, filters));
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }

  const content = insight?.content;
  const points = content ? [...content.themes, ...content.anomalies, ...content.recommendations].slice(0, 5) : [];
  const generatedOn = insight?.created_at?.slice(0, 10);

  return (
    <Card>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-base font-medium">Sintesi per il management</CardTitle>
        <button onClick={generate} disabled={loading}
          className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted transition-colors duration-150 disabled:opacity-50">
          {loading ? "Genero…" : insight ? "Rigenera" : "Genera riepilogo"}
        </button>
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">Riepilogo non disponibile.</p>}
        {!content && !error && (
          <p className="text-xs text-muted-foreground">
            Sintesi AI del progetto: è la stessa usata nel tab Report e nelle slide.
          </p>
        )}
        {content && (
          <div className="space-y-3">
            <p className="text-base font-semibold leading-snug">{content.summary}</p>
            <ul className="space-y-1">
              {points.map((p, i) => (
                <li key={i} className="flex gap-2 text-sm text-muted-foreground">
                  <span className="text-primary">•</span>
                  <span><span className="font-medium text-foreground">{p.title}</span> — {p.detail}</span>
                </li>
              ))}
            </ul>
            {generatedOn && (
              <p className="text-xs text-muted-foreground">
                Generato il {generatedOn}, riferito a: {describeScope(insight?.filters)}. Lo stesso testo compare nel tab Report e nel PPTX.
              </p>
            )}
            {generatedOn && !sameScope(insight?.filters, filters) && (
              <p className="text-xs text-muted-foreground">
                I filtri attivi ora sono diversi: il testo qui sopra non li segue. Premi «Rigenera» per aggiornarlo.
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
