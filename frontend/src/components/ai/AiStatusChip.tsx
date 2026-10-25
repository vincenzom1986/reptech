import { aiChipModel, AiChipModel, useAiStatus } from "@/lib/aiStatus";
import { cn } from "@/lib/utils";

const TONE: Record<AiChipModel["tone"], string> = {
  off: "border-border bg-muted text-muted-foreground",
  on: "border-border bg-accent text-foreground",
  warn: "border-amber-300 bg-amber-50 text-amber-900",
};

/** Pure view: easy to test without the network. */
export function AiStatusChipView({ model, onOpen }: { model: AiChipModel | null; onOpen: () => void }) {
  if (model === null) return null;
  const cls = cn("inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-medium", TONE[model.tone]);
  return (
    <span role="status" className={cls}>
      {model.href ? (
        <button type="button" onClick={onOpen} title="Apri Chiavi dei modelli AI in Collegamenti"
          className="rounded-sm underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          {model.label}
        </button>
      ) : model.label}
    </span>
  );
}

/** Top-bar AI state. Reads the shared, cached AI status: no extra request. */
export function AiStatusChip({ onOpen }: { onOpen: () => void }) {
  const { status } = useAiStatus();
  return <AiStatusChipView model={aiChipModel(status)} onOpen={onOpen} />;
}
