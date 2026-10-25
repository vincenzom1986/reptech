/** Font size of a KPI value that never overflows its tile: at most 28px, shrinking with the number of characters
 *  relative to the tile's own width (container query units; the parent must be `container-type: inline-size`).
 *  A browser without container units drops the declaration and keeps the 28px of the class. */
export function kpiValueFontSize(value: string): string {
  const chars = Math.max(value.length, 4);
  return `min(28px, ${(100 / (chars * 0.62)).toFixed(1)}cqi)`;
}

/** One shared size for a whole row of KPI tiles: the size the longest value needs, so that the numbers of the
 *  six tiles look equal (a short tile never gets a bigger number than its neighbours). */
export function sharedKpiFontSize(values: string[]): string {
  const longest = values.reduce((m, v) => (v.length > m.length ? v : m), "");
  return kpiValueFontSize(longest);
}
