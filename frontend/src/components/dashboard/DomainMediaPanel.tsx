import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface DomainMediaPanelProps {
  domains: { domain: string; volume: number }[];
  mediaTypes: { media_type: string; volume: number }[];
}

export function DomainMediaPanel({ domains, mediaTypes }: DomainMediaPanelProps) {
  const maxDomain = Math.max(1, ...domains.map((d) => d.volume));
  const maxMedia = Math.max(1, ...mediaTypes.map((m) => m.volume));

  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Domini & tipo media</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        <div>
          <p className="mb-1.5 text-xs font-medium text-muted-foreground">Top domini</p>
          <ul className="space-y-1.5 text-sm">
            {domains.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
            {domains.map((d, i) => (
              <li key={i} className="flex items-center gap-2">
                <span className="w-36 shrink-0 truncate">{d.domain}</span>
                <span className="h-2 rounded-full bg-chart" style={{ width: `${(d.volume / maxDomain) * 100}%`, minWidth: 4 }} />
                <span className="ml-auto shrink-0 text-xs text-muted-foreground">{d.volume.toLocaleString("it-IT")}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <p className="mb-1.5 text-xs font-medium text-muted-foreground">Tipo media</p>
          <ul className="space-y-1.5 text-sm">
            {mediaTypes.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
            {mediaTypes.map((m, i) => (
              <li key={i} className="flex items-center gap-2">
                <span className="w-36 shrink-0 truncate">{m.media_type}</span>
                <span className="h-2 rounded-full bg-chart" style={{ width: `${(m.volume / maxMedia) * 100}%`, minWidth: 4 }} />
                <span className="ml-auto shrink-0 text-xs text-muted-foreground">{m.volume.toLocaleString("it-IT")}</span>
              </li>
            ))}
          </ul>
        </div>
      </CardContent>
    </Card>
  );
}
