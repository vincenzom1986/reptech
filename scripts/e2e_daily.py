"""Test end-to-end giornaliero della dashboard RepTech (RNF-TEST-OBB-008).

Verifica, con un browser reale (Playwright/Chromium) e l'utenza tecnica di un RepTech User:
  1. servizio online       — /api/health risponde "ok" e la pagina di accesso si carica;
  2. autenticazione        — un account inesistente viene respinto, l'utente tecnico accede dall'interfaccia;
     autorizzazione        — il ruolo è "member", un'API riservata al Supervisor risponde 403 e le sezioni
                             del Supervisor non compaiono nel menu;
  3. dashboard             — Home, Social e News mostrano indicatori numerici, grafici e tabelle, senza errori;
  e infine l'uscita (logout) invalida la sessione.

    E2E_URL=https://reptech.example.it E2E_EMAIL=… E2E_PASSWORD=… E2E_PROJECT="RepTech demo" \\
        python scripts/e2e_daily.py [--json report.json] [--md report.md] [--out-dir e2e-output]

Variabili facoltative: E2E_SUPERVISOR_SECTION (voci di menu riservate al Supervisor, separate da virgola;
predefinite "Monitoraggio modelli,Interscambio flussi,Configurazione"), E2E_TIMEOUT_MS (predefinito 30000).
L'API è raggiunta come <E2E_URL>/api (proxy nginx del frontend). Uscita 0 se tutti i controlli passano, 1 altrimenti.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from a11y_audit import _chromium  # noqa: E402  (stessa ricerca di Chromium dell'audit di accessibilità)

SUPERVISOR_SECTIONS = ["Monitoraggio modelli", "Interscambio flussi", "Configurazione"]
# API riservata al Supervisor (require_role("admin")), in sola lettura: nessun effetto se per errore passasse
SUPERVISOR_API = "/audit/alerts"
DASHBOARD_SECTIONS = ["Home", "Social e interazioni", "News"]
REQUIREMENT = "RNF-TEST-OBB-008"


class CheckFailed(Exception):
    pass


def _now_rome() -> datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Europe/Rome"))
    except Exception:  # tzdata assente: meglio UTC che nessuna data
        return datetime.now(timezone.utc)


class Runner:
    """Esegue i controlli in sequenza, misurandone la durata; un controllo i cui prerequisiti sono falliti
    viene saltato (non ha senso verificare la dashboard se l'accesso non riesce)."""

    def __init__(self, out_dir: Path):
        self.out_dir = out_dir
        self.results: list[dict] = []
        self.page = None

    def ok(self, cid: str) -> bool:
        return any(r["id"] == cid and r["status"] == "pass" for r in self.results)

    def run(self, cid: str, title: str, point: str, fn, requires: tuple[str, ...] = ()) -> None:
        missing = [r for r in requires if not self.ok(r)]
        rec = {"id": cid, "title": title, "requirement_point": point, "status": "skip", "duration_s": 0.0,
               "detail": "", "screenshot": None}
        if missing:
            rec["detail"] = f"non eseguito: prerequisito non superato ({', '.join(missing)})"
            self.results.append(rec)
            self._print(rec)
            return
        t0 = time.monotonic()
        try:
            rec["detail"] = fn() or "ok"
            rec["status"] = "pass"
        except Exception as exc:  # qualsiasi errore (anche timeout di Playwright) è un fallimento del controllo
            rec["status"] = "fail"
            msg = str(exc).strip().splitlines()
            text = msg[0] if msg else type(exc).__name__
            if "Timeout" in type(exc).__name__ and not isinstance(exc, CheckFailed):
                text = f"tempo scaduto in attesa della pagina ({text})"
            rec["detail"] = text[:500]
            rec["screenshot"] = self._shot(cid)
        rec["duration_s"] = round(time.monotonic() - t0, 2)
        self.results.append(rec)
        self._print(rec)

    def _shot(self, cid: str) -> str | None:
        if self.page is None:
            return None
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            path = self.out_dir / f"fallito-{cid}.png"
            self.page.screenshot(path=str(path), full_page=True)
            return str(path)
        except Exception:
            return None

    @staticmethod
    def _print(rec: dict) -> None:
        mark = {"pass": "OK   ", "fail": "FALLITO", "skip": "SALTATO"}[rec["status"]]
        print(f"[{mark}] {rec['title']} ({rec['duration_s']}s): {rec['detail']}", flush=True)


def _http_get(url: str, timeout: float) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "reptech-e2e-daily"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000).decode("utf-8", "replace")


