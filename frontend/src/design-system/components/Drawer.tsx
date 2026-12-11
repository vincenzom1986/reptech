import { ReactNode, useId, useRef } from "react";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useModalA11y } from "../hooks/useModalA11y";
import { typography } from "../tokens";

type DrawerSize = "sm" | "md" | "lg";
const SIZES: Record<DrawerSize, string> = { sm: "max-w-sm", md: "max-w-md", lg: "max-w-xl" };

export interface DrawerProps {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: ReactNode;
  size?: DrawerSize;
  footer?: ReactNode;
  children: ReactNode;
  className?: string;
}

/** Pannello laterale modale per modificare un elemento: Esc chiude, focus intrappolato e restituito. */
export function Drawer({ open, onClose, title, description, size = "md", footer, children, className }: DrawerProps) {
  const ref = useRef<HTMLDivElement>(null);
  const uid = useId();
  useModalA11y(open, ref, onClose);
  if (!open) return null;
  const titleId = `${uid}-title`, descId = `${uid}-desc`;
  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-black/30" onClick={onClose} aria-hidden="true" />
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby={titleId} aria-describedby={description ? descId : undefined}
        className={cn("relative flex h-full w-full flex-col border-l border-border bg-card shadow-[var(--shadow-pop)]", SIZES[size], className)}>
        <div className="flex items-start gap-3 border-b border-border px-5 py-4">
          <div className="min-w-0 flex-1">
            <h2 id={titleId} className={typography.heading}>{title}</h2>
            {description && <p id={descId} className={cn(typography.muted, "mt-1")}>{description}</p>}
          </div>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Chiudi"><X className="h-4 w-4" /></Button>
        </div>
        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border px-5 py-3">{footer}</div>}
      </div>
    </div>
  );
}
