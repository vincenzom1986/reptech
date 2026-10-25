import { describe, expect, it } from "vitest";
import { toggleOpen } from "./connectionsState";

describe("toggleOpen", () => {
  it("opens the clicked card when none is open", () => expect(toggleOpen(null, "brandwatch")).toBe("brandwatch"));
  it("closes it when the same card is clicked again", () => expect(toggleOpen("brandwatch", "brandwatch")).toBeNull());
  it("switches to another card", () => expect(toggleOpen("brandwatch", "feeds")).toBe("feeds"));
});
