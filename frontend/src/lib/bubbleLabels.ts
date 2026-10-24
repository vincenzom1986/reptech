export interface Box { left: number; right: number; top: number; bottom: number }

export function truncateLabel(name: string, max: number): string {
  return name.length > max ? `${name.slice(0, max)}…` : name;
}

/** Larghezza approssimata di una scritta sans-serif in px (basta per evitare urti, senza misurare il DOM). */
export function estimateTextWidth(text: string, fontSize = 11): number {
  return text.length * fontSize * 0.58 + 6;
}

export function boxesOverlap(a: Box, b: Box, pad = 2): boolean {
  return a.left < b.right + pad && b.left < a.right + pad && a.top < b.bottom + pad && b.top < a.bottom + pad;
}

function labelBox(cx: number, baseline: number, text: string, fontSize: number): Box {
  const w = estimateTextWidth(text, fontSize);
  return { left: cx - w / 2, right: cx + w / 2, top: baseline - fontSize, bottom: baseline + 3 };
}

/** Prova sopra la bolla, poi sotto: restituisce la posizione solo se non urta le etichette già piazzate. */
export function pickLabelPosition(
  placed: Box[], cx: number, cy: number, text: string, fontSize = 11,
): { x: number; y: number; box: Box } | null {
  for (const dy of [-14, 24]) {
    const box = labelBox(cx, cy + dy, text, fontSize);
    if (!placed.some((p) => boxesOverlap(box, p))) return { x: cx, y: cy + dy, box };
  }
  return null;
}

/** Asse del sentiment: include sempre lo zero, ha un'ampiezza minima e resta dentro [-1, 1]. */
export function sentimentDomain(values: number[]): [number, number] {
  if (values.length === 0) return [-1, 1];
  let lo = Math.min(0, ...values);
  let hi = Math.max(0, ...values);
  const pad = Math.max(0.1, (hi - lo) * 0.2);
  lo -= pad; hi += pad;
  if (hi - lo < 0.4) {
    const mid = (hi + lo) / 2;
    lo = mid - 0.2; hi = mid + 0.2;
  }
  return [Math.max(-1, +lo.toFixed(2)), Math.min(1, +hi.toFixed(2))];
}
