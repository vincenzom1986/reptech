"""Controllo del layout: testi sovrapposti, testi tagliati, scroll orizzontale, per ogni sezione e larghezza.

Apre l'app con Playwright (stesso approccio di a11y_audit.py), seleziona un progetto e, per ogni larghezza,
visita le sezioni della barra laterale. Per ogni pagina misura:
  - overlaps: coppie di testi i cui rettangoli si coprono (esclusi antenato/discendente);
  - clipped:  elementi con testo più largo del contenitore, tagliato senza puntini di sospensione;
  - hscroll:  la pagina scorre in orizzontale.
Salva uno screenshot per pagina e un report JSON. Uscita 1 se le sovrapposizioni superano --max-overlaps.

    LAYOUT_URL=http://localhost:5200 LAYOUT_EMAIL=… LAYOUT_PASSWORD=… LAYOUT_PROJECT="Test01" \\
        python scripts/layout_audit.py [--widths 1440,1280,1024,800] [--out layout-report] [--max-overlaps 0]

Le credenziali si passano solo come variabili d'ambiente (mai in riga di comando né in un file versionato).
Opzionale: LAYOUT_CHROMIUM=<percorso eseguibile> per usare un Chromium già installato.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

SECTIONS = ["Sintesi", "Sentiment", "Conversazioni", "Temi e brand", "Report completo",
            "Traffico del sito", "Social e sito a confronto", "Dati", "Collegamenti", "Impostazioni"]

# Positivo/Neutro/Negativo are tabs of Sentiment: each one is measured after a click on its segment of the balance bar
SENTIMENT_TABS = ["Negativo", "Neutro", "Positivo"]
BALANCE = 'main [role=group][aria-label="Scegli il sentiment"] button[aria-label^="{tab}:"]'
# pages with real tabs (role=tab): each tab is clicked and measured (Community and Trend are now tabs)
PAGE_TABS = {
    "Conversazioni": ["Post rilevanti", "Risposte", "Media", "Promoter e detractor"],
    "Temi e brand": ["Temi", "Nel tempo e brand"],
}
SELECTED_TAB = "(name) => [...document.querySelectorAll('main [role=tab]')].some(t => t.textContent.trim() === name && t.getAttribute('aria-selected') === 'true')"

DETECTOR = """
() => {
  const main = document.querySelector('main') || document.body;
  const label = (e) => (e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : ''));
  const els = [...main.querySelectorAll('*')].filter(e => {
    const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) return false;
    if (e.closest('.sr-only')) return false;
    return [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1);
  });
  // un testo accorciato con «…» o fuori da un contenitore che scorre non occupa tutto lo spazio che il suo
  // rettangolo teorico suggerisce: si ritaglia ai contenitori con overflow non visibile
  const clip = (e, b) => {
    let l = b.left, r = b.right, t = b.top, bt = b.bottom;
    for (let p = e; p && p !== document.body; p = p.parentElement) {
      const cs = getComputedStyle(p);
      if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible') {
        const pr = p.getBoundingClientRect();
        l = Math.max(l, pr.left); r = Math.min(r, pr.right); t = Math.max(t, pr.top); bt = Math.min(bt, pr.bottom);
      }
    }
    return {left: l, right: r, top: t, bottom: bt, width: r - l, height: bt - t};
  };
  // one rectangle per LINE of text (getClientRects), not the box around the whole node: a sentence that wraps over
  // two lines would otherwise "overlap" the words that sit beside its second line.
  const rects = els.slice(0, 900).flatMap(e => {
    const tn = [...e.childNodes].find(n => n.nodeType === 3 && n.textContent.trim().length > 1);
    const r = document.createRange(); r.selectNodeContents(tn);
    const t = tn.textContent.trim().slice(0, 30);
    return [...r.getClientRects()].map(b => ({e, b: clip(e, b), t}));
  }).filter(x => x.b.width > 2 && x.b.height > 2);
  const overlaps = [];
  for (let i = 0; i < rects.length; i++) for (let j = i + 1; j < rects.length; j++) {
    const a = rects[i], c = rects[j];
    if (a.e.contains(c.e) || c.e.contains(a.e)) continue;
    const ix = Math.max(0, Math.min(a.b.right, c.b.right) - Math.max(a.b.left, c.b.left));
    const iy = Math.max(0, Math.min(a.b.bottom, c.b.bottom) - Math.max(a.b.top, c.b.top));
    const small = Math.min(a.b.width * a.b.height, c.b.width * c.b.height);
    if (ix * iy > 0.25 * small && iy > 3 && ix > 6) overlaps.push([a.t, c.t, label(a.e), label(c.e)]);
  }
  const clipped = els.filter(e => {
    const cs = getComputedStyle(e);
    return (cs.overflow === 'hidden' || cs.overflowX === 'hidden') && e.scrollWidth > e.clientWidth + 2 && cs.textOverflow !== 'ellipsis';
  }).map(e => [(e.textContent || '').trim().slice(0, 30), label(e)]);
  return {textEls: rects.length, overlaps, clipped, hscroll: document.documentElement.scrollWidth > innerWidth + 2};
}
"""


def _settle(page, timeout_ms: int = 45000, min_chars: int = 120) -> int:
    """Aspetta che il contenuto smetta di cambiare (tre campioni uguali a 1 s): niente misure su pagine ancora vuote."""
    last, stable, waited = -1, 0, 0
    while waited < timeout_ms and stable < 3:
        page.wait_for_timeout(1000)
        waited += 1000
        n = page.evaluate("() => (document.querySelector('main') || document.body).innerText.length")
        stable = stable + 1 if (n == last and n >= min_chars) else 0
        last = n
    return last


def audit(url: str, email: str, password: str, project: str | None, widths: list[int], out_dir: Path,
          sections: list[str] = SECTIONS) -> dict:
    from playwright.sync_api import sync_playwright
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    with sync_playwright() as p:
        exe = os.environ.get("LAYOUT_CHROMIUM")
        browser = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        for width in widths:
            # finestra alta: così la pagina si vede intera senza dover scorrere il contenitore interno
            page = browser.new_page(viewport={"width": width, "height": 2400})
            page.goto(url)
            page.wait_for_selector("input[type=email]")
            page.fill("input[type=email]", email)
            page.fill("input[type=password]", password)
            page.get_by_role("button", name="Accedi").click()
            try:
                page.wait_for_selector("aside", timeout=60000)
            except Exception:
                print(f"Login non riuscito a {width}px. Testo in pagina: {page.inner_text('body')[:300]!r}", file=sys.stderr)
                raise
            if project:
                trigger = page.locator("aside button[aria-haspopup=menu]")
                if project.lower() not in (trigger.inner_text() or "").lower():
                    trigger.click()
                    item = page.get_by_role("menuitem").filter(has_text=project).first
                    item.wait_for(timeout=10000)
                    item.click()
                    page.wait_for_timeout(1500)
            def measure(name: str) -> None:
                _settle(page)
                result = page.evaluate(DETECTOR)
                shot = out_dir / f"{name.replace(' · ', '-').replace(' ', '_')}-{width}.png"
                page.screenshot(path=str(shot))
                result["screenshot"] = str(shot)
                report[f"{name}@{width}"] = result

            for section in sections:
                page.locator("aside").get_by_text(section, exact=True).first.click()
                try:
                    page.wait_for_load_state("networkidle", timeout=25000)
                except Exception:
                    pass
                if section in PAGE_TABS:
                    for tab in PAGE_TABS[section]:
                        t = page.locator("main").get_by_role("tab", name=tab, exact=True)
                        t.wait_for(timeout=30000)
                        t.click()
                        # the panel swaps in place: wait until the clicked tab reads as selected
                        page.wait_for_function(SELECTED_TAB, arg=tab, timeout=10000)
                        measure(f"{section} · {tab}")
                    continue
                if section != "Sentiment":
                    measure(section)
                    continue
                for tab in SENTIMENT_TABS:
                    segment = page.locator(BALANCE.format(tab=tab)).first
                    segment.wait_for(timeout=30000)
                    segment.click()
                    # the content swaps in place: wait until the clicked segment reads as selected
                    page.wait_for_function(
                        "(sel) => document.querySelector(sel)?.getAttribute('aria-pressed') === 'true'",
                        arg=BALANCE.format(tab=tab), timeout=10000)
                    measure(f"Sentiment · {tab}")
            page.close()
        browser.close()
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--widths", default="1440,1280,1024,800")
    ap.add_argument("--out", default="layout-report")
    ap.add_argument("--max-overlaps", type=int, default=0)
    ap.add_argument("--sections", default=",".join(SECTIONS), help="elenco separato da virgole")
    args = ap.parse_args()
    env = os.environ
    missing = [k for k in ("LAYOUT_EMAIL", "LAYOUT_PASSWORD") if not env.get(k)]
    if missing:
        print("Variabili d'ambiente mancanti:", ", ".join(missing), file=sys.stderr)
        return 2
    widths = [int(w) for w in args.widths.split(",") if w.strip()]
    report = audit(env.get("LAYOUT_URL", "http://localhost:5200"), env["LAYOUT_EMAIL"], env["LAYOUT_PASSWORD"],
                   env.get("LAYOUT_PROJECT"), widths, Path(args.out),
                   [x.strip() for x in args.sections.split(",") if x.strip()])
    total_overlaps = 0
    print(f"{'pagina':<32}{'testi':>7}{'sovrapp.':>10}{'tagliati':>10}{'scroll-x':>10}")
    for key, r in report.items():
        total_overlaps += len(r["overlaps"])
        print(f"{key:<32}{r['textEls']:>7}{len(r['overlaps']):>10}{len(r['clipped']):>10}{('sì' if r['hscroll'] else 'no'):>10}")
    Path(args.out, "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(f"\nTotale sovrapposizioni: {total_overlaps} (soglia {args.max_overlaps}). Dettagli: {args.out}/report.json")
    return 1 if total_overlaps > args.max_overlaps else 0


if __name__ == "__main__":
    sys.exit(main())
