import { useEffect, useState } from "react";
import { EngineParamKey, EngineParams, getEngineParams, saveEngineParams } from "@/api";
import { Button } from "@/components/ui/button";
import { FieldMessage } from "./FieldMessage";
import { Panel } from "./widgets";

const input = "h-8 w-full rounded-md border bg-background px-2 text-sm";
const itDateTime = (iso: string | null) => (iso ? new Date(`${iso}Z`).toLocaleString("it-IT") : "—");

export const ENGINE_PARAM_FIELDS: { key: EngineParamKey; label: string; hint: string }[] = [
  { key: "response_window_days", label: "Finestra di risposta – giorni",
    hint: "Entro quanti giorni un post dell'ente che cita l'utente vale come prima risposta per vicinanza. La risposta diretta dichiarata dalla fonte vale sempre." },
  { key: "reiteration_window_days", label: "Finestra di reiterazione – giorni",
    hint: "Entro quanti giorni dall'invio precedente un nuovo post dello stesso utente allo stesso ente è una reiterazione." },
  { key: "resolution_window_days", label: "Finestra dell'esito – giorni",
    hint: "Per quanti giorni dopo la risposta dell'ente (o dopo l'interlocuzione, se non c'è risposta) si cerca l'esito." },
];
export type EngineParamsDraft = Record<EngineParamKey, string>;

/** Stessa regola del server (`backend/app/reptech/params.py`), che ricontrolla: intero tra min e max. */
export function parseDays(label: string, raw: string, min: number, max: number): { value: number | null; error: string | null } {
  const t = raw.trim();
  const ok = /^\d+$/.test(t) && Number(t) >= min && Number(t) <= max;
  return ok ? { value: Number(t), error: null }
    : { value: null, error: `«${label}»: inserire un numero intero tra ${min} e ${max}.` };
}

const daysText = (n: number) => (n === 1 ? "1 giorno" : `${n} giorni`);

/** Parametri del motore RepTech: le tre finestre di tempo del progetto. Tutti le leggono, solo il
 *  RepTech Supervisor le modifica; i dati cambiano al «Ricalcola» successivo. */
export function EngineParamsCard({ projectId, reloadKey = 0 }: { projectId: number; reloadKey?: number }) {
  const [data, setData] = useState<EngineParams | null>(null);
  const [draft, setDraft] = useState<EngineParamsDraft | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);

  const toDraft = (p: EngineParams): EngineParamsDraft => Object.fromEntries(
    ENGINE_PARAM_FIELDS.map((f) => [f.key, String(p.params[f.key])])) as EngineParamsDraft;

  useEffect(() => {
    let alive = true;
    getEngineParams(projectId).then((p) => {
      if (!alive) return;
      setData(p);
      setDraft((d) => d ?? toDraft(p));     // un ricalcolo finito non cancella ciò che si sta scrivendo
      setLoadError(null);
    }).catch((e) => alive && setLoadError(e.message));
    return () => { alive = false; };
  }, [projectId, reloadKey]);
  useEffect(() => { setDraft(null); setMsg(null); }, [projectId]);

  const errors = Object.fromEntries(ENGINE_PARAM_FIELDS.map((f) => [f.key,
    data && draft ? parseDays(f.label, draft[f.key], data.limits[f.key].min, data.limits[f.key].max).error : null,
  ])) as Record<EngineParamKey, string | null>;
  const valid = ENGINE_PARAM_FIELDS.every((f) => !errors[f.key]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!data || !draft) return;
    if (!valid) { setMsg({ ok: false, text: "Correggi i campi evidenziati prima di salvare." }); return; }
    setSaving(true);
    try {
      const p = await saveEngineParams(projectId, Object.fromEntries(
        ENGINE_PARAM_FIELDS.map((f) => [f.key, Number(draft[f.key].trim())])));
      setData(p);
      setDraft(toDraft(p));
      setMsg({ ok: true, text: p.pending_recalc
        ? "Parametri salvati. I dati cambiano solo dopo «Ricalcola» (scheda «Arricchimento RepTech»)."
        : "Parametri salvati: coincidono con quelli già in uso." });
    } catch (err) { setMsg({ ok: false, text: (err as Error).message }); }
    finally { setSaving(false); }
  }

  return (
    <Panel title="Parametri del motore"
      hint="Finestre di tempo usate per ricostruire le interlocuzioni: prima risposta per vicinanza, reiterazione, ricerca dell'esito. Valgono per questo progetto. Dopo una modifica serve «Ricalcola» perché i dati cambino.">
      {loadError && <p role="alert" className="text-sm text-destructive">{loadError}</p>}
      {!data && !loadError && <p className="text-sm text-muted-foreground">Caricamento…</p>}
      {data && draft && (
        <EngineParamsForm data={data} draft={draft} errors={errors} saving={saving} msg={msg} onSubmit={save}
          onChange={(k, v) => { setDraft({ ...draft, [k]: v }); setMsg(null); }} />
      )}
    </Panel>
  );
}

