import { useEffect, useState } from "react";
import { CheckCircle2, Play } from "lucide-react";
import { RegistryModel, TopicRunRow, activateModel, getReptechEnrichStatus, listTopicRuns, runModel } from "@/api";
import { AiAction } from "@/components/ai/AiAction";
import { Button } from "@/components/ui/button";
import { stoppedText } from "@/lib/aiStatus";
import { BACKEND_LABEL, formatPct, RUN_STATUS_LABEL } from "@/lib/reptechFormat";
import { n, Panel } from "../widgets";

/** Registro dei modelli (RF-IA-MOD-OBB-002, RF-IA-RETR-OBB-001): classificare con una nuova versione,
 *  confrontarla, attivarla. Più lo storico del topic modelling con le metriche di qualità. */
export function Models({ projectId, models, available, onChanged }: {
  projectId: number; models: RegistryModel[]; available: { id: string; label?: string }[]; onChanged: () => void;
}) {
  const [llm, setLlm] = useState("");
  const [activate, setActivate] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [runs, setRuns] = useState<TopicRunRow[]>([]);
  useEffect(() => { listTopicRuns(projectId).then(setRuns).catch(() => setRuns([])); }, [projectId]);

  const poll = () => {
    const t = setInterval(() => {
      getReptechEnrichStatus(projectId).then((s) => {
        setStatus(s.status === "running" ? `In corso: ${s.stage} ${s.total ? `(${s.done}/${s.total})` : ""}` : s.status === "error" ? `Errore: ${s.error}` : s.status === "stopped" ? stoppedText(s.stop_reason) : "Completato");
        if (s.status !== "running") { clearInterval(t); onChanged(); }
      }).catch(() => clearInterval(t));
    }, 1500);
  };
  const start = (p: Promise<unknown>) => {
    setErr(null);
    p.then(() => { setStatus("Avviato"); poll(); }).catch((e) => setErr(String(e.message ?? e)));
  };
  return (
    <div className="space-y-4">
      <Panel title="Modelli di classificazione" hint="Ogni modello usato resta nel registro con i suoi risultati: si può confrontare (menu 'Modello' nei filtri e nel playground) e attivare. Il modello attivo alimenta la dashboard.">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-muted-foreground">
            <tr><th className="py-1 font-medium">Modello</th><th className="font-medium">Tipo</th><th className="font-medium">Registrato</th>
              <th className="font-medium">Contenuti classificati</th><th /></tr>
          </thead>
          <tbody className="divide-y">
            {models.map((m) => (
              <tr key={m.id}>
                <td className="py-1.5" title={m.version}>{m.label}{m.active && <span className="ml-2 inline-flex items-center gap-0.5 text-xs text-pos"><CheckCircle2 className="h-3 w-3" /> attivo</span>}</td>
                <td>{BACKEND_LABEL[m.backend] ?? m.backend}</td>
                <td>{m.created_at ? new Date(m.created_at).toLocaleString("it-IT") : "—"}</td>
                <td className="tabular-nums">{n(m.predictions)}</td>
                <td className="text-right">{!m.active && m.predictions > 0 && (
                  <Button size="sm" variant="outline" className="h-7" onClick={() => start(activateModel(projectId, m.id))}>Attiva</Button>
                )}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t pt-3 text-sm">
          <select aria-label="Nuovo modello" className="h-8 max-w-80 rounded-md border bg-background px-2" value={llm} onChange={(e) => setLlm(e.target.value)}>
            <option value="">Modello AI predefinito dell'organizzazione</option>
            {available.map((a) => <option key={a.id} value={a.id}>{a.label ?? a.id}</option>)}
            <option value="__lexicon__">Classificatore lessicale (senza AI)</option>
          </select>
          <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={activate} onChange={(e) => setActivate(e.target.checked)} /> attiva al termine</label>
          {(() => {
            const go = () => start(runModel(projectId, llm === "__lexicon__" ? { backend: "lexicon", activate } : { backend: "llm", llm_model: llm || undefined, activate }));
            const label = <><Play className="h-3.5 w-3.5" /> Classifica tutti i contenuti</>;
            // the lexical classifier needs no AI: only the LLM runs depend on the AI switch
            return llm === "__lexicon__"
              ? <Button size="sm" className="h-8 gap-1" onClick={go}>{label}</Button>
              : <AiAction feature="reptech_model_run" projectId={projectId} params={{ backend: "llm", llm_model: llm || undefined }} className="h-8 gap-1" onRun={go} label={label} />;
          })()}
        </div>
        {status && <p className="mt-2 text-sm">{status}</p>}
        {err && <p className="mt-2 text-sm text-destructive">Errore: {err}</p>}
      </Panel>
      <Panel title="Topic modelling non supervisionato" hint="Run del worker ML con coherence (NPMI, UMass) e diversity dei topic, calcolate sui testi della run: le stesse metriche della valutazione RDI.">
        {runs.length === 0 ? <p className="text-sm text-muted-foreground">Nessuna run.</p> : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr><th className="py-1 font-medium">Esecuzione</th><th className="font-medium">Stato</th><th className="font-medium">Modello</th>
                <th className="font-medium">Fonte</th><th className="font-medium">Topic</th><th className="font-medium">Diversità</th><th className="font-medium">NPMI</th></tr>
            </thead>
            <tbody className="divide-y">
              {runs.flatMap((r) => {
                const scopes = Object.entries(r.metrics ?? {});
                const head = (
                  <>
                    <td className="py-1">#{r.id} · {r.finished_at ? new Date(r.finished_at).toLocaleString("it-IT") : r.created_at ? new Date(r.created_at).toLocaleString("it-IT") : ""}</td>
                    <td>{RUN_STATUS_LABEL[r.status] ?? r.status}</td>
                    <td className="font-mono text-xs">{r.model_version ?? "—"}</td>
                  </>
                );
                if (!scopes.length) return [<tr key={r.id}>{head}<td colSpan={4} className="text-muted-foreground">{r.error ?? "—"}</td></tr>];
                return scopes.map(([scope, m], i) => (
                  <tr key={`${r.id}-${scope}`}>
                    {i === 0 ? head : <><td /><td /><td /></>}
                    <td>{scope === "news" ? "articoli" : "post"}</td>
                    <td className="tabular-nums">{m.n_topics}</td>
                    <td className="tabular-nums">{m.diversity_pct !== undefined ? formatPct(m.diversity_pct) : "—"}</td>
                    <td className="tabular-nums">{m.coherence_npmi !== undefined ? m.coherence_npmi.toLocaleString("it-IT") : "—"}</td>
                  </tr>
                ));
              })}
            </tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
