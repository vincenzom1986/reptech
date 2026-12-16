import { Fragment, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import type { RdiCase, RdiCounts, RdiOption, RdiPerson, RdiReview, RdiSentimentEvidence, RdiTask, RdiTmEvidence, RdiValue } from "@/api";
import { assignRdiCases, bulkRdiDecisions, deleteRdiDecision, getRdiReview, saveRdiDecision } from "@/api";
import { Button, EmptyState, ErrorBlock, InlineMessage, NativeSelect, TableSkeleton, TextInput, UnderlineTabPanel, UnderlineTabs,
  typography, type UnderlineTabItem } from "@/design-system";
import { cn } from "@/lib/utils";
import { CaseDetails } from "./EvidencePanel";
import { TASKS, fmtValue, pct } from "./format";
import { MAX_TOPICS, toggleClosed } from "./reviewKeys";
import { type BulkKind, type Queue, ROW_FILTER_LABEL, type RowFilter, type RowStatus, STATUS_TEXT, bulkItems, currentValue, filterRows, inQueue, isLocked,
  llmValue, localTopics, reasonsOf, removeTopic, rowStatus, sameValue, topicChoices } from "./reviewTable";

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

/** Schede dei task con il contatore «rivisti / casi da rivedere». */
export function reviewTabs(counts: RdiCounts | RdiReview["priority"] | null): UnderlineTabItem<RdiTask>[] {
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
        {!c.decision && <Button size="sm" variant="outline" disabled={busy} onClick={() => onDecide(cur)}>Conferma così</Button>}
      </div>
    );
  }
  // topic modeling: la domanda è «in quale gruppo sta?»; si propongono il gruppo attuale, nessuno e i due più vicini
  const e = c.evidence as RdiTmEvidence;
  const near = e.nearest ?? [];
  const ids = [...new Set([Number(c.model), -1, ...near.map((n) => n.id)])];
  const label = (id: number) => (id === -1 ? "Nessun gruppo" : names[String(id)] || `Gruppo ${id}`);
  const others = options.filter((o) => !ids.includes(Number(o.value)));
  return (
    <div className="space-y-1.5" role="group" aria-label={`Gruppo del post ${c.post_id}`}>
      {ids.map((id) => {
        const n = near.find((x) => x.id === id) ?? (e.topic?.id === id ? e.topic : undefined);
        const on = c.decision !== null && v === id;
        return (
          <div key={id}>
            <Button size="sm" variant={on ? "default" : "outline"} aria-pressed={on} disabled={busy} className="h-auto whitespace-normal py-1 text-left"
              onClick={() => onDecide(id)}>{id === Number(c.model) ? `Lascia: ${label(id)}` : label(id)}</Button>
            {id !== -1 && n && n.keywords.length > 0 && <div className={typography.caption}>{n.keywords.slice(0, 5).join(", ")}</div>}
          </div>
        );
      })}
      {others.length > 0 && (
    <NativeSelect aria-label={`Altro gruppo per il post ${c.post_id}`} className="h-8 w-56 py-0 text-xs" disabled={busy}
      value={others.some((o) => o.value === v) ? String(v) : ""} onChange={(ev) => ev.target.value && onDecide(Number(ev.target.value))}>
      <option value="">altro gruppo…</option>
      {others.map((o) => <option key={String(o.value)} value={String(o.value)}>{o.label || fmtValue(task, o.value, names)}</option>)}
    </NativeSelect>)}
    </div>
  );
}

/** Divisione dei casi fra le persone: si sceglie chi rivede, il server li ripartisce in parti uguali. */
export function SplitPanel({ people, assigned, busy, onSplit, onClose }: {
  people: RdiPerson[]; assigned: string[]; busy: boolean; onSplit: (emails: string[], tasks: RdiTask[]) => void; onClose: () => void;
}) {
  const [on, setOn] = useState<string[]>(assigned.length ? assigned : people.map((p) => p.email));
  const [tm, setTm] = useState(false);
  return (
    <fieldset className="space-y-3 rounded-lg border bg-card px-4 py-3" disabled={busy}>
      <legend className="px-1 text-sm font-semibold">Chi rivede i casi?</legend>
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        {people.map((p) => (
          <label key={p.email} className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={on.includes(p.email)}
              onChange={(e) => setOn((s) => (e.target.checked ? [...s, p.email] : s.filter((x) => x !== p.email)))} />
            <span>{p.name} <span className={typography.caption}>{p.email}</span></span>
          </label>
        ))}
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={tm} onChange={(e) => setTm(e.target.checked)} />
        <span>Dividi anche il topic modeling <span className={typography.caption}>(facoltativo: spostare un post non cambia coerenza e diversità stimate)</span></span>
      </label>
      <p className={typography.caption}>I casi ancora da decidere di sentiment e topic analysis si dividono in parti uguali. Ogni caso va a una sola persona, e solo lei può deciderlo. Quelli già decisi restano a chi li ha decisi. Se manca qualcuno, deve prima accettare l'invito.</p>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" disabled={busy || !on.length} onClick={() => onSplit(people.map((p) => p.email).filter((e) => on.includes(e)), tm ? TASKS : ["sentiment", "topic"])}>
          {on.length === 1 ? "Assegna tutto a 1 persona" : `Dividi fra ${on.length} persone`}</Button>
        {assigned.length > 0 && <Button size="sm" variant="outline" disabled={busy} onClick={() => onSplit([], TASKS)}>Togli la divisione</Button>}
        <Button size="sm" variant="outline" disabled={busy} onClick={onClose}>Chiudi</Button>
      </div>
    </fieldset>
  );
}

