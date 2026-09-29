"""Audit di accessibilità della dashboard RepTech (RNF-ACC-OBB-001: WCAG 2.0 AA; RNF-ACC-QUAN-001: 2.1 AA).

Apre ogni sezione con Playwright, inietta axe-core (dipendenza di sviluppo del frontend) e riporta
le violazioni dei criteri WCAG 2.0/2.1 livello A e AA. Uscita 1 se ci sono violazioni.

    A11Y_URL=http://localhost:5200 A11Y_EMAIL=… A11Y_PASSWORD=… A11Y_PROJECT="RepTech demo" \\
        python scripts/a11y_audit.py [--json report.json]

Non sostituisce la verifica manuale con JAWS (RNF-ACC-OBB-002): axe copre le regole automatizzabili.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from pathlib import Path

AXE = Path(__file__).resolve().parents[1] / "frontend" / "node_modules" / "axe-core" / "axe.min.js"
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]
SECTIONS = ["Home", "Social e interazioni", "News", "Comparativa", "Enti vigilati", "Vista annuale", "Report", "Dati",
            "Monitoraggio modelli", "Interscambio flussi", "Configurazione"]


def _chromium() -> str | None:
    found = glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome")
    return found[0] if found else None


def audit(url: str, email: str, password: str, project: str | None, sections=SECTIONS) -> dict:
    from playwright.sync_api import sync_playwright
    out: dict = {}
    with sync_playwright() as p:
        exe = _chromium()
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        # finestra molto alta: axe ignora ciò che è fuori dall'area visibile dei contenitori che scorrono
        pg = b.new_page(viewport={"width": 1440, "height": 12000})
        pg.goto(url)
        pg.wait_for_selector("input[type=email]")
        out["Accesso"] = _run(pg)
        pg.fill("input[type=email]", email)
        pg.fill("input[type=password]", password)
        if pg.locator("input[type=checkbox]").count():       # banner con accettazione delle condizioni d'uso
            pg.check("input[type=checkbox]")
        pg.keyboard.press("Enter")
        pg.wait_for_selector("nav", timeout=20000)
        if project and not pg.locator("aside").get_by_text(project).first.is_visible():
            pg.locator("aside button").first.click()
            pg.get_by_role("menuitem", name=project).click()
        for name in sections:
            btn = pg.get_by_role("button", name=name, exact=True)
            if not btn.count():
                continue
            btn.first.click()
            _settle(pg)
            out[name] = _run(pg)
            if name == "Configurazione":
                pg.get_by_role("button", name="Controlli sui campi", exact=True).click()
                _settle(pg)
                out["Configurazione — Controlli sui campi"] = _run(pg)
                pg.get_by_role("button", name="Registro di sicurezza", exact=True).click()
                _settle(pg)
                out["Configurazione — Registro di sicurezza"] = _run(pg)
        # help online (pannello modale): si apre dal pulsante "Aiuto", si chiude con Esc
        pg.get_by_role("button", name="Aiuto", exact=True).click()
        pg.wait_for_selector("[role=dialog]")
        _settle(pg)
        out["Aiuto (pannello)"] = _run(pg)
        pg.keyboard.press("Escape")
        b.close()
    return out


def _settle(pg) -> None:
    """Attende che la sezione abbia finito di caricare (niente "Caricamento…") e che il lettore dei
    contenuti, se presente, mostri le etichette: axe controlla solo ciò che è nel DOM."""
    pg.wait_for_load_state("networkidle")
    for _ in range(40):
        if not pg.get_by_text("Caricamento…").count():
            break
        pg.wait_for_timeout(250)
    pg.wait_for_timeout(800)


def _run(pg) -> list[dict]:
    pg.add_script_tag(path=str(AXE))
    res = pg.evaluate("tags => axe.run(document, {runOnly: {type: 'tag', values: tags}})", TAGS)
    return [{"id": v["id"], "impact": v["impact"], "help": v["help"], "nodes": len(v["nodes"]),
             "esempio": v["nodes"][0]["target"] if v["nodes"] else None} for v in res["violations"]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", help="salva il dettaglio in JSON")
    a = ap.parse_args(argv)
    res = audit(os.environ.get("A11Y_URL", "http://localhost:5200"), os.environ["A11Y_EMAIL"],
                os.environ["A11Y_PASSWORD"], os.environ.get("A11Y_PROJECT"))
    total = 0
    for page, viol in res.items():
        total += len(viol)
        print(f"{page}: {'OK' if not viol else f'{len(viol)} violazioni'}")
        for v in viol:
            print(f"  - [{v['impact']}] {v['id']} ({v['nodes']} elementi): {v['help']} — es. {v['esempio']}")
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nTotale violazioni WCAG A/AA: {total}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
