import { ReactNode, useId, useRef } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useModalA11y } from "../hooks/useModalA11y";
import { typography } from "../tokens";

export interface ConfirmDialogProps {
  open: boolean;
  title: string;
  children: ReactNode;
  confirmLabel: string;
  cancelLabel?: string;
  /** azione distruttiva: pulsante di conferma rosso */
  danger?: boolean;
  busy?: boolean;
  error?: string | null;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Dialogo di conferma modale (alertdialog): il focus parte da «Annulla», Esc annulla. */
export function ConfirmDialog({ open, title, children, confirmLabel, cancelLabel = "Annulla", danger, busy, error, onConfirm, onCancel }: ConfirmDialogProps) {
  const ref = useRef<HTMLDivElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const uid = useId();
  useModalA11y(open, ref, onCancel, cancelRef);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4">
      <div className="absolute inset-0 bg-black/30" onClick={onCancel} aria-hidden="true" />
      <div ref={ref} role="alertdialog" aria-modal="true" aria-labelledby={`${uid}-t`} aria-describedby={`${uid}-d`}
        className="relative w-full max-w-md rounded-lg border border-border bg-card shadow-[var(--shadow-pop)]">
        <div className="px-5 py-4">
          <h2 id={`${uid}-t`} className={typography.heading}>{title}</h2>
          <div id={`${uid}-d`} className={cn(typography.body, "mt-2 space-y-2")}>{children}</div>
          {error && <p className="mt-2 text-sm text-neg" role="alert">{error}</p>}
        </div>
        <div className="flex justify-end gap-2 border-t border-border px-5 py-3">
          <Button ref={cancelRef} size="sm" variant="outline" onClick={onCancel} disabled={busy}>{cancelLabel}</Button>
          <Button size="sm" variant={danger ? "destructive" : "default"} onClick={onConfirm} disabled={busy}>{confirmLabel}</Button>
        </div>
      </div>
    </div>
  );
}