def run_checks(url: str, email: str, password: str, project: str | None, supervisor_sections: list[str],
               out_dir: Path, timeout_ms: int) -> list[dict]:
    from playwright.sync_api import sync_playwright

    url = url.rstrip("/")
    api = f"{url}/api"
    r = Runner(out_dir)
    server_errors: list[str] = []

    # --- 1. servizio online -------------------------------------------------------------------------
    def health():
        try:
            status, body = _http_get(f"{api}/health", timeout_ms / 1000)
        except Exception as exc:
            raise CheckFailed(f"{api}/health non raggiungibile: {exc}") from exc
        if status != 200:
            raise CheckFailed(f"{api}/health ha risposto HTTP {status}")
        try:
            data = json.loads(body)
        except ValueError as exc:
            raise CheckFailed(f"{api}/health non restituisce JSON: {body[:80]!r}") from exc
        if data.get("status") != "ok":
            raise CheckFailed(f"{api}/health: stato {data.get('status')!r} invece di 'ok'")
        return "GET /api/health → 200 {status: ok}"

    r.run("online-api", "Servizio online: API (/api/health)", "1", health)

    with sync_playwright() as p:
        exe = _chromium()
        browser = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 1200}, locale="it-IT")
        ctx.set_default_timeout(timeout_ms)
        pg = ctx.new_page()
        r.page = pg
        pg.on("response", lambda resp: server_errors.append(f"{resp.status} {resp.request.method} {resp.url}")
              if "/api/" in resp.url and resp.status >= 500 else None)

        def frontend():
            resp = pg.goto(url, wait_until="domcontentloaded")
            if resp is None or resp.status >= 400:
                raise CheckFailed(f"la pagina {url} ha risposto HTTP {resp.status if resp else '—'}")
            pg.wait_for_selector("input[type=email]")
            pg.wait_for_selector("input[type=password]")
            return f"GET {url} → {resp.status}, modulo di accesso visibile (titolo «{pg.title()}»)"

        r.run("online-frontend", "Servizio online: interfaccia web", "1", frontend)

        # --- 2. autenticazione --------------------------------------------------------------------------
        def _submit_login(user: str, pwd: str):
            pg.fill("input[type=email]", user)
            pg.fill("input[type=password]", pwd)
            box = pg.locator("form input[type=checkbox]")
            if box.count() and not box.first.is_checked():   # banner con accettazione delle condizioni d'uso
                box.first.check()
            with pg.expect_response(lambda x: x.url.endswith("/auth/login") and x.request.method == "POST") as info:
                pg.get_by_role("button", name="Accedi", exact=True).click()
            return info.value

        def unauthenticated():
            # senza sessione le API protette rispondono 401
            me = pg.request.get(f"{api}/auth/me")
            if me.status != 401:
                raise CheckFailed(f"senza sessione GET /api/auth/me risponde {me.status} invece di 401")
            # account inesistente (casuale: nessun account reale accumula tentativi errati né viene bloccato)
            fake = f"e2e-inesistente-{secrets.token_hex(6)}@example.com"
            resp = _submit_login(fake, secrets.token_urlsafe(16))
            if resp.status != 401:
                raise CheckFailed(f"login con account inesistente: HTTP {resp.status} invece di 401")
            alert = pg.locator("[role=alert]")
            alert.first.wait_for(state="visible")
            if pg.locator("nav").count():
                raise CheckFailed("dopo credenziali errate compare il menu dell'applicazione")
            return f"account inesistente respinto (HTTP 401, messaggio «{alert.first.inner_text().strip()[:90]}»); " \
                   "API protette senza sessione → 401"

        r.run("auth-reject", "Autenticazione: credenziali non valide respinte", "2", unauthenticated,
              requires=("online-api", "online-frontend"))

        def login_ok():
            resp = _submit_login(email, password)
            if resp.status != 200:
                raise CheckFailed(f"login dell'utente tecnico: HTTP {resp.status} "
                                  f"({pg.locator('[role=alert]').first.inner_text() if pg.locator('[role=alert]').count() else 'nessun messaggio'})")
            pg.get_by_role("button", name="Esci", exact=True).wait_for()
            me = pg.request.get(f"{api}/auth/me")
            if me.status != 200:
                raise CheckFailed(f"dopo il login GET /api/auth/me risponde {me.status}")
            return f"accesso dall'interfaccia riuscito come {me.json()['user']['email']}"

        r.run("auth-login", "Autenticazione: accesso dell'utente tecnico", "2", login_ok, requires=("auth-reject",))

        # apertura del progetto RepTech (prerequisito di menu e dashboard)
        def open_project():
            aside = pg.locator("aside")
            trigger = aside.get_by_role("button").first     # selettore di progetto (primo pulsante della barra)
            trigger.wait_for()
            try:   # con un solo progetto l'app lo apre da sé: si attende che l'elenco sia caricato
                pg.wait_for_function("() => { const b = document.querySelector('aside button');"
                                     " return b && !/Seleziona progetto/.test(b.innerText); }", timeout=5000)
            except Exception:
                pass
            if project and trigger.inner_text().strip() != project:
                trigger.click()
                pg.get_by_role("menuitem").first.wait_for()
                item = pg.get_by_role("menuitem").filter(has=pg.get_by_text(project, exact=True))
                if not item.count():
                    names = [t.strip() for t in pg.locator("[role=menuitem] span.truncate").all_inner_texts()]
                    pg.keyboard.press("Escape")
                    raise CheckFailed(f"progetto «{project}» non trovato tra quelli visibili all'utente: "
                                      f"{', '.join(names) or 'nessuno'}")
                item.first.click()
            if project and trigger.inner_text().strip() != project:
                raise CheckFailed(f"il progetto aperto è «{trigger.inner_text().strip()}» invece di «{project}»")
            # il menu RepTech compare quando il progetto (di tipo reptech) è caricato
            try:
                pg.locator("nav").get_by_role("button", name=DASHBOARD_SECTIONS[0], exact=True).wait_for()
            except Exception as exc:
                raise CheckFailed(f"il progetto «{trigger.inner_text().strip()}» non mostra il menu RepTech "
                                  "(non è un progetto di tipo RepTech?)") from exc
            return f"progetto «{trigger.inner_text().strip()}» aperto, menu RepTech visibile"

        r.run("project", "Apertura del progetto RepTech", "3", open_project, requires=("auth-login",))

        # --- 2. autorizzazione --------------------------------------------------------------------------
        def authorization():
            me = pg.request.get(f"{api}/auth/me").json()
            role = me["user"]["role"]
            if role != "member":
                raise CheckFailed(f"l'utente tecnico ha ruolo {role!r}: deve essere un RepTech User (member)")
            denied = pg.request.get(f"{api}{SUPERVISOR_API}")
            if denied.status != 403:
                raise CheckFailed(f"GET /api{SUPERVISOR_API} (riservata al Supervisor) risponde {denied.status} "
                                  "invece di 403")
            nav = [t.strip() for t in pg.locator("nav button").all_inner_texts()]
            shown = [s for s in supervisor_sections if s in nav]
            if shown:
                raise CheckFailed(f"sezioni del Supervisor visibili a un RepTech User: {', '.join(shown)}")
            return (f"ruolo member; GET /api{SUPERVISOR_API} → 403; menu senza {', '.join(supervisor_sections)} "
                    f"(voci visibili: {', '.join(nav)})")

        r.run("authz", "Autorizzazione: profilo RepTech User", "2", authorization, requires=("project",))

        # --- 3. dashboard -------------------------------------------------------------------------------
        tables_seen = {"n": 0}

        def section_check(name: str):
            def fn():
                server_errors.clear()
                pg.locator("nav").get_by_role("button", name=name, exact=True).click()
                pg.wait_for_function(
                    """() => { const m = document.querySelector('main');
                               return m && !/Caricamento…/.test(m.innerText)
                                   && m.querySelector('svg.recharts-surface') && m.querySelector('.text-2xl.tabular-nums'); }""",
                    timeout=timeout_ms)
                pg.wait_for_load_state("networkidle")
                pg.wait_for_timeout(500)
                info = pg.evaluate(
                    """() => { const m = document.querySelector('main');
                      const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
                      return {
                        kpi: [...m.querySelectorAll('.text-2xl.tabular-nums')].map(e => e.textContent.trim()),
                        charts: [...m.querySelectorAll('svg.recharts-surface')].filter(vis).length,
                        tables: [...m.querySelectorAll('table:not(.sr-only)')].filter(vis)
                                  .map(t => t.querySelectorAll('tbody tr').length),
                        // messaggi di errore: avvisi (role=alert) e testi "Errore: …" delle sezioni
                        errors: [...m.querySelectorAll('[role=alert], .text-destructive')].filter(vis)
                                  .filter(e => e.getAttribute('role') === 'alert' || /^\\s*errore/i.test(e.textContent))
                                  .map(e => e.textContent.trim()).filter(Boolean)
                      }; }""")
                errors = info["errors"]
                problems = []
                numeric = [k for k in info["kpi"] if any(c.isdigit() for c in k)]
                if not numeric:
                    problems.append(f"nessun indicatore numerico valorizzato (KPI: {info['kpi'] or 'assenti'})")
                if info["charts"] < 1:
                    problems.append("nessun grafico disegnato")
                if errors:
                    problems.append(f"messaggi di errore: {'; '.join(sorted(set(errors)))[:200]}")
                if server_errors:
                    problems.append(f"errori del server: {'; '.join(server_errors[:3])}")
                if problems:
                    raise CheckFailed(" | ".join(problems))
                rows = [t for t in info["tables"] if t > 0]
                tables_seen["n"] += len(rows)
                return (f"{len(numeric)}/{len(info['kpi'])} indicatori numerici (es. {', '.join(numeric[:3])}); "
                        f"{info['charts']} grafici; {len(rows)} tabelle con righe "
                        f"({sum(rows)} righe)")
            return fn

        for s in DASHBOARD_SECTIONS:
            r.run(f"dash-{s.split()[0].lower()}", f"Dashboard: sezione {s}", "3", section_check(s),
                  requires=("project",))

        def tables():
            if tables_seen["n"] < 1:
                raise CheckFailed(f"nessuna tabella con righe nelle sezioni {', '.join(DASHBOARD_SECTIONS)}")
            return f"{tables_seen['n']} tabelle con dati nelle sezioni della dashboard"

        r.run("dash-tables", "Dashboard: tabelle con dati", "3", tables,
              requires=tuple(f"dash-{s.split()[0].lower()}" for s in DASHBOARD_SECTIONS))

        # --- uscita -------------------------------------------------------------------------------------
        def logout():
            pg.keyboard.press("Escape")          # chiude eventuali menu a tendina rimasti aperti
            pg.get_by_role("button", name="Esci", exact=True).click()
            pg.wait_for_selector("input[type=email]")
            me = pg.request.get(f"{api}/auth/me")
            if me.status != 401:
                raise CheckFailed(f"dopo l'uscita GET /api/auth/me risponde {me.status} invece di 401")
            return "uscita riuscita: torna la pagina di accesso e la sessione non è più valida (401)"

        r.run("logout", "Uscita (logout)", "2", logout, requires=("auth-login",))
        browser.close()
    return r.results


