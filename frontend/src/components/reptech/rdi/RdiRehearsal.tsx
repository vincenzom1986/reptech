import { useEffect, useState } from "react";
import { CheckCircle2, CircleDashed, Play, XCircle } from "lucide-react";
import { RdiRun, listRdiRuns, startRdiRehearsal } from "@/api";
import { Button } from "@/components/ui/button";
import { Panel } from "../widgets";
import { STATUS_LABEL, elapsed } from "./run/format";

const PREFIX = "Prova generale";
const ACTIVE = ["queued", "running", "cancel_requested"];

/** Esito di un giro della prova generale: `ok` null finché non è finito. */
export function rehearsalVerdict(r: RdiRun): { ok: boolean | null; note: string } {
  if (ACTIVE.includes(r.status)) return { ok: null, note: STATUS_LABEL[r.status] };
  if (r.status !== "done" || !r.summary) return { ok: false, note: r.error ?? STATUS_LABEL[r.status] };
  const s = r.summary;
  if (!s.validazione.every((v) => v.ok)) return { ok: false, note: "file di consegna non validi (§7)" };
  if ((r.label ?? "").includes("Foundry spento")) {
    const local = [s.sentiment.motore, s.topic_analysis.motore].every((m) => (m ?? "").startsWith("locale"));
    return local ? { ok: true, note: "LLM irraggiungibile: chiuso con i motori locali, dichiarato" }
      : { ok: false, note: "con Foundry spento doveva usare i motori locali" };
  }
  return { ok: true, note: "consegna valida" };
}

/** I giri dell'ultima prova generale: accodati insieme (entro 2 minuti dal più recente). */
export function latestRehearsal(runs: RdiRun[]): RdiRun[] {
  const rs = runs.filter((r) => (r.label ?? "").startsWith(PREFIX) && r.created_at);
  if (!rs.length) return [];
  const last = Math.max(...rs.map((r) => new Date(r.created_at!).getTime()));
  return rs.filter((r) => last - new Date(r.created_at!).getTime() <= 120_000).sort((a, b) => a.id - b.id);
}

/** Scaletta del giorno della prova (runbook): le spunte restano nel browser. */
export const SCALETTA: { id: string; quando: string; cosa: string }[] = [
  { id: "semafori", quando: "Prima", cosa: "Semafori verdi: worker ML acceso, modello linguistico con chiave, embedding già nel worker" },
  { id: "connessione", quando: "Prima", cosa: "«Prova connessione» riuscita in Amministrazione › Modelli AI › Connessioni; deployment dichiarati «Data Zone UE»; nessun giro in coda o in corso" },
  { id: "generale", quando: "Prima", cosa: "Prova generale superata: kit A, B, C e Foundry spento" },
  { id: "file", quando: "Minuti 0-5", cosa: "Scaricare training, test e tassonomia dal Portale Gare; Classificazione testi → Nuovo giro: colonne e tassonomia riconosciute nel passo Dati" },
  { id: "avvio", quando: "Minuti 5-20", cosa: "Prima il giro di riserva solo locale («Dati reali» spuntata, modello LLM vuoto), poi il giro con LLM: il worker esegue un giro alla volta, in ordine di avvio" },
  { id: "controlli", quando: "Minuti 20-35", cosa: "Revisione dei casi incerti (facoltativa), prima i disaccordi: i casi non rivisti restano come deciso dal modello" },
  { id: "consegna", quando: "Minuti 35-45", cosa: "Consegna: controlli §7 verdi sulla versione scelta; firma digitale di metodologia.pdf; caricamento dei tre CSV e del PDF firmato; «Trasmetti Risposta»" },
  { id: "margine", quando: "Minuti 45-60", cosa: "Margine. Se il giro non chiude: «Solo modello» del giro di riserva, oppure piano B dal worker (rerun --local-only, vedi runbook)" },
  { id: "pulizia", quando: "Dopo", cosa: "Eliminare i giri con il materiale della Banca: non va conservato né condiviso" },
];
const STORE = "rdi-scaletta";

export function Scaletta({ done, onToggle }: { done: Record<string, boolean>; onToggle: (id: string) => void }) {
  return (
    <ol className="space-y-1 text-sm">
      {SCALETTA.map((s) => (
        <li key={s.id}>
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-1" checked={!!done[s.id]} onChange={() => onToggle(s.id)} />
            <span className="w-28 shrink-0 text-xs font-medium text-muted-foreground">{s.quando}</span>
            <span className={done[s.id] ? "text-muted-foreground line-through" : ""}>{s.cosa}</span>
          </label>
        </li>
      ))}
    </ol>
  );
}

const pts = (v?: number) => (v === undefined || v === null ? "—" : v.toLocaleString("it-IT", { maximumFractionDigits: 1 }));

