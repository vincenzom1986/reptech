import { expect, test } from "vitest";
import { describeScope, sameScope, staleNotice, generatedLabel } from "./insightScope";

test("no period and no channel reads as the whole data set", () => {
  expect(describeScope(null)).toBe("tutto il periodo dei dati");
  expect(describeScope({})).toBe("tutto il periodo dei dati");
});
test("describes period, channel and brand in Italian", () => {
  expect(describeScope({ from: "2026-10-01", to: "2026-10-20", channel: "Twitter", brand: "ADM" }))
    .toBe("dal 01/10/2026 al 20/10/2026 · canale Twitter · brand ADM");
});
test("handles a period open on one side", () => {
  expect(describeScope({ from: "2026-10-01" })).toBe("dal 01/10/2026");
  expect(describeScope({ to: "2026-10-20" })).toBe("fino al 20/10/2026");
});
test("empty strings count as not set when comparing scopes", () => {
  expect(sameScope({ from: "", channel: undefined }, null)).toBe(true);
  expect(sameScope({ from: "2026-10-01" }, {})).toBe(false);
  expect(sameScope({ channel: "X", brand: "ADM" }, { channel: "X", brand: "ADM", exclude_spam: false })).toBe(true);
});
test("period range is shown as gg/mm/aaaa", () => {
  expect(describeScope({ from: "2026-10-01", to: "2026-10-23" })).toBe("dal 01/10/2026 al 23/10/2026");
});
test("staleNotice warns when the saved scope differs from the active one", () => {
  expect(staleNotice({ from: "2026-10-01", to: "2026-10-23" }, { from: "2026-09-01", to: "2026-09-30" }))
    .toBe("Generata per un altro periodo (dal 01/10/2026 al 23/10/2026): premi Rigenera per aggiornarla");
  expect(staleNotice(null, { channel: "X" }))
    .toBe("Generata per un altro periodo (tutto il periodo dei dati): premi Rigenera per aggiornarla");
});
test("staleNotice is null when scopes coincide", () => {
  expect(staleNotice({ from: "2026-10-01" }, { from: "2026-10-01", channel: "" })).toBeNull();
  expect(staleNotice(null, {})).toBeNull();
});
test("generatedLabel combines date and scope", () => {
  expect(generatedLabel("2026-10-24T09:30:00", { from: "2026-10-01", to: "2026-10-23" }))
    .toBe("Generata il 24/10/2026 · dal 01/10/2026 al 23/10/2026");
  expect(generatedLabel(null, null)).toBe("Generata per: tutto il periodo dei dati");
});

test("staleNotice: «Tutto» over the same data is the same scope as a summary saved without a period", () => {
  const range = { first: "2026-10-01", last: "2026-10-23" };
  // the workspace always sends an explicit from/to equal to the whole dataset; an old summary was saved with {}
  expect(staleNotice({}, { from: "2026-10-01", to: "2026-10-23" }, range)).toBeNull();
  expect(staleNotice({ from: "2026-10-01", to: "2026-10-23" }, {}, range)).toBeNull();
  // a real sub-period is still different
  expect(staleNotice({}, { from: "2026-10-10", to: "2026-10-23" }, range))
    .toBe("Generata per un altro periodo (tutto il periodo dei dati): premi Rigenera per aggiornarla");
  // without a known range the behaviour is unchanged
  expect(staleNotice({}, { from: "2026-10-01", to: "2026-10-23" })).not.toBeNull();
});

import { dataChangedNotice } from "./insightScope";
test("dataChangedNotice says how many mentions the summary was made on when the data changed", () => {
  expect(dataChangedNotice(18050, 18624))
    .toBe("Generata su 18.050 mention, oggi sono 18.624: premi Rigenera per aggiornarla.");
  expect(dataChangedNotice(18624, 18050))
    .toBe("Generata su 18.624 mention, oggi sono 18.050: premi Rigenera per aggiornarla.");
});
test("dataChangedNotice is null when the count did not change", () => {
  expect(dataChangedNotice(10, 10)).toBeNull();
});
test("dataChangedNotice is honest about summaries saved before the count was recorded", () => {
  expect(dataChangedNotice(null, 18624))
    .toBe("Generata prima che registrassimo su quante mention: non posso dirti se è aggiornata. Premi Rigenera per essere sicuro.");
  expect(dataChangedNotice(undefined, undefined)).toBeNull();
});
test("generatedLabel adds the mention count when known", () => {
  expect(generatedLabel("2026-10-24T09:30:00", null, 18050))
    .toBe("Generata il 24/10/2026 · tutto il periodo dei dati · su 18.050 mention");
});
