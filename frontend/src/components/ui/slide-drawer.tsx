import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

interface SlideDrawerProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  children: React.ReactNode;
  width?: string;
}

export function SlideDrawer({ open, onClose, title, children, width = "min(640px,95vw)" }: SlideDrawerProps) {
  const closeRef = useRef<HTMLButtonElement>(null);

  // focus trap: quando si apre, focus al pulsante chiudi
  useEffect(() => {
    if (open) closeRef.current?.focus();
  }, [open]);

  // chiudi con Escape
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape" && open) onClose();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <>
      {/* overlay scuro dietro il drawer */}
      <div
        role="presentation"
        onClick={onClose}
        className={cn(
          "fixed inset-0 z-40 bg-black/40 transition-opacity duration-200",
          open ? "opacity-100 pointer-events-auto" : "opacity-0 pointer-events-none",
        )}
      />

      {/* pannello laterale */}
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        style={{ width }}
        className={cn(
          "fixed right-0 top-0 z-50 flex h-full flex-col bg-background shadow-2xl",
          "transition-transform duration-200 ease-out",
          open ? "translate-x-0" : "translate-x-full",
        )}
      >
        {/* header */}
        <div className="flex items-start justify-between border-b border-border px-5 py-4">
          <h2 className="text-base font-semibold">{title ?? "Dettaglio"}</h2>
          <button
            ref={closeRef}
            onClick={onClose}
            aria-label="Chiudi"
            className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* contenuto scrollabile */}
        <div className="flex-1 overflow-y-auto px-5 py-4">
          {children}
        </div>
      </div>
    </>
  );
}
