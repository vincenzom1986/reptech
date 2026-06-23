import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function TopList({ title, rows }: { title: string; rows: { label: string; value: string }[] }) {
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">{title}</CardTitle></CardHeader>
      <CardContent>
        <ul className="space-y-1.5 text-sm">
          {rows.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
          {rows.map((r, i) => (
            <li key={i} className="flex items-center justify-between gap-2">
              <span className="truncate">{r.label}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{r.value}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
