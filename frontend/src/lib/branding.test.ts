import { expect, test } from "vitest";
import { splitBrand } from "./branding";

test("splitBrand", () => {
  expect(splitBrand("Research.Insight")).toEqual(["Research", ".Insight"]);
  expect(splitBrand("RepTech")).toEqual(["RepTech", ""]);
  expect(splitBrand(".x")).toEqual([".x", ""]);
  expect(splitBrand("x.")).toEqual(["x.", ""]);
});
