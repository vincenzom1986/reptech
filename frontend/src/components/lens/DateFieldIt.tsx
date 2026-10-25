import { useEffect, useId, useState } from "react";
import { Input } from "@/components/ui/input";
import { formatDay, resolveDateInput } from "@/lib/dateIt";

const LABEL_CLS = "flex flex-col text-[10.5px] font-semibold uppercase tracking-[0.06em] text-muted-foreground";

/** Text date field in gg/mm/aaaa; value/onChange use ISO days. Commits on blur or Enter. */
export function DateFieldIt({ label, value, onChange }: { label: string; value: string; onChange: (iso: string) => void }) {
  const [text, setText] = useState(formatDay(value));
  const [invalid, setInvalid] = useState(false);
  const errId = useId();
  useEffect(() => { setText(formatDay(value)); setInvalid(false); }, [value]);

  function commit() {
    const r = resolveDateInput(text, value);
    setInvalid(r.invalid);
    if (!r.invalid && r.iso !== value) onChange(r.iso);
    setText(formatDay(r.iso));
  }

  return (
    <label className={LABEL_CLS}>
      {label}
      <Input type="text" inputMode="numeric" placeholder="gg/mm/aaaa" className="mt-1 h-9 w-40" value={text}
        aria-invalid={invalid ? "true" : undefined} aria-describedby={invalid ? errId : undefined}
        onChange={(e) => { setText(e.target.value); setInvalid(false); }} onBlur={commit}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commit(); } }} />
      {invalid && <span id={errId} role="alert" className="mt-1 text-[11px] font-normal normal-case tracking-normal text-neg-text">Data non valida (gg/mm/aaaa)</span>}
    </label>
  );
}
