export type BoldPart = { text: string; bold: boolean };

// Turns "**word**" markers (what the AI answers use) into parts the UI can render as real bold text.
export function splitBold(input: string): BoldPart[] {
  const parts: BoldPart[] = [];
  const re = /\*\*([^*\n]+)\*\*/g;
  let last = 0;
  for (let m = re.exec(input); m; m = re.exec(input)) {
    if (m.index > last) parts.push({ text: input.slice(last, m.index), bold: false });
    parts.push({ text: m[1], bold: true });
    last = m.index + m[0].length;
  }
  if (last < input.length) parts.push({ text: input.slice(last), bold: false });
  return parts;
}
