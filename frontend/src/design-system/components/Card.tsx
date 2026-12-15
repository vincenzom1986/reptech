import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Card as UiCard } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { typography } from "../tokens";

const cardVariants = cva("rounded-lg border-border bg-card text-card-foreground", {
  variants: {
    variant: {
      default: "border shadow-[var(--shadow-card)]",
      bordered: "border shadow-none",
      muted: "border-0 bg-muted shadow-none",
      warning: "border border-[hsl(var(--warn)/0.5)] bg-[hsl(var(--warn)/0.06)] shadow-none",
    },
  },
  defaultVariants: { variant: "default" },
});

export interface CardProps extends React.HTMLAttributes<HTMLDivElement>, VariantProps<typeof cardVariants> {}

export const Card = React.forwardRef<HTMLDivElement, CardProps>(({ className, variant, ...props }, ref) => (
  <UiCard ref={ref} className={cn(cardVariants({ variant }), className)} {...props} />
));
Card.displayName = "Card";

export interface CardHeaderProps extends Omit<React.HTMLAttributes<HTMLDivElement>, "title"> {
  title?: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  /** id del titolo, utile per `aria-labelledby` della sezione */
  titleId?: string;
}

/** Intestazione di card: titolo + descrizione a sinistra, azioni a destra, bordo inferiore. */
export function CardHeader({ title, description, actions, titleId, className, children, ...props }: CardHeaderProps) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-3 border-b border-border px-5 py-4", className)} {...props}>
      {(title || description) && (
        <div className="min-w-0">
          {title && <h3 id={titleId} className={typography.subheading}>{title}</h3>}
          {description && <p className={cn(typography.caption, "mt-0.5")}>{description}</p>}
        </div>
      )}
      {children}
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export const CardContent = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(({ className, ...props }, ref) => (
  <div ref={ref} className={cn("px-5 py-4", className)} {...props} />
));
CardContent.displayName = "CardContent";

export const CardFooter = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(({ className, ...props }, ref) => (
  <div ref={ref} className={cn("flex flex-wrap items-center gap-2 border-t border-border px-5 py-3", className)} {...props} />
));
CardFooter.displayName = "CardFooter";
