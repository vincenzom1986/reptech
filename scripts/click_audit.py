"""Controllo dei clic: ogni scheda delle sezioni di sentiment deve offrire almeno un elemento cliccabile.

Apre l'app con Playwright, seleziona il progetto, visita le sezioni e, per ogni scheda (<section> con titolo h2 o h3),
stampa OK se contiene un pulsante/link/ruolo button, NO altrimenti. Segnala anche i riquadri KPI non cliccabili.
Uscita 1 se c'è una scheda NO diversa da quella nota (dati insufficienti): «Post che generano più conversazione».

    LAYOUT_URL=http://localhost:5200 LAYOUT_EMAIL=… LAYOUT_PASSWORD=… LAYOUT_PROJECT="Brandwatch" \\
        python scripts/click_audit.py

Le credenziali si passano solo come variabili d'ambiente (mai in riga di comando né in un file versionato).
Opzionale: LAYOUT_CHROMIUM=<percorso eseguibile> per usare un Chromium già installato.
"""
from __future__ import annotations

import os
import sys

SECTIONS = ["Sintesi", "Positivo", "Neutro", "Negativo", "Conversazioni rilevanti", "Community", "Trend e brand", "Report completo"]
KNOWN_NO = {"Post che generano più conversazione"}  # limitato dai dati, non da un difetto della scheda

JS = """() => {
  const main = document.querySelector('main');
  const out = {kpi: [], cards: []};
  main.querySelectorAll('div.rounded-2xl').forEach(c => {
    if (c.querySelector('[class*="28px"]')) out.kpi.push({label: (c.textContent||'').slice(0,40), clickable: c.matches('[role=button]')});
  });
  main.querySelectorAll('section').forEach(c => {
    const t = (c.querySelector('h2, h3')?.textContent || '').trim();
    if (!t) return;
    out.cards.push({title: t, clickable: !!c.querySelector('[role=button],button,a'), n: c.querySelectorAll('[role=button],button,a').length});
  });
  return out;
}"""


def main() -> int:
    env = os.environ
    missing = [k for k in ("LAYOUT_EMAIL", "LAYOUT_PASSWORD") if not env.get(k)]
    if missing:
        print("Variabili d'ambiente mancanti:", ", ".join(missing), file=sys.stderr)
        return 2
    from playwright.sync_api import sync_playwright

    project = env.get("LAYOUT_PROJECT")
    bad: list[str] = []
    with sync_playwright() as p:
        exe = env.get("LAYOUT_CHROMIUM")
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page(viewport={"width": 1440, "height": 2400})
        pg.goto(env.get("LAYOUT_URL", "http://localhost:5200"))
        pg.wait_for_selector("input[type=email]")
        pg.fill("input[type=email]", env["LAYOUT_EMAIL"])
        pg.fill("input[type=password]", env["LAYOUT_PASSWORD"])
        pg.get_by_role("button", name="Accedi").click()
        pg.wait_for_selector("aside", timeout=60000)
        if project:
            trigger = pg.locator("aside button[aria-haspopup=menu]")
            if project.lower() not in (trigger.inner_text() or "").lower():
                trigger.click()
                item = pg.get_by_role("menuitem").filter(has_text=project).first
                item.wait_for(timeout=10000)
                item.click()
                pg.wait_for_timeout(1500)
        for s in SECTIONS:
            pg.locator("aside").get_by_text(s, exact=True).first.click()
            pg.wait_for_timeout(2500)
            r = pg.evaluate(JS)
            print("##", s)
            for k in r["kpi"]:
                if not k["clickable"]:
                    print("   KPI non cliccabile:", k["label"].replace("\n", " | "))
            for c in r["cards"]:
                print("   ", "OK " if c["clickable"] else "NO ", c["title"], f"({c['n']})")
                if not c["clickable"] and c["title"] not in KNOWN_NO:
                    bad.append(f"{s}: {c['title']}")
        b.close()
    if bad:
        print("\nSchede non cliccabili inattese:", *bad, sep="\n  ", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
