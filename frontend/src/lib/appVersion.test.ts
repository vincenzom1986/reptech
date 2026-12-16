import { describe, expect, it } from "vitest";
import { entryScript, isOutdated } from "./appVersion";

const page = (hash: string) => `<!doctype html><script type="module" crossorigin src="/assets/index-${hash}.js"></script>`;

describe("versione dell'app", () => {
  it("legge il file principale dalla pagina", () => {
    expect(entryScript(page("BYUjs1y-"))).toBe("/assets/index-BYUjs1y-.js");
    expect(entryScript('<script type="module" src="/src/main.tsx"></script>')).toBeNull();
  });
  it("avvisa solo quando la versione servita è diversa", () => {
    const a = entryScript(page("aaa")), b = entryScript(page("bbb"));
    expect(isOutdated(a, b)).toBe(true);
    expect(isOutdated(a, a)).toBe(false);
    expect(isOutdated(null, b)).toBe(false);
    expect(isOutdated(a, null)).toBe(false);
  });
});
