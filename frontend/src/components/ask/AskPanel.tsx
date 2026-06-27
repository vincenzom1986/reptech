import { useState } from "react";
import { AnalyticsFilters, AskResult, askData } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { ModelCustomInput, ModelHelp, ModelSelect, useModelSelect } from "@/components/ai/ModelSelect";

const EXAMPLES = [
  "Qual è il sentiment per canale?",
  "Quali sono gli autori più negativi?",
  "Com'è andato il volume nel periodo?",
];

export function AskPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const { models, model, setModel, custom, setCustom, chosenModel } = useModelSelect();
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(q?: string) {
    const text = (q ?? question).trim();
    if (!text) return;
    if (q) setQuestion(q);
    setError(null);
    setLoading(true);
    setResult(null);
    try {
      setResult(await askData(projectId, text, chosenModel || undefined, filters));
    } catch {
      setError("Risposta non riuscita (LLM non disponibile o nessuna chiave provider).");
    } finally {
      setLoading(false);
    }
  }

  const uf = result?.used_filter;
  const filterChip = uf && (uf.from || uf.to || uf.channel)
    ? "Risposta per: " + [uf.from && uf.to ? `${uf.from} – ${uf.to}` : uf.from || uf.to, uf.channel].filter(Boolean).join(" · ")
    : null;

  return (
    <div className="space-y-4">
      <Card><CardContent className="space-y-3 p-4">
        <textarea
          className="min-h-[72px] w-full rounded-md border border-input bg-background p-2 text-sm"
          placeholder="Fai una domanda sui dati… (es. 'quali temi sono cresciuti nel periodo?')"
          value={question} onChange={(e) => setQuestion(e.target.value)} />
        <div className="flex items-center justify-between gap-2">
          <ModelSelect models={models} model={model} onModel={setModel} />
          <Button onClick={() => run()} disabled={loading || !question.trim()} size="sm">{loading ? "Penso…" : "Chiedi"}</Button>
        </div>
        <ModelCustomInput model={model} custom={custom} onCustom={setCustom} />
        <ModelHelp />
      </CardContent></Card>

      {error && <p className="text-sm text-destructive">{error}</p>}

      {!result && !loading && !error && (
        <Card><CardContent className="space-y-2 p-4">
          <p className="text-sm text-muted-foreground">Prova una domanda:</p>
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button key={ex} onClick={() => run(ex)}
                className="rounded-full border border-border px-3 py-1 text-xs hover:bg-muted">{ex}</button>
            ))}
          </div>
        </CardContent></Card>
      )}

      {result && (
        <Card><CardContent className="space-y-3 p-4">
          {filterChip && <div className="text-xs text-muted-foreground">{filterChip}</div>}
          {result.comparison && result.comparison.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Confronto brand</div>
              {result.comparison.map((b) => {
                const tot = b.sentiment.positive + b.sentiment.neutral + b.sentiment.negative || 1;
                const pct = (n: number) => `${Math.round((n / tot) * 100)}%`;
                return (
                  <div key={b.brand} className="rounded-md border border-border/60 p-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{b.brand}</span>
                      <span className="tabular-nums text-muted-foreground">{b.volume.toLocaleString("it-IT")} menzioni · {b.share_of_voice}% SoV</span>
                    </div>
                    <div className="mt-2 flex h-2 overflow-hidden rounded-full bg-muted">
                      <span className="bg-pos" style={{ width: pct(b.sentiment.positive) }} />
                      <span className="bg-neu" style={{ width: pct(b.sentiment.neutral) }} />
                      <span className="bg-neg" style={{ width: pct(b.sentiment.negative) }} />
                    </div>
                    {(b.drivers.negative.length > 0 || b.examples.negative) && (
                      <p className="mt-1.5 text-[11px] text-muted-foreground">
                        {b.drivers.negative.length > 0 && <><span className="font-medium text-neg">negativi:</span> {b.drivers.negative.join(" · ")}</>}
                        {b.examples.negative && <span className="mt-0.5 block italic">«{b.examples.negative}»</span>}
                      </p>
                    )}
                    {(b.drivers.positive.length > 0 || b.examples.positive) && (
                      <p className="mt-1 text-[11px] text-muted-foreground">
                        {b.drivers.positive.length > 0 && <><span className="font-medium text-pos">positivi:</span> {b.drivers.positive.join(" · ")}</>}
                        {b.examples.positive && <span className="mt-0.5 block italic">«{b.examples.positive}»</span>}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
          <p className="whitespace-pre-wrap text-sm">{result.answer}</p>
          {result.caveats.length > 0 && <p className="text-xs text-amber-700">Note: {result.caveats.join(" · ")}</p>}
        </CardContent></Card>
      )}
    </div>
  );
}