def to_markdown(rep: dict) -> str:
    icon = {"pass": "OK", "fail": "**FALLITO**", "skip": "saltato"}
    lines = [f"# Test end-to-end giornaliero — {rep['requirement']}", "",
             f"- **Esito complessivo:** {'SUPERATO' if rep['passed'] else '**NON SUPERATO**'}",
             f"- **Data e ora:** {rep['timestamp']} (Europe/Rome)",
             f"- **Ambiente:** {rep['target_url']}",
             f"- **Utente tecnico:** {rep['user']} — progetto «{rep['project'] or 'predefinito'}»",
             f"- **Durata totale:** {rep['duration_s']} s", "",
             "Punti del requisito: 1 = servizio online; 2 = autenticazione e autorizzazione; "
             "3 = dashboard (dati, grafici, tabelle).", "",
             "| Punto | Controllo | Esito | Durata (s) | Dettaglio |", "|---|---|---|---:|---|"]
    for c in rep["checks"]:
        det = c["detail"].replace("|", "\\|")
        if c.get("screenshot"):
            det += f" (schermata: `{Path(c['screenshot']).name}`)"
        lines.append(f"| {c['requirement_point']} | {c['title']} | {icon[c['status']]} | {c['duration_s']} | {det} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", help="salva il resoconto in JSON")
    ap.add_argument("--md", help="salva il resoconto in Markdown")
    ap.add_argument("--out-dir", default="e2e-output", help="cartella delle schermate in caso di errore")
    a = ap.parse_args(argv)
    missing = [k for k in ("E2E_URL", "E2E_EMAIL", "E2E_PASSWORD") if not os.environ.get(k)]
    if missing:
        print(f"Variabili mancanti: {', '.join(missing)}", file=sys.stderr)
        return 2
    url = os.environ["E2E_URL"].rstrip("/")
    project = os.environ.get("E2E_PROJECT") or None
    sup = [s.strip() for s in (os.environ.get("E2E_SUPERVISOR_SECTION") or ",".join(SUPERVISOR_SECTIONS)).split(",")
           if s.strip()]
    started = _now_rome()
    t0 = time.monotonic()
    try:
        checks = run_checks(url, os.environ["E2E_EMAIL"], os.environ["E2E_PASSWORD"], project, sup,
                            Path(a.out_dir), int(os.environ.get("E2E_TIMEOUT_MS") or 30000))
    except Exception as exc:  # errore dell'infrastruttura di test (es. browser non avviabile)
        checks = [{"id": "runner", "title": "Esecuzione del test", "requirement_point": "-", "status": "fail",
                   "duration_s": 0.0, "detail": f"{type(exc).__name__}: {exc}"[:500], "screenshot": None}]
        print(f"[FALLITO] {checks[0]['detail']}")
    passed = bool(checks) and all(c["status"] == "pass" for c in checks)
    rep = {"requirement": REQUIREMENT, "timestamp": started.isoformat(timespec="seconds"), "target_url": url,
           "user": os.environ["E2E_EMAIL"], "project": project, "passed": passed,
           "duration_s": round(time.monotonic() - t0, 2),
           "summary": {s: sum(c["status"] == s for c in checks) for s in ("pass", "fail", "skip")},
           "checks": checks}
    if a.json:
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.md:
        Path(a.md).parent.mkdir(parents=True, exist_ok=True)
        Path(a.md).write_text(to_markdown(rep), encoding="utf-8")
    s = rep["summary"]
    print(f"\n{'SUPERATO' if passed else 'NON SUPERATO'}: {s['pass']} superati, {s['fail']} falliti, "
          f"{s['skip']} saltati in {rep['duration_s']} s")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
