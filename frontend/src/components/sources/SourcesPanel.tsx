import { useCallback, useEffect, useId, useState } from "react";
import { ChevronDown, Pause, Play, Plus, RefreshCw, Trash2 } from "lucide-react";
import { DataSourceRow, createSource, deleteSource, listSources, runSource, updateSource } from "@/api";
import { useAuthContext } from "@/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "@/components/dashboard/InfoHint";
import { FieldMessage } from "@/components/reptech/FieldMessage";
import { useFieldRules } from "@/components/reptech/useFieldRules";
import { formatInt } from "@/lib/formatNumber";

const INPUT = "h-8 rounded-md border bg-background px-2 text-sm";

function describe(s: DataSourceRow): string {
  return s.kind === "gdelt" ? `ricerca «${s.config.query}» · ${s.config.language} · ultime ${s.config.timespan}` : String(s.config.url ?? "");
}

/** Fonti automatiche del progetto (RSS delle testate, GDELT): raccolta continua conforme, solo admin. */
export function SourcesPanel({ projectId, onCollected, collapsible = false }: { projectId: number; onCollected?: () => void; collapsible?: boolean }) {
  const { me } = useAuthContext();
  const [open, setOpen] = useState(!collapsible);
  const bodyId = useId();
  const admin = me?.user.role === "admin" || me?.user.role === "owner";
  const [rows, setRows] = useState<DataSourceRow[]>([]);
  const [kind, setKind] = useState("rss");
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [interval, setInterval] = useState(60);
  const [busy, setBusy] = useState<number | "new" | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [fieldErr, setFieldErr] = useState<string | null>(null);
  const check = useFieldRules(projectId);
  const refresh = useCallback(() => { listSources(projectId).then(setRows).catch(() => setRows([])); }, [projectId]);
  useEffect(() => { if (admin) refresh(); }, [admin, refresh]);
  if (!admin) return null;

  const act = (id: number | "new", p: Promise<unknown>, ok?: string) => {
    setBusy(id); setMsg(null);
    p.then((r) => {
      const run = r as { new?: number; fetched?: number; status?: string; error?: string | null } | undefined;
      if (run && run.status === "error") setMsg({ ok: false, text: `Raccolta non riuscita: ${run.error}` });
      else if (run && run.fetched !== undefined) { setMsg({ ok: true, text: `${run.fetched} contenuti letti, ${run.new} nuovi` }); if (run.new) onCollected?.(); }
      else if (ok) setMsg({ ok: true, text: ok });
      refresh();
    }).catch((e) => setMsg({ ok: false, text: String(e.message ?? e) })).finally(() => setBusy(null));
  };
  const add = () => {
    const bad = (kind === "rss" ? check("fonti.url", target) : null) ?? check("fonti.intervallo_minuti", interval);
    setFieldErr(bad);
    if (bad) return;
    doAdd();
  };
  const doAdd = () => act("new", createSource(projectId, {
    kind, name: name || (kind === "gdelt" ? `GDELT: ${target}` : target), interval_minutes: interval,
    config: kind === "gdelt" ? { query: target, language: "it", timespan: "1d" } : { url: target },
  }).then(() => { setName(""); setTarget(""); }), "Fonte aggiunta");
  const hint = <InfoHint text="Raccolta continua da fonti pubbliche e conformi: feed RSS/Atom delle testate (titolo, sommario, link) e GDELT (metadati degli articoli per parole chiave: il testo integrale resta sul sito dell'editore). I contenuti entrano come un caricamento di file, con deduplica per link." />;
  return (
    <Card>
      <CardHeader className={collapsible && !open ? "" : "pb-2"}>
        {collapsible ? (
          <CardTitle className="flex items-center gap-1.5 text-lg font-semibold">
            <button type="button" aria-expanded={open} aria-controls={bodyId} onClick={() => setOpen((v) => !v)}
              className="flex items-center gap-1.5 rounded focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring">
              <ChevronDown className={`h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden="true" />
              Fonti automatiche
              <span className="font-normal text-muted-foreground">
                ({rows.length === 1 ? "1 configurata" : `${rows.length} configurate`})
              </span>
            </button>
            {hint}
          </CardTitle>
        ) : (
          <CardTitle className="flex items-center gap-1.5 text-lg font-semibold">Fonti automatiche {hint}</CardTitle>
        )}
      </CardHeader>
      <CardContent id={bodyId} hidden={!open} className="space-y-3 text-sm">
        {rows.length === 0 ? <p className="text-muted-foreground">Nessuna fonte configurata.</p> : (
          <table className="w-full">
            <thead className="text-left text-xs text-muted-foreground">
              <tr><th className="py-1 font-medium">Fonte</th><th className="font-medium">Ogni</th><th className="font-medium">Ultima raccolta</th>
                <th className="font-medium">Raccolti</th><th /></tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((s) => (
                <tr key={s.id} className={s.enabled ? "" : "opacity-60"}>
                  <td className="py-1.5"><div className="font-medium">{s.name}</div><div className="max-w-md truncate text-xs text-muted-foreground" title={describe(s)}>{s.kind.toUpperCase()} · {describe(s)}</div></td>
                  <td className="tabular-nums">{s.interval_minutes} min</td>
                  <td className="text-xs">{s.last_run_at ? new Date(s.last_run_at).toLocaleString("it-IT") : "mai"}
                    {s.last_status === "error" && <div className="text-destructive" title={s.last_error ?? ""}>errore: {s.last_error}</div>}
                    {s.last_status === "ok" && <div className="text-muted-foreground">{s.last_fetched} letti · {s.last_new} nuovi</div>}</td>
                  <td className="tabular-nums">{formatInt(s.total_new)}</td>
                  <td className="whitespace-nowrap text-right">
                    <Button size="sm" variant="ghost" className="h-7" disabled={busy !== null} title="Raccogli ora" onClick={() => act(s.id, runSource(projectId, s.id))}>
                      <RefreshCw className={`h-3.5 w-3.5 ${busy === s.id ? "animate-spin" : ""}`} /></Button>
                    <Button size="sm" variant="ghost" className="h-7" disabled={busy !== null} title={s.enabled ? "Sospendi" : "Riattiva"}
                      onClick={() => act(s.id, updateSource(projectId, s.id, { enabled: !s.enabled }))}>{s.enabled ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}</Button>
                    <Button size="sm" variant="ghost" className="h-7" disabled={busy !== null} title="Rimuovi la fonte (i contenuti raccolti restano)"
                      onClick={() => act(s.id, deleteSource(projectId, s.id), "Fonte rimossa")}><Trash2 className="h-3.5 w-3.5" /></Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="flex flex-wrap items-center gap-2 border-t pt-3">
          <select aria-label="Tipo di fonte" className={INPUT} value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="rss">Feed RSS/Atom</option><option value="gdelt">GDELT (parole chiave)</option>
          </select>
          <input aria-label="Indirizzo o parole chiave" className={`${INPUT} w-80`} value={target}
            onChange={(e) => { setTarget(e.target.value); setFieldErr(null); }} aria-invalid={!!fieldErr} aria-describedby={fieldErr ? "fonte-err" : undefined}
            placeholder={kind === "gdelt" ? "Parole chiave, es. \"banca aurora\" OR \"credinord\"" : "https://www.testata.it/feed/economia.xml"} />
          <input aria-label="Nome" className={`${INPUT} w-44`} value={name} onChange={(e) => setName(e.target.value)} placeholder="Nome (facoltativo)" />
          <label className="flex items-center gap-1 text-xs text-muted-foreground">ogni
            <input aria-label="Intervallo in minuti" type="number" min={15} className={`${INPUT} w-20`} value={interval}
              onChange={(e) => { setInterval(Number(e.target.value)); setFieldErr(null); }} aria-invalid={!!fieldErr} aria-describedby={fieldErr ? "fonte-err" : undefined} /> min</label>
          <Button size="sm" className="h-8 gap-1" disabled={busy !== null || !target.trim()} onClick={add}><Plus className="h-3.5 w-3.5" /> Aggiungi</Button>
        </div>
        <FieldMessage id="fonte-err" message={fieldErr} />
        {msg && <p className={msg.ok ? "text-pos" : "text-destructive"} role="status">{msg.text}</p>}
      </CardContent>
    </Card>
  );
}
