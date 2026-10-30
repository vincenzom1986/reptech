import { useEffect, useId, useState } from "react";
import { Input } from "@/components/ui/input";
import { formatDay, resolveDateInput } from "@/lib/dateIt";

const LABEL_CLS = "flex flex-col text-[10.5px] font-semibold uppercase tracking-[0.06em] text-muted-foreground";
const INPUT_CLS = "mt-1 h-9 w-40";

/** Text date field in gg/mm/aaaa (the native date input shows mm/dd/yyyy in an English browser); value/onChange use
 *  ISO days. Commits on blur or Enter.
 *  Optional: `id` (the label points at it with htmlFor), `labelClassName`/`inputClassName` to match the form around it,
 *  `allowEmpty` (an optional filter: emptying the field clears the date), `invalid`/`describedBy` for an error shown by
 *  the form (e.g. «Dal» after «Al»). */
export function DateFieldIt({ label, value, onChange, id, labelClassName, inputClassName, allowEmpty = false, invalid: formInvalid = false, describedBy }: {
  label: string; value: string; onChange: (iso: string) => void;
  id?: string; labelClassName?: string; inputClassName?: string; allowEmpty?: boolean; invalid?: boolean; describedBy?: string;
}) {
  const [text, setText] = useState(formatDay(value));
  const [invalid, setInvalid] = useState(false);
  const autoId = useId();
  const inputId = id ?? `${autoId}-date`;
  const errId = `${inputId}-err`;
  useEffect(() => { setText(formatDay(value)); setInvalid(false); }, [value]);

  function commit() {
    const r = resolveDateInput(text, value, allowEmpty);
    setInvalid(r.invalid);
    if (!r.invalid && r.iso !== value) onChange(r.iso);
    setText(formatDay(r.iso));
  }

  const described = [invalid ? errId : "", formInvalid && describedBy ? describedBy : ""].filter(Boolean).join(" ") || undefined;
  return (
    <label htmlFor={inputId} className={labelClassName ?? LABEL_CLS}>
      {label}
      <Input id={inputId} type="text" inputMode="numeric" placeholder="gg/mm/aaaa" className={inputClassName ?? INPUT_CLS} value={text}
        aria-invalid={invalid || formInvalid ? "true" : undefined} aria-describedby={described}
        onChange={(e) => { setText(e.target.value); setInvalid(false); }} onBlur={commit}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commit(); } }} />
      {invalid && <span id={errId} role="alert" className="mt-1 text-[11px] font-normal normal-case tracking-normal text-neg-text">Data non valida (gg/mm/aaaa)</span>}
    </label>
  );
}
