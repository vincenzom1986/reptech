import { useEffect, useState } from "react";
import { AnalyticsFilters, Insight, generateInsight, getInsight } from "../../api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

function Section({ title, items }: { title: string; items: { title: string; detail: string; evidence?: string }[] }) {
  if (items.length === 0) return null;
  return (
    <div className="mb-3">
      <h4 className="font-semibold text-sm">{title}</h4>
      <ul className="space-y-1">
        {items.map((it, i) => (
          <li key={i} className="text-sm">
            <span className="font-medium">{it.title}</span> — {it.detail}
            {it.evidence && <span className="text-gray-500"> ({it.evidence})</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function InsightPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [insight, setInsight] = useState<Insight | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getInsight(projectId).then(setInsight).catch(() => setInsight(null));
  }, [projectId]);

  async function run() {
    setError(null);
    setLoading(true);
    try {
      setInsight(await generateInsight(projectId, filters));
    } catch (e) {
      setError("Generazione non riuscita (LLM non disponibile o nessuna chiave provider).");
    } finally {
      setLoading(false);
    }
  }

  const c = insight?.content;
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
        <CardTitle className="text-sm">Insight AI</CardTitle>
        <Button onClick={run} disabled={loading} size="sm">
          {loading ? "Genero…" : insight ? "Rigenera" : "Genera"}
        </Button>
      </CardHeader>
      <CardContent>
        {error && <p className="text-destructive text-sm mb-2">{error}</p>}
        {!c && <p className="text-gray-500 text-sm">Nessun insight ancora. Premi "Genera".</p>}
        {c && (
          <div>
            <p className="text-sm mb-3">{c.summary || <span className="text-gray-400">nessun riassunto</span>}</p>
            <Section title="Temi" items={c.themes} />
            <Section title="Anomalie" items={c.anomalies} />
            <Section title="Raccomandazioni" items={c.recommendations} />
            {c.caveats.length > 0 && (
              <p className="text-xs text-amber-700 mt-2">Note: {c.caveats.join(" · ")}</p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