/** Topic di un motore, uno per riga: in evidenza quelli che l'altro motore non ha indicato. */
function EngineTopics({ topics, other, missing }: { topics: string[] | null; other: string[] | null; missing: string }) {
  if (!topics) return <><div className="font-medium">—</div><div className={typography.caption}>{missing}</div></>;
  if (!topics.length) return <div className={cn("font-medium", !!other?.length && "text-warn")}>nessun topic</div>;
  return (
    <ul className="space-y-0.5">
      {topics.map((t) => {
        const only = other !== null && !other.includes(t);
        return <li key={t} className={cn("text-xs", only && "font-semibold text-warn")}>{t}{only && <span className="font-normal"> (solo qui)</span>}</li>;
      })}
    </ul>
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
  queue?: Queue; onQueue?: (q: Queue) => void;
  /** Email della persona di cui si vedono i casi ("" = tutte). */
  who?: string; onWho?: (email: string) => void; onSplit?: (emails: string[], tasks: RdiTask[]) => void; splitting?: boolean; onSplitOpen?: (open: boolean) => void;
  /** Righe decise in questa vista: non spariscono da «Da rivedere» sotto le mani di chi le sta modificando. */
  keep?: Set<number>;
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
  else if (!r.cases.length) body = <EmptyState title="Nessun caso incerto per questo task" description={`${r.message ? `${r.message} ` : ""}Criterio: ${r.criterion}.`} />;
  else {
    const names = namesFromOptions(r.options);
    const queue = p.queue ?? "all";
    const who = p.who ?? "";
    const scope = r.cases.filter((c) => inQueue(c, queue) && (!who || c.assignee === who));
    const rest = r.cases.filter((c) => c.priority === false).length;
    const main = r.cases.length - rest;
    const people = r.people ?? [];
    const assigned = r.assigned_to ?? [];
    const nameOf = (email: string) => people.find((x) => x.email === email)?.name ?? email;
    const rows = filterRows(r.cases, { status: p.status, reason: p.reason, q: p.q, queue, who, keep: p.keep });
    const open = rows.filter((c) => !isLocked(c, r.me));
    const allOn = open.length > 0 && open.every((c) => p.selected.has(c.index));
    const by = (s: RowStatus) => scope.filter((c) => rowStatus(c) === s).length;
    const count = (f: RowFilter) => filterRows(scope, { status: f, reason: "", q: "" }).length;
    const note = rationaleNote(p.task, r.rationale);
    const hasLlm = p.task !== "topic_modeling";
    const cols = hasLlm ? 7 : 6;
    body = (
      <div className="space-y-3">
        <div className="grid gap-4 rounded-lg border bg-card px-4 py-3 md:grid-cols-[minmax(0,1fr)_auto] md:items-center">
          <div className="space-y-1">
            <p className="text-sm"><strong>{r.cases.length === 1 ? "1 caso incerto" : `${r.cases.length} casi incerti`}</strong>{` su ${TAB_LABEL[p.task].toLowerCase()} (${WHAT[p.task]})`}
              {r.found > r.cases.length ? (r.cases.length === 1 ? `: mostrato il caso più incerto su ${r.found}` : `: mostrati i ${r.cases.length} più incerti su ${r.found}`) : ""}.</p>
            {rest > 0 && (
              <p className="text-sm">{`Da rivedere per primi: `}<strong>{main}</strong>{`, dove i due motori non concordano o manca una delle due risposte. Negli altri ${rest} concordano: guardali a campione, se avanza tempo.`}</p>)}
            {p.task === "topic_modeling" && <p className="text-sm">Qui non c'è una tassonomia: il sistema ha raggruppato da solo i post simili, e questi sono rimasti fuori (outlier), somigliano poco al proprio gruppo (appartenenza debole) o somigliano almeno altrettanto a un altro (caso ambiguo). I casi «controllo» sono un campione: servono a verificare, non sono segnalati come errori. <strong>La domanda è: il post parla dello stesso argomento di uno dei gruppi proposti?</strong> Se sì, scegli il gruppo; se no, lascialo com'è. È la revisione meno urgente: falla se avanza tempo.</p>}
            {p.task === "topic" && <p className="text-sm">Le prime due colonne mostrano cosa ha scelto ciascun motore; in evidenza i topic indicati da uno solo. In «Decisione» sono accesi i topic che andranno in consegna.</p>}
            <p className={typography.caption}>{`Perché sono qui: ${r.criterion}. I casi che non tocchi restano come ha deciso il modello; ogni decisione si salva subito e va nel registro.`}</p>
            {p.task === "topic_modeling" && r.by_reason && <p className={typography.caption}>{`Trovati per motivo: ${Object.entries(r.by_reason).map(([k, n]) => `${k} ${n}`).join(", ")}. Un post può avere più motivi.`}</p>}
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
          {rest > 0 && (
            <NativeSelect aria-label="Quali casi" className="w-60" value={queue} onChange={(e) => p.onQueue?.(e.target.value as Queue)}>
              <option value="priority">{`Da rivedere per primi (${main})`}</option>
              <option value="rest">{`Motori concordi (${rest})`}</option>
              <option value="all">{`Tutti i segnalati (${r.cases.length})`}</option>
            </NativeSelect>)}
          {assigned.length > 0 && (
            <NativeSelect aria-label="Di chi sono i casi" className="w-56" value={who} onChange={(e) => p.onWho?.(e.target.value)}>
              <option value="">Casi di tutti</option>
              {assigned.map((e) => {
                const mine = r.cases.filter((c) => c.assignee === e);
                return <option key={e} value={e}>{`${e === r.me ? "I miei casi" : nameOf(e)} (${mine.filter((c) => c.decision).length} di ${mine.length} fatti)`}</option>;
              })}
            </NativeSelect>)}
          {people.length > 0 && !p.splitting && (
            <Button size="sm" variant="outline" onClick={() => p.onSplitOpen?.(true)}>{assigned.length ? "Cambia la divisione" : "Dividi i casi"}</Button>)}
          <NativeSelect aria-label="Filtra per motivo" className="w-56" value={p.reason} onChange={(e) => p.onReason(e.target.value)}>
            <option value="">Tutti i motivi</option>
            {reasonsOf(scope).map((x) => <option key={x} value={x}>{`${x} (${scope.filter((c) => c.reasons.includes(x)).length})`}</option>)}
          </NativeSelect>
          <TextInput aria-label="Cerca nel testo o nell'id del post" placeholder="Cerca nel testo o nell'id del post" className="w-72"
            value={p.q} onChange={(e) => p.onQ(e.target.value)} />
          <span className={typography.caption} aria-live="polite">{rows.length === 1 ? "1 caso mostrato" : `${rows.length} casi mostrati`}</span>
        </div>
        {p.splitting && <SplitPanel people={people} assigned={assigned} busy={p.bulkBusy} onSplit={(e, t) => p.onSplit?.(e, t)} onClose={() => p.onSplitOpen?.(false)} />}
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
                  <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" aria-label="Seleziona tutti i casi mostrati" checked={allOn} disabled={!open.length}
                    onChange={(e) => p.onSelect(open.map((c) => c.index), e.target.checked)} />
                </th>
                <th scope="col" className="px-3 py-2 text-left">Post</th>
                <th scope="col" className="w-40 px-3 py-2 text-left">{p.task === "topic" ? "Motore locale" : p.task === "topic_modeling" ? "Gruppo assegnato" : "Modello locale"}</th>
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
                const loc = p.task === "topic" ? localTopics(c, r.options) : null;
                // «in disaccordo» solo se i due valori mostrati sono davvero diversi
                const dis = hasLlm && llm !== null && !sameValue(llm, c.model);
                const prob = p.task === "sentiment" ? (c.evidence as RdiSentimentEvidence).local?.probability : null;
                const isOpen = p.open.has(c.index);
                const locked = isLocked(c, r.me);
                const rowBusy = p.busy.has(c.index) || p.bulkBusy || locked;
                const detailsId = `rdi-case-${c.index}`;
                return (
                  <Fragment key={`${c.index}-${c.post_id}`}>
                    <tr className={cn("align-top", p.selected.has(c.index) && "bg-accent/40")}>
                      <td className="px-3 py-2.5">
                        <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" aria-label={`Seleziona il post ${c.post_id}`}
                          checked={p.selected.has(c.index)} disabled={locked} onChange={(e) => p.onSelect([c.index], e.target.checked)} />
                      </td>
                      <td className="px-3 py-2.5">
                        <div>{c.text}</div>
                        <div className="mt-1 flex flex-wrap items-center gap-1.5">
                          <span className={typography.caption}>{`Post n. ${c.post_id}`}</span>
                          {c.assignee && <span className="rounded-full bg-accent px-2 text-[11px] text-accent-foreground">{c.assignee === r.me ? "assegnato a te" : `assegnato a ${nameOf(c.assignee)} · sola lettura`}</span>}
                          {c.reasons.map((x) => <span key={x} className="rounded-full bg-[hsl(var(--warn)/0.12)] px-2 text-[11px] text-warn">{x}</span>)}
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        {p.task === "topic" ? <EngineTopics topics={loc} other={llm as string[] | null} missing="non disponibile" /> : <>
                        <div className="font-medium">{p.task === "sentiment" ? cap(String(c.model)) : fmtValue(p.task, c.model, names)}
                          {prob != null && <span className="ml-1 text-xs text-muted-foreground">{pct(prob)}</span>}</div>
                        <div className={typography.caption}>{p.task === "topic_modeling" ? (c.model === -1 ? "non somiglia abbastanza a nessun gruppo" : "ma il post gli somiglia poco") : "proposta del modello"}</div></>}
                      </td>
                      {hasLlm && (
                        <td className="px-3 py-2.5">
                          {p.task === "topic" ? <EngineTopics topics={llm as string[] | null} other={loc} missing="nessuna risposta" /> : <>
                          <div className={cn("font-medium", dis && "text-warn")}>{llm === null ? "—" : p.task === "sentiment" ? cap(String(llm)) : fmtValue(p.task, llm, names)}</div>
                          <div className={typography.caption}>{llm === null ? "nessuna risposta" : dis ? "in disaccordo" : "d'accordo"}</div></>}
                        </td>
                      )}
                      <td className="px-3 py-2.5">
                        <DecisionCell task={p.task} c={c} options={r.options} names={names} busy={rowBusy}
                          onDecide={(v) => p.onDecide(c, v, c.decision?.note ?? null)} />
                      </td>
                      <td className="px-3 py-2.5"><span className={cn("whitespace-nowrap rounded-full px-2 py-0.5 text-xs", STATUS_CLASS[st])}>{STATUS_TEXT[st]}</span>
                        {c.decision?.decided_by && <div className={cn(typography.caption, "mt-1")}>{c.decision.decided_by === r.me ? "da te" : `da ${nameOf(c.decision.decided_by)}`}</div>}
                        {c.decision && !locked && <button type="button" className="mt-1 text-xs text-primary underline disabled:opacity-60" disabled={rowBusy} onClick={() => p.onRestore(c)}>Annulla</button>}</td>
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
      <UnderlineTabs value={p.task} onChange={p.onTask} tabs={reviewTabs(r?.priority ?? r?.counts)} ariaLabel="Task da rivedere" idPrefix={ID_PREFIX} />
      <UnderlineTabPanel idPrefix={ID_PREFIX} value={p.task}>{body}</UnderlineTabPanel>
    </div>
  );
}

const REFRESH_MS = 10_000;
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
  const [queue, setQueue] = useState<Queue>(initialPost ? "all" : "priority");
  // null = non ancora scelto: si parte dai propri casi, se la divisione ne ha assegnati
  const [who, setWho] = useState<string | null>(initialPost ? "" : null);
  const [splitting, setSplitting] = useState(false);
  const [keep, setKeep] = useState<Set<number>>(new Set());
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

  const seq = useRef(0);
  const refresh = (t: RdiTask) => {
    const mine = ++seq.current;                        // una risposta partita prima di un salvataggio non lo copre
    return getRdiReview(runId, t).then((r) => { if (taskRef.current === t && mine === seq.current) setReview(r); });
  };
  // più persone insieme: le decisioni degli altri arrivano da sole, senza ricaricare la pagina
  const idle = useRef(true);
  idle.current = review !== null && busy.size === 0 && !bulkBusy;
  useEffect(() => {
    const id = window.setInterval(() => {
      if (idle.current && !document.hidden) refresh(taskRef.current).catch(() => {});
    }, REFRESH_MS);
    return () => window.clearInterval(id);
  }, [runId]); // eslint-disable-line react-hooks/exhaustive-deps
  const effectiveWho = who ?? (review?.me && review.cases.some((c) => c.assignee === review.me && inQueue(c, queue)) ? review.me : "");
  const split = (emails: string[], tasks: RdiTask[]) => {
    const t = task;
    setBulkBusy(true); setError(null); setNotice(null);
    assignRdiCases(runId, emails, tasks).then((res) => {
      const name = (e: string) => review?.people?.find((x) => x.email === e)?.name ?? e;
      setNotice(emails.length ? `Casi divisi${tasks.length < TASKS.length ? " (sentiment e topic analysis)" : ", sui tre task"}: ${emails.map((e) => `${name(e)} ${res.assigned[e] ?? 0}`).join(", ")}.` : "Divisione tolta.");
      setSplitting(false); setWho(null); setKeep(new Set()); setSelected(new Set());
      return refresh(t);
    }).catch((e) => setError(msg(e))).finally(() => setBulkBusy(false));
  };
  const mark = (index: number, on: boolean) => setBusy((s) => { const n = new Set(s); if (on) n.add(index); else n.delete(index); return n; });

  const decide = (c: RdiCase, v: RdiValue, note?: string | null) => {
    const t = task;
    setKeep((s) => new Set(s).add(c.index));
    mark(c.index, true); setError(null); setNotice(null);
    saveRdiDecision(runId, t, c.post_id, v, note, c.decision?.created_at ?? null).then(() => refresh(t))
      .catch((e) => { setError(`Post ${c.post_id}: decisione non salvata. ${msg(e)}`); refresh(t).catch(() => {}); })
      .finally(() => mark(c.index, false));
  };
  const restore = (c: RdiCase) => {
    const t = task;
    mark(c.index, true); setError(null); setNotice(null);
    deleteRdiDecision(runId, t, c.post_id, c.decision?.created_at).then(() => refresh(t))
      .catch((e) => { setError(`Post ${c.post_id}: ripristino non riuscito. ${msg(e)}`); refresh(t).catch(() => {}); })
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
    const seenAt = new Map(cases.map((c) => [c.post_id, c.decision?.created_at ?? null]));
    bulkRdiDecisions(runId, t, kind === "restore" ? "restore" : "save", items.map((i) => ({ ...i, seen: seenAt.get(i.post_id) ?? null })))
      .then((res) => {
        setNotice(bulkNotice(kind, kind === "restore" ? res.removed : res.saved, skipped, why));
        setSelected(new Set());
        return refresh(t);
      })
      .catch((e) => { setError(msg(e)); refresh(t).catch(() => {}); })
      .finally(() => setBulkBusy(false));
  };

  const view: ReviewTableProps = useMemo(() => ({
    task, review, loadError, status, reason, q, selected, open, busy, bulkBusy, error, notice, llmModel,
    queue, keep, who: effectiveWho, splitting, onSplitOpen: setSplitting, onSplit: split,
    onQueue: (x: Queue) => { setQueue(x); setKeep(new Set()); setWho(null); setSelected(new Set()); }, onWho: (e: string) => { setWho(e); setKeep(new Set()); setSelected(new Set()); },
    onTask: (t: RdiTask) => { setTask(t); setReview(null); setSelected(new Set()); setOpen(new Set()); setReason(""); setQ(""); setStatus("todo"); setKeep(new Set()); setQueue("priority"); setWho(null); setError(null); setNotice(null); },
    onRetry: () => setReload((x) => x + 1),
    onStatus: (f: RowFilter) => { setStatus(f); setKeep(new Set()); }, onReason: setReason, onQ: setQ,
    onSelect: (idx: number[], on: boolean) => setSelected((s) => { const n = new Set(s); idx.forEach((i) => (on ? n.add(i) : n.delete(i))); return n; }),
    onToggleOpen: (i: number) => setOpen((s) => { const n = new Set(s); if (n.has(i)) n.delete(i); else n.add(i); return n; }),
    onDecide: decide, onRestore: restore, onBulk: bulk,
  }), [task, review, loadError, status, reason, q, selected, open, busy, bulkBusy, error, notice, llmModel, queue, effectiveWho, splitting, keep]); // eslint-disable-line react-hooks/exhaustive-deps
  return <ReviewTable {...view} />;
}
