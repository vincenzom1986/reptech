import { useState } from "react";
import { Download, FlaskConical } from "lucide-react";
import { AnalysisKind, AnalyzeResult, RegistryModel, playgroundAnalyze, playgroundBatch } from "@/api";
import { AiAction } from "@/components/ai/AiAction";
import { Button } from "@/components/ui/button";
import { chipStyle, confidenceText, formatScore, saveBlob, SENTIMENT_COLORS, SENTIMENT_SHORT, TONE_COLOR, TONE_TEXT } from "@/lib/reptechFormat";
import { Panel } from "../widgets";
import { ModelPicker } from "./ModelPicker";
import { pickedUsesLlm } from "./llmModel";
import { FileInput } from "@/components/ui/file-input";
import { FieldMessage } from "../FieldMessage";
import { useFieldRules } from "../useFieldRules";

const ANALYSES: { id: AnalysisKind; label: string }[] = [
  { id: "all", label: "Tutte" }, { id: "sentiment", label: "Sentiment" },
  { id: "topic", label: "Topic" }, { id: "interlocution", label: "Interlocuzione" }, { id: "tone", label: "Tono" },
];
const SELECT = "h-8 rounded-md border bg-background px-2 text-sm";

/** Playground (RF-IA-MON-OBB-001): singola istanza con spiegazione, oppure file Excel per più istanze. */
export function Playground({ projectId, models, entities }: {
  projectId: number; models: RegistryModel[]; entities: { key: string; name: string }[];
}) {
  const [text, setText] = useState("");
  const [analysis, setAnalysis] = useState<AnalysisKind>("all");
  const [target, setTarget] = useState("");
  const [source, setSource] = useState("post");
  const [modelId, setModelId] = useState<number | undefined>();
  const [res, setRes] = useState<AnalyzeResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [batchMsg, setBatchMsg] = useState<string | null>(null);

  const check = useFieldRules(projectId);
  const [textErr, setTextErr] = useState<string | null>(null);
  // only an LLM model needs the AI switch: the lexical one, and the topic analysis, work without it
  const usesLlm = analysis !== "topic" && pickedUsesLlm(models, modelId);
  const trigger = (params: Record<string, unknown>, onRun: () => void, disabled: boolean, label: React.ReactNode) => usesLlm
    ? <AiAction feature="reptech_monitor" projectId={projectId} params={params} className="h-8 gap-1" onRun={onRun} disabled={disabled} label={label} />
    : <Button size="sm" className="h-8 gap-1" disabled={disabled} onClick={onRun}>{label}</Button>;
  const run = () => {
    const bad = check("playground.testo", text);
    if (bad) { setTextErr(bad); return; }
    setBusy(true); setErr(null);
    playgroundAnalyze(projectId, { text, analysis, target: target || undefined, source, model_id: modelId })
      .then(setRes).catch((e) => setErr(String(e.message ?? e))).finally(() => setBusy(false));
  };
  const runBatch = () => {
    if (!file) return;
    setBusy(true); setErr(null); setBatchMsg(null);
    playgroundBatch(projectId, file, analysis, modelId)
      .then(({ blob, name, rows }) => { saveBlob(blob, name); setBatchMsg(`${rows} righe analizzate: scaricato ${name}`); })
      .catch((e) => setErr(String(e.message ?? e))).finally(() => setBusy(false));
  };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-1 text-xs text-muted-foreground">Analisi
          <select aria-label="Analisi" className={SELECT} value={analysis} onChange={(e) => setAnalysis(e.target.value as AnalysisKind)}>
            {ANALYSES.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
          </select>
        </label>
        <ModelPicker models={models} value={modelId} onChange={setModelId} />
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Singola istanza" hint="Testo da analizzare (post, articolo, sequenza di post di un'interazione) con l'ente target opzionale: se non indicato si usa il primo ente riconosciuto.">
          <div className="space-y-2">
            <textarea aria-label="Testo da analizzare" className="min-h-32 w-full rounded-md border bg-background p-2 text-sm"
              placeholder="Es. @bancaxyz mi avete bloccato il conto da giorni e nessuno risponde" value={text}
              onChange={(e) => { setText(e.target.value); setTextErr(null); }}
              aria-invalid={!!textErr} aria-describedby={textErr ? "testo-err" : undefined} />
            <FieldMessage id="testo-err" message={textErr} />
            <div className="flex flex-wrap gap-2">
              <select aria-label="Ente target" className={SELECT} value={target} onChange={(e) => setTarget(e.target.value)}>
                <option value="">Ente target: automatico</option>
                {entities.map((e) => <option key={e.key} value={e.key}>{e.name}</option>)}
              </select>
              <select aria-label="Tipo di fonte" className={SELECT} value={source} onChange={(e) => setSource(e.target.value)}>
                <option value="post">Post / interazione</option><option value="news">Articolo</option>
              </select>
              {trigger({ action: "analyze", text, analysis, target: target || undefined, source, model_id: modelId }, run, busy, <><FlaskConical className="h-3.5 w-3.5" /> Analizza</>)}
            </div>
          </div>
          {res && <ResultCard r={res} />}
        </Panel>
        <Panel title="Istanze multiple (Excel)" hint="Prima colonna: testi da analizzare; colonne facoltative 'ente' (chiave, nome o @account) e 'fonte'. Si scarica lo stesso file con le colonne dei risultati accodate. Massimo 1.000 righe.">
          <div className="space-y-2 text-sm">
            <FileInput accept=".xlsx" label="File Excel" file={file} onFile={setFile} />
            {trigger({ action: "batch", analysis, model_id: modelId }, runBatch, busy || !file, <><Download className="h-3.5 w-3.5" /> Analizza e scarica</>)}
            {batchMsg && <p className="text-pos">{batchMsg}</p>}
          </div>
        </Panel>
      </div>
      {busy && <p className="text-sm text-muted-foreground">Analisi in corso…</p>}
      {err && <p className="text-sm text-destructive">Errore: {err}</p>}
    </div>
  );
}

function ResultCard({ r }: { r: AnalyzeResult }) {
  return (
    <dl className="mt-4 grid grid-cols-[9rem_1fr] gap-x-3 gap-y-1.5 rounded-md border bg-muted/30 p-3 text-sm">
      <dt className="text-muted-foreground">Ente target</dt>
      <dd>{r.entity_name ?? "nessun ente riconosciuto"}{r.mention_kind ? ` · menzione ${r.mention_kind === "explicit" ? "esplicita" : "implicita"}` : ""}</dd>
      <dt className="text-muted-foreground">Testo per il modello</dt>
      <dd className="font-mono text-xs">{r.masked_text}</dd>
      {r.sentiment_class !== undefined && <>
        <dt className="text-muted-foreground">Sentiment</dt>
        <dd>{r.sentiment_class ? <span className="rounded px-1.5" style={chipStyle(SENTIMENT_COLORS[r.sentiment_class])}>
          {SENTIMENT_SHORT[r.sentiment_class]} {formatScore(r.sentiment_score)}</span> : <span className="text-destructive">{r.error}</span>}</dd>
        <dt className="text-muted-foreground">Motivazione</dt><dd>{r.rationale ?? "—"}</dd>
        <dt className="text-muted-foreground">Interlocuzione</dt>
        <dd>{r.interlocution === null || r.interlocution === undefined ? "— (solo per i post)" : r.interlocution ? "sì: l'utente manifesta un problema verso l'ente" : "no"}</dd>
      </>}
      {r.tone !== undefined && <>
        <dt className="text-muted-foreground">Tono</dt>
        <dd>{r.tone ? <><span className="rounded px-1.5" style={chipStyle(TONE_COLOR[r.tone], TONE_TEXT[r.tone])}>{r.tone_label}</span>
          <span className="text-muted-foreground"> · confidenza {confidenceText(r.tone_confidence)}</span></> : "— (solo per i post)"}</dd>
        {r.tone && <><dt className="text-muted-foreground">Evidenze del tono</dt>
          <dd>{r.tone_evidence?.length ? r.tone_evidence.map((e) => <mark key={e} className="mr-1 rounded bg-amber-100 px-1 dark:bg-amber-900/40">{e}</mark>) : "nessun indizio specifico"}
            {r.tone_source && <span className="ml-1 text-xs text-muted-foreground">({r.tone_source})</span>}</dd></>}
        {r.sentiment_refined_from && <><dt className="text-muted-foreground">Affinamento</dt>
          <dd>il modello aveva dato «{r.sentiment_refined_from}»: il tono ha corretto il sentiment</dd></>}
      </>}
      {r.topic !== undefined && <>
        <dt className="text-muted-foreground">Ambito di tutela</dt>
        <dd>{r.topic_name ?? "nessuno"}{r.topic_evidence?.length ? <span className="text-muted-foreground"> · parole chiave: {r.topic_evidence.join(", ")}</span> : ""}</dd>
        <dt className="text-muted-foreground">Topic generale</dt>
        <dd>{r.general_topic ? <>{r.general_topic.label} <span className="text-muted-foreground">(parole in comune: {r.general_topic.matched.join(", ")})</span></> : "nessuno affine"}</dd>
      </>}
      {r.model && <><dt className="text-muted-foreground">Modello</dt><dd className="font-mono text-xs">{r.model}</dd></>}
    </dl>
  );
}
