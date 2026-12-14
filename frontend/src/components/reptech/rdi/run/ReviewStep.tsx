import { Fragment, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import type { RdiCase, RdiCounts, RdiOption, RdiReview, RdiSentimentEvidence, RdiTask, RdiValue } from "@/api";
import { bulkRdiDecisions, deleteRdiDecision, getRdiReview, saveRdiDecision } from "@/api";
import { Button, EmptyState, ErrorBlock, InlineMessage, NativeSelect, TableSkeleton, TextInput, UnderlineTabPanel, UnderlineTabs,
  typography, type UnderlineTabItem } from "@/design-system";
import { cn } from "@/lib/utils";
import { CaseDetails } from "./EvidencePanel";
import { TASKS, fmtValue, pct } from "./format";
import { MAX_TOPICS, toggleClosed } from "./reviewKeys";
import { type BulkKind, ROW_FILTER_LABEL, type RowFilter, type RowStatus, STATUS_TEXT, bulkItems, currentValue, filterRows,
  llmValue, reasonsOf, removeTopic, rowStatus, sameValue, topicChoices } from "./reviewTable";

const msg = (e: unknown) => String((e as Error)?.message ?? e);
const ID_PREFIX = "rdi-review";
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const TAB_LABEL: Record<RdiTask, string> = { sentiment: "Sentiment", topic: "Topic analysis", topic_modeling: "Topic modeling" };
const WHAT: Record<RdiTask, string> = {
  sentiment: "un'etichetta per post", topic: `da 0 a ${MAX_TOPICS} topic della tassonomia per post`, topic_modeling: "un gruppo (o -1 outlier) per post",
};
const STATUS_CLASS: Record<RowStatus, string> = {
  todo: "bg-muted text-muted-foreground", confirmed: "bg-[hsl(var(--pos)/0.12)] text-pos", corrected: "bg-accent text-accent-foreground",
};

/** Schede dei task con il contatore «rivisti / casi incerti». */
export function reviewTabs(counts: RdiCounts | null | undefined): UnderlineTabItem<RdiTask>[] {
  return TASKS.map((t) => ({
    key: t, label: TAB_LABEL[t],
    badge: counts ? (
      <span className="ml-1 rounded-full bg-accent px-2 text-[11px] tabular-nums text-accent-foreground">
        <span aria-hidden="true">{`${counts[t].reviewed} / ${counts[t].cases}`}</span>
        <span className="sr-only">{`${counts[t].reviewed} rivisti su ${counts[t].cases} casi`}</span>
      </span>) : undefined,
  }));
}
/** id → nome dei topic del topic modeling, dalle etichette «id · nome» delle opzioni. */
export function namesFromOptions(options: RdiOption[]): Record<string, string> {
  return Object.fromEntries(options.filter((o) => typeof o.value === "number" && o.value !== -1)
    .map((o) => [String(o.value), o.label.split(" · ").slice(1).join(" · ")]));
}
/** Nota sulle motivazioni dell'LLM (solo sentiment e topic), null se sono arrivate tutte. */
export function rationaleNote(task: RdiTask, r: RdiReview["rationale"]): string | null {
  if (task === "topic_modeling") return null;
  if (!r || r.status === "off" || !r.requested) return "Motivazioni dell'LLM non richieste in questo giro";
  const got = r.received ?? 0;
  return got >= r.requested ? null : `Motivazioni dell'LLM ricevute per ${got} casi su ${r.requested}`;
}

/** Decisione sulla riga: tre pulsanti (sentiment), topic da accendere e spegnere (topic), elenco dei gruppi (topic modeling). */
function DecisionCell({ task, c, options, names, busy, onDecide }: {
  task: RdiTask; c: RdiCase; options: RdiOption[]; names: Record<string, string>; busy: boolean; onDecide: (v: RdiValue) => void;
}) {
  const v = currentValue(c);
  if (task === "sentiment") {
    return (
      <div className="flex flex-wrap gap-1" role="group" aria-label={`Decisione sul post ${c.post_id}`}>
        {options.map((o) => (
          <Button key={String(o.value)} size="sm" variant={v === o.value ? "default" : "outline"} aria-pressed={v === o.value} disabled={busy}
            onClick={() => onDecide(o.value)}>{cap(o.label)}</Button>
        ))}
      </div>
    );
  }
  if (task === "topic") {
    const cur = v as string[];
    const shown = topicChoices(c);
    const others = options.map((o) => String(o.value)).filter((t) => !shown.includes(t));
    return (
      <div className="flex flex-wrap items-center gap-1" role="group" aria-label={`Topic del post ${c.post_id}`}>
        {shown.map((t) => {
          const on = cur.includes(t);
          return (
            <button key={t} type="button" aria-pressed={on} disabled={busy}
              onClick={() => onDecide(on ? removeTopic(options, cur, t) : toggleClosed(options, cur, t))}
              className={cn("rounded-full border px-2 py-0.5 text-xs disabled:opacity-60",
                on ? "border-primary bg-accent text-accent-foreground" : "border-border bg-background hover:bg-muted")}>
              {on ? "✓ " : "+ "}{t}
            </button>
          );
        })}
        {others.length > 0 && (
          <NativeSelect aria-label={`Aggiungi un altro topic al post ${c.post_id}`} className="h-7 w-32 py-0 text-xs" value="" disabled={busy}
            onChange={(e) => e.target.value && onDecide(toggleClosed(options, cur, e.target.value))}>
            <option value="">altri…</option>
            {others.map((t) => <option key={t} value={t}>{t}</option>)}
          </NativeSelect>
        )}
        {cur.length === 0 && <span className={typography.caption}>nessun topic</span>}
      </div>
    );
  }
  return (
    <NativeSelect aria-label={`Gruppo del post ${c.post_id}`} value={String(v)} disabled={busy} onChange={(e) => onDecide(Number(e.target.value))}>
      {options.map((o) => <option key={String(o.value)} value={String(o.value)}>{o.label || fmtValue(task, o.value, names)}</option>)}
    </NativeSelect>
  );
}

function NoteField({ c, busy, onSave }: { c: RdiCase; busy: boolean; onSave: (note: string) => void }) {
  const [note, setNote] = useState(c.decision?.note ?? "");
  useEffect(() => { setNote(c.decision?.note ?? ""); }, [c.decision?.note]);
  const id = `rdi-note-${c.index}`;
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label htmlFor={id} className="min-w-[280px] flex-1 space-y-1">
        <span className={typography.label}>Motivazione della decisione (facoltativa, va nel registro)</span>
        <TextInput id={id} value={note} placeholder="es. giudizio misto, prevale il disservizio" onChange={(e) => setNote(e.target.value)} />
      </label>
      <Button size="sm" variant="outline" disabled={busy || note === (c.decision?.note ?? "")} onClick={() => onSave(note)}>Salva la motivazione</Button>
    </div>
  );
}

