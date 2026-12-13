"""Tabella requisito → prove → esito. Uso, da `backend/`: python -m tests.conformita.tracciabilita

Esegue le prove di `tests/conformita`, raggruppa gli esiti per marcatore `requisito` e segnala i
requisiti attesi che non hanno prove. Esce con 1 se una prova fallisce o un requisito è scoperto.
"""
from __future__ import annotations

import sys
from collections import defaultdict

import pytest

ATTESI_SOCIAL = [f"RF-SOCIAL-OBB-{n:03d}" for n in range(2, 16)] + ["RF-WEB-DASH-SOC-OBB-009"]
ATTESI_NEWS = [f"RF-NEWS-OBB-{n:03d}" for n in range(2, 7)]
ATTESI_DASH = ["RF-WEB-DASH-GEN-OBB-002"] + [f"RF-WEB-DASH-VIS-OBB-{n:03d}" for n in range(1, 5)]
ATTESI = ATTESI_SOCIAL + ATTESI_NEWS + ATTESI_DASH


def _vuoto() -> dict:
    return {"superate": 0, "fallite": 0, "saltate": 0}


class Raccolta:
    def __init__(self) -> None:
        self.esiti: dict[str, dict] = defaultdict(_vuoto)
        self._requisiti: dict[str, list[str]] = {}

    def pytest_collection_modifyitems(self, items) -> None:
        for it in items:
            self._requisiti[it.nodeid] = [m.args[0] for m in it.iter_markers("requisito") if m.args]

    def pytest_runtest_logreport(self, report) -> None:
        if report.when == "call":
            chiave = "superate" if report.passed else "fallite"
        elif report.when == "setup" and report.skipped:
            chiave = "saltate"
        elif report.when == "setup" and report.failed:
            chiave = "fallite"
        else:
            return
        for r in self._requisiti.get(report.nodeid, []):
            self.esiti[r][chiave] += 1


def tabella(esiti: dict[str, dict], attesi: list[str] = ATTESI) -> list[tuple]:
    out = []
    for r in list(attesi) + sorted(k for k in esiti if k not in attesi):
        e = esiti.get(r) or _vuoto()
        n = e["superate"] + e["fallite"] + e["saltate"]
        stato = "SENZA PROVE" if n == 0 else "FALLITO" if e["fallite"] else "ok"
        out.append((r, n, e["superate"], e["fallite"], e["saltate"], stato))
    return out


def main() -> int:
    racc = Raccolta()
    pytest.main(["tests/conformita", "-q", "-p", "no:warnings", "--no-header"], plugins=[racc])
    righe = tabella(racc.esiti)
    print(f"\n{'requisito':<28}{'prove':>6}{'ok':>5}{'fallite':>9}{'saltate':>9}  stato")
    for r, n, ok, ko, sk, stato in righe:
        print(f"{r:<28}{n:>6}{ok:>5}{ko:>9}{sk:>9}  {stato}")
    return 1 if any(x[5] != "ok" for x in righe) else 0


if __name__ == "__main__":
    sys.exit(main())
