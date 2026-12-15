import type { ElementType, ReactNode } from "react";
import { Inbox, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";

export function EmptyState({ title, description, icon: Icon = Inbox, action }: {
  title: string; description?: ReactNode; icon?: ElementType; action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-4 py-10 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-accent ring-8 ring-accent/40">
        <Icon className="h-5 w-5 text-accent-foreground" strokeWidth={1.75} aria-hidden="true" />
      </div>
      <h3 className="text-sm font-semibold text-foreground">{title}</h3>
      {description && <p className="mt-1 max-w-sm text-xs text-muted-foreground">{description}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

/** Errore di caricamento con «Riprova» (se l'errore non è definitivo). */
export function ErrorBlock({ message, onRetry, title = "Errore di caricamento" }: {
  message: string; onRetry?: () => void; title?: string;
}) {
  return (
    <div role="alert">
      <EmptyState title={title} description={message} icon={TriangleAlert}
        action={onRetry && <Button size="sm" onClick={onRetry}>Riprova</Button>} />
    </div>
  );
}
