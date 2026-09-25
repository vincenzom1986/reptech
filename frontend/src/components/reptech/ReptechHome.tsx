import { useEffect, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ReptechFilters, ReptechHome as HomeData, getReptechHome } from "@/api";
import { formatPct } from "@/lib/reptechFormat";
import { TopicDetail } from "./TopicDetail";
import { EntityRank, Kpi, n, Panel, TopicTable } from "./widgets";
import { useReptech } from "./useReptech";
import { ChartA11y } from "./ChartA11y";

/** Homepage di sintesi (RF-WEB-DASH-HOME-OBB-001…005). */
export function ReptechHome({ projectId, filters, onFilters, data: given, singleEntity = false }: {
  projectId: number; filters: ReptechFilters; onFilters: (f: ReptechFilters) => void; data?: HomeData;
  singleEntity?: boolean;   // scheda ente: le classifiche tra enti non hanno senso
}) {
  const [topic, setTopic] = useState<string | null>(null);
  const detailRef = useRef<HTMLDivElement>(null);
  // la pagina scorre in un contenitore interno: si porta in vista l'approfondimento appena aperto
  useEffect(() => { if (topic) detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }); }, [topic]);
  const loaded = useReptech(() => (given ? Promise.resolve(given) : getReptechHome(projectId, filters)), [projectId, filters, !!given]);
  const d = given ?? loaded.data;
  if (loaded.error && !given) return <p className="text-sm text-destructive">Errore: {loaded.error}</p>;
  if (!d) return <p className="text-sm text-muted-foreground">Caricamento…</p>;
  const pickEntity = (k: string) => onFilters({ ...filters, entities: [k] });
  // RF-WEB-DASH-HOME-OBB-005: il clic su un topic apre l'approfondimento in cima alla pagina
  const pickTopic = (t: string) => setTopic(t);
  const chart = d.explicit_chart.map((x) => ({ ...x, answered: x.explicit - x.unanswered }));
  return (
    <div className="space-y-4">
      {topic && <div ref={detailRef} className="scroll-mt-4"><TopicDetail projectId={projectId} topic={topic} filters={filters}
        onClose={() => setTopic(null)} onPickEntity={singleEntity ? undefined : pickEntity} /></div>}
      <div className="grid gap-3 sm:grid-cols-3">
        <Kpi label="Post degli utenti verso gli enti" value={n(d.totals.posts)} />
        <Kpi label="Interlocuzioni" value={n(d.totals.interlocutions)}
          hint="Post in cui l'utente manifesta un problema o una difficoltà verso un ente vigilato." />
        <Kpi label="Articoli di stampa" value={n(d.totals.articles)} />
      </div>
      {!singleEntity && <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Enti con più post" hint="Clic su un ente per filtrare tutte le sezioni."><EntityRank items={d.posts.top_volume} metric="count" onPick={pickEntity} /></Panel>
        <Panel title="Enti con più post negativi (%)" hint="Quota di post negativi o fortemente negativi; solo enti con almeno 5 post."><EntityRank items={d.posts.top_negative} metric="negative_pct" onPick={pickEntity} /></Panel>
        <Panel title="Enti con più interlocuzioni"><EntityRank items={d.interlocutions.top_volume} metric="count" onPick={pickEntity} /></Panel>
        <Panel title="Enti con più interlocuzioni negative (%)"><EntityRank items={d.interlocutions.top_negative} metric="negative_pct" onPick={pickEntity} /></Panel>
      </div>}
      <Panel title="Interlocuzioni esplicite, risposte e reclami" hint="Per ente: interlocuzioni esplicite con e senza risposta dell'ente; nel tooltip anche i reclami (dati della Banca) e la % di interlocuzioni negative.">
        {chart.length === 0 ? <p className="text-sm text-muted-foreground">nessuna interlocuzione esplicita nel periodo</p> : (
          <ChartA11y label="Interlocuzioni esplicite con e senza risposta, per ente" data={chart} x="name" xName="Ente" series={[{ key: "answered", name: "Con risposta" }, { key: "unanswered", name: "Senza risposta" }, { key: "reclami", name: "Reclami" }, { key: "negative_pct", name: "% negative" }]}><ResponsiveContainer width="100%" height={260}>
            <BarChart data={chart} margin={{ left: -10, right: 8, top: 4 }}>
              <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
              <XAxis dataKey="name" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
              <YAxis allowDecimals={false} fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
              <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }}
                formatter={(v: number, name: string) => [n(v), name]}
                labelFormatter={(label: string, p) => {
                  const x = p?.[0]?.payload;
                  return x ? `${label} · reclami: ${n(x.reclami)} · negative: ${formatPct(x.negative_pct)}` : label;
                }} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="answered" name="Con risposta" stackId="e" fill="hsl(var(--chart))" />
              <Bar dataKey="unanswered" name="Senza risposta" stackId="e" fill="hsl(var(--neg))" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer></ChartA11y>
        )}
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        {!singleEntity && <><Panel title="Enti con più articoli"><EntityRank items={d.articles.top_volume} metric="count" onPick={pickEntity} /></Panel>
        <Panel title="Enti con più articoli negativi (%)"><EntityRank items={d.articles.top_negative} metric="negative_pct" onPick={pickEntity} /></Panel></>}
        <Panel title="Topic di tutela più trattati nei post" hint="Topic del Dizionario Tematico; clic per approfondire.">
          <TopicTable items={d.topics} onPick={pickTopic} />
        </Panel>
        <Panel title="Topic di tutela più trattati negli articoli"><TopicTable items={d.articles.topics} onPick={pickTopic} /></Panel>
      </div>
    </div>
  );
}
