import { describe, it, expect } from "vitest";
import { postTypeLabel } from "./postTypeLabel";

describe("postTypeLabel", () => {
  it("maps known post types to Italian labels", () => {
    expect(postTypeLabel("post")).toBe("Post originale");
    expect(postTypeLabel("reply")).toBe("Reply/commento");
    expect(postTypeLabel("repost")).toBe("Repost/share");
    expect(postTypeLabel("news")).toBe("News/articolo");
    expect(postTypeLabel("unknown")).toBe("Altro");
  });
  it("echoes an unmapped type", () => {
    expect(postTypeLabel("xyz")).toBe("xyz");
  });
});
