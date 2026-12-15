"""Kit FINTI per provare la prova RDI prima di avere i dati veri (tassonomia, training, test, golden).

Il formato reale si conosce solo il giorno della prova: le tre varianti cambiano di proposito
nomi dei campi, separatori, formati di file, forma degli id e della tassonomia.

    python -m reptech_ml.rdi_kit --out runs/kit_a --variant A

I testi sono costruiti da frammenti (con negazioni, ironia, post senza topic): servono a
provare la pipeline e i formati, NON misurano la qualità dei modelli.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import random
from pathlib import Path

from openpyxl import Workbook

# (nome, genitore, propagazione, descrizione, frammenti)
TAXONOMY: list[tuple[str, str | None, bool, str, list[str]]] = [
    ("Credito ai consumatori", None, False, "Finanziamenti alle famiglie per beni e servizi",
     ["il finanziamento per la cucina", "il credito al consumo", "la richiesta di finanziamento"]),
    ("Prestito personale", "Credito ai consumatori", True, "Prestito non finalizzato",
     ["il prestito personale", "la rata del prestito", "un prestito di 15 mila euro"]),
    ("Cessione del quinto", "Credito ai consumatori", True, "Prestito con trattenuta sullo stipendio o pensione",
     ["la cessione del quinto", "la trattenuta in busta paga", "il quinto della pensione"]),
    ("Carte revolving", "Credito ai consumatori", False, "Carte con rimborso rateale del credito",
     ["la carta revolving", "il credito revolving", "gli interessi della revolving"]),
    ("Mutui", None, False, "Mutui ipotecari per l'acquisto della casa",
     ["il mutuo per la casa", "la pratica del mutuo", "la perizia dell'immobile"]),
    ("Surroga", "Mutui", True, "Portabilità del mutuo verso altra banca",
     ["la surroga del mutuo", "la portabilità del mutuo", "il trasferimento del mutuo"]),
    ("Tasso variabile", "Mutui", False, "Andamento delle rate a tasso variabile",
     ["la rata a tasso variabile", "l'euribor", "l'aumento dei tassi"]),
    ("Conti correnti", None, False, "Apertura, gestione e chiusura del conto",
     ["il conto corrente", "l'apertura del conto", "il saldo del conto"]),
    ("Home banking", "Conti correnti", True, "Servizi online e app della banca",
     ["l'app della banca", "l'home banking", "l'accesso online"]),
    ("Chiusura del conto", "Conti correnti", True, "Recesso ed estinzione del conto",
     ["la chiusura del conto", "il recesso dal conto", "l'estinzione del conto"]),
    ("Costi, spese e commissioni", None, False, "Canoni, commissioni e spese addebitate",
     ["le commissioni", "il canone mensile", "le spese di tenuta conto", "un addebito di 30 euro"]),
    ("Informativa precontrattuale", None, False, "Chiarezza delle informazioni prima della firma",
     ["il foglio informativo", "il documento di sintesi", "le condizioni prima della firma"]),
    ("Truffe e frodi", None, False, "Operazioni fraudolente a danno dei clienti",
     ["una truffa", "un addebito non autorizzato", "un finto operatore"]),
    ("Phishing", "Truffe e frodi", True, "Messaggi e siti fraudolenti per rubare credenziali",
     ["un sms di phishing", "una mail falsa della banca", "un link fraudolento"]),
    ("Assistenza clienti", None, False, "Contatti con il servizio clienti e reclami",
     ["il servizio clienti", "il numero verde", "la filiale"]),
    ("Reclami", "Assistenza clienti", True, "Presentazione e gestione dei reclami",
     ["il reclamo", "la risposta al reclamo", "l'esposto"]),
    ("Bonifici", None, False, "Bonifici ordinari e istantanei",
     ["il bonifico", "il bonifico istantaneo", "l'accredito del bonifico"]),
]

FRAMES = {
    "negativo": [
        "Sono furioso: {a} è un disastro.", "{A} mi sta rovinando la vita.",
        "Ancora problemi con {a}, nessuno risponde.", "Esperienza pessima con {a} e {b}.",
        "Mai più: {a} si è rivelato un incubo.", "Vergognoso come gestiscono {a}.",
        "Complimenti davvero, terzo mese che aspetto per {a}. Bravissimi.",       # ironia
        "Fantastico, {a} bloccato di nuovo proprio oggi. Che efficienza!",        # ironia
        "Non mi aspettavo nulla di buono da {a} e infatti nessuna sorpresa.",
        "Ho dovuto insistere per settimane su {a}, e poi anche {b}.",
    ],
    "positivo": [
        "Devo ammetterlo, {a} è stato gestito benissimo.", "Grazie per {a}, tutto chiarito in un giorno.",
        "Non sono affatto deluso da {a}, anzi.",                                  # negazione
        "Ottima esperienza con {a} e anche con {b}.", "Finalmente {a} senza intoppi, consigliato.",
        "Temevo il peggio per {a}, invece tutto perfetto.",
        "Nessun problema con {a}: veloci e gentili.",                             # negazione
    ],
    "neutro": [
        "Qualcuno sa come funziona {a}?", "Domani vado in banca per {a}.",
        "Leggo che cambiano le regole per {a}.", "Info: per {a} servono documenti?",
        "Sto confrontando {a} e {b} di due banche.", "Oggi ho chiesto informazioni su {a}.",
    ],
}
OFF_TOPIC = {
    "negativo": ["Che giornata orribile, piove da tre giorni.", "Odio il traffico del lunedì mattina."],
    "positivo": ["Bellissima giornata al mare con gli amici!", "Che spettacolo la partita di ieri."],
    "neutro": ["Qualcuno ha visto il programma di ieri sera?", "Domani si torna al lavoro."],
}
INCIDENTAL = ["Sono passato davanti alla banca e ho preso un caffè.", "Ho incontrato un amico che lavora in banca."]

IRONIC = {"Complimenti davvero, terzo mese che aspetto per {a}. Bravissimi.",
          "Fantastico, {a} bloccato di nuovo proprio oggi. Che efficienza!"}
# Frammenti che descrivono un danno: con le cornici positive o neutre generiche danno frasi senza senso
# («Ottima esperienza con un sms di phishing»). Con `coerente` usano cornici dedicate.
HARMFUL = {"una truffa", "un addebito non autorizzato", "un finto operatore", "un sms di phishing",
           "una mail falsa della banca", "un link fraudolento"}
HARMFUL_FRAMES = {
    "positivo": ["Grazie alla banca: hanno fermato {a} in tempo.", "Per fortuna la banca ha bloccato subito {a}, ottimo servizio.",
                 "Temevo {a}, ma la banca mi ha aiutato benissimo."],
    "neutro": ["Mi hanno segnalato {a}: a chi devo rivolgermi?", "Leggo che in questi giorni circola {a}.",
               "Qualcuno sa cosa fare in caso di {a}?"],
}
# Frammenti che non reggono un tono positivo: in un post positivo si usa un altro frammento dello stesso tema.
NOT_POSITIVE = {"l'aumento dei tassi": "la rata a tasso variabile"}


_PREP = [(" da il ", " dal "), (" su il ", " sul "), (" di il ", " del "), (" a il ", " al "),
         (" da la ", " dalla "), (" su la ", " sulla "), (" di la ", " della "), (" a la ", " alla "),
         (" da l'", " dall'"), (" su l'", " sull'"), (" di l'", " dell'"), (" a l'", " all'"),
         (" da gli ", " dagli "), (" su gli ", " sugli "), (" di gli ", " degli "), (" a gli ", " agli "),
         (" da le ", " dalle "), (" su le ", " sulle "), (" di le ", " delle "), (" a le ", " alle ")]


def _preposizioni(text: str) -> str:
    """Preposizioni articolate: le cornici incollano «da» + «il servizio» → «dal servizio»."""
    for a, b in _PREP:
        text = text.replace(a, b)
    return text


class KitOptions:
    """Parametri della generazione: mix del sentiment (pesi), quota di post fuori tema e di ironia fra i negativi,
    coerenza fra tono e tema. I valori predefiniti sono quelli dei kit A/B/C."""

    def __init__(self, *, negativo: float = 45, positivo: float = 25, neutro: float = 30, fuori_tema: float = 0.10,
                 incidentali: float = 0.03, ironia: float | None = None, coerente: bool = True):
        if min(negativo, positivo, neutro) < 0 or negativo + positivo + neutro <= 0:
            raise ValueError("mix del sentiment non valido")
        if not (0 <= fuori_tema <= 1 and 0 <= incidentali <= 1 and fuori_tema + incidentali <= 1):
            raise ValueError("quote di fuori tema non valide")
        if ironia is not None and not 0 <= ironia <= 1:
            raise ValueError("quota di ironia non valida")
        self.weights = [negativo, positivo, neutro]
        self.fuori_tema, self.incidentali, self.ironia, self.coerente = fuori_tema, incidentali, ironia, coerente


def _post(rng: random.Random, opt: KitOptions | None = None) -> tuple[str, str, list[str]]:
    opt = opt or KitOptions()
    sent = rng.choices(["negativo", "positivo", "neutro"], weights=opt.weights)[0]
    r = rng.random()
    if r < opt.fuori_tema:
        return rng.choice(OFF_TOPIC[sent]), sent, []
    if r < opt.fuori_tema + opt.incidentali:
        return rng.choice(INCIDENTAL), "neutro", []                    # riferimento incidentale
    k = rng.choices([1, 2], weights=[65, 35])[0]
    picked = rng.sample(TAXONOMY, k)
    frag = [rng.choice(t[4]) for t in picked]
    if opt.coerente and sent == "positivo":
        frag = [NOT_POSITIVE.get(f, f) for f in frag]
    a, b = frag[0], frag[1] if k > 1 else rng.choice(TAXONOMY[10][4])
    if k == 1 and "{b}" in " ".join(FRAMES[sent]):
        frames = [f for f in FRAMES[sent] if "{b}" not in f]
    else:
        frames = [f for f in FRAMES[sent] if ("{b}" in f) == (k > 1)] or FRAMES[sent]
    if sent == "negativo" and opt.ironia is not None:
        ironic = rng.random() < opt.ironia
        frames = [f for f in frames if (f in IRONIC) == ironic] or frames
    if opt.coerente and sent in HARMFUL_FRAMES and any(f in HARMFUL for f in frag):
        if k > 1:                                                      # il frammento dannoso va per primo
            picked, frag = ([picked[1], picked[0]], [frag[1], frag[0]]) if frag[1] in HARMFUL else (picked, frag)
            a = frag[0]
        frames = HARMFUL_FRAMES[sent]
        picked = picked[:1]                                            # le cornici dedicate citano un solo tema
    frame = rng.choice(frames)
    if opt.coerente:                       # «bloccato» non concorda con tutti i temi
        frame = frame.replace("Fantastico, {a} bloccato di nuovo", "Fantastico, di nuovo problemi con {a}")
    text = frame.format(a=a, b=b, A=a[:1].upper() + a[1:])
    if opt.coerente:
        text = _preposizioni(text)
    if rng.random() < 0.3:
        tail = " 😡" if sent == "negativo" else " 🙂" if sent == "positivo" or not opt.coerente else " #info"
        text += rng.choice([" #banca", " Qualcuno ha avuto lo stesso problema?", " @banca_help", tail])
    topics = [t[0] for t in picked]
    for t in picked:
        if t[1] and t[2] and t[1] not in topics:
            topics.append(t[1])
    order = [t[0] for t in TAXONOMY]
    return text, sent, sorted(set(topics), key=order.index)


def _taxonomy_json(variant: str):
    if variant == "A":     # lista piatta con campi italiani
        return [{"nome": n, "tipo": "Specificazione" if p else "Macro-topic", "parent_is_a": p,
                 "propagazione": prop, "descrizione": d} for n, p, prop, d, _ in TAXONOMY]
    if variant == "B":     # contenitore, campi inglesi, genitore per id, booleani come stringhe
        ids = {n: f"T{i:02d}" for i, (n, *_r) in enumerate(TAXONOMY, 1)}
        return {"versione": "1.0", "tassonomia": [
            {"id": ids[n], "name": n, "parent_is_a": ids[p] if p else "", "propagazione": "true" if prop else "false",
             "description": d} for n, p, prop, d, _ in TAXONOMY]}
    # C: annidata
    out = []
    for n, p, prop, d, _ in TAXONOMY:
        if p is None:
            out.append({"denominazione": n, "descrizione": d, "specificazioni": [
                {"denominazione": cn, "propagazione": cprop, "descrizione": cd}
                for cn, cp, cprop, cd, _ in TAXONOMY if cp == n]})
    return {"topics": out}


def _csv(rows: list[list[str]], delim: str, quote_all: bool) -> bytes:
    buf = io.StringIO(newline="")
    csv.writer(buf, delimiter=delim, quoting=csv.QUOTE_ALL if quote_all else csv.QUOTE_MINIMAL,
               lineterminator="\n").writerows(rows)
    return buf.getvalue().encode("utf-8")


def _xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_kit(out_dir: str | Path, variant: str = "A", *, n_train: int = 300, n_test: int = 600,
              seed: int = 7, options: KitOptions | None = None) -> dict[str, Path]:
    rng = random.Random(seed)
    posts = [_post(rng, options) for _ in range(n_train + n_test)]
    train, test = posts[:n_train], posts[n_train:]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if variant == "B":
        tid = [f"P-{i:05d}" for i in rng.sample(range(1, 99999), n_test)]
        trid = [f"T-{i:04d}" for i in range(1, n_train + 1)]
    else:
        trid = [str(i) for i in range(1, n_train + 1)]
        tid = [str(i) for i in rng.sample(range(1000, 9999), n_test)]
    files: dict[str, Path] = {}
    tax = _taxonomy_json(variant)
    files["taxonomy"] = out / "tassonomia.json"
    files["taxonomy"].write_text(json.dumps(tax, ensure_ascii=False, indent=2), "utf-8")
    if variant == "A":
        files["train"] = out / "training_set.csv"
        files["train"].write_bytes(_csv([["id", "testo", "sentiment", "topic"]] +
                                        [[i, t, s, "|".join(tp)] for i, (t, s, tp) in zip(trid, train)], ";", True))
        files["test"] = out / "dataset_test.csv"
        files["test"].write_bytes(_csv([["id", "testo"]] + [[i, t] for i, (t, _, _) in zip(tid, test)], ";", True))
    elif variant == "B":
        files["train"] = out / "Training.xlsx"
        files["train"].write_bytes(_xlsx([["ID", "Text", "Sentiment", "Topics"]] +
                                         [[i, t, s, "|".join(tp)] for i, (t, s, tp) in zip(trid, train)]))
        files["test"] = out / "Test.xlsx"
        files["test"].write_bytes(_xlsx([["ID", "Text"]] + [[i, t] for i, (t, _, _) in zip(tid, test)]))
    else:
        files["train"] = out / "train.csv"
        files["train"].write_bytes(_csv([["post_id", "contenuto", "polarita", "etichette"]] +
                                        [[i, t, s, json.dumps(tp, ensure_ascii=False)]
                                         for i, (t, s, tp) in zip(trid, train)], ",", False))
        files["test"] = out / "test.json"
        files["test"].write_text(json.dumps([{"post_id": int(i), "contenuto": t} for i, (t, _, _) in zip(tid, test)],
                                            ensure_ascii=False), "utf-8")
    files["golden"] = out / "golden_test.csv"           # SOLO per le nostre prove: la Banca non lo dà
    files["golden"].write_bytes(_csv([["id", "sentiment", "topic"]] +
                                     [[i, s, "|".join(tp)] for i, (_, s, tp) in zip(tid, test)], ";", True))
    return files


def kit_files(variant: str = "A", *, seed: int = 7, n_train: int = 300, n_test: int = 600,
              options: KitOptions | None = None) -> dict[str, tuple[str, bytes]]:
    """Come `build_kit`, ma in memoria: {"train"|"test"|"taxonomy"|"golden": (nome file, byte)}.
    Serve alla «Prova generale» del prodotto, che genera i kit sul server."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix="rdi_kit_") as tmp:
        return {k: (p.name, p.read_bytes()) for k, p in build_kit(tmp, variant, n_train=n_train, n_test=n_test,
                                                                    seed=seed, options=options).items()}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Kit finti per provare la prova RDI")
    ap.add_argument("--out", required=True)
    ap.add_argument("--variant", choices=["A", "B", "C"], default="A")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    for k, p in build_kit(a.out, a.variant, seed=a.seed).items():
        print(f"{k}: {p}")


if __name__ == "__main__":
    main()
