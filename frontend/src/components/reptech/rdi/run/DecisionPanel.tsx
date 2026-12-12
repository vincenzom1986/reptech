import { useEffect, useRef } from "react";
import type { RdiCase, RdiOption, RdiTask, RdiValue } from "@/api";
import { Button, Card, CardContent, InlineMessage, TextInput, typography } from "@/design-system";
import { cn } from "@/lib/utils";
import { fmtValue } from "./format";
import { MAX_TOPICS, NOTE_ID, closeTopics, sentimentKeyOf, toggleClosed, topicRows } from "./reviewKeys";

const KBD = "rounded border border-border px-1.5 font-sans text-[11px] text-muted-foreground";
const BUSY_ID = "rdi-decision-busy";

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
 *  I topic bloccati (limite di 5, genitore obbligatorio) usano `aria-disabled`, non `disabled`: restano raggiungibili
 *  da tastiera con il motivo collegato, e il clic non cambia nulla.
 *  `highlight` = opzione evidenziata (topic, topic modeling): coincide con il fuoco. Quando la tastiera la sposta,
 *  `focusRequest` cambia e il fuoco va sull'opzione; quando il fuoco arriva su un'opzione (Tab, frecce native dei radio,
 *  clic), `onHighlight` aggiorna l'evidenziazione. */
export function DecisionPanel({ task, c, options, value, highlight, note, names, busy, error, onValue, onNote, onConfirm, onSkip, onRestore,
  onHighlight, focusRequest }: {
  task: RdiTask; c: RdiCase; options: RdiOption[]; value: RdiValue; highlight: number; note: string; names: Record<string, string>;
  busy: boolean; error: string | null; onValue: (v: RdiValue) => void; onNote: (s: string) => void;
  onConfirm: () => void; onSkip: () => void; onRestore: () => void;
  onHighlight: (i: number) => void; focusRequest: number;
}) {
  const selected = Array.isArray(value) ? value : [];
  const busyRef = busy ? BUSY_ID : undefined;
  const inputs = useRef<(HTMLInputElement | null)[]>([]);
  useEffect(() => {
    if (!focusRequest) return;
    const el = inputs.current[highlight];
    el?.focus({ preventScroll: true });
    el?.scrollIntoView({ block: "nearest" });
  }, [focusRequest]);       // eslint-disable-line react-hooks/exhaustive-deps
  const row = (i: number, on: boolean) => cn("flex cursor-pointer items-center gap-2 px-3 py-1.5 text-sm",
    i === highlight && "ring-1 ring-inset ring-primary", on && "bg-accent");
  return (
    <Card>
      <CardContent className="space-y-3">
        <fieldset className="space-y-2">
          <legend className={cn(typography.label, "mb-2")}>{task === "topic" ? `Decisione · ${closeTopics(options, selected).length}/${MAX_TOPICS} topic` : "Decisione"}</legend>
          {task === "sentiment" && (
            <div className="flex flex-wrap gap-2">
              {options.map((o) => (
                <Button key={String(o.value)} variant={value === o.value ? "default" : "outline"} aria-pressed={value === o.value}
                  aria-keyshortcuts={sentimentKeyOf(o.value) ?? undefined} onClick={() => onValue(o.value)}>
                  <kbd aria-hidden="true" className={cn(KBD, value === o.value && "border-primary-foreground/50 text-primary-foreground")}>{sentimentKeyOf(o.value) ?? "·"}</kbd>{cap(o.label)}
                </Button>
              ))}
            </div>
          )}
          {task === "topic" && (
            <ul className="max-h-72 overflow-y-auto rounded-md border">
              {topicRows(options, selected).map((r, i) => {
                const noteId = r.reason || r.hint ? `rdi-topic-note-${i}` : undefined;
                return (
                  <li key={r.value} data-highlight={i === highlight ? "true" : undefined} className={cn(i === highlight && "ring-1 ring-inset ring-primary", r.checked && "bg-accent")}>
                    <label className={cn("flex cursor-pointer items-center gap-2 px-3 pt-1.5 text-sm", !noteId && "pb-1.5", r.child && "pl-8", r.disabled && "cursor-not-allowed")}>
                      <input ref={(el) => { inputs.current[i] = el; }} type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]"
                        aria-disabled={r.disabled || undefined} aria-describedby={noteId} checked={r.checked}
                        onFocus={() => onHighlight(i)} onClick={(e) => { if (r.disabled) e.preventDefault(); }}
                        onChange={() => { if (!r.disabled) onValue(toggleClosed(options, selected, r.value)); }} />
                      <span>{r.label}</span>
                    </label>
                    {noteId && <p id={noteId} className={cn(typography.caption, "px-3 pb-1.5", r.child ? "pl-14" : "pl-9")}>{[r.reason, r.hint].filter(Boolean).join(" · ")}</p>}
                  </li>
                );
              })}
            </ul>
          )}
          {task === "topic_modeling" && (
            <ul className="max-h-72 overflow-y-auto rounded-md border">
              {options.map((o, i) => (
                <li key={String(o.value)} data-highlight={i === highlight ? "true" : undefined}>
                  <label className={row(i, value === o.value)}>
                    <input ref={(el) => { inputs.current[i] = el; }} type="radio" name="rdi-tm-choice" className="h-4 w-4 accent-[hsl(var(--primary))]"
                      checked={value === o.value} onFocus={() => onHighlight(i)} onChange={() => onValue(o.value)} />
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
