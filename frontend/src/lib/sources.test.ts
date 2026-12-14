import { describe, expect, it } from "vitest";
import { SOURCE_CHOICES, describeSource, isApify, sourcePayload } from "./sources";

describe("sources", () => {
  it("offre RSS, GDELT e i sei social Apify, questi ultimi giornalieri", () => {
    expect(SOURCE_CHOICES.map((c) => c.value)).toEqual([
      "rss", "gdelt", "apify:tiktok", "apify:instagram", "apify:facebook", "apify:x", "apify:linkedin", "apify:reddit"]);
    expect(SOURCE_CHOICES.filter((c) => isApify(c.value)).every((c) => c.interval === 1440)).toBe(true);
  });

  it("costruisce il payload per tipo", () => {
    expect(sourcePayload("apify:x", " banca aurora ", "", 1440, 20)).toEqual({
      kind: "apify", name: "X / Twitter: banca aurora", interval_minutes: 1440,
      config: { preset: "x", query: "banca aurora", max_items: 20 } });
    expect(sourcePayload("gdelt", "aurora", "Mia", 60, 20)).toEqual({
      kind: "gdelt", name: "Mia", interval_minutes: 60, config: { query: "aurora", language: "it", timespan: "1d" } });
    expect(sourcePayload("rss", "https://q.it/f.xml", "", 60, 20).config).toEqual({ url: "https://q.it/f.xml" });
  });

  it("descrive le fonti salvate", () => {
    expect(describeSource({ kind: "apify", config: { preset: "reddit", query: "aurora", max_items: 20 } }))
      .toBe("Reddit · «aurora» · max 20");
    expect(describeSource({ kind: "apify", config: { preset: "custom", actor: "u~a", max_items: 5 } })).toBe("attore u~a · max 5");
    expect(describeSource({ kind: "rss", config: { url: "https://q.it/f.xml" } })).toBe("https://q.it/f.xml");
  });
});
