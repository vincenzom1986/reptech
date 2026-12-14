import type { RdiColumns, RdiFiles, RdiKit, RdiPreview, RdiTablePreview, RdiValues } from "@/api";
import { kitFile } from "@/api";

export const RUN_KEYS = ["sentiment_engine", "topic_engine", "llm_model", "llm_topic_names", "embedding_model"];
export interface Draft {
  train: File | null; test: File | null; taxonomy: File | null; golden: File | null; label: string;
  opts: RdiValues; realData: boolean; trainCols: RdiColumns; testCols: RdiColumns; colsTouched: boolean;
}
export const emptyDraft = (): Draft => ({ train: null, test: null, taxonomy: null, golden: null, label: "", opts: {},
  realData: false, trainCols: {}, testCols: {}, colsTouched: false });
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
export const canStart = (d: Draft, p: RdiPreview | null) => !!draftFiles(d) && !!p?.ok;
export function distribution(t: RdiTablePreview | null) {
  const s = Object.entries(t?.sentiment ?? {});
  const tot = s.reduce((a, [, n]) => a + n, 0) || 1;
  return { sentiment: s.sort((a, b) => b[1] - a[1]).map(([k, n]) => [k, n, Math.round((n / tot) * 100)] as [string, number, number]),
           topics: (t?.topic_piu_frequenti ?? []) as [string, number][], none: t?.senza_topic ?? 0 };
}
const AUTO_LABEL = /^(Kit di prova|Dati sintetici) /;
/** Bozza con i file di un kit di prova o di dati sintetici (golden compreso). Un nome scritto a mano resta. */
export function kitDraft(d: Draft, kit: RdiKit, label?: string): Draft {
  const f = (k: keyof RdiKit["files"]) => (kit.files[k] ? kitFile(kit.files[k]!) : null);
  return { ...d, train: f("train"), test: f("test"), taxonomy: f("taxonomy"), golden: f("golden"),
    label: d.label && !AUTO_LABEL.test(d.label) ? d.label : label ?? `Kit di prova ${kit.variant}`, trainCols: {}, testCols: {}, colsTouched: false };
}
