import { type ReactNode, type Ref, useEffect, useRef, useState } from "react";
import type { RdiCase, RdiCounts, RdiOption, RdiReview, RdiTask, RdiValue } from "@/api";
import { deleteRdiDecision, getRdiReview, saveRdiDecision } from "@/api";
import { Button, EmptyState, ErrorBlock, InlineMessage, TableSkeleton, UnderlineTabPanel, UnderlineTabs, typography, type UnderlineTabItem } from "@/design-system";
import { DecisionPanel } from "./DecisionPanel";
import { EvidencePanel } from "./EvidencePanel";
import { ReviewQueue } from "./ReviewQueue";
import { TASKS, TASK_LABEL } from "./format";
import { applyOutcome, writeAndRefresh } from "./reviewActions";
import { type Filter, filterCases, nextCase, reduceKey, reviewKey } from "./reviewKeys";

const msg = (e: unknown) => String((e as Error)?.message ?? e);
const ID_PREFIX = "rdi-review";
const EMPTY_ID = "rdi-review-empty";

/** Schede dei task con il contatore «rivisti / casi incerti». */
export function reviewTabs(counts: RdiCounts | null | undefined): UnderlineTabItem<RdiTask>[] {
  return TASKS.map((t) => ({
    key: t, label: TASK_LABEL[t],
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
/** [numero del caso, totale] del caso con quell'indice; null se non c'è. */
export function casePosition(cases: RdiCase[], index: number | null): [number, number] | null {
  const i = cases.findIndex((c) => c.index === index);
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
export { confirmAnnouncement } from "./reviewActions";

export interface ReviewViewProps {
  task: RdiTask; onTask: (t: RdiTask) => void; review: RdiReview | null; loadError: string | null; onRetry: () => void;
  filter: Filter; onFilter: (f: Filter) => void;
  /** Caso aperto, per indice (gli id dei post possono ripetersi). */
  selectedIndex: number | null; onSelect: (index: number) => void;
  value: RdiValue; highlight: number; note: string; busy: boolean; error: string | null;
  /** Annuncio per lo screen reader (decisione salvata, caso successivo). */
  announce: string;
  /** Decisione salvata ma elenco non ricaricato: messaggio e «Ricarica l'elenco». */
  refreshError: string | null; onRefresh: () => void;
  onHighlight: (i: number) => void; focusRequest: number;
  rootRef?: Ref<HTMLDivElement>;
  /** Nome del modello linguistico del giro, accanto al verdetto dell'LLM. */
  llmModel?: string | null;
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
    const current = r.cases.find((c) => c.index === p.selectedIndex) ?? null;
    const pos = casePosition(r.cases, p.selectedIndex);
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
        {p.refreshError && (
          <div className="flex flex-wrap items-center gap-3">
            <InlineMessage tone="error">{p.refreshError}</InlineMessage>
            <Button size="sm" variant="outline" onClick={p.onRefresh}>Ricarica l'elenco</Button>
          </div>
        )}
        <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
          <section aria-labelledby="rdi-review-queue-title" className="min-w-0 space-y-2">
            <h2 id="rdi-review-queue-title" className={typography.label}>Casi incerti</h2>
            <ReviewQueue task={p.task} cases={r.cases} names={names} filter={p.filter} onFilter={p.onFilter} selected={p.selectedIndex} onSelect={p.onSelect} />
          </section>
          <section aria-labelledby="rdi-review-case-title" className="min-w-0">
            <h2 id="rdi-review-case-title" className="sr-only">Caso aperto</h2>
            {current && pos ? (
              <div className="space-y-4">
                <EvidencePanel task={p.task} c={current} position={pos} names={names} llmModel={p.llmModel} />
                <DecisionPanel task={p.task} c={current} options={r.options} value={p.value} highlight={p.highlight} note={p.note} names={names}
                  busy={p.busy} error={p.error} onValue={p.onValue} onNote={p.onNote} onConfirm={p.onConfirm} onSkip={p.onSkip} onRestore={p.onRestore}
                  onHighlight={p.onHighlight} focusRequest={p.focusRequest} />
              </div>
            ) : (
              <div id={EMPTY_ID} tabIndex={-1} className="focus-visible:outline-none">
                <EmptyState title={empty.title} description={empty.description} />
              </div>
            )}
          </section>
        </div>
      </div>
    );
  }
  return (
    <div data-rdi-review="true" tabIndex={-1} ref={p.rootRef} className="space-y-4 focus-visible:outline-none">
      <UnderlineTabs value={p.task} onChange={p.onTask} tabs={reviewTabs(r?.counts)} ariaLabel="Task da rivedere" idPrefix={ID_PREFIX} />
      <UnderlineTabPanel idPrefix={ID_PREFIX} value={p.task}>{body}</UnderlineTabPanel>
      <p role="status" aria-live="polite" className="sr-only">{p.announce}</p>
    </div>
  );
}

/** Passo 3: carica i casi del task, tiene caso corrente e scelta, salva subito ogni decisione, gestisce la tastiera.
 *  `initialTask`/`initialPost` servono a «Torna alla revisione» dalla Consegna (il post si apre alla prima riga con quell'id). */
export function ReviewStep({ runId, initialTask, initialPost, llmModel }: {
  runId: number; initialTask?: RdiTask; initialPost?: string; llmModel?: string | null;
}) {
  const [task, setTask] = useState<RdiTask>(initialTask ?? "sentiment");
  const [review, setReview] = useState<RdiReview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>(initialPost ? "reviewed" : "todo");
  const [selected, setSelected] = useState<number | null>(null);
  const [value, setValue] = useState<RdiValue>("");
  const [highlight, setHighlight] = useState(0);
  const [focusRequest, setFocusRequest] = useState(0);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [announce, setAnnounce] = useState("");
  const [reload, setReload] = useState(0);
  const taskRef = useRef(task);
  taskRef.current = task;
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const pendingPost = useRef(initialPost ?? null);
  const rootRef = useRef<HTMLDivElement>(null);

  // Il passo prende il fuoco all'apertura: le scorciatoie valgono solo dentro `[data-rdi-review]`.
  useEffect(() => { rootRef.current?.focus({ preventScroll: true }); }, []);

  useEffect(() => {
    let stop = false;
    setReview(null); setLoadError(null); setRefreshError(null);
    getRdiReview(runId, task).then((r) => {
      if (stop) return;
      setReview(r);
      const wanted = pendingPost.current;
      pendingPost.current = null;
      setSelected((cur) => (wanted !== null ? r.cases.find((c) => c.post_id === wanted)?.index ?? null : null)
        ?? (cur !== null && r.cases.some((c) => c.index === cur) ? cur : (filterCases(r.cases, "todo")[0] ?? r.cases[0])?.index ?? null));
    }).catch((e) => { if (!stop) setLoadError(msg(e)); });
    return () => { stop = true; };
  }, [runId, task, reload]);

  const current = review?.cases.find((c) => c.index === selected) ?? null;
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

  // Se il pannello sparisce mentre aveva il fuoco, il fuoco va sullo stato vuoto (o sul passo), non si perde sul body.
  const hadCase = useRef(false);
  useEffect(() => {
    const had = hadCase.current;
    hadCase.current = !!current;
    if (!had || current) return;
    const root = rootRef.current;
    const active = document.activeElement;
    if (active && active !== document.body && root?.contains(active)) return;
    (document.getElementById(EMPTY_ID) ?? root)?.focus({ preventScroll: true });
  }, [current]);

  const apply = (patch: ReturnType<typeof applyOutcome>) => {
    if (patch.review) setReview(patch.review);
    if (patch.selected !== undefined) setSelected(patch.selected);
    if (patch.announce !== undefined) setAnnounce(patch.announce);
    if (patch.error !== undefined) setError(patch.error);
    if (patch.refreshError !== undefined) setRefreshError(patch.refreshError);
  };
  const write = (op: "confirm" | "restore", call: () => Promise<unknown>) => {
    if (!current || busy) return;
    const t = task, confirmed = current.index;
    setBusy(true); setError(null);
    writeAndRefresh({ write: call, refresh: () => getRdiReview(runId, t), isCurrent: () => taskRef.current === t })
      .then((out) => apply(applyOutcome(op, out, { confirmed, selectedNow: selectedRef.current })))
      .finally(() => setBusy(false));
  };
  const confirm = () => { if (current) write("confirm", () => saveRdiDecision(runId, task, current.post_id, value, note)); };
  const restore = () => { if (current) write("restore", () => deleteRdiDecision(runId, task, current.post_id)); };
  const skip = () => {
    const next = nextCase(filterCases(review?.cases ?? [], filter), selected, 1);
    setSelected(next);
    const post = review?.cases.find((c) => c.index === next)?.post_id;
    if (post) setAnnounce(`Prossimo caso: post n. ${post}`);
  };
  const refreshList = () => {
    const t = task;
    getRdiReview(runId, t).then((r) => { if (taskRef.current === t) { setReview(r); setRefreshError(null); } })
      .catch((e) => { if (taskRef.current === t) setRefreshError(`Elenco non aggiornato: ${msg(e)}`); });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || !review || !current) return;
      const t = e.target instanceof HTMLElement ? e.target : null;
      const a = reviewKey(task, { key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, altKey: e.altKey, isComposing: e.isComposing,
        repeat: e.repeat, keyCode: e.keyCode,
        target: t && { tagName: t.tagName, type: (t as HTMLInputElement).type, id: t.id, isContentEditable: t.isContentEditable,
          getAttribute: (n) => t.getAttribute(n), closest: (sel) => t.closest(sel) } });
      if (!a) return;
      e.preventDefault();
      const s = reduceKey(a, { value, highlight, selected }, { task, options: review.options, cases: review.cases, filter });
      setValue(s.value); setHighlight(s.highlight); setSelected(s.selected);
      if (s.focus) setFocusRequest((x) => x + 1);
      if (s.run === "confirm") confirm();
      else if (s.run === "skip") skip();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <ReviewView rootRef={rootRef} llmModel={llmModel} task={task} onTask={(t) => { setTask(t); setSelected(null); setFilter("todo"); setAnnounce(""); }} review={review}
      loadError={loadError} onRetry={() => setReload((x) => x + 1)} filter={filter} onFilter={setFilter} selectedIndex={selected}
      onSelect={setSelected} value={value} highlight={highlight} note={note} busy={busy} error={error} announce={announce}
      refreshError={refreshError} onRefresh={refreshList} onHighlight={setHighlight} focusRequest={focusRequest}
      onValue={setValue} onNote={setNote} onConfirm={confirm} onSkip={skip} onRestore={restore} />
  );
}
