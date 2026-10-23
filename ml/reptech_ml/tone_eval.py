"""Misura del tono sul set di sviluppo (RF-SOCIAL-QUAL-001) → report Markdown GENERATO.

    python -m reptech_ml.tone_eval > ../docs/reptech/tono-validazione-sviluppo.md
    python -m reptech_ml.tone_eval --xlsx tono_sviluppo.xlsx   # stesso set, da caricare in Monitoraggio → Valutazione

Il set (`ml/data/tone/tone_devset.jsonl`, 64 frasi scritte a mano, 8 per tono, casi facili e
difficili) NON è una validazione indipendente: serve a documentare il comportamento delle regole e a
bloccare regressioni. La validazione vera si fa sul golden set annotato da persone (colonna "tono"),
con lo stesso calcolo (`evaluate_tone`), dall'interfaccia di monitoraggio.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.reptech.core import metrics as M
from app.reptech.core import tone as tn
from app.reptech.core.lexicon import classify_text

DEVSET = Path(__file__).resolve().parents[1] / "data" / "tone" / "tone_devset.jsonl"


def load(path: Path = DEVSET) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def measure(rows: list[dict]) -> dict:
    preds = [tn.detect_tone(r["testo"]) for r in rows]
    gold = [r["tono"] for r in rows]
    tone = tn.evaluate_tone(gold, [p.tone for p in preds], [p.confidence for p in preds])
    acc = lambda g, p: 100.0 * sum(a == b for a, b in zip(g, p)) / len(g)  # noqa: E731
    tone["accuracy_ci95"] = [round(x, 1) for x in M.bootstrap_ci(acc, gold, [p.tone for p in preds], n=1000, seed=7)]
    raw = [classify_text(r["testo"], "post")[0] for r in rows]
    refined = [tn.refine_sentiment(s, p)[0] for s, p in zip(raw, preds)]
    gs = [r["sentiment"] for r in rows]
    errors = [{"id": r["id"], "testo": r["testo"], "atteso": g, "previsto": p.tone, "confidenza": p.confidence}
              for r, g, p in zip(rows, gold, preds) if g != p.tone]
    return {"n": len(rows), "tone": tone, "errors": errors,
            "sentiment": {"macro_f1_without_tone": round(M.macro_f1(gs, raw), 1),
                          "macro_f1_with_tone": round(M.macro_f1(gs, refined), 1),
                          "neg_recall_without_tone": round(M.negative_precision_recall(gs, raw)[1], 1),
                          "neg_recall_with_tone": round(M.negative_precision_recall(gs, refined)[1], 1),
                          "changed": sum(a != b for a, b in zip(raw, refined)),
                          "changed_correct": sum(a != b and b == g for a, b, g in zip(raw, refined, gs))}}


def _f(x) -> str:
    return f"{x:.1f}".replace(".", ",") if isinstance(x, float) else str(x)


def render(m: dict) -> str:
    t, s = m["tone"], m["sentiment"]
    lines = [
        "# Tono — misura sul set di sviluppo",
        "",
        f"> Documento GENERATO da `ml/reptech_ml/tone_eval.py` (regole `{tn.RULES_VERSION}`). Non modificare a "
        "mano: `cd ml && python -m reptech_ml.tone_eval > ../docs/reptech/tono-validazione-sviluppo.md`.",
        "",
        f"Set: `ml/data/tone/tone_devset.jsonl`, {m['n']} frasi scritte a mano (8 per tono, con casi difficili: ironia "
        "senza marcatori, negazioni, toni misti). **Non è una validazione indipendente** — le frasi sono state scritte "
        "da chi ha scritto le regole — ma documenta il comportamento del metodo; la validazione si fa sul golden set "
        "annotato (colonna `tono`) da Monitoraggio modelli → Valutazione, con lo stesso calcolo.",
        "",
        "## Tono (regole)",
        "",
        f"- Accuratezza: **{_f(t['accuracy'])}%** (IC 95% bootstrap {_f(t['accuracy_ci95'][0])}–{_f(t['accuracy_ci95'][1])}%)",
        f"- Macro-F1 sui toni: **{_f(t['macro_f1'])}%**",
        "",
        "Storia: prima misura (regole appena scritte) 84,4% di accuratezza e 85,2% di macro-F1. Dopo quella "
        "misura sono stati corretti SOLO due difetti di implementazione emersi dagli errori, cioè flessioni non "
        "coperte (\"ottima\": la regola aveva solo \"ottimo\"; \"esasperante\": il confine di parola bloccava la "
        "radice). Le altre regole non sono state adattate al set: gli errori restanti sono il limite reale del "
        "metodo a regole.",
        "",
        "| Tono | Supporto | Precision | Recall | F1 |",
        "|---|---:|---:|---:|---:|",
    ]
    lines += [f"| {x['label']} | {x['support']} | {_f(x['precision'])} | {_f(x['recall'])} | {_f(x['f1'])} |"
              for x in t["per_tone"]]
    lines += ["", "### Calibrazione della confidenza", "",
              "Una confidenza alta deve corrispondere a un'accuratezza alta.", "",
              "| Confidenza | Testi | Accuratezza |", "|---|---:|---:|"]
    lines += [f"| {_f(float(b['from']))}–{_f(float(b['to']))} | {b['n']} | {_f(b['accuracy'])}% |" for b in t["calibration"]]
    lines += ["", "## Contributo del tono alla sentiment analysis (classificatore lessicale di ripiego)", "",
              "La regola \"sarcasmo su sentiment neutro → negativo\" è stata aggiunta dopo lo smoke sui dati "
              "dimostrativi (\"grazie tante per le nuove commissioni\" restava neutro), non per migliorare questo set.",
              "",
              f"- Macro-F1 sentiment: {_f(s['macro_f1_without_tone'])}% senza tono → **{_f(s['macro_f1_with_tone'])}%** con tono",
              f"- Recall sui negativi: {_f(s['neg_recall_without_tone'])}% → **{_f(s['neg_recall_with_tone'])}%**",
              f"- Testi il cui sentiment è cambiato: {s['changed']} (di cui corretti dopo il cambio: {s['changed_correct']})",
              "", "## Errori (per l'analisi qualitativa)", "", "| Id | Atteso | Previsto | Conf. | Testo |", "|---|---|---|---:|---|"]
    lines += [f"| {e['id']} | {e['atteso']} | {e['previsto']} | {_f(e['confidenza'])} | {e['testo']} |" for e in m["errors"]]
    lines.append("")
    return "\n".join(lines)


def write_xlsx(rows: list[dict], path: str) -> None:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["testo", "fonte", "sentiment", "tono"])
    for r in rows:
        ws.append([r["testo"], "post", r["sentiment"], r["tono"]])
    wb.save(path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xlsx", help="scrive il set in Excel per la valutazione da interfaccia")
    a = ap.parse_args(argv)
    rows = load()
    if a.xlsx:
        write_xlsx(rows, a.xlsx)
        print(f"scritto {a.xlsx} ({len(rows)} righe)", file=sys.stderr)
        return 0
    sys.stdout.write(render(measure(rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
