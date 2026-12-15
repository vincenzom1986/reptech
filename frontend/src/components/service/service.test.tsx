import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { NoticeList } from "./MaintenanceBanner";

const notice = { id: 1, starts_at: "2026-12-17T21:00:00Z", ends_at: "2026-12-17T23:00:00Z", message: "Aggiornamento del database.",
  state: "programmato" as const, created_by: null, created_at: null, emailed_at: null, emailed_to: 0, advance_hours: 30 };

describe("fascia degli avvisi di manutenzione", () => {
  it("non occupa spazio senza avvisi", () => {
    expect(renderToStaticMarkup(<NoticeList notices={[]} />)).toBe("");
  });
  it("mostra data e ora di inizio e di fine e il testo aggiuntivo, annunciati come stato", () => {
    const html = renderToStaticMarkup(<NoticeList notices={[notice]} />);
    expect(html).toContain('role="status"');
    expect(html).toContain("dal 17/12/2026 alle 22:00 al 18/12/2026 alle 00:00");
    expect(html).toContain("Aggiornamento del database.");
  });
});
