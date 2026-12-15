import type { ReactNode } from "react";
import { badgeVariants } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

/** Varianti semantiche: il significato, non il colore. Testo sempre con contrasto ≥ 4,5:1. */
export type StatusVariant = "success" | "warning" | "danger" | "info" | "neutral";

export const STATUS_CLASSES: Record<StatusVariant, string> = {
  success: "border-[hsl(var(--pos)/0.35)] bg-[hsl(var(--pos)/0.08)] text-pos",
  warning: "border-[hsl(var(--warn)/0.45)] bg-[hsl(var(--warn)/0.10)] text-warn",
  danger: "border-[hsl(var(--neg)/0.35)] bg-[hsl(var(--neg)/0.08)] text-neg",
  info: "border-primary/30 bg-accent text-accent-foreground",
  neutral: "border-border bg-muted text-muted-foreground",
};

const DOT: Record<StatusVariant, string> = {
  success: "bg-pos", warning: "bg-[hsl(var(--warn))]", danger: "bg-neg", info: "bg-primary", neutral: "bg-muted-foreground",
};

export interface StatusBadgeProps {
  variant: StatusVariant;
  children: ReactNode;
  /** pallino colorato davanti al testo (stati «vivi»: online, attivo…) */
  dot?: boolean;
  className?: string;
}

export function StatusBadge({ variant, children, dot, className }: StatusBadgeProps) {
  return (
    <span data-status={variant}
      className={cn(badgeVariants({ variant: "outline" }), "gap-1.5 whitespace-nowrap px-2 py-0.5 text-xs font-medium shadow-none", STATUS_CLASSES[variant], className)}>
      {dot && <span className={cn("h-1.5 w-1.5 rounded-full", DOT[variant])} aria-hidden="true" />}
      {children}
    </span>
  );
}
