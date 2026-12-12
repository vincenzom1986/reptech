import { type ReactNode, useEffect, useRef, useState } from "react";
import type { RdiCase, RdiCounts, RdiOption, RdiReview, RdiTask, RdiValue } from "@/api";
import { deleteRdiDecision, getRdiReview, saveRdiDecision } from "@/api";
import { EmptyState, ErrorBlock, TableSkeleton, UnderlineTabPanel, UnderlineTabs, typography, type UnderlineTabItem } from "@/design-system";
import { DecisionPanel } from "./DecisionPanel";
import { EvidencePanel } from "./EvidencePanel";
import { ReviewQueue } from "./ReviewQueue";
import { TASKS, TASK_LABEL } from "./format";
import { type Filter, afterConfirm, filterCases, nextCase, reduceKey, reviewKey } from "./reviewKeys";

const msg = (e: unknown) => String((e as Error)?.message ?? e);
const ID_PREFIX = "rdi-review";

/** Schede dei task con il contatore «rivisti / casi incerti». */
export function reviewTabs(counts: RdiCounts | null | undefined): UnderlineTabItem<RdiTask>[] {
  return TASKS.map((t) => ({
    key: t, label: TASK_LABEL[t],
    badge: counts ? (
      <span className="ml-1 rounded-full bg-accent px-2 text-[11px] tabular-nums text-accent-foreground">
        {`${counts[t].reviewed} / ${counts[t].cases}`}<span className="sr-only"> rivisti</span>
      </span>) : undefined,
  }));
}
/** id → nome dei topic del topic modeling, dalle etichette «id · nome» delle opzioni. */
export function namesFromOptions(options: RdiOption[]): Record<string, string> {
  return Object.fromEntries(options.filter((o) => typeof o.value === "number" && o.value !== -1)
    .map((o) => [String(o.value), o.label.split(" · ").slice(1).join(" · ")]));
}
/** [numero del caso, totale] del primo caso con quell'id; null se non c'è. */
export function casePosition(cases: RdiCase[], postId: string | null): [number, number] | null {
  const i = cases.findIndex((c) => c.post_id === postId);
  return i < 0 ? null : [i + 1, cases.length];
}
export function noCaseMessage(cases: RdiCase[]): { title: string; description: string } {
  return filterCases(cases, "todo").length === 0
    ? { title: "Tutti i casi di questo task sono stati rivisti", description: "Puoi passare alla consegna. I post non segnalati restano come deciso dal modello." }
    : { title: "Nessun caso aperto", description: "Scegli un caso dall'elenco. I casi non rivisti restano come deciso dal modello." };
}
/** Nota sulle motivazioni dell'LLM (solo sentiment e topic), null se sono arrivate tutte. */
export function rationaleNote(task: RdiTask, r: RdiReview["rationale"]): string | null {
  if (task === "topic_modeling") return null;
  if (!r || r.status === "off" || !r.requested) return "Motivazioni dell'LLM non richieste in questo giro";
  const got = r.received ?? 0;
  return got >= r.requested ? null : `Motivazioni dell'LLM ricevute per ${got} casi su ${r.requested}`;
}
/** Messaggio per lo screen reader dopo una conferma. */
export function confirmAnnouncement(next: string | null): string {
  return next ? `Decisione salvata. Prossimo caso: post n. ${next}` : "Decisione salvata. Tutti i casi di questo task sono stati rivisti";
}

export interface ReviewViewProps {
  task: RdiTask; onTask: (t: RdiTask) => void; review: RdiReview | null; loadError: string | null; onRetry: () => void;
  filter: Filter; onFilter: (f: Filter) => void; selectedId: string | null; onSelect: (id: string) => void;
  value: RdiValue; highlight: number; note: string; busy: boolean; error: string | null;
  /** Annuncio per lo screen reader (decisione salvata, caso successivo). */
  announce: string;
  onValue: (v: RdiValue) => void; onNote: (s: string) => void; onConfirm: () => void; onSkip: () => void; onRestore: () => void;
}

