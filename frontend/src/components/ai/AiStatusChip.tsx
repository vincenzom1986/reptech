import { aiChipModel, AiChipModel, compactChip, useAiStatus } from "@/lib/aiStatus";
import { cn } from "@/lib/utils";

const TONE: Record<AiChipModel["tone"], string> = {
  off: "border-border bg-muted text-muted-foreground",
  on: "border-border bg-accent text-foreground",
  warn: "border-amber-300 bg-amber-50 text-amber-900",
};
// The compact chip lives on the dark sidebar.
const TONE_COMPACT: Record<AiChipModel["tone"], string> = {
  off: "border-white/15 bg-white/5 text-white/60",
  on: "border-white/20 bg-white/10 text-white/90",
  warn: "border-amber-300/50 bg-amber-300/10 text-amber-200",
};

/** Pure view: easy to test without the network. `compact` = short label, full text only in title + screen-reader text. */
export function AiStatusChipView({ model, onOpen, compact = false }: { model: AiChipModel | null; onOpen: () => void; compact?: boolean }) {
  if (model === null) return null;
  const c = compact ? compactChip(model) : null;
  const label = c ? c.label : model.label;
  const extra = c && c.detail !== c.label ? c.detail : null;
  const cls = cn("inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-medium", (compact ? TONE_COMPACT : TONE)[model.tone]);
  const open = "Apri Chiavi dei modelli AI in Collegamenti";
  const body = (
    <>
      {label}
      {extra && <span className="sr-only"> ({extra})</span>}
    </>
  );
  return (
    <span role="status" className={cls} title={extra ?? undefined}>
      {model.href ? (
        <button type="button" onClick={onOpen} title={extra ? `${extra} \u2014 ${open}` : open}
          className="rounded-sm underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          {body}
        </button>
      ) : body}
    </span>
  );
}

/** AI state chip. Reads the shared, cached AI status: no extra request. */
export function AiStatusChip({ onOpen, compact = false }: { onOpen: () => void; compact?: boolean }) {
  const { status } = useAiStatus();
  return <AiStatusChipView model={aiChipModel(status)} onOpen={onOpen} compact={compact} />;
}
