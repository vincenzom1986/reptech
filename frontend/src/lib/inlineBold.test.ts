import { expect, test } from "vitest";
import { splitBold } from "./inlineBold";

test("splits **bold** markers into plain and bold parts", () => {
  expect(splitBold("**X**: 145 positivi, **Instagram**: 3")).toEqual([
    { text: "X", bold: true }, { text: ": 145 positivi, ", bold: false },
    { text: "Instagram", bold: true }, { text: ": 3", bold: false },
  ]);
});
test("leaves text without markers untouched", () => {
  expect(splitBold("niente da evidenziare")).toEqual([{ text: "niente da evidenziare", bold: false }]);
});
test("ignores an unmatched marker instead of swallowing the text", () => {
  expect(splitBold("costa **molto")).toEqual([{ text: "costa **molto", bold: false }]);
});
test("returns nothing for an empty string", () => {
  expect(splitBold("")).toEqual([]);
});
