import { useEffect, useReducer, useRef, useState } from "react";
import { Download, Trash2 } from "lucide-react";
import {
  deleteContents, exportContents, getReptechFiltersMeta, getRetention, matchingContents, previewRetention,
  RetentionPolicy, RetentionPreview, saveRetention,
} from "@/api";
import { Button } from "@/components/ui/button";
import { saveBlob } from "@/lib/reptechFormat";
import {
  confirmText, ContentFilters, contentsText, Counts, deleteFlow, EMPTY_FILTERS, filtersError, filtersText,
  KIND_LABEL, MAX_MONTHS, MIN_MONTHS, monthsText, parseMonths, RETENTION_LABEL, RetentionField, WHOLE_CONTRACT,
} from "@/lib/retention";
import { FieldMessage } from "../FieldMessage";
import { Panel } from "../widgets";
import { DateFieldIt } from "@/components/lens/DateFieldIt";

const input = "h-8 w-full rounded-md border bg-background px-2 text-sm";
const DATE_LABEL = "block text-xs text-muted-foreground";
const DATE_INPUT = "mt-0 h-8 w-full rounded-md px-2 text-sm";
const itDateTime = (iso: string | null) => (iso ? new Date(`${iso}Z`).toLocaleString("it-IT") : "—");

/** Conservazione dei dati (RNF-PRIV-OBB-004): tempi di conservazione del progetto, anteprima di quanto
 *  verrebbe cancellato, estrazione e cancellazione su richiesta. Solo RepTech Supervisor. */
export function RetentionPanel({ projectId }: { projectId: number }) {
  return (
    <div className="space-y-4">
      <RetentionPolicyEditor projectId={projectId} />
      <OnRequestSection projectId={projectId} />
    </div>
  );
}

// --- tempi di conservazione -------------------------------------------------------------------

function RetentionPolicyEditor({ projectId }: { projectId: number }) {
  const [policy, setPolicy] = useState<RetentionPolicy | null>(null);
  const [draft, setDraft] = useState<Record<RetentionField, string>>({ social_months: "", news_months: "" });
  const [preview, setPreview] = useState<RetentionPreview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getRetention(projectId).then((p) => {
      setPolicy(p);
      setDraft({ social_months: p.social_months?.toString() ?? "", news_months: p.news_months?.toString() ?? "" });
    }).catch((e) => setLoadError(e.message));
  }, [projectId]);

  const social = parseMonths("social_months", draft.social_months);
  const news = parseMonths("news_months", draft.news_months);
  const valid = !social.error && !news.error;

  // anteprima sui valori in modifica (con un piccolo ritardo mentre si scrive)
  useEffect(() => {
    if (!policy || !valid) { setPreview(null); return; }
    let alive = true;
    const t = setTimeout(() => {
      previewRetention(projectId, social.value, news.value).then((p) => alive && setPreview(p)).catch(() => alive && setPreview(null));
    }, 300);
    return () => { alive = false; clearTimeout(t); };
  }, [projectId, policy, valid, social.value, news.value]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!valid) { setMsg({ ok: false, text: "Correggi i campi evidenziati prima di salvare." }); return; }
    setSaving(true);
    try {
      const p = await saveRetention(projectId, social.value, news.value);
      setPolicy(p);
      setMsg({ ok: true, text: "Tempi di conservazione salvati: il job giornaliero li applicherà entro un'ora." });
    } catch (err) { setMsg({ ok: false, text: (err as Error).message }); }
    finally { setSaving(false); }
  }

  return (
    <Panel title="Tempi di conservazione dei dati"
      hint={`Per quanti mesi il servizio conserva i contenuti del progetto, in base alla data di pubblicazione. Ogni giorno i contenuti più vecchi del termine vengono cancellati insieme alle analisi collegate (sentiment, enti, topic, interlocuzioni). Campo vuoto = conservazione ${WHOLE_CONTRACT}. I contenuti senza data non scadono.`}>
      {loadError && <p role="alert" className="text-sm text-destructive">{loadError}</p>}
      {!policy && !loadError && <p className="text-sm text-muted-foreground">Caricamento…</p>}
      {policy && (
        <RetentionForm draft={draft} errors={{ social_months: social.error, news_months: news.error }}
          onChange={(field, value) => { setDraft({ ...draft, [field]: value }); setMsg(null); }}
          onSubmit={save} saving={saving} editable={policy.editable} preview={valid ? preview : null} msg={msg}
          policy={policy} />
      )}
    </Panel>
  );
}