/** Passo 3, solo presentazione: schede dei task, coda a sinistra, post con gli elementi e decisione al centro. */
export function ReviewView(p: ReviewViewProps) {
  const r = p.review;
  let body: ReactNode;
  if (p.loadError) body = <ErrorBlock message={p.loadError} onRetry={p.onRetry} />;
  else if (!r) body = <TableSkeleton rows={6} label="Caricamento dei casi" />;
  else if (!r.available) body = <EmptyState title="Giro eseguito prima della revisione" description={r.message ?? ""} />;
  else if (!r.cases.length) body = <EmptyState title="Nessun caso incerto per questo task" description={`Criterio: ${r.criterion}`} />;
  else {
    const current = r.cases.find((c) => c.post_id === p.selectedId) ?? null;
    const pos = casePosition(r.cases, p.selectedId);
    const names = namesFromOptions(r.options);
    const note = rationaleNote(p.task, r.rationale);
    const empty = noCaseMessage(r.cases);
    body = (
      <div className="space-y-3">
        <div className="space-y-0.5">
          <p className={typography.caption}>{`Criterio: ${r.criterion} · ${r.found} casi trovati${r.found > r.cases.length ? `, mostrati i ${r.cases.length} più incerti` : ""}`}</p>
          {r.message && <p className={typography.caption}>{r.message}</p>}
          {note && <p className={typography.caption}>{note}</p>}
        </div>
        <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
          <ReviewQueue task={p.task} cases={r.cases} names={names} filter={p.filter} onFilter={p.onFilter} selected={p.selectedId} onSelect={p.onSelect} />
          {current && pos ? (
            <div className="min-w-0 space-y-4">
              <EvidencePanel task={p.task} c={current} position={pos} names={names} />
              <DecisionPanel task={p.task} c={current} options={r.options} value={p.value} highlight={p.highlight} note={p.note} names={names}
                busy={p.busy} error={p.error} onValue={p.onValue} onNote={p.onNote} onConfirm={p.onConfirm} onSkip={p.onSkip} onRestore={p.onRestore} />
            </div>
          ) : <EmptyState title={empty.title} description={empty.description} />}
        </div>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <UnderlineTabs value={p.task} onChange={p.onTask} tabs={reviewTabs(r?.counts)} ariaLabel="Task da rivedere" idPrefix={ID_PREFIX} />
      <UnderlineTabPanel idPrefix={ID_PREFIX} value={p.task}>{body}</UnderlineTabPanel>
      <p role="status" aria-live="polite" className="sr-only">{p.announce}</p>
    </div>
  );
}

/** Passo 3: carica i casi del task, tiene caso corrente e scelta, salva subito ogni decisione, gestisce la tastiera.
 *  `initialTask`/`initialPost` servono a «Torna alla revisione» dalla Consegna. */
export function ReviewStep({ runId, initialTask, initialPost }: { runId: number; initialTask?: RdiTask; initialPost?: string }) {
  const [task, setTask] = useState<RdiTask>(initialTask ?? "sentiment");
  const [review, setReview] = useState<RdiReview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>(initialPost ? "reviewed" : "todo");
  const [selected, setSelected] = useState<string | null>(initialPost ?? null);
  const [value, setValue] = useState<RdiValue>("");
  const [highlight, setHighlight] = useState(0);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [announce, setAnnounce] = useState("");
  const [reload, setReload] = useState(0);
  const taskRef = useRef(task);
  taskRef.current = task;

  useEffect(() => {
    let stop = false;
    setReview(null); setLoadError(null);
    getRdiReview(runId, task).then((r) => {
      if (stop) return;
      setReview(r);
      setSelected((cur) => (cur && r.cases.some((c) => c.post_id === cur) ? cur
        : (filterCases(r.cases, "todo")[0] ?? r.cases[0])?.post_id ?? null));
    }).catch((e) => { if (!stop) setLoadError(msg(e)); });
    return () => { stop = true; };
  }, [runId, task, reload]);

  const current = review?.cases.find((c) => c.post_id === selected) ?? null;
  // Al cambio di caso (o della sua decisione salvata) si riparte dalla decisione salvata, altrimenti dal modello.
  const syncKey = current ? `${task}:${current.index}:${JSON.stringify(current.decision?.value ?? null)}:${current.decision?.note ?? ""}` : "";
  useEffect(() => {
    if (!current || !review) return;
    const v = current.decision?.value ?? current.model;
    setValue(v);
    setNote(current.decision?.note ?? "");
    setHighlight(task === "topic_modeling" ? Math.max(0, review.options.findIndex((o) => o.value === v)) : 0);
    setError(null);
  }, [syncKey]);       // eslint-disable-line react-hooks/exhaustive-deps

  /** Ricarica i casi dopo una scrittura (vince l'ultima decisione, anche di un'altra persona); ignora se il task è cambiato. */
  const refresh = (t: RdiTask) => getRdiReview(runId, t).then((r) => {
    if (taskRef.current !== t) return null;
    setReview(r);
    return r;
  });

  const confirm = () => {
    if (!current || busy) return;
    const id = current.post_id, t = task;
    setBusy(true); setError(null);
    saveRdiDecision(runId, t, id, value, note).then(() => refresh(t)).then((r) => {
      if (!r) return;
      const next = afterConfirm(r.cases, id);
      setSelected(next ?? id);
      setAnnounce(confirmAnnouncement(next));
    }).catch((e) => setError(msg(e))).finally(() => setBusy(false));
  };
  const skip = () => {
    const next = nextCase(filterCases(review?.cases ?? [], filter), selected, 1);
    setSelected(next);
    if (next) setAnnounce(`Prossimo caso: post n. ${next}`);
  };
  const restore = () => {
    if (!current || busy) return;
    const t = task;
    setBusy(true); setError(null);
    deleteRdiDecision(runId, t, current.post_id).then(() => refresh(t))
      .then((r) => { if (r) setAnnounce("Ripristinata la decisione del modello"); })
      .catch((e) => setError(msg(e))).finally(() => setBusy(false));
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || !review || !current) return;
      const t = e.target instanceof HTMLElement ? e.target : null;
      const a = reviewKey(task, { key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, altKey: e.altKey, isComposing: e.isComposing,
        target: t && { tagName: t.tagName, type: (t as HTMLInputElement).type, isContentEditable: t.isContentEditable, getAttribute: (n) => t.getAttribute(n) } });
      if (!a) return;
      e.preventDefault();
      const s = reduceKey(a, { value, highlight, selected }, { task, options: review.options, cases: review.cases, filter });
      setValue(s.value); setHighlight(s.highlight); setSelected(s.selected);
      if (s.run === "confirm") confirm();
      else if (s.run === "skip") skip();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <ReviewView task={task} onTask={(t) => { setTask(t); setSelected(null); setFilter("todo"); setAnnounce(""); }} review={review}
      loadError={loadError} onRetry={() => setReload((x) => x + 1)} filter={filter} onFilter={setFilter} selectedId={selected}
      onSelect={setSelected} value={value} highlight={highlight} note={note} busy={busy} error={error} announce={announce}
      onValue={setValue} onNote={setNote} onConfirm={confirm} onSkip={skip} onRestore={restore} />
  );
}
