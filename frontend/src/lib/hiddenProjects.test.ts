import { describe, expect, it } from "vitest";
import { defaultHidden, parseHidden } from "./hiddenProjects";

describe("hiddenProjects", () => {
  it("parses stored ids and ignores garbage", () => {
    expect(parseHidden(null)).toBeNull();
    expect(parseHidden("[1,2]")).toEqual([1, 2]);
    expect(parseHidden("nope")).toBeNull();
    expect(parseHidden('{"a":1}')).toBeNull();
  });
  it("first run keeps only Brandwatch visible", () => {
    const ps = [{ id: 50, name: "Test01" }, { id: 91, name: "Brandwatch" }, { id: 88, name: "x" }];
    expect(defaultHidden(ps)).toEqual([50, 88]);
  });
  it("hides nothing without a Brandwatch project or with a single project", () => {
    expect(defaultHidden([{ id: 1, name: "A" }, { id: 2, name: "B" }])).toEqual([]);
    expect(defaultHidden([{ id: 91, name: "Brandwatch" }])).toEqual([]);
  });
});
