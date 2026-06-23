import { useEffect, useState } from "react";
import { AiModel, AnalyticsFilters, Insight, InsightItem, generateInsight, getAiModels, getInsight } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const TIER_LABEL: Record<string, string> = { top: "Migliori", balanced: "Bilanciati", cheap: "Economici", free: "Gratuiti" };
const TIER_ORDER = ["top", "balanced", "cheap", "free"];
const OTHER = "__other__";

function Section({ title, items }: { title: string; items: InsightItem[] }) {
  if (items.length === 0) return null;
  return (
    <div className="rounded-lg border border-border p-3">
      <h4 className="text-sm font-semibold">{title}</h4>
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

export function InsightPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [insight, setInsight] = useState<Insight | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [models, setModels] = useState<AiModel[]>([]);
  const [model, setModel] = useState<string>("");
  const [custom, setCustom] = useState<string>("");

  useEffect(() => { getInsight(projectId).then(setInsight).catch(() => setInsight(null)); }, [projectId]);
  useEffect(() => {
    getAiModels().then((r) => {
      setModels(r.models);
      setModel(r.models.some((m) => m.id === r.default) ? r.default : (r.models[0]?.id ?? OTHER));
    }).catch(() => { setModels([]); setModel(OTHER); });
  }, []);

  async function run() {
    setError(null);
    setLoading(true);
    const chosen = model === OTHER ? custom.trim() : model;
    try { setInsight(await generateInsight(projectId, filters, chosen || undefined)); }
    catch { setError("Generazione non riuscita (LLM non disponibile o nessuna chiave provider)."); }
    finally { setLoading(false); }
  }

  const grouped = TIER_ORDER
    .map((tier) => ({ tier, items: models.filter((m) => m.tier === tier) }))
    .filter((g) => g.items.length > 0);

  const c = insight?.content;
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0 pb-2">
        <CardTitle className="text-sm">Insight AI</CardTitle>
        <div className="flex items-center gap-2">
          <select className="h-8 max-w-[200px] rounded-md border border-input bg-background px-2 text-xs"
            value={model} onChange={(e) => setModel(e.target.value)} aria-label="Modello">
            {grouped.map((g) => (
              <optgroup key={g.tier} label={TIER_LABEL[g.tier] ?? g.tier}>
                {g.items.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
              </optgroup>
            ))}
            <option value={OTHER}>Altro…</option>
          </select>
          <Button onClick={run} disabled={loading} size="sm">{loading ? "Genero…" : insight ? "Rigenera" : "Genera"}</Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {model === OTHER && (
          <input className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm"
            placeholder="id modello LiteLLM (es. openrouter/...:free)" value={custom}
            onChange={(e) => setCustom(e.target.value)} />
        )}
        {error && <p className="text-sm text-destructive">{error}</p>}
        {!c && <p className="text-sm text-muted-foreground">Nessun insight ancora. Premi "Genera".</p>}
        {c && (
          <>
            {c.summary
              ? <p className="rounded-lg bg-muted/50 p-3 text-sm">{c.summary}</p>
              : <p className="text-sm text-muted-foreground">nessun riassunto</p>}
            <Section title="Temi" items={c.themes} />
            <Section title="Anomalie" items={c.anomalies} />
            <Section title="Raccomandazioni" items={c.recommendations} />
            {c.caveats.length > 0 && <p className="text-xs text-amber-600">Note: {c.caveats.join(" · ")}</p>}
          </>
        )}
      </CardContent>
    </Card>
  );
}
