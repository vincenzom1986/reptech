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

import { isOutdated, latestImport, outdatedNotice } from "./insightScope";
const OLD_COPY = "Questa analisi è vecchia: è stata generata il 24/10/2026, i dati sono stati aggiornati dopo (fino al 29/10/2026)."
  + " I numeri nel testo possono non corrispondere a quelli sopra. Rigenera per allinearla.";
test("outdatedNotice: a summary without a saved count but older than the data gets the strong warning", () => {
  // the real case: saved on 24/10 before the count was recorded, data now go to 29/10
  const x = { createdAt: "2026-10-24T09:30:00", mentionsSaved: null, mentionsNow: 11507, dataLast: "2026-10-29" };
  expect(isOutdated(x)).toBe(true);
  expect(outdatedNotice(x)).toBe(OLD_COPY);
});
test("outdatedNotice: a different count is enough, and the counts are said", () => {
  expect(outdatedNotice({ createdAt: "2026-10-24T09:30:00", mentionsSaved: 18050, mentionsNow: 11507, dataLast: "2026-10-23" }))
    .toBe("Questa analisi è vecchia: è stata generata il 24/10/2026, i dati sono stati aggiornati dopo (fino al 23/10/2026)."
      + " Era su 18.050 mention, oggi sono 11.507. I numeri nel testo possono non corrispondere a quelli sopra. Rigenera per allinearla.");
});
test("outdatedNotice: an import after the generation is enough (data days unchanged, no count)", () => {
  const x = { createdAt: "2026-10-24T09:30:00", mentionsSaved: undefined, mentionsNow: 11507, dataLast: "2026-10-23", lastImport: "2026-10-25T03:00:00" };
  expect(isOutdated(x)).toBe(true);
  expect(isOutdated({ ...x, lastImport: "2026-10-24T08:00:00" })).toBe(false);
  // without the data range the sentence has no «fino al»
  expect(outdatedNotice({ ...x, dataLast: undefined })).toContain("i dati sono stati aggiornati dopo. I numeri");
});
test("outdatedNotice is null for a summary that matches the data, or without a generation date", () => {
  expect(outdatedNotice({ createdAt: "2026-10-29T18:00:00", mentionsSaved: 11507, mentionsNow: 11507, dataLast: "2026-10-29", lastImport: "2026-10-29T03:00:00" })).toBeNull();
  // same day as the last data day is not «after»
  expect(isOutdated({ createdAt: "2026-10-29T08:00:00", dataLast: "2026-10-29" })).toBe(false);
  expect(isOutdated({ createdAt: null, mentionsSaved: 1, mentionsNow: 2, dataLast: "2026-10-29" })).toBe(false);
  // bad inputs do not fire
  expect(isOutdated({ createdAt: "2026-10-24T09:30:00", dataLast: "abc", lastImport: "boh" })).toBe(false);
});
test("latestImport picks the newest dataset", () => {
  expect(latestImport([{ created_at: "2026-10-20T10:00:00" }, { created_at: "2026-10-26T01:00:00" }, { created_at: "x" }])).toBe("2026-10-26T01:00:00");
  expect(latestImport([])).toBeNull();
  expect(latestImport(null)).toBeNull();
});
