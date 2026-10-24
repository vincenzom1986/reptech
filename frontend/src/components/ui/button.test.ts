import { describe, expect, it } from "vitest";
import { buttonVariants } from "./button";

describe("buttonVariants", () => {
  it("outline sets its own text color, so it stays readable inside dark containers", () => {
    expect(buttonVariants({ variant: "outline" })).toContain("text-foreground");
  });
});
