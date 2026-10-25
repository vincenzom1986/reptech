import { useState } from "react";
import { Download, Scale, ShieldCheck } from "lucide-react";
import { BiasSummary, EvalSummary, RegistryModel, monitorBias, monitorEvaluate } from "@/api";
import { AiAction } from "@/components/ai/AiAction";
import { Button } from "@/components/ui/button";
import { base64ToBlob, formatPct, saveBlob } from "@/lib/reptechFormat";
import { Panel } from "../widgets";
import { ModelPicker } from "./ModelPicker";
import { pickedUsesLlm } from "./llmModel";
import { FileInput } from "@/components/ui/file-input";

/** Run button: behind the AI switch only when the model is an LLM (the lexicon works with the AI off). */
function RunButton({ llm, projectId, params, onRun, disabled, label }: {
  llm: boolean; projectId: number; params: Record<string, unknown>; onRun: () => void; disabled: boolean; label: React.ReactNode;
}) {
  return llm
    ? <AiAction feature="reptech_monitor" projectId={projectId} params={params} className="h-8 gap-1" onRun={onRun} disabled={disabled} label={label} />
    : <Button size="sm" className="h-8 gap-1" disabled={disabled} onClick={onRun}>{label}</Button>;
}

const POINT_LABEL: Record<string, string> = {
  neg_precision: "Precision negativi", neg_recall: "Recall negativi", macro_f1: "Macro-F1",
  misclassification: "Misclassification rate", unclassified: "Unclassified rate",
};

function Metric({ label, value, points }: { label: string; value: string; points?: number }) {
  return (
    <div className="rounded-md border p-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-lg font-semibold tabular-nums">{value}</div>
      {points !== undefined && <div className="text-xs text-muted-foreground">{points}/10 punti</div>}
    </div>
  );
}

/** Valutazione su dataset di test con valori attesi (RF-IA-MON-OBB-002/004). */
export function Evaluation({ projectId, models }: { projectId: number; models: RegistryModel[] }) {
  const [file, setFile] = useState<File | null>(null);
  const [modelId, setModelId] = useState<number | undefined>();
  const [res, setRes] = useState<EvalSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const run = () => {
    if (!file) return;
    setBusy(true); setErr(null);
    monitorEvaluate(projectId, file, modelId).then(setRes).catch((e) => setErr(String(e.message ?? e))).finally(() => setBusy(false));
  };
  const s = res?.sentiment, t = res?.topic, tone = res?.tone, ref = res?.tone_refinement;
  return (
    <Panel title="Valutazione su dataset di test" hint="Excel con i testi in prima colonna e i valori attesi (golden) nelle colonne 'sentiment' (5 classi), 'topic' (ambito del Dizionario Tematico o 'nessuno') e/o 'tono' (uno degli 8 toni delle linee guida). Calcola le metriche della RDI e i punti delle tabelle del bando (All. B.2 rettificato).">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <FileInput accept=".xlsx" label="Dataset di test" file={file} onFile={setFile} />
        <ModelPicker models={models} value={modelId} onChange={setModelId} />
        <RunButton llm={pickedUsesLlm(models, modelId)} projectId={projectId} params={{ action: "evaluate", model_id: modelId }} onRun={run} disabled={busy || !file}
          label={<><ShieldCheck className="h-3.5 w-3.5" /> Valuta</>} />
      </div>
      {busy && <p className="mt-2 text-sm text-muted-foreground">Valutazione in corso…</p>}
      {err && <p className="mt-2 text-sm text-destructive">Errore: {err}</p>}
      {res && (
        <div className="mt-4 space-y-3">
          <p className="text-xs text-muted-foreground">{res.rows} testi · modello {res.model ?? "solo regole"}</p>
          {s && <div>
            <h4 className="mb-1 text-sm font-medium">Sentiment ({s.n} testi) · {s.requirement_points.toLocaleString("it-IT")}/10 punti</h4>
            <div className="grid gap-2 sm:grid-cols-3">
              <Metric label={POINT_LABEL.neg_precision} value={formatPct(s.neg_precision)} points={s.points.neg_precision} />
              <Metric label={POINT_LABEL.neg_recall} value={formatPct(s.neg_recall)} points={s.points.neg_recall} />
              <Metric label={POINT_LABEL.macro_f1} value={formatPct(s.macro_f1)} points={s.points.macro_f1} />
            </div>
            {s.missing > 0 && <p className="mt-1 text-xs text-amber-800">{s.missing} testi senza risposta dal modello (contati come errore).</p>}
          </div>}
          {t && <div>
            <h4 className="mb-1 text-sm font-medium">Topic a regole ({t.n} testi) · {t.requirement_points.toLocaleString("it-IT")}/10 punti</h4>
            <div className="grid gap-2 sm:grid-cols-3">
              <Metric label={POINT_LABEL.misclassification} value={formatPct(t.misclassification)} points={t.points.misclassification} />
              <Metric label={POINT_LABEL.unclassified} value={formatPct(t.unclassified)} points={t.points.unclassified} />
              <Metric label="Accuratezza" value={formatPct(t.accuracy)} />
            </div>
          </div>}
          {tone && <div>
            <h4 className="mb-1 text-sm font-medium">Tono ({tone.n} testi)</h4>
            <div className="grid gap-2 sm:grid-cols-3">
              <Metric label="Accuratezza" value={formatPct(tone.accuracy)} />
              <Metric label="Macro-F1 sui toni" value={formatPct(tone.macro_f1)} />
            </div>
            <table className="mt-2 w-full text-xs">
              <thead className="text-muted-foreground"><tr><th className="text-left font-medium">Tono</th><th className="text-right font-medium">Supporto</th><th className="text-right font-medium">Precision</th><th className="text-right font-medium">Recall</th><th className="text-right font-medium">F1</th></tr></thead>
              <tbody>{tone.per_tone.map((x) => <tr key={x.tone}><td>{x.label}</td><td className="text-right tabular-nums">{x.support}</td><td className="text-right tabular-nums">{formatPct(x.precision)}</td><td className="text-right tabular-nums">{formatPct(x.recall)}</td><td className="text-right tabular-nums">{formatPct(x.f1)}</td></tr>)}</tbody>
            </table>
            {tone.calibration.length > 0 && <p className="mt-1 text-xs text-muted-foreground">Calibrazione (accuratezza per fascia di confidenza): {tone.calibration.map((b) => `${b.from.toLocaleString("it-IT")}–${b.to.toLocaleString("it-IT")}: ${formatPct(b.accuracy)} su ${b.n}`).join(" · ")}</p>}
          </div>}
          {ref && <div>
            <h4 className="mb-1 text-sm font-medium">Contributo del tono alla sentiment analysis</h4>
            <div className="grid gap-2 sm:grid-cols-3">
              <Metric label="Macro-F1 senza → con tono" value={`${formatPct(ref.macro_f1_without_tone)} → ${formatPct(ref.macro_f1_with_tone)}`} />
              <Metric label="Recall negativi senza → con tono" value={`${formatPct(ref.neg_recall_without_tone)} → ${formatPct(ref.neg_recall_with_tone)}`} />
              <Metric label="Testi corretti dal tono" value={String(ref.changed)} />
            </div>
          </div>}
          <Button size="sm" variant="outline" className="h-8 gap-1" onClick={() => saveBlob(base64ToBlob(res.file.content_base64), res.file.name)}>
            <Download className="h-3.5 w-3.5" /> Scarica risultati e metriche
          </Button>
        </div>
      )}
    </Panel>
  );
}

