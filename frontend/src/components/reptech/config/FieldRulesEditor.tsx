import { useEffect, useState } from "react";
import { getFieldRules, resetFieldRule, saveFieldRule } from "@/api";
import { Button } from "@/components/ui/button";
import { FieldRule, FieldRuleRow } from "@/lib/fieldRules";
import { Panel } from "../widgets";
import { invalidateFieldRules } from "../useFieldRules";

/** Controlli configurabili sui campi compilati dagli utenti (RNF-ACC-OBB-005). */
export function FieldRulesEditor({ projectId }: { projectId: number }) {
  const [rows, setRows] = useState<FieldRuleRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { getFieldRules(projectId).then(setRows).catch((e) => setError(e.message)); }, [projectId]);
  const updated = (r: FieldRuleRow[]) => { setRows(r); invalidateFieldRules(projectId); };
  return (
    <Panel title="Controlli sui campi" hint="Valore corretto dei campi compilati dagli utenti e messaggio mostrato se il valore non è valido. Il controllo avviene nel browser prima dell'invio e di nuovo sul server. Per i testi minimo e massimo sono lunghezze in caratteri.">
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {!rows && !error && <p className="text-sm text-muted-foreground">Caricamento…</p>}
      <div className="space-y-3">
        {rows?.map((r) => <RuleRow key={r.field} projectId={projectId} row={r} onSaved={updated} />)}
      </div>
    </Panel>
  );
}

const numOrUndef = (s: string): number | undefined => {
  const t = s.trim().replace(",", ".");
  return t === "" ? undefined : Number(t);
};

function RuleRow({ projectId, row, onSaved }: { projectId: number; row: FieldRuleRow; onSaved: (r: FieldRuleRow[]) => void }) {
  const init = (r: FieldRule) => ({
    required: !!r.required, min: r.min?.toString() ?? "", max: r.max?.toString() ?? "",
    pattern: r.pattern ?? "", allowed: (r.allowed ?? []).join(", "), message: r.message ?? "",
  });
  const [f, setF] = useState(init(row.rule));
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => setF(init(row.rule)), [row]);
  const id = `rule-${row.field.replace(/\W/g, "-")}`;
  const unit = row.kind === "text" ? " (caratteri)" : "";

  async function save() {
    const min = numOrUndef(f.min), max = numOrUndef(f.max);
    if ((min !== undefined && Number.isNaN(min)) || (max !== undefined && Number.isNaN(max))) {
      setMsg({ ok: false, text: "Minimo e massimo devono essere numeri." }); return;
    }
    if (min !== undefined && max !== undefined && min > max) { setMsg({ ok: false, text: "Il minimo non può superare il massimo." }); return; }
    const rule: FieldRule = { required: f.required };
    if (min !== undefined) rule.min = min;
    if (max !== undefined) rule.max = max;
    if (f.pattern.trim()) rule.pattern = f.pattern.trim();
    const allowed = f.allowed.split(",").map((s) => s.trim()).filter(Boolean);
    if (allowed.length) rule.allowed = allowed;
    if (f.message.trim()) rule.message = f.message.trim();
    try { onSaved(await saveFieldRule(projectId, row.field, rule)); setMsg({ ok: true, text: "Regola salvata." }); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }
  async function reset() {
    try { onSaved(await resetFieldRule(projectId, row.field)); setMsg({ ok: true, text: "Ripristinata la regola predefinita." }); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }
  const input = "h-8 w-full rounded-md border bg-background px-2";
  return (
    <fieldset className="rounded-md border border-border p-3 text-sm">
      <legend className="px-1 font-medium">{row.label}
        <span className="ml-2 text-xs font-normal text-muted-foreground">
          {row.customized ? `personalizzata${row.updated_by ? ` da ${row.updated_by}` : ""}` : "regola predefinita"}
        </span>
      </legend>
      <div className="grid gap-2 sm:grid-cols-6">
        <label className="flex items-center gap-2 self-end pb-1 sm:col-span-1">
          <input type="checkbox" checked={f.required} onChange={(e) => setF({ ...f, required: e.target.checked })} /> Obbligatorio
        </label>
        <div><label htmlFor={`${id}-min`} className="text-xs text-muted-foreground">Minimo{unit}</label>
          <input id={`${id}-min`} inputMode="decimal" className={input} value={f.min} onChange={(e) => setF({ ...f, min: e.target.value })} /></div>
        <div><label htmlFor={`${id}-max`} className="text-xs text-muted-foreground">Massimo{unit}</label>
          <input id={`${id}-max`} inputMode="decimal" className={input} value={f.max} onChange={(e) => setF({ ...f, max: e.target.value })} /></div>
        <div className="sm:col-span-3"><label htmlFor={`${id}-pat`} className="text-xs text-muted-foreground">Formato (espressione regolare, facoltativo)</label>
          <input id={`${id}-pat`} className={input} maxLength={200} value={f.pattern} onChange={(e) => setF({ ...f, pattern: e.target.value })} /></div>
        <div className="sm:col-span-3"><label htmlFor={`${id}-all`} className="text-xs text-muted-foreground">Valori ammessi (separati da virgola, facoltativo)</label>
          <input id={`${id}-all`} className={input} value={f.allowed} onChange={(e) => setF({ ...f, allowed: e.target.value })} /></div>
        <div className="sm:col-span-3"><label htmlFor={`${id}-msg`} className="text-xs text-muted-foreground">Messaggio se non valido (facoltativo)</label>
          <input id={`${id}-msg`} className={input} maxLength={300} value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} /></div>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button size="sm" onClick={save}>Salva</Button>
        {row.customized && <Button size="sm" variant="outline" onClick={reset}>Ripristina predefinita</Button>}
        {msg && <span role={msg.ok ? "status" : "alert"} className={msg.ok ? "text-xs text-pos" : "text-xs text-destructive"}>{msg.text}</span>}
      </div>
    </fieldset>
  );
}
