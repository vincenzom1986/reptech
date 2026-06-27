import { IndexExtreme } from "@/api";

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

function driverLabel(extreme: IndexExtreme, kind: "visibility" | "reputational"): string {
  const map = kind === "visibility" ? VIS_DRIVER : REP_DRIVER;
  return map[extreme.driver] ?? extreme.driver;
}

export function indexPeakCaption(extreme: IndexExtreme | null | undefined, kind: "visibility" | "reputational"): string | null {
  if (!extreme) return null;
  const when = ddmm(extreme.date);
  const theme = extreme.theme ? ` · ${extreme.theme}` : "";
  if (kind === "visibility") return `Picco ${when} · trainato da ${driverLabel(extreme, kind)}${theme}`;
  return `Giorno critico ${when} · ${driverLabel(extreme, kind)}${theme}`;
}

export function indexExtremeTip(extreme: IndexExtreme, kind: "visibility" | "reputational"): string {
  const theme = extreme.theme ? ` · ${extreme.theme}` : "";
  const prefix = kind === "visibility" ? `trainato da ${driverLabel(extreme, kind)}` : driverLabel(extreme, kind);
  return `${prefix}${theme}`;
}
