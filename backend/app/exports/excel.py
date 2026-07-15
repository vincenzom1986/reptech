from __future__ import annotations

import io

from openpyxl import Workbook

from app.ingest.normalize import FIELD_TYPES

_HEADER = ["id"] + list(FIELD_TYPES)


def mentions_workbook(rows: list[dict], summary: dict, indices: dict) -> bytes:
    # write_only: openpyxl non tiene le celle in RAM (77k righe × 25 col su Test01).
    # Vincolo: niente wb.active, i fogli si creano SOLO con create_sheet() e si puo'
    # solo append() — che e' gia' l'unico uso qui.
    wb = Workbook(write_only=True)
    ws = wb.create_sheet(title="Mentions")
    ws.append(_HEADER)
    for r in rows:
        ws.append([_cell(r.get(k)) for k in _HEADER])

    s = wb.create_sheet("Summary")
    s.append(["Metrica", "Valore"])
    s.append(["Totale mentions", summary.get("total_mentions")])
    s.append(["Reach totale", summary.get("total_reach")])
    s.append(["Engagement totale", summary.get("total_engagement")])
    s.append([])
    sb = summary.get("sentiment_breakdown", {})
    s.append(["Sentiment", "Conteggio"])
    for label, key in (("Positivo", "positive"), ("Neutro", "neutral"), ("Negativo", "negative"), ("N/D", "unknown")):
        s.append([label, sb.get(key, 0)])
    s.append([])
    s.append(["Canale", "Volume"])
    for c in summary.get("channel_breakdown", []):
        s.append([c.get("channel"), c.get("volume")])
    s.append([])
    s.append(["Indice di Visibilità", indices.get("visibility", {}).get("value")])
    rep = indices.get("reputational_impact", {})
    s.append(["Impatto Reputazionale", rep.get("value")])
    s.append(["Copertura sentiment", rep.get("coverage")])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _cell(value):
    # openpyxl accetta str/numeri/None/datetime; converte liste/dict a stringa.
    if isinstance(value, (list, dict)):
        return str(value)
    return value