export interface ReviewTableProps {
  task: RdiTask; onTask: (t: RdiTask) => void; review: RdiReview | null; loadError: string | null; onRetry: () => void;
  status: RowFilter; onStatus: (f: RowFilter) => void; reason: string; onReason: (r: string) => void; q: string; onQ: (q: string) => void;
  /** Righe selezionate e righe con i dettagli aperti, per indice (gli id dei post possono ripetersi). */
  selected: Set<number>; onSelect: (indexes: number[], on: boolean) => void; open: Set<number>; onToggleOpen: (index: number) => void;
  busy: Set<number>; bulkBusy: boolean; error: string | null; notice: string | null; llmModel?: string | null;
  onDecide: (c: RdiCase, v: RdiValue, note?: string | null) => void; onRestore: (c: RdiCase) => void;
  onBulk: (kind: BulkKind | "restore", value?: RdiValue) => void;
}

function BulkBar({ task, n, options, names, busy, onBulk, onClear }: {
  task: RdiTask; n: number; options: RdiOption[]; names: Record<string, string>; busy: boolean;
  onBulk: ReviewTableProps["onBulk"]; onClear: () => void;
}) {
  const [v, setV] = useState<string>("");
  const value = v || String(options[0]?.value ?? "");
  const parsed: RdiValue = task === "topic_modeling" ? Number(value) : value;
  const light = "border-primary-foreground/50 bg-primary-foreground/10 text-primary-foreground hover:bg-primary-foreground/20";
  return (
    <div role="region" aria-label="Azioni sui casi selezionati"
      className="sticky top-0 z-10 flex flex-wrap items-center gap-2 rounded-lg bg-primary px-4 py-2.5 text-primary-foreground shadow-[var(--shadow-card)]">
      <span className="mr-1 text-sm font-semibold">{`${n} ${n === 1 ? "caso selezionato" : "casi selezionati"}`}</span>
      <Button size="sm" variant="outline" className={light} disabled={busy} onClick={() => onBulk("model")}>Conferma la scelta del modello</Button>
      {task !== "topic_modeling" && <Button size="sm" variant="outline" className={light} disabled={busy} onClick={() => onBulk("llm")}>Usa la risposta dell'LLM</Button>}
      <label className="flex items-center gap-1.5 text-sm">
        <span>{task === "topic" ? "Topic" : "Imposta"}</span>
        <NativeSelect className="h-8 w-48 py-0 text-foreground" value={value} disabled={busy} onChange={(e) => setV(e.target.value)}>
          {options.map((o) => <option key={String(o.value)} value={String(o.value)}>{task === "sentiment" ? cap(o.label) : o.label || fmtValue(task, o.value, names)}</option>)}
        </NativeSelect>
      </label>
      <Button size="sm" variant="secondary" disabled={busy} onClick={() => onBulk("set", parsed)}>{task === "topic" ? `Aggiungi a ${n}` : `Applica a ${n}`}</Button>
      {task === "topic" && <Button size="sm" variant="outline" className={light} disabled={busy} onClick={() => onBulk("remove", parsed)}>{`Togli da ${n}`}</Button>}
      <Button size="sm" variant="outline" className={light} disabled={busy} onClick={() => onBulk("restore")}>Ripristina il modello</Button>
      {busy && <span className="text-sm">Salvataggio…</span>}
      <button type="button" className="ml-auto text-sm underline" onClick={onClear}>Deseleziona</button>
    </div>
  );
}

/** Passo 3, solo presentazione: una tabella dei casi incerti con decisione sulla riga, dettagli a richiesta e azioni massive. */
export function ReviewTable(p: ReviewTableProps) {
  // al cambio di scheda, finché non arrivano i casi del nuovo task, quelli vecchi non si mostrano con le regole del nuovo
  const r = p.review && p.review.task === p.task ? p.review : null;
  let body: ReactNode;
  if (p.loadError) body = <ErrorBlock message={p.loadError} onRetry={p.onRetry} />;
  else if (!r) body = <TableSkeleton rows={6} label="Caricamento dei casi" />;
  else if (!r.available) body = <EmptyState title="Giro eseguito prima della revisione" description={r.message ?? ""} />;
  else if (!r.cases.length) body = <EmptyState title="Nessun caso incerto per questo task" description={`Criterio: ${r.criterion}`} />;
  else {
    const names = namesFromOptions(r.options);
    const rows = filterRows(r.cases, { status: p.status, reason: p.reason, q: p.q });
    const allOn = rows.length > 0 && rows.every((c) => p.selected.has(c.index));
    const by = (s: RowStatus) => r.cases.filter((c) => rowStatus(c) === s).length;
    const count = (f: RowFilter) => filterRows(r.cases, { status: f, reason: "", q: "" }).length;
    const note = rationaleNote(p.task, r.rationale);
    const hasLlm = p.task !== "topic_modeling";
    const cols = hasLlm ? 7 : 6;
    body = (
      <div className="space-y-3">
        <div className="grid gap-4 rounded-lg border bg-card px-4 py-3 md:grid-cols-[minmax(0,1fr)_auto] md:items-center">
          <div className="space-y-1">
            <p className="text-sm"><strong>{r.cases.length === 1 ? "1 caso incerto" : `${r.cases.length} casi incerti`}</strong>{` su ${TAB_LABEL[p.task].toLowerCase()} (${WHAT[p.task]})`}
              {r.found > r.cases.length ? (r.cases.length === 1 ? `: mostrato il caso più incerto su ${r.found}` : `: mostrati i ${r.cases.length} più incerti su ${r.found}`) : ""}.</p>
            <p className={typography.caption}>{`Perché sono qui: ${r.criterion}. I casi che non tocchi restano come ha deciso il modello; ogni decisione si salva subito e va nel registro.`}</p>
            {r.message && <p className={typography.caption}>{r.message}</p>}
            {note && <p className={typography.caption}>{note}</p>}
          </div>
          <dl className="flex gap-6 text-center">
            {([["da rivedere", by("todo")], ["confermati", by("confirmed")], ["corretti", by("corrected")]] as [string, number][]).map(([k, n]) => (
              <div key={k} className="flex flex-col-reverse"><dt className={typography.caption}>{k}</dt><dd className="text-xl font-semibold tabular-nums">{n}</dd></div>
            ))}
          </dl>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex overflow-hidden rounded-md border" role="group" aria-label="Stato dei casi">
            {(Object.keys(ROW_FILTER_LABEL) as RowFilter[]).map((f) => (
              <button key={f} type="button" aria-pressed={f === p.status} onClick={() => p.onStatus(f)}
                className={cn("px-3 py-1.5 text-sm", f === p.status ? "bg-primary text-primary-foreground" : "bg-background text-muted-foreground hover:bg-muted")}>
                {`${ROW_FILTER_LABEL[f]} ${count(f)}`}
              </button>
            ))}
          </div>
          <NativeSelect aria-label="Filtra per motivo" className="w-56" value={p.reason} onChange={(e) => p.onReason(e.target.value)}>
            <option value="">Tutti i motivi</option>
            {reasonsOf(r.cases).map((x) => <option key={x} value={x}>{x}</option>)}
          </NativeSelect>
          <TextInput aria-label="Cerca nel testo o nell'id del post" placeholder="Cerca nel testo o nell'id del post" className="w-72"
            value={p.q} onChange={(e) => p.onQ(e.target.value)} />
          <span className={typography.caption} aria-live="polite">{rows.length === 1 ? "1 caso mostrato" : `${rows.length} casi mostrati`}</span>
        </div>
        {p.notice && <InlineMessage tone="success">{p.notice}</InlineMessage>}
        {p.error && <InlineMessage tone="error">{p.error}</InlineMessage>}
        {p.selected.size > 0 && (
          <BulkBar task={p.task} n={p.selected.size} options={r.options} names={names} busy={p.bulkBusy} onBulk={p.onBulk}
            onClear={() => p.onSelect([...p.selected], false)} />
        )}
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-sm">
            <caption className="sr-only">{`Casi incerti: ${TAB_LABEL[p.task]}`}</caption>
            <thead className={cn(typography.label, "border-b bg-muted/40")}>
              <tr>
                <th scope="col" className="w-10 px-3 py-2 text-left">
                  <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" aria-label="Seleziona tutti i casi mostrati" checked={allOn}
                    onChange={(e) => p.onSelect(rows.map((c) => c.index), e.target.checked)} />
                </th>
                <th scope="col" className="px-3 py-2 text-left">Post</th>
                <th scope="col" className="w-40 px-3 py-2 text-left">Modello locale</th>
                {hasLlm && <th scope="col" className="w-40 px-3 py-2 text-left">LLM</th>}
                <th scope="col" className={cn("px-3 py-2 text-left", p.task === "topic" ? "w-[30%]" : "w-64")}>Decisione</th>
                <th scope="col" className="w-28 px-3 py-2 text-left">Stato</th>
                <th scope="col" className="w-24 px-3 py-2"><span className="sr-only">Dettagli</span></th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.length === 0 && <tr><td colSpan={cols} className={cn(typography.muted, "px-3 py-6 text-center")}>Nessun caso con questi filtri.</td></tr>}
              {rows.map((c) => {
                const st = rowStatus(c);
                const llm = llmValue(p.task, c, r.options);
                // «in disaccordo» solo se i due valori mostrati sono davvero diversi
                const dis = hasLlm && llm !== null && !sameValue(llm, c.model);
                const prob = p.task === "sentiment" ? (c.evidence as RdiSentimentEvidence).local?.probability : null;
                const isOpen = p.open.has(c.index);
                const rowBusy = p.busy.has(c.index) || p.bulkBusy;
                const detailsId = `rdi-case-${c.index}`;
                return (
                  <Fragment key={`${c.index}-${c.post_id}`}>
                    <tr className={cn("align-top", p.selected.has(c.index) && "bg-accent/40")}>
                      <td className="px-3 py-2.5">
                        <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" aria-label={`Seleziona il post ${c.post_id}`}
                          checked={p.selected.has(c.index)} onChange={(e) => p.onSelect([c.index], e.target.checked)} />
                      </td>
                      <td className="px-3 py-2.5">
                        <div>{c.text}</div>
                        <div className="mt-1 flex flex-wrap items-center gap-1.5">
                          <span className={typography.caption}>{`Post n. ${c.post_id}`}</span>
                          {c.reasons.map((x) => <span key={x} className="rounded-full bg-[hsl(var(--warn)/0.12)] px-2 text-[11px] text-warn">{x}</span>)}
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="font-medium">{p.task === "sentiment" ? cap(String(c.model)) : fmtValue(p.task, c.model, names)}
                          {prob != null && <span className="ml-1 text-xs text-muted-foreground">{pct(prob)}</span>}</div>
                        <div className={typography.caption}>{p.task === "topic_modeling" ? "gruppo assegnato" : "proposta del modello"}</div>
                      </td>
                      {hasLlm && (
                        <td className="px-3 py-2.5">
                          <div className={cn("font-medium", dis && "text-warn")}>{llm === null ? "—" : p.task === "sentiment" ? cap(String(llm)) : fmtValue(p.task, llm, names)}</div>
                          <div className={typography.caption}>{llm === null ? "nessuna risposta" : dis ? "in disaccordo" : "d'accordo"}</div>
                        </td>
                      )}
                      <td className="px-3 py-2.5">
                        <DecisionCell task={p.task} c={c} options={r.options} names={names} busy={rowBusy}
                          onDecide={(v) => p.onDecide(c, v, c.decision?.note ?? null)} />
                      </td>
                      <td className="px-3 py-2.5"><span className={cn("whitespace-nowrap rounded-full px-2 py-0.5 text-xs", STATUS_CLASS[st])}>{STATUS_TEXT[st]}</span></td>
                      <td className="px-3 py-2.5 text-right">
                        <button type="button" className="whitespace-nowrap text-sm text-primary hover:underline" aria-expanded={isOpen} aria-controls={detailsId}
                          onClick={() => p.onToggleOpen(c.index)}>{isOpen ? "Chiudi ▴" : "Dettagli ▾"}</button>
                      </td>
                    </tr>
                    {isOpen && (
                      <tr id={detailsId} className="bg-muted/20">
                        <td />
                        <td colSpan={cols - 1} className="space-y-3 px-3 py-3">
                          <CaseDetails task={p.task} c={c} llmModel={p.llmModel} />
                          <NoteField c={c} busy={rowBusy} onSave={(n) => p.onDecide(c, currentValue(c), n)} />
                          {c.decision && (
                            <p className={typography.caption}>
                              {`Decisione salvata: ${fmtValue(p.task, c.decision.value, names)}${c.decision.decided_by ? ` (${c.decision.decided_by})` : ""} · `}
                              <button type="button" className="text-primary underline" disabled={rowBusy} onClick={() => p.onRestore(c)}>Ripristina la decisione del modello</button>
                            </p>
                          )}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    );
  }
  return (
    <div data-rdi-review="true" className="space-y-4">
      <UnderlineTabs value={p.task} onChange={p.onTask} tabs={reviewTabs(r?.counts)} ariaLabel="Task da rivedere" idPrefix={ID_PREFIX} />
      <UnderlineTabPanel idPrefix={ID_PREFIX} value={p.task}>{body}</UnderlineTabPanel>
    </div>
  );
}

const BULK_DONE: Record<BulkKind | "restore", [string, string]> = {
  model: ["confermato come da modello", "confermati come da modello"], llm: ["impostato sulla risposta dell'LLM", "impostati sulla risposta dell'LLM"],
  set: ["aggiornato", "aggiornati"], remove: ["aggiornato", "aggiornati"], restore: ["riportato alla decisione del modello", "riportati alla decisione del modello"],
};
/** Avviso dopo un'azione massiva, con singolare e plurale. */
export function bulkNotice(kind: BulkKind | "restore", n: number, skipped = 0, why = ""): string {
  const one = n === 1;
  const ex = skipped ? ` · ${skipped} ${skipped === 1 ? "escluso" : "esclusi"} (${why})` : "";
  return `${n} ${one ? "caso" : "casi"} ${BULK_DONE[kind][one ? 0 : 1]}${ex}.`;
}

/** Passo 3: carica i casi del task, salva subito ogni decisione (anche massiva) e ricarica l'elenco.
 *  `initialTask`/`initialPost` servono a «Torna alla revisione» dalla Consegna: si apre il dettaglio di quel post. */
export function ReviewStep({ runId, initialTask, initialPost, llmModel }: {
  runId: number; initialTask?: RdiTask; initialPost?: string; llmModel?: string | null;
}) {
  const [task, setTask] = useState<RdiTask>(initialTask ?? "sentiment");
  const [review, setReview] = useState<RdiReview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [status, setStatus] = useState<RowFilter>(initialPost ? "all" : "todo");
  const [reason, setReason] = useState("");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [open, setOpen] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState<Set<number>>(new Set());
  const [bulkBusy, setBulkBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const taskRef = useRef(task);
  taskRef.current = task;
  const pendingPost = useRef(initialPost ?? null);

  useEffect(() => {
    let stop = false;
    setReview(null); setLoadError(null);
    getRdiReview(runId, task).then((r) => {
      if (stop) return;
      setReview(r);
      const wanted = pendingPost.current;
      pendingPost.current = null;
      const hit = wanted !== null ? r.cases.find((c) => c.post_id === wanted) : undefined;
      if (hit) setOpen(new Set([hit.index]));
    }).catch((e) => { if (!stop) setLoadError(msg(e)); });
    return () => { stop = true; };
  }, [runId, task, reload]);

  const refresh = (t: RdiTask) => getRdiReview(runId, t).then((r) => { if (taskRef.current === t) setReview(r); });
  const mark = (index: number, on: boolean) => setBusy((s) => { const n = new Set(s); if (on) n.add(index); else n.delete(index); return n; });

  const decide = (c: RdiCase, v: RdiValue, note?: string | null) => {
    const t = task;
    mark(c.index, true); setError(null); setNotice(null);
    saveRdiDecision(runId, t, c.post_id, v, note).then(() => refresh(t))
      .catch((e) => setError(`Post ${c.post_id}: decisione non salvata. ${msg(e)}`))
      .finally(() => mark(c.index, false));
  };
  const restore = (c: RdiCase) => {
    const t = task;
    mark(c.index, true); setError(null); setNotice(null);
    deleteRdiDecision(runId, t, c.post_id).then(() => refresh(t))
      .catch((e) => setError(`Post ${c.post_id}: ripristino non riuscito. ${msg(e)}`))
      .finally(() => mark(c.index, false));
  };
  const bulk = (kind: BulkKind | "restore", value?: RdiValue) => {
    if (!review) return;
    const t = task;
    const cases = review.cases.filter((c) => selected.has(c.index));
    const { items, skipped } = kind === "restore"
      ? { items: [...new Map(cases.filter((c) => c.decision).map((c) => [c.post_id, { post_id: c.post_id }])).values()], skipped: 0 }
      : bulkItems(t, kind, cases, review.options, value);
    const why = kind === "llm" ? "senza risposta dell'LLM" : kind === "restore" ? "" : `oltre i ${MAX_TOPICS} topic`;
    if (!items.length) {
      setError(kind === "restore" ? "Nessuno dei casi selezionati ha una decisione da ripristinare" : `Nessun caso aggiornabile (${skipped} ${why})`);
      return;
    }
    setBulkBusy(true); setError(null); setNotice(null);
    bulkRdiDecisions(runId, t, kind === "restore" ? "restore" : "save", items)
      .then((res) => {
        setNotice(bulkNotice(kind, kind === "restore" ? res.removed : res.saved, skipped, why));
        setSelected(new Set());
        return refresh(t);
      })
      .catch((e) => setError(msg(e)))
      .finally(() => setBulkBusy(false));
  };

  const view: ReviewTableProps = useMemo(() => ({
    task, review, loadError, status, reason, q, selected, open, busy, bulkBusy, error, notice, llmModel,
    onTask: (t: RdiTask) => { setTask(t); setReview(null); setSelected(new Set()); setOpen(new Set()); setReason(""); setQ(""); setStatus("todo"); setError(null); setNotice(null); },
    onRetry: () => setReload((x) => x + 1),
    onStatus: setStatus, onReason: setReason, onQ: setQ,
    onSelect: (idx: number[], on: boolean) => setSelected((s) => { const n = new Set(s); idx.forEach((i) => (on ? n.add(i) : n.delete(i))); return n; }),
    onToggleOpen: (i: number) => setOpen((s) => { const n = new Set(s); if (n.has(i)) n.delete(i); else n.add(i); return n; }),
    onDecide: decide, onRestore: restore, onBulk: bulk,
  }), [task, review, loadError, status, reason, q, selected, open, busy, bulkBusy, error, notice, llmModel]); // eslint-disable-line react-hooks/exhaustive-deps
  return <ReviewTable {...view} />;
}
