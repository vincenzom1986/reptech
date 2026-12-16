import type { RdiSummary, RdiTopicScore } from "@/api";
import { Card, CardContent, CardHeader, DataTable, typography, type DataTableColumn } from "@/design-system";
import { num } from "./format";

const LABELS = ["negativo", "neutro", "positivo"];
type Row = { label: string; counts: Record<string, number>; recall: number };

const TOPIC_COLUMNS: DataTableColumn<RdiTopicScore>[] = [
  { key: "topic", header: "Topic", cell: (r) => r.topic },
  { key: "supporto", header: "Post", align: "right", cell: (r) => r.supporto },
  { key: "mancati", header: "Mancati", align: "right", cell: (r) => r.mancati },
  { key: "in_piu", header: "In più", align: "right", cell: (r) => r.in_piu },
  { key: "f1", header: "F1", align: "right", cell: (r) => `${num(r.f1)}%` },
];

function points(t: { punti_cv?: number; stima_prudente?: { punti: number } | null }): string {
  if (typeof t.punti_cv !== "number") return "";
  return `Punti stimati: ${num(t.punti_cv)}${t.stima_prudente ? `, ${num(t.stima_prudente.punti)} con la stima prudente` : ""}.`;
}

/** Dove sbagliano i motori scelti, misurato sui post del training che non avevano visto. I giri vecchi non hanno
 * questi dati: in quel caso non si mostra nulla. */
export function Accuracy({ summary: s }: { summary: RdiSummary }) {
  const sent = s.sentiment?.dettaglio, topics = s.topic_analysis?.dettaglio?.per_topic, runs = s.topic_modeling?.stabilita?.prove;
  const why = s.topic_modeling?.scelta?.testo;
  if (!sent && !topics && !runs?.length && !why) return null;
  const rows: Row[] = sent ? LABELS.map((l) => ({ label: l, counts: sent.confusione[l] ?? {}, recall: sent.per_classe[l]?.recall ?? 0 })) : [];
  const wrong = topics?.filter((t) => t.mancati + t.in_piu > 0) ?? [];
  const columns: DataTableColumn<Row>[] = [
    { key: "label", header: "Etichetta della Banca", cell: (r) => r.label },
    ...LABELS.map((l): DataTableColumn<Row> => ({ key: l, header: `Detto ${l}`, align: "right",
      cell: (r) => <span className={r.label === l ? "font-semibold" : undefined}>{r.counts[l] ?? 0}</span> })),
    { key: "recall", header: "Trovati", align: "right", cell: (r) => `${num(r.recall)}%` },
  ];
  return (
    <Card>
      <CardHeader title="Dove sbagliano i modelli" description="Misurato sui post del training, giudicati senza averli già visti" />
      <CardContent className="space-y-6 py-4">
        {sent && <section className="space-y-2">
          <h4 className="text-sm font-medium">Sentiment</h4>
          <p className={typography.caption}>{points(s.sentiment)}</p>
          <DataTable columns={columns} rows={rows} rowKey={(r) => r.label} />
        </section>}
        {topics && <section className="space-y-2">
          <h4 className="text-sm font-medium">Topic con almeno un errore</h4>
          <p className={typography.caption}>{`${points(s.topic_analysis)} ${topics.length - wrong.length} topic su ${topics.length} senza errori.`.trim()}</p>
          {wrong.length > 0 && <DataTable columns={TOPIC_COLUMNS} rows={wrong} rowKey={(r) => r.topic} />}
        </section>}
        {why && <section className="space-y-1">
          <h4 className="text-sm font-medium">Perché questo metodo per il topic modeling</h4>
          <p className={typography.caption}>{why}</p>
        </section>}
        {!!runs?.length && <section className="space-y-1">
          <h4 className="text-sm font-medium">Stabilità del topic modeling</h4>
          <p className={typography.caption}>{`Il giro ha trovato ${s.topic_modeling.numero_topic ?? "—"} gruppi. Rifacendo i gruppi con altri seed: ${runs.map((r) =>
            `${r.topic} gruppi${r.ari === null ? "" : ` (accordo ${num(r.ari)} su 1)`}`).join("; ")}.`}</p>
        </section>}
      </CardContent>
    </Card>
  );
}
