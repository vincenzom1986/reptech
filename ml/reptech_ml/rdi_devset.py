"""Set di sviluppo REALISTICO per la prova RDI, generato da un LLM (Foundry o altro provider).

I kit di `rdi_kit` hanno testi da modelli di frase: bastano per provare formati e pipeline, non
per tarare i modelli (sono troppo facili per i task 1-2 e troppo ripetitivi per il 3). Qui si
chiede all'LLM di SCRIVERE post credibili su specifiche decise a monte (topic, sentiment, stile,
difficoltà), quindi le etichette sono note per costruzione.

    python -m reptech_ml.rdi_devset --model azure/<deployment> --taxonomy T.json --out runs/dev --n 900

Esce un kit nello stesso formato di `rdi_kit` (variante A): training 1/3, test 2/3, golden.
NON sostituisce i dati della Banca: serve a tarare iperparametri e a misurare in modo plausibile.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from app.reptech.core.rdi.taxonomy import Taxonomy, load_taxonomy

STYLES = [
    "tweet breve e sfogato, con hashtag", "recensione su un sito di recensioni, 3-5 frasi",
    "commento sotto un post Facebook della banca", "messaggio su un forum di risparmiatori, tono riflessivo",
    "post Instagram con emoji", "risposta in un thread, colloquiale con abbreviazioni (x, cmq, nn, xké)",
    "post con refusi e senza punteggiatura", "post lungo e dettagliato che racconta un'esperienza",
]
TWISTS = [
    "", "", "",
    # casi tipici del contesto Banca d'Italia (tutela della clientela), dove sbagliano i classificatori
    "è una NOTIZIA o un'informazione su truffe/frodi/disservizi riportata senza giudizio personale sull'intermediario",
    "il cliente ha subito un problema (es. truffa, addebito) ma loda come la banca lo ha gestito o rimborsato",
    "giudizio misto: critica un aspetto e ne apprezza un altro; il sentiment indicato è quello complessivo",
    "usa termini tecnici del settore (es. ABF, Euribor, surroga, TAEG, SCA, chargeback, Centrale rischi, esposto alla Banca d'Italia)",
    "è una domanda o una richiesta di consiglio ad altri utenti",
    "usa l'ironia o il sarcasmo (lodi apparenti che in realtà sono critiche)",
    "usa una negazione che ribalta il senso (es. 'non posso lamentarmi')",
    "esprimi il giudizio in modo implicito, senza parole esplicitamente positive o negative",
    "cita un intermediario con un nome inventato",
]
SENT_DESC = {"positivo": "giudizio complessivamente POSITIVO verso l'intermediario/prodotto/servizio/esperienza",
             "negativo": "giudizio complessivamente NEGATIVO verso l'intermediario/prodotto/servizio/esperienza",
             "neutro": "nessun giudizio: domanda, informazione, notizia o racconto neutro"}

SYSTEM = (
    "Scrivi post realistici in italiano, come quelli pubblicati da clienti di banche e intermediari finanziari "
    "su social, forum e siti di recensioni. Ogni post deve rispettare ESATTAMENTE la specifica: parla in modo "
    "chiaro e non incidentale di TUTTI i topic indicati e di NESSUN altro topic dell'elenco; se i topic sono "
    "vuoti il post non tocca nessun topic dell'elenco (può parlare d'altro o citare la banca di sfuggita). "
    "Varia lessico e struttura: evita di ripetere le parole del nome del topic, usa sinonimi e parafrasi. "
    'Rispondi SOLO con un array JSON: [{"i": 1, "testo": "..."}]'
)


def _specs(tax: Taxonomy, n: int, rng: random.Random) -> list[dict]:
    leaves = tax.names
    out = []
    for _ in range(n):
        r = rng.random()
        k = 0 if r < 0.12 else 1 if r < 0.62 else 2 if r < 0.90 else 3
        chosen = rng.sample(leaves, min(k, len(leaves)))
        topics = tax.finalize(chosen)
        sent = rng.choices(["negativo", "positivo", "neutro"], weights=[45, 25, 30])[0]
        out.append({"topics": topics, "sentiment": sent, "stile": rng.choice(STYLES), "variante": rng.choice(TWISTS)})
    return out


def _user(tax: Taxonomy, batch: list[dict]) -> str:
    elenco = "\n".join(f"- {n.name}" + (f" (specificazione di {n.parent})" if n.parent else "") +
                       (f": {n.description}" if n.description else "") for n in tax.nodes)
    req = [{"i": i, "topic": s["topics"] or "NESSUNO", "sentiment": SENT_DESC[s["sentiment"]], "stile": s["stile"],
            "accorgimento": s["variante"] or "nessuno"} for i, s in enumerate(batch, 1)]
    return "ELENCO DEI TOPIC:\n" + elenco + "\n\nPOST DA SCRIVERE:\n" + json.dumps(req, ensure_ascii=False)


def generate(tax: Taxonomy, n: int, complete: Callable[[list[dict]], str], *, batch_size: int = 8,
             concurrency: int = 8, seed: int = 11) -> list[dict]:
    from app.reptech.core.rdi.llm import _first_json
    rng = random.Random(seed)
    specs = _specs(tax, n, rng)
    batches = [specs[i:i + batch_size] for i in range(0, len(specs), batch_size)]

    def run(batch):
        for _ in range(3):
            try:
                arr = _first_json(complete([{"role": "system", "content": SYSTEM},
                                            {"role": "user", "content": _user(tax, batch)}]), list)
                by_i = {o.get("i"): o.get("testo") for o in arr or [] if isinstance(o, dict)}
                if all(isinstance(by_i.get(i), str) and by_i[i].strip() for i in range(1, len(batch) + 1)):
                    return [{**s, "testo": " ".join(by_i[i].split())} for i, s in enumerate(batch, 1)]
            except Exception:                        # noqa: BLE001
                continue
        return []
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        rows = [r for part in pool.map(run, batches) for r in part]
    return rows


def write_kit(rows: list[dict], tax_bytes: bytes, out_dir: str | Path, *, seed: int = 11) -> dict[str, Path]:
    rng = random.Random(seed)
    rows = rows[:]
    rng.shuffle(rows)
    n_train = len(rows) // 3
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    def csvb(table):
        buf = io.StringIO(newline="")
        csv.writer(buf, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\n").writerows(table)
        return buf.getvalue().encode("utf-8")
    ids = [str(i) for i in rng.sample(range(10000, 99999), len(rows))]
    tr, te = list(zip(ids, rows))[:n_train], list(zip(ids, rows))[n_train:]
    files = {"taxonomy": out / "tassonomia.json", "train": out / "training_set.csv",
             "test": out / "dataset_test.csv", "golden": out / "golden_test.csv"}
    files["taxonomy"].write_bytes(tax_bytes)
    files["train"].write_bytes(csvb([["id", "testo", "sentiment", "topic"]] +
                                    [[i, r["testo"], r["sentiment"], "|".join(r["topics"])] for i, r in tr]))
    files["test"].write_bytes(csvb([["id", "testo"]] + [[i, r["testo"]] for i, r in te]))
    files["golden"].write_bytes(csvb([["id", "sentiment", "topic"]] +
                                     [[i, r["sentiment"], "|".join(r["topics"])] for i, r in te]))
    (out / "specifiche.jsonl").write_text("\n".join(json.dumps({"id": i, **r}, ensure_ascii=False) for i, r in zip(ids, rows)),
                                          "utf-8")
    return files


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Set di sviluppo realistico per la prova RDI (generato da LLM)")
    ap.add_argument("--model", required=True)
    ap.add_argument("--taxonomy", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=900)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--temperature", type=float, default=0.9, help="varietà dei testi (ignorata con --reasoning)")
    ap.add_argument("--reasoning", default="", help="livello di ragionamento per i modelli che lo richiedono (GPT-6)")
    a = ap.parse_args(argv)
    from app.reptech.core.rdi.llm import litellm_complete
    tb = Path(a.taxonomy).read_bytes()
    rows = generate(load_taxonomy(tb), a.n,
                    litellm_complete(a.model, timeout=180, temperature=a.temperature,
                                     reasoning_effort=a.reasoning or None), seed=a.seed)
    files = write_kit(rows, tb, a.out, seed=a.seed)
    print(f"{len(rows)} post generati su {a.n} richiesti")
    for k, p in files.items():
        print(f"{k}: {p}")


if __name__ == "__main__":
    main()
