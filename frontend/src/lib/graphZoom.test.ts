import { expect, test } from "vitest";
import { zoomAt } from "./graphZoom";

test("zoomAt keeps the point under the cursor fixed", () => {
  const out = zoomAt({ k: 1, tx: 0, ty: 0 }, 2, 100, 100);
  expect(out).toEqual({ k: 2, tx: -100, ty: -100 });
  // il punto (100,100) resta fisso: tx + 100*k === 100
  expect(out.tx + 100 * out.k).toBe(100);
  expect(out.ty + 100 * out.k).toBe(100);
});

test("zoomAt clamps k to [0.4, 4]", () => {
  expect(zoomAt({ k: 1, tx: 0, ty: 0 }, 100, 0, 0).k).toBe(4);
  expect(zoomAt({ k: 1, tx: 0, ty: 0 }, 0.01, 0, 0).k).toBe(0.4);
});

test("zoomAt uses the clamped scale for translation (no drift at the max)", () => {
  const out = zoomAt({ k: 1, tx: 0, ty: 0 }, 100, 50, 50); // k clampa a 4, scale=4
  expect(out.k).toBe(4);
  expect(out.tx).toBe(50 - 50 * 4); // -150
});
