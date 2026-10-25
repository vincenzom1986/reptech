import { useId } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/** A card on its own, or (bare) a titled block inside the "Arricchisci i dati" panel. */
export function EnrichShell({ title, bare = false, children }: { title: string; bare?: boolean; children: React.ReactNode }) {
  const id = useId();
  if (bare) {
    return (
      <section aria-labelledby={id} className="space-y-2 py-3 text-sm first:pt-0 last:pb-0">
        <h3 id={id} className="text-sm font-medium">{title}</h3>
        {children}
      </section>
    );
  }
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-lg font-semibold">{title}</CardTitle></CardHeader>
      <CardContent className="space-y-2 text-sm">{children}</CardContent>
    </Card>
  );
}
