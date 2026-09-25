import { useEffect, useState } from "react";
import { FileDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ReportFormat, ReportKind, ReptechFilters, ReptechFiltersMeta, downloadReptechReport, getReptechFiltersMeta } from "@/api";
import { saveBlob } from "@/lib/reptechFormat";
import { Panel } from "./widgets";

const FORMATS: { id: ReportFormat; label: string }[] = [{ id: "pdf", label: "PDF" }, { id: "xlsx", label: "Excel" }, { id: "csv", label: "CSV" }];

/** Bottoni di scarico PDF/XLSX/CSV di un report; gli errori del server (es. ente mancante) restano visibili. */
export function ReportButtons({ projectId, kind, filters, params, disabled }: {
  projectId: number; kind: ReportKind; filters: ReptechFilters; params?: { entity?: string; year?: number; topic?: string }; disabled?: boolean;
}) {
  const [busy, setBusy] = useState<ReportFormat | null>(null);
  const [error, setError] = useState<string | null>(null);
  const get = async (fmt: ReportFormat) => {
    setBusy(fmt); setError(null);
    try {
      const { blob, name } = await downloadReptechReport(projectId, kind, fmt, filters, params);
      saveBlob(blob, name);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap gap-2">
        {FORMATS.map((f) => (
          <Button key={f.id} size="sm" variant="outline" className="gap-1" disabled={disabled || busy !== null} onClick={() => get(f.id)}>
            <FileDown className="h-3.5 w-3.5" /> {busy === f.id ? "Preparazione…" : f.label}
          </Button>
        ))}
      </div>
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}

const SELECT = "h-8 rounded-md border bg-background px-2 text-sm";

/** Sezione "Reportistica" (RF-WEB-DASH-GEN-OBB-004): quattro report, esportabili in PDF, XLSX e CSV. */
export function ReptechReports({ projectId, filters }: { projectId: number; filters: ReptechFilters }) {
  const [meta, setMeta] = useState<ReptechFiltersMeta | null>(null);
  const [entity, setEntity] = useState("");
  const [year, setYear] = useState("");
  const [topic, setTopic] = useState("");
  useEffect(() => {
    getReptechFiltersMeta(projectId).then((m) => {
      setMeta(m);
      setEntity((e) => e || m.entities[0]?.key || "");
      setYear((y) => y || m.years[m.years.length - 1] || String(new Date().getFullYear()));
    }).catch(() => setMeta(null));
  }, [projectId]);
  const names = meta?.topic_names ?? {};
  const scope = filters.period ? `Periodo selezionato: ${filters.period}.` : "Nessun periodo selezionato: tutto lo storico disponibile.";
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        I report usano i filtri impostati sopra (ente, categoria, fonte, lingua, modello…) e gli stessi calcoli della dashboard.
        Il PDF segue il modello di impaginazione configurato per la Banca.
      </p>
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Report annuale per ente vigilato" hint="Social, news, esito delle interlocuzioni, ambiti di tutela, dati della Banca per l'anno e i due precedenti, ottile di posizionamento e contenuti più negativi.">
          <div className="space-y-3">
            <div className="flex flex-wrap gap-2">
              <select aria-label="Ente del report" className={SELECT} value={entity} onChange={(e) => setEntity(e.target.value)}>
                {(meta?.entities ?? []).map((e) => <option key={e.key} value={e.key}>{e.name}</option>)}
              </select>
              <select aria-label="Anno del report" className={SELECT} value={year} onChange={(e) => setYear(e.target.value)}>
                {(meta?.years.length ? meta.years : [year]).map((y) => <option key={y} value={y}>{y}</option>)}
              </select>
            </div>
            <ReportButtons projectId={projectId} kind="ente" filters={{ ...filters, period: undefined }}
              params={{ entity, year: year ? Number(year) : undefined }} disabled={!entity} />
            <p className="text-xs text-muted-foreground">L'anno sostituisce il filtro di periodo.</p>
          </div>
        </Panel>
        <Panel title="Report tematico" hint="Principali fenomeni: ambiti di tutela del Dizionario Tematico (volumi, interlocuzioni, articoli, sentiment, enti più coinvolti, andamento) e topic generali; oppure il dettaglio di un solo ambito.">
          <div className="space-y-3">
            <select aria-label="Ambito del report" className={SELECT} value={topic} onChange={(e) => setTopic(e.target.value)}>
              <option value="">Tutti i principali fenomeni</option>
              {(meta?.topics ?? []).map((t) => <option key={t} value={t}>{names[t] ?? t}</option>)}
            </select>
            <ReportButtons projectId={projectId} kind="tematico" filters={filters} params={{ topic: topic || undefined }} />
            <p className="text-xs text-muted-foreground">{scope}</p>
          </div>
        </Panel>
        <Panel title="Report periodico sull'andamento degli indicatori" hint="Indicatori social e news mese per mese, indicatori per ente (risposte, esito, tempi) e anomalie degli articoli nel periodo.">
          <div className="space-y-3">
            <ReportButtons projectId={projectId} kind="periodico" filters={filters} />
            <p className="text-xs text-muted-foreground">{scope} Scegli un anno o un mese nella barra dei filtri.</p>
          </div>
        </Panel>
        <Panel title="Enti per interlocuzioni e articoli negativi" hint="Elenco degli enti vigilati ordinato per volume di interlocuzioni e, in un secondo elenco, per numero di articoli con sentiment negativo.">
          <div className="space-y-3">
            <ReportButtons projectId={projectId} kind="classifica" filters={filters} />
            <p className="text-xs text-muted-foreground">{scope}</p>
          </div>
        </Panel>
      </div>
    </div>
  );
}
