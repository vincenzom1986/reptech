import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { DateFieldIt } from "./DateFieldIt";

describe("DateFieldIt", () => {
  it("mostra la data in formato italiano con label e placeholder", () => {
    const html = renderToStaticMarkup(<DateFieldIt label="Dal" value="2026-10-14" onChange={() => {}} />);
    expect(html).toContain('value="14/10/2026"');
    expect(html).toContain('placeholder="gg/mm/aaaa"');
    expect(html).toContain("Dal");
    expect(html).toContain("<label");
    expect(html).not.toContain('role="alert"');
  });
});
