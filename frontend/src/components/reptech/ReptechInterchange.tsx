import { useEffect, useState } from "react";
import { FileSpreadsheet, FileText } from "lucide-react";
import { indicatorFileUrl, listIndicatorMonths } from "@/api";
import { periodLabel } from "@/lib/reptechFormat";
import { DictionaryPanel } from "./DictionaryPanel";
import { Panel } from "./widgets";

const FLOWS = [
  { kind: "social" as const, title: "Indicatori social media e interazioni digitali", hint: "Requisiti del §4.2: post, interlocuzioni, reiterazioni, risposte degli enti, popolarità, sentiment e topic, per ente vigilato e per il sistema." },
  { kind: "news" as const, title: "Indicatori news database", hint: "Requisiti del §4.3: articoli, articoli su tematiche di tutela, sentiment, topic più diffusi e anomalie, per ente vigilato e per il sistema." },
];

/** Sezione "Interscambio Flussi" (RF-WEB-INTER-OBB-001…004): solo RepTech Supervisor.
 *  `part` = upload dei dizionari o download dei file mensili (lo sceglie il menu). */
export function ReptechInterchange({ projectId, part, onChanged }: { projectId: number; part: "upload" | "download"; onChanged?: () => void }) {
  const [months, setMonths] = useState<string[]>([]);
  const [month, setMonth] = useState("");
  useEffect(() => {
    listIndicatorMonths(projectId).then((r) => { setMonths(r.months); setMonth(r.current); }).catch(() => setMonths([]));
  }, [projectId]);
  return (
    <div className="space-y-6">
      {part === "upload" && <section className="space-y-3">
        <h3 className="text-base font-semibold">Caricamento dizionari</h3>
        <div className="grid gap-4 xl:grid-cols-2">
          <DictionaryPanel projectId={projectId} kind="enti" onChanged={onChanged} />
          <DictionaryPanel projectId={projectId} kind="tematico" onChanged={onChanged} />
        </div>
      </section>}
      {part === "download" && <section className="space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <h3 className="text-base font-semibold">Scarico file mensili</h3>
          <label className="flex items-center gap-1 text-xs text-muted-foreground">Mese
            <select aria-label="Mese degli indicatori" className="h-8 rounded-md border bg-background px-2 text-sm text-foreground"
              value={month} onChange={(e) => setMonth(e.target.value)}>
              {months.map((m) => <option key={m} value={m}>{periodLabel(m)}</option>)}
            </select>
          </label>
        </div>
        <div className="grid gap-4 xl:grid-cols-2">
          {FLOWS.map((f) => (
            <Panel key={f.kind} title={f.title} hint={f.hint}>
              {!month ? <p className="text-sm text-muted-foreground">Caricamento…</p> : (
                <ul className="space-y-2 text-sm">
                  <li><a className="inline-flex items-center gap-1.5 text-primary underline underline-offset-2" href={indicatorFileUrl(projectId, f.kind, month, "xlsx")}>
                    <FileSpreadsheet className="h-4 w-4" /> reptech_indicatori_{f.kind}_{month}.xlsx</a>
                    <span className="ml-2 text-xs text-muted-foreground">indicatori + legenda + informazioni di produzione</span></li>
                  <li><a className="inline-flex items-center gap-1.5 text-primary underline underline-offset-2" href={indicatorFileUrl(projectId, f.kind, month, "csv")}>
                    <FileText className="h-4 w-4" /> reptech_indicatori_{f.kind}_{month}.csv</a>
                    <span className="ml-2 text-xs text-muted-foreground">UTF-8, separatore ";"</span></li>
                </ul>
              )}
            </Panel>
          ))}
        </div>
        <p className="text-xs text-muted-foreground">Una riga per ente vigilato del Dizionario Enti più la riga SISTEMA; i valori coincidono con quelli della dashboard e riportano le versioni dei modelli usati.</p>
      </section>}
    </div>
  );
}
