import { describe, expect, it } from "vitest";
import { UNKNOWN_LABEL, buildMentionsParams, describePostsFilter, isHttpUrl, interactionsOf } from "./postsQuery";

describe("buildMentionsParams", () => {
  it("always sends spam/duplicate flags explicitly so the total matches the widget", () => {
    const p = buildMentionsParams({}, {}, { limit: 25, offset: 0 });
    expect(p.get("exclude_spam")).toBe("true");
    expect(p.get("exclude_duplicates")).toBe("true");
    expect(p.get("limit")).toBe("25");
    expect(p.get("offset")).toBe("0");
  });

  it("carries the global filters and lets the widget channel win", () => {
    const g = { from: "2026-03-01", to: "2026-03-31", channel: "tw", brand: "ADM", exclude_spam: false, exclude_duplicates: true };
    const p = buildMentionsParams({ channel: "ig", sentiment: "neg" }, g, { limit: 25, offset: 50 });
    expect(p.get("from")).toBe("2026-03-01");
    expect(p.get("to")).toBe("2026-03-31");
    expect(p.get("brand")).toBe("ADM");
    expect(p.get("channel")).toBe("ig");
    expect(p.get("sentiment")).toBe("neg");
    expect(p.get("exclude_spam")).toBe("false");
    expect(p.get("offset")).toBe("50");
  });

  it("falls back to the global channel and trims the free text", () => {
    const p = buildMentionsParams({ q: "  #casino " }, { channel: "tw" }, { limit: 10, offset: 0 });
    expect(p.get("channel")).toBe("tw");
    expect(p.get("q")).toBe("#casino");
  });

  it("only sets order when it is not the default", () => {
    expect(buildMentionsParams({ order: "interactions" }, {}, { limit: 1, offset: 0 }).get("order")).toBe("interactions");
    expect(buildMentionsParams({ order: "date" }, {}, { limit: 1, offset: 0 }).has("order")).toBe(false);
  });
});

describe("describePostsFilter", () => {
  it("names every active filter in Italian", () => {
    expect(describePostsFilter({})).toBe("Tutti i post");
    expect(describePostsFilter({ channel: "Instagram", sentiment: "neg" })).toBe("Canale Instagram · sentiment negativo");
    expect(describePostsFilter({ author: "@a", order: "interactions" })).toBe("Autore @a · più interagiti");
    expect(describePostsFilter({ domain: "x.com" })).toBe("Dominio x.com");
    expect(describePostsFilter({ q: "casino" })).toBe("Testo contiene «casino»");
    expect(describePostsFilter({ channel: UNKNOWN_LABEL })).toBe("Canale non indicato");
  });
});

describe("helpers", () => {
  it("accepts only http(s) links", () => {
    expect(isHttpUrl("https://x.com/a")).toBe(true);
    expect(isHttpUrl("javascript:alert(1)")).toBe(false);
    expect(isHttpUrl(null)).toBe(false);
  });

  it("sums likes/comments/shares and falls back to engagement like the dashboard", () => {
    expect(interactionsOf({ likes: 3, comments: 2, shares: null, engagement: 99 })).toBe(5);
    expect(interactionsOf({ likes: null, comments: null, shares: null, engagement: 7 })).toBe(7);
    expect(interactionsOf({ likes: null, comments: null, shares: null, engagement: null })).toBe(0);
  });
});