/** Modulo delle tre finestre (presentazionale: testato senza DOM). */
export function EngineParamsForm({ data, draft, errors, onChange, onSubmit, saving, msg }: {
  data: EngineParams; draft: EngineParamsDraft; errors: Record<EngineParamKey, string | null>;
  onChange: (key: EngineParamKey, value: string) => void; onSubmit: (e: React.FormEvent) => void;
  saving: boolean; msg: { ok: boolean; text: string } | null;
}) {
  return (
    <form className="space-y-3 text-sm" onSubmit={onSubmit} noValidate aria-label="Parametri del motore">
      <div className="grid gap-3 sm:grid-cols-3">
        {ENGINE_PARAM_FIELDS.map((f) => {
          const id = `eng-${f.key}`;
          const lim = data.limits[f.key];
          return (
            <div key={f.key}>
              <label htmlFor={id} className="block text-xs text-muted-foreground">{f.label}</label>
              <input id={id} name={f.key} inputMode="numeric" className={input} value={draft[f.key]}
                disabled={!data.editable} aria-invalid={!!errors[f.key]}
                aria-describedby={`${id}-hint${errors[f.key] ? ` ${id}-err` : ""}`}
                onChange={(e) => onChange(f.key, e.target.value)} />
              <p id={`${id}-hint`} className="mt-0.5 text-xs text-muted-foreground">
                {f.hint} Da {lim.min} a {lim.max}; predefinito {data.defaults[f.key]}. In uso nei dati: {daysText(data.applied[f.key])}.
              </p>
              <FieldMessage id={`${id}-err`} message={errors[f.key]} />
            </div>
          );
        })}
      </div>
      {data.pending_recalc ? (
        <p role="status" className="rounded-md border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">
          I valori salvati non sono ancora applicati: i dati sono calcolati con risposta {daysText(data.applied.response_window_days)},
          reiterazione {daysText(data.applied.reiteration_window_days)}, esito {daysText(data.applied.resolution_window_days)}.
          Premi «Ricalcola» nella scheda «Arricchimento RepTech» per applicarli.
        </p>
      ) : (
        <p className="rounded-md border border-border bg-muted/30 p-2 text-xs text-muted-foreground">
          Dopo una modifica i dati (interlocuzioni, risposte, reiterazioni, esiti) cambiano solo con «Ricalcola», nella scheda «Arricchimento RepTech».
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {data.editable && <Button type="submit" size="sm" disabled={saving}>{saving ? "Salvataggio…" : "Salva"}</Button>}
        {!data.editable && <span className="text-xs text-muted-foreground">Solo il RepTech Supervisor può modificare i parametri.</span>}
        {msg && <span role={msg.ok ? "status" : "alert"} className={msg.ok ? "text-xs text-pos" : "text-xs text-destructive"}>{msg.text}</span>}
      </div>
      {data.updated_by && (
        <p className="text-xs text-muted-foreground">Ultima modifica di {data.updated_by} ({itDateTime(data.updated_at)}).</p>
      )}
    </form>
  );
}
