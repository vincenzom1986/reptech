import type { RdiColumns, RdiFiles, RdiKit, RdiPreview, RdiTablePreview, RdiValues } from "@/api";
import { kitFile } from "@/api";

export const RUN_KEYS = ["sentiment_engine", "topic_engine", "llm_model", "llm_topic_names", "embedding_model"];
/** Da dove arrivano i dati del giro: file ricevuti dalla Banca oppure generati qui per provare il percorso. */
export type DataSource = "bank" | "synthetic";
export interface Draft {
  source: DataSource | null;
  train: File | null; test: File | null; taxonomy: File | null; golden: File | null; label: string;
  opts: RdiValues; realData: boolean; trainCols: RdiColumns; testCols: RdiColumns; colsTouched: boolean;
  /** La persona ha confermato la configurazione (predefinita o modificata): senza, il giro non parte. */
  configOk: boolean;
}
export const emptyDraft = (): Draft => ({ source: null, train: null, test: null, taxonomy: null, golden: null, label: "", opts: {},
  realData: false, trainCols: {}, testCols: {}, colsTouched: false, configOk: false });
/** Cambio di un valore della configurazione: la conferma già data non vale più. */
export const changeOption = (d: Draft, k: string, v: string | number | boolean): Draft => ({ ...d, opts: { ...d.opts, [k]: v }, configOk: false });
export function draftFiles(d: Draft): RdiFiles | null {
  return d.train && d.test && d.taxonomy ? { train: d.train, test: d.test, taxonomy: d.taxonomy, golden: d.golden } : null;
}
/** Modifiche del singolo giro: motori, dati reali, colonne scelte a mano (il test ha solo id e testo). */
export function buildOverrides(d: Draft): Record<string, unknown> {
  const o: Record<string, unknown> = { ...d.opts };
  if (d.realData) o.dati_reali = true;
  if (d.colsTouched) { o.train_columns = d.trainCols; o.test_columns = { id: d.testCols.id, text: d.testCols.text }; }
  return o;
}
export const canStart = (d: Draft, p: RdiPreview | null) => !!draftFiles(d) && !!p?.ok && d.configOk;
export function distribution(t: RdiTablePreview | null) {
  const s = Object.entries(t?.sentiment ?? {});
  const tot = s.reduce((a, [, n]) => a + n, 0) || 1;
  return { sentiment: s.sort((a, b) => b[1] - a[1]).map(([k, n]) => [k, n, Math.round((n / tot) * 100)] as [string, number, number]),
           topics: (t?.topic_piu_frequenti ?? []) as [string, number][], none: t?.senza_topic ?? 0 };
}
const AUTO_LABEL = /^(Kit di prova|Dati sintetici) /;
/** Cambio della fonte dei dati: i file dell'altra fonte si tolgono (non si mescolano), «Dati reali» segue la fonte
 *  (acceso per i file della Banca, spento per i sintetici); un nome scritto a mano resta. */
export function switchSource(d: Draft, source: DataSource): Draft {
  if (d.source === source) return d;
  return { ...d, source, train: null, test: null, taxonomy: null, golden: null, realData: source === "bank",
    label: AUTO_LABEL.test(d.label) ? "" : d.label, trainCols: {}, testCols: {}, colsTouched: false };
}
/** Bozza con i file di un kit di prova o di dati sintetici (golden compreso). Un nome scritto a mano resta. */
export function kitDraft(d: Draft, kit: RdiKit, label?: string): Draft {
  const f = (k: keyof RdiKit["files"]) => (kit.files[k] ? kitFile(kit.files[k]!) : null);
  return { ...d, source: "synthetic", realData: false, train: f("train"), test: f("test"), taxonomy: f("taxonomy"), golden: f("golden"),
    label: d.label && !AUTO_LABEL.test(d.label) ? d.label : label ?? `Kit di prova ${kit.variant}`, trainCols: {}, testCols: {}, colsTouched: false };
}
