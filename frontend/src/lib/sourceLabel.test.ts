import { expect, test } from "vitest";
import { sourceLabel } from "./sourceLabel";

test("known tools get their display name regardless of case", () => {
  expect(sourceLabel("brandwatch")).toBe("Brandwatch");
  expect(sourceLabel("Apify")).toBe("Apify");
  expect(sourceLabel("RSS")).toBe("RSS");
  expect(sourceLabel("gdelt")).toBe("GDELT");
});

test("unknown or missing tools fall back", () => {
  expect(sourceLabel(null)).toBe("Import file");
  expect(sourceLabel("  ")).toBe("Import file");
  expect(sourceLabel("Talkwalker")).toBe("Talkwalker");
});