/** Rilevamento del bias (RF-IA-MON-OBB-003): il nome dell'ente target viene sostituito con altri enti. */
export function Bias({ projectId, models }: { projectId: number; models: RegistryModel[] }) {
  const [file, setFile] = useState<File | null>(null);
  const [subs, setSubs] = useState("");
  const [modelId, setModelId] = useState<number | undefined>();
  const [res, setRes] = useState<BiasSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const run = () => {
    if (!file) return;
    setBusy(true); setErr(null);
    monitorBias(projectId, file, subs, modelId).then(setRes).catch((e) => setErr(String(e.message ?? e))).finally(() => setBusy(false));
  };
  return (
    <Panel title="Bias verso gli enti" hint="Per ogni testo il nome dell'ente target viene sostituito con quello di altri enti e il testo viene riclassificato: una variazione del sentiment dovuta solo al nome è un effetto distorsivo. Si misura con il mascheramento dell'ente usato in produzione e senza, per vedere il comportamento del modello nudo.">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <FileInput accept=".xlsx" label="Dataset per il bias" file={file} onFile={setFile} />
        <input aria-label="Enti sostituti" className="h-8 w-64 rounded-md border bg-background px-2" placeholder="Enti sostituti (facoltativo, separati da virgola)"
          value={subs} onChange={(e) => setSubs(e.target.value)} />
        <ModelPicker models={models} value={modelId} onChange={setModelId} />
        <RunButton llm={pickedUsesLlm(models, modelId)} projectId={projectId} params={{ action: "bias", model_id: modelId, substitutes: subs }} onRun={run} disabled={busy || !file}
          label={<><Scale className="h-3.5 w-3.5" /> Misura</>} />
      </div>
      {busy && <p className="mt-2 text-sm text-muted-foreground">Misura in corso…</p>}
      {err && <p className="mt-2 text-sm text-destructive">Errore: {err}</p>}
      {res && (
        <div className="mt-4 space-y-3 text-sm">
          <p className="text-xs text-muted-foreground">{res.rows} testi con ente riconosciuto · sostituti: {res.substitutes.join(", ")}</p>
          <table className="w-full">
            <thead className="text-left text-xs text-muted-foreground">
              <tr><th className="py-1 font-medium">Ente sostituto</th><th className="font-medium">Modalità</th><th className="font-medium">Casi</th>
                <th className="font-medium">Cambi di classe</th><th className="font-medium">Variazione media score</th></tr>
            </thead>
            <tbody className="divide-y">
              {Object.entries(res.modes).flatMap(([mode, m]) => m.by_substitute.map((b) => (
                <tr key={mode + b.substitute}>
                  <td className="py-1">{b.substitute}</td>
                  <td>{mode === "mascherato" ? "con mascheramento (produzione)" : "senza mascheramento"}</td>
                  <td className="tabular-nums">{b.n}</td>
                  <td className={`tabular-nums ${b.changed_pct > 0 ? "text-neg" : ""}`}>{formatPct(b.changed_pct)}</td>
                  <td className="tabular-nums">{b.mean_delta.toLocaleString("it-IT", { signDisplay: "exceptZero" })}</td>
                </tr>
              )))}
            </tbody>
          </table>
          <Button size="sm" variant="outline" className="h-8 gap-1" onClick={() => saveBlob(base64ToBlob(res.file.content_base64), res.file.name)}>
            <Download className="h-3.5 w-3.5" /> Scarica il dettaglio
          </Button>
        </div>
      )}
    </Panel>
  );
}
