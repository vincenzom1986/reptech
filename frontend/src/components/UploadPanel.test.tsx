import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { UploadPanel } from "./UploadPanel";

const noop = () => {};

describe("UploadPanel", () => {
  it("senza allowBrandwatch mostra anche la scheda Brandwatch", () => {
    const html = renderToStaticMarkup(<UploadPanel projectId={1} onPreview={noop} />);
    expect(html).toContain("Da Brandwatch");
  });
  it("con allowBrandwatch false mostra solo il caricamento da file", () => {
    const html = renderToStaticMarkup(<UploadPanel projectId={1} onPreview={noop} allowBrandwatch={false} />);
    expect(html).not.toContain("Da Brandwatch");
    expect(html).toContain("Trascina qui i file");
  });
});
