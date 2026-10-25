import type { ReactNode } from "react";
import type { ThemesMeta } from "@/api";
import { Button } from "@/components/ui/button";
import type { AiActionState } from "@/lib/aiStatus";
import { formatDay } from "@/lib/dateIt";

/** Empty state of Temi: two paths. Writing the themes by hand is always there; the AI path is a slot (hidden when the AI is off). */
export function ThemesEmptyView({ aiState, onManual, aiSlot }: { aiState: AiActionState; onManual: () => void; aiSlot: ReactNode }) {
  return (
    <div className="grid place-items-center gap-4 p-12 text-center">
      <p className="text-sm text-muted-foreground">Nessun tema ancora. Scegli come creare la mappa dei temi del progetto.</p>
      <div className="flex flex-wrap items-center justify-center gap-2">
        <Button type="button" onClick={onManual}>Crea i temi a mano</Button>
        {aiState === "ready" && aiSlot}
      </div>
      {aiState === "hint" && (
        <p className="text-xs text-muted-foreground">L&apos;AI è spenta: puoi creare i temi a mano oppure accenderla in Collegamenti → Chiavi dei modelli AI.</p>
      )}
      {aiState === "hidden" && (
        <p className="text-xs text-muted-foreground">L&apos;AI è spenta: puoi creare i temi a mano.</p>
      )}
    </div>
  );
}

/** «Creati a mano il …» / «Generati con l'AI · modello · …» */
export function ThemesMetaLine({ meta }: { meta: ThemesMeta }) {
  if (!meta.generated_at) return null;
  const day = formatDay(meta.generated_at.slice(0, 10));
  if (meta.source === "manual") return <>Creati a mano il {day} · </>;
  return <>Generati con l&apos;AI{meta.model ? ` · ${meta.model}` : ""} · {day} · </>;
}

export function ThemesEditButton({ onClick }: { onClick: () => void }) {
  return <Button type="button" size="sm" variant="outline" onClick={onClick}>Modifica a mano</Button>;
}

/** The themes are saved but the mentions are still being tagged: say so, never an endless spinner. */
export function ThemesRebuildingView({ phase, onRetry }: { phase: "applying" | "timeout"; onRetry: () => void }) {
  if (phase === "timeout") {
    return (
      <div className="grid place-items-center gap-3 p-12 text-center" role="alert">
        <p className="text-sm text-destructive">L&apos;applicazione dei temi ci sta mettendo troppo. Il calcolo può essere ancora in corso sul server.</p>
        <Button type="button" size="sm" onClick={onRetry}>Riprova</Button>
      </div>
    );
  }
  return (
    <div className="grid place-items-center gap-2 p-12 text-center" aria-busy="true">
      <p role="status" className="text-sm text-muted-foreground">Sto applicando i temi alle mention… con molti dati può richiedere qualche minuto.</p>
    </div>
  );
}
