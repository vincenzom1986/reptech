import { describe, expect, it } from "vitest";
import { auditDetailText } from "./auditFormat";

describe("auditDetailText", () => {
  it("traduce chiavi e valori noti", () => {
    expect(auditDetailText({ project_id: 2, apply_now: true, status: "valid" })).toBe("progetto: 2 · applica subito: sì · stato: valido");
    expect(auditDetailText({ member: "a@b.it", from: "member", to: "admin" })).toBe("utente: a@b.it · da: membro · a: amministratore");
  });
  it("lascia com'è ciò che non conosce", () => {
    expect(auditDetailText({ nuovo: "x", rule: { min: 2 } })).toBe('nuovo: x · regola: {"min":2}');
    expect(auditDetailText(null)).toBe("");
  });
});
