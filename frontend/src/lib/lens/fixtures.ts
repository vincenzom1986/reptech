import type { LensRow } from "./types";

let seq = 0;
/** small LensRow factory for tests */
export function row(o: Partial<LensRow> = {}): LensRow {
  seq++;
  return { id: seq, d: "2026-09-10", p: "Instagram", s: "neutral", t: [], pr: [], a: "", ak: "", r: 0, i: 0, dom: "", reply: false, tu: "", ow: "", media: false, u: "", ...o };
}