/** Modulo dei due termini (presentazionale: testato senza DOM). */
export function RetentionForm({ draft, errors, onChange, onSubmit, saving, editable, preview, msg, policy }: {
  draft: Record<RetentionField, string>; errors: Record<RetentionField, string | null>;
  onChange: (field: RetentionField, value: string) => void; onSubmit: (e: React.FormEvent) => void;
  saving: boolean; editable: boolean; preview: RetentionPreview | null; msg: { ok: boolean; text: string } | null;
  policy: Pick<RetentionPolicy, "updated_by" | "updated_at" | "last_run_at" | "last_run_result" | "social_months" | "news_months">;
}) {
  const fields: RetentionField[] = ["social_months", "news_months"];
  const last = policy.last_run_result;
  return (
    <form className="space-y-3 text-sm" onSubmit={onSubmit} noValidate aria-label="Tempi di conservazione">
      <div className="grid gap-3 sm:grid-cols-2">
        {fields.map((f) => {
          const id = `ret-${f}`;
          return (
            <div key={f}>
              <label htmlFor={id} className="block text-xs text-muted-foreground">{RETENTION_LABEL[f]}</label>
              <input id={id} name={f} inputMode="numeric" className={input} value={draft[f]} disabled={!editable}
                placeholder={WHOLE_CONTRACT} aria-invalid={!!errors[f]}
                aria-describedby={`${id}-hint${errors[f] ? ` ${id}-err` : ""}`}
                onChange={(e) => onChange(f, e.target.value)} />
              <p id={`${id}-hint`} className="mt-0.5 text-xs text-muted-foreground">
                Da {MIN_MONTHS} a {MAX_MONTHS}; vuoto = {WHOLE_CONTRACT}. In vigore: {monthsText(policy[f])}.
              </p>
              <FieldMessage id={`${id}-err`} message={errors[f]} />
            </div>
          );
        })}
      </div>
      <div role="status" aria-live="polite" className="rounded-md border border-border bg-muted/30 p-2 text-xs">
        {preview
          ? preview.total > 0
            ? <>Con questi valori verrebbero cancellati adesso <b>{contentsText(preview.social.count, preview.news.count)}</b>.</>
            : "Con questi valori oggi non verrebbe cancellato nessun contenuto."
          : "Anteprima non disponibile finché i valori non sono validi."}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {editable && <Button type="submit" size="sm" disabled={saving}>{saving ? "Salvataggio…" : "Salva"}</Button>}
        {msg && <span role={msg.ok ? "status" : "alert"} className={msg.ok ? "text-xs text-pos" : "text-xs text-destructive"}>{msg.text}</span>}
      </div>
      <p className="text-xs text-muted-foreground">
        {policy.updated_by ? `Ultima modifica di ${policy.updated_by} (${itDateTime(policy.updated_at)}). ` : ""}
        {last ? (last.status === "ok"
          ? `Ultima cancellazione automatica: ${itDateTime(policy.last_run_at)}, ${(last.deleted ?? 0).toLocaleString("it-IT")} contenuti.`
          : `Ultima cancellazione automatica non riuscita (${itDateTime(last.at)}): verrà ritentata.`)
          : "La cancellazione automatica non è ancora stata eseguita."}
      </p>
    </form>
  );
}

// --- estrazione e cancellazione su richiesta ---------------------------------------------------------

