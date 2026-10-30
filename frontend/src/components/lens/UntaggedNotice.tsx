import { X } from "lucide-react";
import { formatInt } from "@/lib/formatNumber";
import { untaggedNoticeText } from "@/lib/lens/themesState";

const FOCUSABLE = "a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";

/** Usage: const prev = focusableBefore(notice) → the control just before `el` in the Tab order (null if none).
 *  The notice disappears when it is closed: the focus goes to the control before it instead of falling to the page. */
export function focusableBefore(el: Element, doc: Document = document): HTMLElement | null {
  const all = Array.from(doc.querySelectorAll<HTMLElement>(FOCUSABLE));
  const i = all.findIndex((x) => el.contains(x));
  return i > 0 ? all[i - 1] : null;
}

/** Small tag in the filter row: many mentions have no theme, so the themes may be out of date (e.g. after a new import). */
export function UntaggedNotice({ count, pct, onUpdate, onDismiss, rebuilding = false }: { count: number; pct: number; rebuilding?: boolean; onUpdate: () => void; onDismiss: () => void }) {
  const btn = "rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
  return (
    <span role="status" data-untagged-notice="" title={`${formatInt(count)} mention senza tema`}
      className="inline-flex items-center gap-1.5 self-center whitespace-nowrap rounded-full border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground">
      <span>{untaggedNoticeText(rebuilding, pct, count)}</span>
      {!rebuilding && (
        <>
          <span aria-hidden="true">·</span>
          <button type="button" onClick={onUpdate} className={`${btn} font-medium text-[hsl(var(--primary-2))] underline-offset-2 hover:underline`}>
            Vai a Temi<span className="sr-only"> ({formatInt(count)} mention senza tema)</span>
          </button>
        </>
      )}
      <button type="button" aria-label="Chiudi l'avviso sui temi"
        onClick={(e) => {
          const notice = e.currentTarget.closest("[data-untagged-notice]");
          const prev = notice ? focusableBefore(notice) : null;
          onDismiss();
          prev?.focus();
        }} className={`${btn} -mr-1.5 inline-flex h-6 w-6 items-center justify-center hover:text-foreground`}>
        <X className="h-3 w-3" aria-hidden="true" />
      </button>
    </span>
  );
}
