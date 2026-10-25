import { expect, test } from "vitest";
import { inviteErrorMessage } from "./errorText";

test("shows the specific reason the server gave", () => {
  expect(inviteErrorMessage({ status: 409, detail: "Esiste già un invito in attesa per questa e-mail" }))
    .toBe("Esiste già un invito in attesa per questa e-mail");
});
test("explains a permission error", () => {
  expect(inviteErrorMessage({ status: 403 })).toBe("Solo un amministratore può invitare nuovi membri.");
});
test("falls back to a generic line only when nothing more is known", () => {
  expect(inviteErrorMessage(new Error("network"))).toBe("Invito fallito. Riprova.");
  expect(inviteErrorMessage(undefined)).toBe("Invito fallito. Riprova.");
});
