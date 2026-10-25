import { useEffect, useState } from "react";
import { AnalyticsFilters, Insight, generateInsight, getInsight } from "@/api";
import { AiAction } from "@/components/ai/AiAction";
import { rangeParams } from "@/lib/aiEstimate";
import { aiErrorText } from "@/lib/aiStatus";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { describeScope, sameScope } from "@/lib/insightScope";

export function ExecutiveSummary({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [insight, setInsight] = useState<Insight | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setInsight(null);
    setError(null);
    getInsight(projectId).then(setInsight).catch(() => setInsight(null));
  }, [projectId]);

  async function generate() {
    setLoading(true);
    setError(null);
    try {
      setInsight(await generateInsight(projectId, filters));
    } catch (e) {
      setError(aiErrorText(e, "Riepilogo non disponibile."));
    } finally {
      setLoading(false);
    }
  }

  const content = insight?.content;
  const points = content ? [...content.themes, ...content.anomalies, ...content.recommendations].slice(0, 5) : [];
  const generatedOn = insight?.created_at?.slice(0, 10);

  return (
    <Card className="border-[#f3d7e8] bg-[linear-gradient(135deg,#ffffff_0%,#fdf2f8_60%,#f5eefd_100%)]">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <div className="flex items-center gap-2.5">
          <span className="rounded-full bg-gradient-to-br from-primary to-[hsl(var(--primary-2))] px-2.5 py-1 text-[10.5px] font-bold uppercase tracking-[0.07em] text-white">Insight</span>
          <CardTitle>Sintesi per il management</CardTitle>
        </div>
        <AiAction feature="insight" projectId={projectId} params={rangeParams(filters)} variant="outline" onRun={generate} disabled={loading} label={loading ? "Genero…" : insight ? "Rigenera" : "Genera riepilogo"} />
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">{error}</p>}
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
