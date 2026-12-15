import { describe, expect, it } from "vitest";
import { isUnavailable } from "./auth";

describe("pagina di cortesia", () => {
  it("scatta solo quando il servizio non risponde", () => {
    expect(isUnavailable(undefined)).toBe(true);      // errore di rete
    expect([502, 503, 504].every(isUnavailable)).toBe(true);
    expect([401, 403, 404, 500].some(isUnavailable)).toBe(false);
  });
});