function OnRequestSection({ projectId }: { projectId: number }) {
  const [f, setF] = useState<ContentFilters>(EMPTY_FILTERS);
  const [entities, setEntities] = useState<{ key: string; name: string }[]>([]);
  const [flow, dispatch] = useReducer(deleteFlow, { step: "idle" });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [exporting, setExporting] = useState(false);
  const deleteBtn = useRef<HTMLButtonElement>(null);

  useEffect(() => { getReptechFiltersMeta(projectId).then((m) => setEntities(m.entities)).catch(() => setEntities([])); }, [projectId]);

  const fErr = filtersError(f);
  const entityName = entities.find((e) => e.key === f.entity)?.name;

  async function download() {
    if (fErr) return;
    setMsg(null); setExporting(true);
    try {
      const { blob, name } = await exportContents(projectId, f);
      saveBlob(blob, name);
      setMsg({ ok: true, text: "Estrazione completata: file CSV scaricato." });
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
    finally { setExporting(false); }
  }
  async function askDelete() {
    if (fErr) return;
    setMsg(null);
    dispatch({ type: "count" });
    try { dispatch({ type: "counted", counts: await matchingContents(projectId, f) }); }
    catch (e) { dispatch({ type: "fail", message: (e as Error).message }); }
  }
  async function confirmDelete(counts: Counts) {
    dispatch({ type: "confirm" });
    try { dispatch({ type: "deleted", deleted: await deleteContents(projectId, f, counts.total) }); }
    catch (e) { dispatch({ type: "fail", message: (e as Error).message }); }
  }
  const closeDialog = () => { dispatch({ type: "cancel" }); deleteBtn.current?.focus(); };

  return (
    <Panel title="Estrazione e cancellazione su richiesta"
      hint="Scarica in CSV (UTF-8, separatore punto e virgola) o cancella definitivamente i contenuti del progetto che corrispondono ai filtri. Ente: contenuti che lo citano o pubblicati dal suo account. Ogni estrazione e cancellazione resta nel registro di sicurezza.">
      <form className="flex flex-wrap items-end gap-2 text-sm" aria-label="Filtri per estrazione e cancellazione"
        onSubmit={(e) => { e.preventDefault(); download(); }}>
        <div><DateFieldIt id="rq-from" label="Dal" value={f.date_from} allowEmpty invalid={!!fErr} describedBy="rq-err"
          labelClassName={DATE_LABEL} inputClassName={DATE_INPUT} onChange={(v) => setF({ ...f, date_from: v })} /></div>
        <div><DateFieldIt id="rq-to" label="Al" value={f.date_to} allowEmpty invalid={!!fErr} describedBy="rq-err"
          labelClassName={DATE_LABEL} inputClassName={DATE_INPUT} onChange={(v) => setF({ ...f, date_to: v })} /></div>
        <div><label htmlFor="rq-kind" className="block text-xs text-muted-foreground">Tipo di contenuto</label>
          <select id="rq-kind" className={input} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value as ContentFilters["kind"] })}>
            {(Object.keys(KIND_LABEL) as ContentFilters["kind"][]).map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
          </select></div>
        <div><label htmlFor="rq-ente" className="block text-xs text-muted-foreground">Ente (facoltativo)</label>
          <select id="rq-ente" className={input} value={f.entity} onChange={(e) => setF({ ...f, entity: e.target.value })}>
            <option value="">Tutti gli enti</option>
            {entities.map((e) => <option key={e.key} value={e.key}>{e.name}</option>)}
          </select></div>
        <Button type="submit" size="sm" variant="outline" className="h-8" disabled={!!fErr || exporting}>
          <Download className="mr-1 h-3.5 w-3.5" /> {exporting ? "Estrazione…" : "Scarica CSV"}
        </Button>
        <Button ref={deleteBtn} type="button" size="sm" variant="destructive" className="h-8" disabled={!!fErr || flow.step === "counting"}
          onClick={askDelete}>
          <Trash2 className="mr-1 h-3.5 w-3.5" /> Cancella
        </Button>
      </form>
      <FieldMessage id="rq-err" message={fErr} />
      <div className="mt-2 text-xs">
        {flow.step === "counting" && <p role="status">Conteggio dei contenuti…</p>}
        {flow.step === "done" && <p role="status" className="text-pos">Cancellati {contentsText(flow.deleted.social, flow.deleted.news)}.</p>}
        {flow.step === "error" && <p role="alert" className="text-destructive">{flow.message}</p>}
        {msg && <p role={msg.ok ? "status" : "alert"} className={msg.ok ? "text-pos" : "text-destructive"}>{msg.text}</p>}
      </div>
      {(flow.step === "confirm" || flow.step === "deleting") && (
        <DeleteConfirmDialog counts={flow.counts} description={filtersText(f, entityName)} busy={flow.step === "deleting"}
          onConfirm={() => confirmDelete(flow.counts)} onCancel={closeDialog} />
      )}
    </Panel>
  );
}

/** Conferma della cancellazione: dialog modale (Esc annulla, focus su «Annulla» e intrappolato). */
export function DeleteConfirmDialog({ counts, description, busy, onConfirm, onCancel }: {
  counts: Counts; description: string; busy: boolean; onConfirm: () => void; onCancel: () => void;
}) {
  const boxRef = useRef<HTMLDivElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) { e.preventDefault(); onCancel(); return; }
      if (e.key !== "Tab" || !boxRef.current) return;
      const items = boxRef.current.querySelectorAll<HTMLElement>("button:not([disabled])");
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [busy, onCancel]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/30" aria-hidden="true" onClick={busy ? undefined : onCancel} />
      <div ref={boxRef} role="alertdialog" aria-modal="true" aria-labelledby="del-title" aria-describedby="del-desc"
        className="relative w-full max-w-md rounded-lg border border-border bg-background p-5 shadow-xl">
        <h2 id="del-title" className="text-base font-semibold">Cancellare {counts.total.toLocaleString("it-IT")} {counts.total === 1 ? "contenuto" : "contenuti"}?</h2>
        <p id="del-desc" className="mt-2 text-sm leading-relaxed">{confirmText(counts, description)}</p>
        <div className="mt-4 flex justify-end gap-2">
          <Button ref={cancelRef} size="sm" variant="outline" onClick={onCancel} disabled={busy}>Annulla</Button>
          <Button size="sm" variant="destructive" onClick={onConfirm} disabled={busy}>
            {busy ? "Cancellazione…" : `Cancella definitivamente ${counts.total.toLocaleString("it-IT")}`}
          </Button>
        </div>
      </div>
    </div>
  );
}
