export interface ZoomView { k: number; tx: number; ty: number }

export function zoomAt(v: ZoomView, factor: number, px: number, py: number, min = 0.4, max = 4): ZoomView {
  const k = Math.min(max, Math.max(min, v.k * factor));
  const scale = k / v.k; // rapporto reale dopo il clamp → nessun drift ai limiti
  return { k, tx: px - (px - v.tx) * scale, ty: py - (py - v.ty) * scale };
}
