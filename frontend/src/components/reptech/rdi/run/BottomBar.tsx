import type { ReactNode } from "react";
import { Button, typography } from "@/design-system";
import type { ActionId, Bar, BarAction } from "./steps";

function BarButton({ a, primary, onAction }: { a: BarAction; primary?: boolean; onAction: (id: ActionId) => void }) {
  const reasonId = a.disabled && a.reason ? `rdi-bar-reason-${a.id}` : undefined;
  return (
    <div className={primary ? "flex items-center justify-end gap-3" : "flex items-center gap-3"}>
      {primary && reasonId && <span id={reasonId} className={typography.caption}>{a.reason}</span>}
      <Button variant={primary ? "default" : "outline"} disabled={a.disabled} aria-describedby={reasonId} onClick={() => onAction(a.id)}>{a.label}</Button>
      {!primary && reasonId && <span id={reasonId} className={typography.caption}>{a.reason}</span>}
    </div>
  );
}

/** Barra fuori dall'area che scorre, solo pulsanti (stesso schema della barra «Salva» di Modelli AI).
 *  `<footer role="region">` etichettato: dentro `<main>` un footer da solo non è un landmark.
 *  Chi la monta la mette dopo il contenitore che scorre, mai dentro. Il motivo di un pulsante
 *  disabilitato è scritto accanto e collegato con `aria-describedby`. */
export function BottomBar({ bar, onAction }: { bar: Bar; onAction: (id: ActionId) => void }) {
  const { left, right } = bar;
  return (
    <footer role="region" aria-label="Azioni del passo" className="flex shrink-0 items-center justify-between gap-2 border-t bg-card px-6 py-3">
      <div>{left && <BarButton a={left} onAction={onAction} />}</div>
      <div>{right && <BarButton a={right} primary onAction={onAction} />}</div>
    </footer>
  );
}

/** Area del passo che scorre (sopra la barra): raggiungibile con Tab ed etichettata, così si scorre anche da tastiera. */
export function StepScrollArea({ label, children }: { label: string; children: ReactNode }) {
  return (
    <section tabIndex={0} aria-label={label} className="relative min-h-0 flex-1 overflow-y-auto px-6 py-5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring">
      {children}
    </section>
  );
}
