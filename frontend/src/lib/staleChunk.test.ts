import { describe, expect, it } from "vitest";
import { shouldReloadForStaleChunk } from "./staleChunk";

describe("shouldReloadForStaleChunk", () => {
  it("ricarica se non l'ha mai fatto", () => {
    expect(shouldReloadForStaleChunk(null, 1_000_000)).toBe(true);
  });
  it("non ricarica in loop: una volta al minuto al massimo", () => {
    expect(shouldReloadForStaleChunk("999000", 1_000_000)).toBe(false);
    expect(shouldReloadForStaleChunk("900000", 1_000_000)).toBe(true);
  });
  it("valore illeggibile = mai ricaricato", () => {
    expect(shouldReloadForStaleChunk("abc", 1_000_000)).toBe(true);
  });
});
