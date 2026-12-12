import type { RdiCase, RdiOption, RdiTask, RdiValue } from "@/api";
import { Button, Card, CardContent, InlineMessage, TextInput, typography } from "@/design-system";
import { cn } from "@/lib/utils";
import { fmtValue } from "./format";
import { MAX_TOPICS, sentimentKeyOf, toggleTopic } from "./reviewKeys";

const KBD = "rounded border border-border px-1.5 font-sans text-[11px] text-muted-foreground";
const NOTE_ID = "rdi-review-note";
const BUSY_ID = "rdi-decision-busy";
const LIMIT_ID = "rdi-topic-limit";

const HELP: Record<RdiTask, [string, string][]> = {
  sentiment: [["1 2 3", "sceglie"], ["↑ ↓", "caso precedente o successivo"], ["Invio", "conferma e passa al successivo"], ["S", "salta"]],
  topic: [["↑ ↓", "scorre i topic"], ["Spazio", "attiva o disattiva"], ["Invio", "conferma e passa al successivo"], ["S", "salta"]],
  topic_modeling: [["↑ ↓", "scorre i topic"], ["Spazio", "sceglie"], ["-", "outlier"], ["Invio", "conferma e passa al successivo"], ["S", "salta"]],
};
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function Help({ task }: { task: RdiTask }) {
  return (
    <p className={typography.caption}>
      {HELP[task].map(([k, d], i) => <span key={k}>{i > 0 && " · "}<kbd className={KBD}>{k}</kbd>{` ${d}`}</span>)}
    </p>
  );
}

/** Scelta del valore e motivazione facoltativa; ogni conferma si salva subito (nessun «Salva»).
 *  `highlight` = opzione evidenziata dalla tastiera (topic, topic modeling). */
export function DecisionPanel({ task, c, options, value, highlight, note, names, busy, error, onValue, onNote, onConfirm, onSkip, onRestore }: {
  task: RdiTask; c: RdiCase; options: RdiOption[]; value: RdiValue; highlight: number; note: string; names: Record<string, string>;
  busy: boolean; error: string | null; onValue: (v: RdiValue) => void; onNote: (s: string) => void;
  onConfirm: () => void; onSkip: () => void; onRestore: () => void;
}) {
  const selected = Array.isArray(value) ? value : [];
  const full = selected.length >= MAX_TOPICS;
  const busyRef = busy ? BUSY_ID : undefined;
  const row = (i: number, on: boolean) => cn("flex cursor-pointer items-center gap-2 px-3 py-1.5 text-sm",
    i === highlight && "ring-1 ring-inset ring-primary", on && "bg-accent");
  return (
    <Card>
      <CardContent className="space-y-3">
        <fieldset className="space-y-2">
          <legend className={cn(typography.label, "mb-2")}>{task === "topic" ? `Decisione · ${selected.length}/${MAX_TOPICS} topic` : "Decisione"}</legend>
          {task === "sentiment" && (
            <div className="flex flex-wrap gap-2">
              {options.map((o) => (
                <Button key={String(o.value)} variant={value === o.value ? "default" : "outline"} aria-pressed={value === o.value}
                  onClick={() => onValue(o.value)}><kbd className={cn(KBD, value === o.value && "border-primary-foreground/50 text-primary-foreground")}>{sentimentKeyOf(o.value) ?? "·"}</kbd>{cap(o.label)}</Button>
              ))}
            </div>
          )}
          {task === "topic" && <>
            {full && <p id={LIMIT_ID} className={typography.caption}>Massimo 5 topic: togline uno per sceglierne un altro</p>}
            <ul className="max-h-72 overflow-y-auto rounded-md border">
              {options.map((o, i) => {
                const v = String(o.value);
                const on = selected.includes(v);
                return (
                  <li key={v} data-highlight={i === highlight ? "true" : undefined}>
                    <label className={cn(row(i, on), o.parent && "pl-8")}>
                      <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={on} disabled={!on && full}
                        aria-describedby={!on && full ? LIMIT_ID : undefined} onChange={() => onValue(toggleTopic(selected, v))} />
                      {o.parent ? `${o.label} (di ${o.parent}${o.propagate ? ", propaga" : ""})` : o.label}
                    </label>
                  </li>
                );
              })}
            </ul>
          </>}
          {task === "topic_modeling" && (
            <ul className="max-h-72 overflow-y-auto rounded-md border">
              {options.map((o, i) => (
                <li key={String(o.value)} data-highlight={i === highlight ? "true" : undefined}>
                  <label className={row(i, value === o.value)}>
                    <input type="radio" name="rdi-tm-choice" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={value === o.value}
                      onChange={() => onValue(o.value)} />
                    {o.label}
                  </label>
                </li>
              ))}
            </ul>
          )}
        </fieldset>
        <Help task={task} />
        <div className="space-y-1">
          <label htmlFor={NOTE_ID} className={typography.label}>Motivazione (facoltativa, va nel registro)</label>
          <TextInput id={NOTE_ID} placeholder="es. giudizio misto, prevale il disservizio" value={note} onChange={(e) => onNote(e.target.value)} />
        </div>
        {c.decision && <p className={typography.caption}>{`Decisione salvata: ${fmtValue(task, c.decision.value, names)}${c.decision.decided_by ? ` (${c.decision.decided_by})` : ""}`}</p>}
        {error && <InlineMessage tone="error">{error}</InlineMessage>}
        <div className="flex flex-wrap items-center gap-2">
          <Button disabled={busy} aria-describedby={busyRef} onClick={onConfirm}>Conferma e prosegui (Invio)</Button>
          <Button variant="outline" disabled={busy} aria-describedby={busyRef} onClick={onSkip}>Salta (S)</Button>
          {c.decision && <Button variant="ghost" disabled={busy} aria-describedby={busyRef} onClick={onRestore}>Ripristina il modello</Button>}
          {busy && <span id={BUSY_ID} className={typography.caption}>Salvataggio in corso…</span>}
        </div>
      </CardContent>
    </Card>
  );
}
