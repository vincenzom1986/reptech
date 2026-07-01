import { expect, test } from "vitest";
import { sentimentColor } from "./sentimentColor";

test("sentimentColor maps score to sentiment CSS vars", () => {
  expect(sentimentColor(null)).toContain("muted-foreground");
  expect(sentimentColor(0.5)).toContain("--pos");
  expect(sentimentColor(-0.5)).toContain("--neg");
  expect(sentimentColor(0)).toContain("--neu");
  expect(sentimentColor(0.15)).toContain("--neu");  // boundary: non > 0.15
});
