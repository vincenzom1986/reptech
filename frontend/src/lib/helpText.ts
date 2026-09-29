/** Testo dell'help online → blocchi: paragrafi separati da una riga vuota; le righe che iniziano
 *  con "- " diventano elenchi puntati (stesso formato descritto in `backend/app/help/defaults.py`). */
export type HelpBlock = { kind: "p"; text: string } | { kind: "ul"; items: string[] };

export function parseHelpBody(body: string): HelpBlock[] {
  const out: HelpBlock[] = [];
  for (const chunk of body.replace(/\r\n/g, "\n").split(/\n\s*\n/)) {
    let para: string[] = [];
    let list: string[] = [];
    const flushPara = () => { if (para.length) out.push({ kind: "p", text: para.join(" ") }); para = []; };
    const flushList = () => { if (list.length) out.push({ kind: "ul", items: list }); list = []; };
    for (const raw of chunk.split("\n")) {
      const line = raw.trim();
      if (!line) continue;
      if (line.startsWith("- ")) { flushPara(); list.push(line.slice(2).trim()); }
      else if (list.length) list[list.length - 1] += ` ${line}`;   // continuazione della voce
      else para.push(line);
    }
    flushPara();
    flushList();
  }
  return out;
}
