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
