import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";
import { rememberFocus } from "@/lib/focusRestore";

interface DialogProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  /** "alertdialog" for a confirmation that interrupts the user (default "dialog") */
  role?: "dialog" | "alertdialog";
  children: React.ReactNode;
}

export function Dialog({ open, onClose, title, role = "dialog", children }: DialogProps) {
  // the element focused before the dialog opened is read DURING render (before the autoFocus of its content)
  const restoreRef = useRef<(() => void) | null>(null);
  if (open && !restoreRef.current) restoreRef.current = rememberFocus();
  useEffect(() => {
    if (!open) return;
    return () => { restoreRef.current?.(); restoreRef.current = null; };
  }, [open]);
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape" && open) onClose();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return createPortal(
    <>
      <div
        role="presentation"
        onClick={onClose}
        className="fixed inset-0 z-40 bg-black/50"
      />
      <div
        role={role}
        aria-modal="true"
        aria-label={title}
        className={cn(
          "fixed left-1/2 top-1/2 z-50 w-full max-w-sm -translate-x-1/2 -translate-y-1/2",
          "rounded-xl border border-border bg-background p-6 shadow-2xl text-foreground",
        )}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-base font-semibold">{title}</h2>
          <button
            onClick={onClose}
            aria-label="Chiudi"
            className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </>,
    document.body,
  );
}
