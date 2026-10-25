import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ConnectBanner } from "./ConnectBanner";

describe("ConnectBanner", () => {
  it("rimanda a Collegamenti", () => {
    const html = renderToStaticMarkup(<ConnectBanner onGo={() => {}} />);
    expect(html).toContain("Vai a Collegamenti");
    expect(html).toContain("Vuoi collegare una fonte");
  });
});
