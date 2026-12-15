import * as React from "react";
import { cn } from "@/lib/utils";
import { control } from "../tokens";

/** Input e select nativi in densità compatta: si passano a `FormField`, che assegna id e aria. */
export const TextInput = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => <input ref={ref} className={cn(control.base, className)} {...props} />,
);
TextInput.displayName = "TextInput";

export const NativeSelect = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, ...props }, ref) => <select ref={ref} className={cn(control.base, className)} {...props} />,
);
NativeSelect.displayName = "NativeSelect";

/** Messaggio di esito: `role="status"` per i successi, `role="alert"` per gli errori. */
export function InlineMessage({ tone, children, className }: { tone: "success" | "error" | "info"; children: React.ReactNode; className?: string }) {
  return (
    <p role={tone === "error" ? "alert" : "status"}
      className={cn("text-sm", tone === "success" ? "text-pos" : tone === "error" ? "text-neg" : "text-muted-foreground", className)}>
      {children}
    </p>
  );
}
