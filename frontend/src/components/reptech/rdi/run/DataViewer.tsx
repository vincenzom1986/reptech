import { useMemo, useState } from "react";
import type { RdiDataRow, RdiPreview } from "@/api";
import { Button, Card, CardContent, CardHeader, NativeSelect, TextInput, UnderlineTabPanel, UnderlineTabs, typography } from "@/design-system";

const PAGE = 50;
type Which = "train" | "test";
const NONE = "__nessuno__";

export interface ViewerFilter { q: string; sentiment: string; topic: string }

const sentimentOf = (r: RdiDataRow, which: Which) => (which === "train" ? r.sentiment : r.sentiment_atteso ?? null);
const topicsOf = (r: RdiDataRow, which: Which) => (which === "train" ? r.topic : r.topic_atteso ?? null);

/** Righe che rispettano ricerca (testo o id), sentiment e topic («senza topic» = lista vuota). */
export function filterRows(rows: RdiDataRow[], which: Which, f: ViewerFilter): RdiDataRow[] {
  const q = f.q.trim().toLowerCase();
  return rows.filter((r) => {
    if (q && !r.testo.toLowerCase().includes(q) && !r.id.toLowerCase().includes(q)) return false;
    if (f.sentiment && sentimentOf(r, which) !== f.sentiment) return false;
    if (f.topic) {
      const t = topicsOf(r, which);
      if (f.topic === NONE ? !(t && t.length === 0) : !t?.includes(f.topic)) return false;
    }
    return true;
  });
}

const topicText = (t: string[] | null | undefined) => (t == null ? "—" : t.length ? t.join(" | ") : "nessuno");

/** Training e test per intero: ricerca, filtri e pagine da 50. Nel test, con il golden, le etichette attese. */
export function DataViewer({ preview }: { preview: RdiPreview }) {
  const [which, setWhich] = useState<Which>("train");
  const [f, setF] = useState<ViewerFilter>({ q: "", sentiment: "", topic: "" });
  const [page, setPage] = useState(0);
  const table = which === "train" ? preview.train : preview.test;
  const rows = table?.righe_tutte ?? [];
  const labelled = which === "train" || !!preview.golden;
  const topics = useMemo(() => (preview.taxonomy?.nodi ?? []).map((n) => n.nome), [preview.taxonomy]);
  const filtered = useMemo(() => filterRows(rows, which, f), [rows, which, f]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE));
  const cur = Math.min(page, pages - 1);
  const shown = filtered.slice(cur * PAGE, cur * PAGE + PAGE);
  const update = (patch: Partial<ViewerFilter>) => { setF((x) => ({ ...x, ...patch })); setPage(0); };
  const count = (n: number | undefined) => (n === undefined ? undefined : (
    <span className="ml-1 rounded-full bg-accent px-2 text-[11px] tabular-nums text-accent-foreground">
      <span aria-hidden="true">{n}</span><span className="sr-only">{`${n} post`}</span>
    </span>));
  const tabs = [
    { key: "train" as const, label: "Training", badge: count(preview.train?.righe) },
    { key: "test" as const, label: "Test", badge: count(preview.test?.righe) },
  ];
  const testNote = which === "test" ? (preview.golden
    ? `Etichette attese dal golden «${preview.golden.name}»${preview.golden.test_senza_golden ? ` · ${preview.golden.test_senza_golden} post senza golden` : ""}`
    : "Il test non ha etichette: carica un golden per vedere quelle attese") : null;
  return (
    <Card>
      <CardHeader title="Dati completi" description="Tutti i post letti, per controllare testi ed etichette prima di avviare il giro" />
      <CardContent className="space-y-3 py-4">
        <UnderlineTabs value={which} onChange={(k) => { setWhich(k); setPage(0); }} tabs={tabs} ariaLabel="Dati da visualizzare" idPrefix="rdi-dati" />
        <UnderlineTabPanel value={which} idPrefix="rdi-dati" className="space-y-3">
          {testNote && <p className={typography.caption}>{testNote}</p>}
          <div className="grid gap-2 md:grid-cols-[minmax(240px,1fr)_180px_260px]">
            <TextInput aria-label="Cerca nel testo o nell'id" placeholder="Cerca nel testo o nell'id" value={f.q} onChange={(e) => update({ q: e.target.value })} />
            <NativeSelect aria-label="Filtra per sentiment" value={f.sentiment} disabled={!labelled} onChange={(e) => update({ sentiment: e.target.value })}>
              <option value="">Tutti i sentiment</option>
              {["negativo", "positivo", "neutro"].map((s) => <option key={s} value={s}>{s}</option>)}
            </NativeSelect>
            <NativeSelect aria-label="Filtra per topic" value={f.topic} disabled={!labelled} onChange={(e) => update({ topic: e.target.value })}>
              <option value="">Tutti i topic</option>
              <option value={NONE}>Senza topic</option>
              {topics.map((t) => <option key={t} value={t}>{t}</option>)}
            </NativeSelect>
          </div>
          <p className={typography.caption} aria-live="polite">{`${filtered.length} post su ${rows.length}`}</p>
          <div className="overflow-x-auto">
            <table className="w-full table-fixed text-xs">
              <caption className="sr-only">{`${which === "train" ? "Training" : "Test"}: pagina ${cur + 1} di ${pages}`}</caption>
              <thead className={typography.label}><tr>
                <th scope="col" className="w-16 py-1 text-left">id</th><th scope="col" className="text-left">testo</th>
                {labelled && <th scope="col" className="w-28 text-left">{which === "train" ? "sentiment" : "sentiment atteso"}</th>}
                {labelled && <th scope="col" className="w-64 text-left">{which === "train" ? "topic" : "topic attesi"}</th>}
              </tr></thead>
              <tbody className="divide-y">
                {shown.map((r, i) => (
                  <tr key={`${cur}-${i}-${r.id}`} className="align-top">
                    <td className="break-all py-1">{r.id}</td><td className="whitespace-pre-wrap py-1 pr-2">{r.testo}</td>
                    {labelled && <td className="py-1">{sentimentOf(r, which) ?? "—"}</td>}
                    {labelled && <td className="py-1">{topicText(topicsOf(r, which))}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {pages > 1 && (
            <div className="flex items-center justify-end gap-2">
              <Button size="sm" variant="outline" disabled={cur === 0} onClick={() => setPage(cur - 1)}>Precedenti</Button>
              <span className={typography.caption}>{`Pagina ${cur + 1} di ${pages}`}</span>
              <Button size="sm" variant="outline" disabled={cur >= pages - 1} onClick={() => setPage(cur + 1)}>Successivi</Button>
            </div>
          )}
        </UnderlineTabPanel>
      </CardContent>
    </Card>
  );
}
