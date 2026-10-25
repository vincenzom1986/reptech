import { Button } from "@/components/ui/button";
import { formatInt } from "@/lib/formatNumber";

/** Strip under the filters: many posts have no theme, so the themes may be out of date (e.g. after a new import). */
export function UntaggedNotice({ count, pct, onUpdate, onDismiss }: { count: number; pct: number; onUpdate: () => void; onDismiss: () => void }) {
  return (
    <div role="status" className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[10px] border border-border bg-card px-4 py-2.5 text-[13px]">
      <span>
        Il <strong>{pct}%</strong> delle mention ({formatInt(count)}) non ha nessun tema. Se hai importato dati nuovi, aggiorna i temi.
      </span>
      <span className="ml-auto flex gap-2">
        <Button type="button" size="sm" variant="outline" onClick={onUpdate}>Vai a Temi</Button>
        <Button type="button" size="sm" variant="outline" onClick={onDismiss}>Chiudi</Button>
      </span>
    </div>
  );
}
