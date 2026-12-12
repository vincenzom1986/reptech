import { describe, expect, it } from "vitest";
import type { RdiCase } from "@/api";
import { afterConfirm, nextCase } from "./reviewKeys";
import { casePosition } from "./ReviewStep";
import { sentimentCase } from "./testFixtures";

/** Coda [A, B, A, C]: l'id «A» compare due volte, gli indici (posizione nel test) sono unici. */
const Q: RdiCase[] = [sentimentCase({ index: 10, post_id: "A" }), sentimentCase({ index: 11, post_id: "B" }),
  sentimentCase({ index: 12, post_id: "A" }), sentimentCase({ index: 13, post_id: "C" })];
const decided = { value: "negativo", confirmed_model: false, note: null, decided_by: null, created_at: null };

describe("id dei post ripetuti: navigazione per indice", () => {
  it("avanti e indietro raggiungono tutti i casi, compresa C dopo la seconda A", () => {
    const fwd: (number | null)[] = [10];
    for (let i = 0; i < 4; i++) fwd.push(nextCase(Q, fwd[fwd.length - 1], 1));
    expect(fwd).toEqual([10, 11, 12, 13, 13]);                          // all'ultima estremità resta su C
    const back: (number | null)[] = [13];
    for (let i = 0; i < 4; i++) back.push(nextCase(Q, back[back.length - 1], -1));
    expect(back).toEqual([13, 12, 11, 10, 10]);                         // alla prima estremità resta su A
    expect(nextCase([], 10, 1)).toBeNull();
    expect(nextCase(Q, 99, 1)).toBe(10);                                // indice non in coda: dal primo
  });
  it("posizione della seconda A: 3 di 4", () => {
    expect(casePosition(Q, 12)).toEqual([3, 4]);
    expect(casePosition(Q, 10)).toEqual([1, 4]);
    expect(casePosition(Q, 13)).toEqual([4, 4]);
    expect(casePosition(Q, null)).toBeNull();
  });
  it("dopo la conferma di A (decisione per id: entrambe le A rivedute) si passa a B, poi a C, poi fine", () => {
    const aDone = Q.map((c) => (c.post_id === "A" ? { ...c, decision: decided } : c));
    expect(afterConfirm(aDone, 10)).toBe(11);
    expect(afterConfirm(aDone, 12)).toBe(13);
    const onlyC = aDone.map((c) => (c.post_id === "B" ? { ...c, decision: decided } : c));
    expect(afterConfirm(onlyC, 11)).toBe(13);
    expect(afterConfirm(onlyC.map((c) => ({ ...c, decision: decided })), 13)).toBeNull();
    expect(afterConfirm(Q, 13)).toBe(10);                               // dall'ultima si riparte dall'inizio
  });
});
