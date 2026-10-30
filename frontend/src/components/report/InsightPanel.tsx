import { useEffect, useState } from "react";
import { AnalyticsFilters, Insight, InsightItem, generateInsight, getInsight } from "@/api";
import { AiAction, AiOnly } from "@/components/ai/AiAction";
import { rangeParams } from "@/lib/aiEstimate";
import { aiErrorText } from "@/lib/aiStatus";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ModelCustomInput, ModelHelp, ModelSelect, useModelSelect } from "@/components/ai/ModelSelect";
import { dataChangedNotice, generatedLabel, staleNotice } from "@/lib/insightScope";
import { TimeoutError, withTimeout } from "@/lib/withTimeout";

function Section({ title, items }: { title: string; items: InsightItem[] }) {
  if (items.length === 0) return null;
  return (
    <div className="rounded-lg border border-border p-3">
      <h3 className="text-sm font-semibold">{title}</h3>
      <ul className="mt-2 space-y-2">
        {items.map((it, i) => (
          <li key={i} className="text-sm">
            <span className="font-medium">{it.title}</span> — {it.detail}
            {it.evidence && (
              <blockquote className="mt-1 border-l-2 border-border pl-2 text-xs text-muted-foreground">{it.evidence}</blockquote>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Usage: <InsightPanel projectId={id} filters={f} dataRange={…} />, or `embedded` inside a card that already has its
 *  title (Report completo): same controls, estimate, notices and text, without the own card and «Insight AI» title. */
export function InsightPanel({ projectId, filters, dataRange, embedded = false }: {
  projectId: number; filters: AnalyticsFilters; dataRange?: { first: string; last: string }; embedded?: boolean;
}) {
  const [insight, setInsight] = useState<Insight | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { models, model, setModel, custom, setCustom, chosenModel } = useModelSelect();

  useEffect(() => { getInsight(projectId).then(setInsight).catch(() => setInsight(null)); }, [projectId]);

  async function run() {
    setError(null);
    setLoading(true);
    try { setInsight(await withTimeout(generateInsight(projectId, filters, chosenModel || undefined), 180_000)); }
    catch (e) { setError(e instanceof TimeoutError
      ? "La generazione sta impiegando troppo: riprova tra poco, oppure scegli un modello più veloce."
      : aiErrorText(e, "Generazione non riuscita (AI non disponibile o nessuna chiave).")); }
    finally { setLoading(false); }
  }

  const c = insight?.content;
  const controls = (
    <div className="flex items-center gap-2">
      <AiOnly><ModelSelect models={models} model={model} onModel={setModel} label="Modello per l'analisi" /></AiOnly>
      <AiAction feature="insight" projectId={projectId} params={rangeParams(filters)} model={chosenModel || undefined} onRun={run} disabled={loading} label={loading ? "Genero…" : insight ? "Rigenera" : "Genera"} />
    </div>
  );
  const body = (
    <div className="space-y-3">
        <AiOnly><ModelCustomInput model={model} custom={custom} onCustom={setCustom} /><ModelHelp /></AiOnly>
        {error && <p className="text-sm text-destructive">{error}</p>}
        {insight && (
          <div className="space-y-1">
            <p className="text-xs text-muted-foreground">{generatedLabel(insight.created_at, insight.filters, insight.mentions_saved)}</p>
            {staleNotice(insight.filters, filters, dataRange) && (
              <p role="status" className="rounded-md border border-amber-300 bg-amber-50 px-2 py-1 text-xs text-amber-900">
                ⚠ {staleNotice(insight.filters, filters, dataRange)}
              </p>
            )}
            {dataChangedNotice(insight.mentions_saved, insight.mentions_now) && (
              <p role="status" className="rounded-md border border-amber-300 bg-amber-50 px-2 py-1 text-xs text-amber-900">
                ⚠ {dataChangedNotice(insight.mentions_saved, insight.mentions_now)}
              </p>
            )}
          </div>
        )}
        {!c && <p className="text-sm text-muted-foreground">Nessun insight ancora. Premi "Genera".</p>}
        {c && (
          <>
            {c.summary
              ? <p className="rounded-lg bg-muted/50 p-3 text-sm">{c.summary}</p>
              : <p className="text-sm text-muted-foreground">nessun riassunto</p>}
            <Section title="Temi" items={c.themes} />
            <Section title="Anomalie" items={c.anomalies} />
            <Section title="Raccomandazioni" items={c.recommendations} />
            {c.caveats.length > 0 && <p className="text-xs text-amber-800">Note: {c.caveats.join(" · ")}</p>}
          </>
        )}
    </div>
  );
  if (embedded) {
    return (
      <div className="space-y-3">
        <div className="flex justify-end">{controls}</div>
        {body}
      </div>
    );
  }
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0 pb-2">
        <CardTitle>Insight AI</CardTitle>
        {controls}
      </CardHeader>
      <CardContent>{body}</CardContent>
    </Card>
  );
}
