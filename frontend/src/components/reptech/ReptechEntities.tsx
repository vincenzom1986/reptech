import { useState } from "react";
import { ArrowLeft } from "lucide-react";
import { ReptechFilters, getReptechEntities, getReptechEntityCard } from "@/api";
import { Button } from "@/components/ui/button";
import { formatMinutes, formatPct, formatScore } from "@/lib/reptechFormat";
import { ReportButtons } from "./ReptechReports";
import { MentionReader } from "./MentionReader";
import { ReptechHome } from "./ReptechHome";
import { ReptechSocial } from "./ReptechSocial";
import { Kpi, n, Panel } from "./widgets";
import { useReptech } from "./useReptech";

type SortKey = "posts" | "interlocutions" | "negative_pct" | "articles" | "response_rate" | "resolved_pct";

/** Lista enti (ordinabile) e scheda ente (RF-WEB-DASH-GEN-OBB-003). */
export function ReptechEntities({ projectId, filters, onFilters }: {
  projectId: number; filters: ReptechFilters; onFilters: (f: ReptechFilters) => void;
}) {
  const [selected, setSelected] = useState<string | null>(null);
  const [sort, setSort] = useState<SortKey>("posts");
  const list = useReptech(() => getReptechEntities(projectId, filters), [projectId, filters]);
  if (selected) return <EntityCardView projectId={projectId} entityKey={selected} filters={filters} onFilters={onFilters} onBack={() => setSelected(null)} />;
  const rows = [...(list.data ?? [])].sort((a, b) => ((b[sort] ?? -1) as number) - ((a[sort] ?? -1) as number));
  const th = (k: SortKey, label: string) => (
    <th className="px-2 py-2 text-right font-medium">
      <button type="button" className={sort === k ? "text-primary" : "hover:text-foreground"} onClick={() => setSort(k)}>{label}{sort === k ? " ▾" : ""}</button>
    </th>
  );
  return (
    <Panel title="Enti vigilati" hint="Clic sul nome per aprire la scheda dell'ente; clic sull'intestazione per ordinare.">
      {list.error && <p className="text-sm text-destructive">Errore: {list.error}</p>}
      {!list.data && !list.error && <p className="text-sm text-muted-foreground">Caricamento…</p>}
      {list.data && list.data.length === 0 && <p className="text-sm text-muted-foreground">Nessun ente: carica il Dizionario Enti nella sezione Dati.</p>}
      {rows.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b text-xs text-muted-foreground">
              <tr>
                <th className="px-2 py-2 text-left font-medium">Ente</th>
                <th className="px-2 py-2 text-left font-medium">Categoria</th>
                {th("posts", "Post")}
                {th("interlocutions", "Interlocuzioni")}
                {th("negative_pct", "% negativi")}
                {th("articles", "Articoli")}
                {th("response_rate", "% risposte")}
                <th className="px-2 py-2 text-right font-medium">Prima risposta</th>
                {th("resolved_pct", "% esito positivo")}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.entity} className="border-b last:border-0 hover:bg-muted/40">
                  <td className="px-2 py-1.5"><button type="button" className="font-medium text-primary hover:underline" onClick={() => setSelected(r.entity)}>{r.name}</button></td>
                  <td className="px-2 py-1.5 text-muted-foreground">{r.category ?? "—"}</td>
                  <td className="px-2 py-1.5 text-right tabular-nums">{n(r.posts)}</td>
                  <td className="px-2 py-1.5 text-right tabular-nums">{n(r.interlocutions)}</td>
                  <td className="px-2 py-1.5 text-right tabular-nums">{formatPct(r.negative_pct)}</td>
                  <td className="px-2 py-1.5 text-right tabular-nums">{n(r.articles)}</td>
                  <td className="px-2 py-1.5 text-right tabular-nums">{formatPct(r.response_rate)}</td>
                  <td className="px-2 py-1.5 text-right tabular-nums">{formatMinutes(r.avg_first_response_minutes)}</td>
                  <td className="px-2 py-1.5 text-right tabular-nums" title={r.avg_resolution_minutes != null ? `Risoluzione media ${formatMinutes(r.avg_resolution_minutes)}` : undefined}>{formatPct(r.resolved_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

function EntityCardView({ projectId, entityKey, filters, onFilters, onBack }: {
  projectId: number; entityKey: string; filters: ReptechFilters; onFilters: (f: ReptechFilters) => void; onBack: () => void;
}) {
  const card = useReptech(() => getReptechEntityCard(projectId, entityKey, filters), [projectId, entityKey, filters]);
  const scoped = { ...filters, entities: [entityKey], categories: [] };
  const d = card.data;
  return (
    <div className="space-y-4">
      <Button variant="ghost" size="sm" className="gap-1" onClick={onBack}><ArrowLeft className="h-4 w-4" /> Tutti gli enti</Button>
      {card.error && <p className="text-sm text-destructive">Errore: {card.error}</p>}
      {!d && !card.error && <p className="text-sm text-muted-foreground">Caricamento…</p>}
      {d && (
        <>
          <div>
            <h2 className="text-xl font-semibold">{d.entity.name}</h2>
            <p className="text-sm text-muted-foreground">{d.entity.category ?? "categoria n.d."}{d.entity.abi ? ` · ABI ${d.entity.abi}` : ""}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              Report annuale {filters.period ? filters.period.slice(0, 4) : "(ultimo anno)"}:
              <ReportButtons projectId={projectId} kind="ente" filters={{ ...filters, period: undefined, entities: [], categories: [] }}
                params={{ entity: entityKey, year: filters.period ? Number(filters.period.slice(0, 4)) : undefined }} />
            </div>
          </div>
          {d.stats && (
            <div className="grid gap-3 sm:grid-cols-4">
              <Kpi label={`Reclami (${d.stats.year})`} value={n(d.stats.reclami)} hint="Dato interno fornito dalla Banca nel Dizionario Enti." />
              <Kpi label={`Esposti (${d.stats.year})`} value={n(d.stats.esposti)} />
              <Kpi label={`Ricorsi ABF (${d.stats.year})`} value={n(d.stats.ricorsi_abf)} />
              <Kpi label="Score medio dei post" value={formatScore(d.social.posts.avg_score)} />
            </div>
          )}
          <ReptechHome projectId={projectId} filters={scoped} onFilters={onFilters} data={d.home} singleEntity />
          <ReptechSocial projectId={projectId} filters={scoped} onFilters={onFilters} data={d.social} showReader={false} />
          <MentionReader projectId={projectId} filters={scoped} />
        </>
      )}
    </div>
  );
}
