import { expect, test } from "vitest";
import { describeScope, sameScope } from "./insightScope";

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
