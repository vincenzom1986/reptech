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

describe("DateFieldIt options (forms outside the lens)", () => {
  it("keeps the given id, links the label with htmlFor and never renders a native date input", () => {
    const html = renderToStaticMarkup(<DateFieldIt id="bw-from" label="Dal" value="2026-10-01" onChange={() => {}}
      labelClassName="flex flex-col text-xs" inputClassName="h-8 w-full" />);
    expect(html).toContain('id="bw-from"');
    expect(html).toContain('for="bw-from"');
    expect(html).toContain('value="01/10/2026"');
    expect(html).toContain('type="text"');
    expect(html).not.toContain('type="date"');
    expect(html).toContain('class="flex flex-col text-xs"');
  });
  it("an error of the form marks the field and points at the message", () => {
    const html = renderToStaticMarkup(<DateFieldIt id="rq-from" label="Dal" value="" onChange={() => {}} invalid describedBy="rq-err" />);
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain('aria-describedby="rq-err"');
    const ok = renderToStaticMarkup(<DateFieldIt id="rq-from" label="Dal" value="" onChange={() => {}} describedBy="rq-err" />);
    expect(ok).not.toContain("aria-invalid");
    expect(ok).not.toContain("aria-describedby");
  });
});
