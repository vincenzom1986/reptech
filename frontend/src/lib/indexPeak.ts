import { IndexPeak } from "@/api";

const VIS_DRIVER: Record<string, string> = {
  reach: "reach", volume: "volume", audience: "audience", amplification: "condivisioni",
};
const REP_DRIVER: Record<string, string> = {
  positive: "sentiment positivo", negative: "sentiment negativo",
};

function ddmm(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${d}/${m}`;
}

export function indexPeakCaption(peak: IndexPeak | null | undefined, kind: "visibility" | "reputational"): string | null {
  if (!peak) return null;
  const when = ddmm(peak.date);
  const theme = peak.theme ? ` · ${peak.theme}` : "";
  if (kind === "visibility") {
    return `Picco ${when} · trainato da ${VIS_DRIVER[peak.driver] ?? peak.driver}${theme}`;
  }
  return `Giorno critico ${when} · ${REP_DRIVER[peak.driver] ?? peak.driver}${theme}`;
}
