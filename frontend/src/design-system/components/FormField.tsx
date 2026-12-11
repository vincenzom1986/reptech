import * as React from "react";
import { cn } from "@/lib/utils";
import { typography } from "../tokens";

type ControlProps = { id?: string; "aria-describedby"?: string; "aria-invalid"?: boolean; "aria-required"?: boolean };

export interface FormFieldProps {
  id: string;
  label: string;
  required?: boolean;
  error?: string | null;
  helper?: React.ReactNode;
  /** contenuto sotto il controllo (es. «Ripristina predefinito») */
  extra?: React.ReactNode;
  /** etichetta a sinistra e controllo a destra (pagine di impostazioni) */
  inline?: boolean;
  children: React.ReactElement<ControlProps>;
  className?: string;
}

/** Etichetta + controllo + testo d'aiuto + errore. Collega l'etichetta al controllo (`htmlFor`/`id`) e
 *  aiuto/errore con `aria-describedby`. */
export function FormField({ id, label, required, error, helper, extra, inline, children, className }: FormFieldProps) {
  const errorId = error ? `${id}-error` : undefined;
  const helperId = helper ? `${id}-helper` : undefined;
  const describedBy = [errorId, helperId].filter(Boolean).join(" ") || undefined;
  const control = React.cloneElement(children, {
    id, "aria-describedby": describedBy, "aria-invalid": error ? true : undefined, "aria-required": required || undefined,
  });
  const labelEl = (
    <label htmlFor={id} className={typography.subheading}>
      {label}{required && <span className="ml-0.5 text-neg" aria-hidden="true">*</span>}
    </label>
  );
  const helperEl = helper && <p id={helperId} className={typography.caption}>{helper}</p>;
  const errorEl = error && <p id={errorId} className="text-xs text-neg" role="alert">{error}</p>;
  if (inline) {
    return (
      <div className={cn("grid gap-1 py-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] md:gap-4", className)}>
        <div>{labelEl}{helperEl}</div>
        <div className="flex flex-col justify-center gap-1">{control}{errorEl}{extra}</div>
      </div>
    );
  }
  return (
    <div className={cn("space-y-1", className)}>
      <div>{labelEl}</div>
      {control}
      {errorEl}
      {helperEl}
      {extra}
    </div>
  );
}