/** Prova generale: i kit finti nei tre formati (più Foundry spento) con il golden, poi la scaletta. */
export function RdiRehearsal({ onOpen }: { onOpen: (id: number) => void }) {
  const [runs, setRuns] = useState<RdiRun[] | null>(null);
  const [down, setDown] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [done, setDone] = useState<Record<string, boolean>>(() => {
    try { return JSON.parse(localStorage.getItem(STORE) ?? "{}"); } catch { return {}; }
  });
  const toggle = (id: string) => setDone((d) => {
    const n = { ...d, [id]: !d[id] };
    try { localStorage.setItem(STORE, JSON.stringify(n)); } catch { /* spunte solo in memoria */ }
    return n;
  });

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = () => listRdiRuns().then((r) => {
      if (stop) return;
      const last = latestRehearsal(r);
      setRuns(last);
      if (last.some((x) => ACTIVE.includes(x.status))) timer = setTimeout(load, 3000);
    }).catch((e) => !stop && setErr(String(e.message ?? e)));
    load();
    return () => { stop = true; clearTimeout(timer); };
  }, [reload]);

  const start = () => {
    setBusy(true); setErr(null);
    startRdiRehearsal(down).then(() => setReload((x) => x + 1))
      .catch((e) => setErr(String(e.message ?? e))).finally(() => setBusy(false));
  };
  const verdicts = (runs ?? []).map(rehearsalVerdict);
  const finished = verdicts.length > 0 && verdicts.every((v) => v.ok !== null);
  const passed = finished && verdicts.every((v) => v.ok);

  return (
    <div className="space-y-4">
      <Panel title="Prova generale"
        hint="Kit FINTI generati sul server in tre formati diversi (CSV con ;, Excel, CSV con , più JSON), ciascuno con il suo golden: si misura tutto il percorso, dalla lettura alla consegna, con la configurazione salvata. I punti sul golden misurano la catena, non la qualità sui dati della Banca (i testi finti sono facili).">
        <div className="space-y-3 text-sm">
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2"><input type="checkbox" checked={down} onChange={(e) => setDown(e.target.checked)} />
              Aggiungi un giro con Foundry spento (endpoint inesistente: deve chiudere con i motori locali)</label>
            <Button size="sm" className="h-8 gap-1" disabled={busy || (runs ?? []).some((r) => ACTIVE.includes(r.status))} onClick={start}>
              <Play className="h-3.5 w-3.5" /> {busy ? "Avvio…" : "Avvia la prova generale"}</Button>
          </div>
          {err && <p className="text-destructive" role="alert">Errore: {err}</p>}
          {runs && runs.length === 0 && <p className="text-muted-foreground">Nessuna prova generale ancora.</p>}
          {runs && runs.length > 0 && (
            <>
              {finished && (
                <p className={passed ? "font-medium text-emerald-700" : "font-medium text-destructive"} role="status">
                  {passed ? "Prova generale superata." : "Prova generale NON superata: vedere i giri segnati."}
                </p>
              )}
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-muted-foreground">
                  <tr><th className="py-1 font-medium">Caso</th><th className="font-medium">Durata</th><th className="font-medium">Motori</th>
                    <th className="font-medium">Punti stimati (sent. / topic / TM)</th><th className="font-medium">Punti sul golden (sent. / topic)</th>
                    <th className="font-medium">Esito</th><th /></tr>
                </thead>
                <tbody className="divide-y">
                  {runs.map((r, i) => {
                    const s = r.summary;
                    const v = verdicts[i];
                    return (
                      <tr key={r.id}>
                        <td className="py-1">{(r.label ?? "").replace(`${PREFIX} · `, "")}</td>
                        <td className="tabular-nums">{elapsed(r) || "—"}</td>
                        <td className="text-xs">{s ? `${s.sentiment.motore ?? "—"} · ${s.topic_analysis.motore ?? "—"} · ${s.topic_modeling.metodo ?? "—"}` : "—"}</td>
                        <td className="tabular-nums">{s ? `${pts(s.sentiment.punti_cv)} / ${pts(s.topic_analysis.punti_cv)} / ${pts(s.topic_modeling.punti_stimati)}` : "—"}</td>
                        <td className="tabular-nums">{s?.golden ? (s.golden.errore ? <span className="text-destructive">{s.golden.errore}</span>
                          : `${pts(s.golden.sentiment_punti)} / ${pts(s.golden.topic_punti)}`) : "—"}</td>
                        <td className="flex items-start gap-1 py-1">
                          {v.ok === null ? <CircleDashed className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                            : v.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-label="superato" />
                            : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-destructive" aria-label="non superato" />}
                          <span className="text-xs">{v.note}</span>
                        </td>
                        <td className="text-right"><Button size="sm" variant="outline" className="h-7" onClick={() => onOpen(r.id)}>Apri</Button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </>
          )}
        </div>
      </Panel>
      <Panel title="Scaletta del giorno della prova" hint="Un'ora sul Portale Gare. Le spunte restano in questo browser.">
        <Scaletta done={done} onToggle={toggle} />
        <button type="button" className="mt-2 text-xs underline text-muted-foreground"
          onClick={() => { setDone({}); try { localStorage.removeItem(STORE); } catch { /* niente */ } }}>Azzera le spunte</button>
      </Panel>
    </div>
  );
}
