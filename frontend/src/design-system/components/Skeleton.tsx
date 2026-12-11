import { Skeleton as UiSkeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return <UiSkeleton className={cn("bg-muted", className)} aria-hidden="true" />;
}

/** Segnaposto di una tabella in caricamento, annunciato una sola volta agli screen reader. */
export function TableSkeleton({ rows = 3, label = "Caricamento in corso" }: { rows?: number; label?: string }) {
  return (
    <div role="status" aria-label={label} className="space-y-2">
      {Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className="h-9 w-full" />)}
    </div>
  );
}
