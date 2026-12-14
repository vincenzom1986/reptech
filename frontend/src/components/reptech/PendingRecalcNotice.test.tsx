import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { PendingRecalcReason } from "@/api";
import { PendingRecalcNotice } from "./PendingRecalcNotice";

describe("PendingRecalcNotice", () => {
  it("mostra l'etichetta del motivo «valutazioni» così come arriva dall'API (D5)", () => {
    const valutazioni: PendingRecalcReason = { id: "valutazioni", label: "3 valutazioni per ente da fare" };
    const html = renderToStaticMarkup(<PendingRecalcNotice reasons={[{ id: "regole", label: "regole del motore aggiornate" }, valutazioni]} />);
    expect(html).toContain("Dati da ricalcolare: regole del motore aggiornate, 3 valutazioni per ente da fare.");
  });
});
