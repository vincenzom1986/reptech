import { formatInt } from "./formatNumber";

const MONTHS = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"];

// Brandwatch pulls are stored as "brandwatch:<query id>:<start>:<end>": a name made for the machine.
const BW_NAME = /^brandwatch:\d+:(\d{4})-(\d{2})-(\d{2}):(\d{4})-(\d{2})-(\d{2})$/;

export function datasetLabel(filename: string, sourceTool: string | null | undefined): string {
  const m = BW_NAME.exec(filename);
  if (!m || (sourceTool ?? "").toLowerCase() !== "brandwatch") return filename;
  const [, y1, m1, d1, y2, m2, d2] = m;
  const from = { y: +y1, m: +m1, d: +d1 };
  const to = { y: +y2, m: +m2, d: +d2 };
  if (from.m < 1 || from.m > 12 || to.m < 1 || to.m > 12) return filename;
  const sameDay = from.y === to.y && from.m === to.m && from.d === to.d;
  if (sameDay) return `Brandwatch · ${to.d} ${MONTHS[to.m - 1]} ${to.y}`;
  if (from.y === to.y && from.m === to.m) return `Brandwatch · ${from.d}–${to.d} ${MONTHS[to.m - 1]} ${to.y}`;
  const left = from.y === to.y ? `${from.d} ${MONTHS[from.m - 1]}` : `${from.d} ${MONTHS[from.m - 1]} ${from.y}`;
  return `Brandwatch · ${left} – ${to.d} ${MONTHS[to.m - 1]} ${to.y}`;
}

export function datasetRowsLabel(rowsOk: number, rowsTotal: number): string {
  if (rowsOk === 0 && rowsTotal === 0) return "nessuna riga importata";
  if (rowsOk === rowsTotal) return `${formatInt(rowsOk)} righe`;
  return `${formatInt(rowsOk)} di ${formatInt(rowsTotal)} righe`;
}
