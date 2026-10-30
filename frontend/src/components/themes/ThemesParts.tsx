import type { ReactNode } from "react";
import type { ThemesMeta } from "@/api";
import { Button } from "@/components/ui/button";
import type { AiActionState } from "@/lib/aiStatus";
import { formatDay } from "@/lib/dateIt";

/** Empty state of Temi: two paths. Writing the themes by hand is always there; the AI path is a slot (hidden when the AI is off). */
export function ThemesEmptyView({ aiState, onManual, aiSlot, onDiscover }: {
  aiState: AiActionState; onManual: () => void; aiSlot: ReactNode;
  /** «Scopri temi dai dati»: free statistical proposals, available with the AI on or off */
  onDiscover?: () => void;
}) {
  return (
    <div className="grid place-items-center gap-4 p-12 text-center">
      <p className="text-sm text-muted-foreground">Nessun tema: scegli come crearli per questo progetto.</p>
      <div className="flex flex-wrap items-center justify-center gap-2">
        <Button type="button" onClick={onManual}>Crea i temi a mano</Button>
        {onDiscover && <Button type="button" variant="outline" onClick={onDiscover}>Scopri temi dai dati</Button>}
        {aiState === "ready" && aiSlot}
      </div>
      {onDiscover && (
        <p className="text-xs text-muted-foreground">«Scopri temi dai dati» è gratis: propone temi dalle parole che compaiono spesso insieme, li controlli e li salvi tu.</p>
      )}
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

/** `takeFocus`: set while the editor has just closed (saved or cancelled): the button that opened it takes the focus back
 *  when it shows up. The owner clears the flag once the reloaded themes are on screen (the button can mount twice: once
 *  with the old data, then again after the loading skeleton). */
export function ThemesEditButton({ onClick, takeFocus }: { onClick: () => void; takeFocus?: { current: boolean } }) {
  const ref = (el: HTMLButtonElement | null) => {
    if (el && takeFocus?.current) el.focus();
  };
  return <Button ref={ref} type="button" size="sm" variant="outline" onClick={onClick}>Modifica a mano</Button>;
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
      <p role="status" className="text-sm text-muted-foreground">Sto assegnando i temi alle mention: con molti dati servono alcuni minuti.</p>
    </div>
  );
}
