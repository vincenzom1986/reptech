"""Export sintetici nel formato `export.csv` di research-insight, per provare la pipeline
end-to-end prima dei dati reali. Testi FINTI su enti del dizionario (di default il template
"Banca Esempio"): non usarli mai per addestrare o valutare modelli."""
from __future__ import annotations

import csv
import random
from pathlib import Path

from reptech_ml.dictionaries import Entity, Topic

_TEMPLATES = {
    "fortemente negativo": ("{ent} mi ha {kw} e nessuno risponde, vi denuncio all'ABF",
                            "Vergogna {ent}: {kw}, ho perso 900 euro. Truffatori."),
    "negativo": ("Con {ent} ancora problemi di {kw}, che pazienza",
                 "{ent} servizio deludente sul {kw}, sto pensando di cambiare"),
    "neutro": ("Qualcuno sa come funziona il {kw} con {ent}?",
               "{ent} ha pubblicato le nuove condizioni su {kw}"),
    "positivo": ("Problema di {kw} risolto in giornata, grazie {ent}",
                 "Mi trovo bene con {ent} per il {kw}"),
    "fortemente positivo": ("{ent} eccezionale sul {kw}, la consiglio a tutti!",
                            "Grazie di cuore {ent}, per il {kw} personale fantastico!"),
}
_NEWS = ("L'inchiesta su {ent} e il {kw}: i clienti chiedono chiarezza",
         "{ent}, novità sul {kw} per i correntisti")


def synthetic_export(path: str | Path, entities: list[Entity], topics: list[Topic], n: int = 500,
                     *, news_share: float = 0.3, seed: int = 0) -> Path:
    from app.exports.csv import _HEADER

    rng = random.Random(seed)
    classes = list(_TEMPLATES)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=_HEADER, extrasaction="ignore")
        w.writeheader()
        for i in range(1, n + 1):
            e = rng.choice(entities)
            t = rng.choice(topics)
            kw = rng.choice(t.keywords)
            news = rng.random() < news_share
            cls = rng.choice(classes)
            if news:
                text, channel = rng.choice(_NEWS).format(ent=e.name, kw=kw), "News"
            else:
                handles = [h for hs in e.accounts.values() for h in hs]
                ent = "@" + handles[0] if handles and rng.random() < 0.4 else e.name
                text, channel = rng.choice(_TEMPLATES[cls]).format(ent=ent, kw=kw), rng.choice(("Twitter", "Facebook", "Trustpilot"))
            score = {"fortemente negativo": -0.8, "negativo": -0.4, "neutro": 0.0,
                     "positivo": 0.4, "fortemente positivo": 0.8}[cls]
            w.writerow({"id": i, "text": f"{text} (#{i})", "channel": channel, "language": "it",
                        "author_handle": f"utente{rng.randint(1, n // 3)}",
                        "sentiment": "" if news else score,
                        "published_at": f"2026-0{rng.randint(1, 9)}-1{rng.randint(0, 9)} 10:00:00"})
    return p
