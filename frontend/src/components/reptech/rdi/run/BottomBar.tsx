import type { ReactNode } from "react";
import { Button } from "@/design-system";
import type { ActionId, Bar } from "./steps";

/** Barra fuori dall'area che scorre, solo pulsanti (stesso schema della barra «Salva» di Modelli AI).
 *  `<footer>` con etichetta: chi la monta la mette dopo il contenitore che scorre, mai dentro. */
export function BottomBar({ bar, onAction }: { bar: Bar; onAction: (id: ActionId) => void }) {
  const { left, right } = bar;
  return (
    <footer className="flex shrink-0 items-center justify-between gap-2 border-t bg-card px-6 py-3" aria-label="Azioni del passo">
      <div>{left && <Button variant="outline" disabled={left.disabled} onClick={() => onAction(left.id)}>{left.label}</Button>}</div>
      <div>{right && <Button disabled={right.disabled} onClick={() => onAction(right.id)}>{right.label}</Button>}</div>
    </footer>
  );
}

/** Area del passo che scorre (sopra la barra): raggiungibile con Tab ed etichettata, così si scorre anche da tastiera. */
export function StepScrollArea({ label, children }: { label: string; children: ReactNode }) {
  return (
    <section tabIndex={0} aria-label={label} className="min-h-0 flex-1 overflow-y-auto px-6 py-5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring">
      {children}
    </section>
  );
}
