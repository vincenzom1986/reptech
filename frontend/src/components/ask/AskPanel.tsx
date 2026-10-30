import { useState } from "react";
import { AnalyticsFilters, AskResult, askData } from "@/api";
import { AiAction, AiOnly } from "@/components/ai/AiAction";
import { aiErrorText } from "@/lib/aiStatus";
import { Card, CardContent } from "@/components/ui/card";
import { ModelCustomInput, ModelHelp, ModelSelect, useModelSelect } from "@/components/ai/ModelSelect";
import { BrandComparisonTable } from "@/components/BrandComparisonTable";
import { FiltersBar } from "@/components/dashboard/Filters";
import { filterParams } from "@/lib/aiEstimate";
import { splitBold } from "@/lib/inlineBold";

const EXAMPLES = [
  "Qual è il sentiment per canale?",
  "Quali sono gli autori più negativi?",
  "Com'è andato il volume nel periodo?",
];

/** text of the hidden live region of «Chiedi ai dati»: announced while the answer is prepared and when it arrives */
export function askStatusText(loading: boolean, hasResult: boolean): string {
  if (loading) return "Sto preparando la risposta…";
  return hasResult ? "Risposta pronta: la trovi sotto la domanda." : "";
}

export function AskPanel({ projectId, filters, onFilters }: { projectId: number; filters: AnalyticsFilters; onFilters?: (f: AnalyticsFilters) => void }) {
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
    } catch (e) {
      setError(aiErrorText(e, "Risposta non riuscita (AI non disponibile o nessuna chiave)."));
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
      {onFilters && (
        <FiltersBar projectId={projectId} value={filters} onChange={onFilters}
          note="Le risposte usano i filtri attivi, brand compreso." />
      )}
      <Card><CardContent className="space-y-3 p-4">
        <textarea
          className="min-h-[72px] w-full rounded-md border border-input bg-background p-2 text-sm"
          aria-label="Domanda sui dati"
          placeholder="Fai una domanda sui dati… (es. 'quali temi sono cresciuti nel periodo?')"
          value={question} onChange={(e) => setQuestion(e.target.value)} />
        <div className="flex items-center justify-between gap-2">
          <AiOnly><ModelSelect models={models} model={model} onModel={setModel} label="Modello per le domande" /></AiOnly>
          <AiAction feature="ask" projectId={projectId} params={{ question: question.trim(), ...filterParams(filters) }} model={chosenModel || undefined} variant="outline" onRun={() => run()} disabled={loading || !question.trim()} label={loading ? "Penso…" : "Chiedi"} />
        </div>
        <AiOnly><ModelCustomInput model={model} custom={custom} onCustom={setCustom} /><ModelHelp /></AiOnly>
      </CardContent></Card>

      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {/* a screen reader hears when the answer is being prepared and when it is ready (the answer itself appears below) */}
      <p role="status" className="sr-only">{askStatusText(loading, !!result)}</p>

      {!result && !loading && !error && (
        <AiOnly><Card><CardContent className="space-y-2 p-4">
          <p className="text-sm text-muted-foreground">Prova una domanda:</p>
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button key={ex} onClick={() => setQuestion(ex)}
                className="rounded-full border border-border px-3 py-1 text-xs hover:bg-muted">{ex}</button>
            ))}
          </div>
        </CardContent></Card></AiOnly>
      )}

      {result && (
        <Card><CardContent className="space-y-3 p-4">
          {filterChip && <div className="text-xs text-muted-foreground">{filterChip}</div>}
          {result.comparison && result.comparison.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Confronto brand</div>
              <BrandComparisonTable rows={result.comparison} />
            </div>
          )}
          <p className="whitespace-pre-wrap text-sm">
            {splitBold(result.answer).map((part, i) => (part.bold ? <strong key={i}>{part.text}</strong> : <span key={i}>{part.text}</span>))}
          </p>
          {result.caveats.length > 0 && <p className="text-xs text-amber-700">Note: {result.caveats.join(" · ")}</p>}
        </CardContent></Card>
      )}
    </div>
  );
}
