"""Linee guida di annotazione RepTech — SORGENTE UNICA.

Usate sia dal prompt di distillazione LLM (Task 6) sia dagli annotatori umani del golden set
(Task 9): se divergessero, l'LLM e le persone etichetterebbero cose diverse e il golden set non
misurerebbe il modello. Il documento `docs/reptech/linee-guida-annotazione.md` è GENERATO da
`render_markdown()` (test di allineamento in `tests/test_guidelines.py`).

Rigenerare il documento:  cd backend && python -m app.reptech.core.guidelines > ../docs/reptech/linee-guida-annotazione.md
"""
from __future__ import annotations

from app.reptech.core.labels import SENTIMENT_CLASSES
from app.reptech.core.tone import TONE_DEFINITION, TONES

VERSION = "v2"   # v2: tono (RF-SOCIAL-QUAL-001)

GENERAL_PRINCIPLES: tuple[str, ...] = (
    "Il testo è mostrato con i nomi degli intermediari mascherati: [ENTE_TARGET] è l'ente vigilato "
    "oggetto dell'analisi, [ENTE_ALTRO] qualunque altro ente. Si valuta SEMPRE la posizione "
    "espressa verso [ENTE_TARGET], non il tono generale del testo.",
    "Ironia e sarcasmo si annotano secondo il significato inteso, non secondo le parole "
    "(\"Complimenti [ENTE_TARGET], terzo giorno senza app, bravissimi\" è negativo).",
    "Un fatto negativo che coinvolge i clienti dell'ente (es. una truffa di terzi) è negativo "
    "verso l'ente solo se il testo lo indica come responsabile, inadempiente o inerte; se l'ente "
    "è solo il contesto o si attiva per tutelare i clienti, il sentiment verso l'ente è neutro o positivo.",
    "Domande informative, annunci, comunicati e notizie senza giudizio sull'ente sono neutri.",
    "Nel dubbio tra due classi adiacenti scegliere la meno estrema e annotarlo nel campo note.",
    "Non usare conoscenze esterne sull'ente: conta solo ciò che è scritto nel testo.",
)

SENTIMENT_DEFINITIONS: dict[str, dict] = {
    "fortemente negativo": {
        "definizione": "Accusa esplicita di illecito o scorrettezza, danno economico concreto "
                       "subito, linguaggio di forte rabbia o disprezzo, minaccia di azioni legali "
                       "o richiesta di intervento di autorità (Banca d'Italia, ABF, avvocato).",
        "esempi": (
            "[ENTE_TARGET] mi ha prelevato 800€ senza autorizzazione e nessuno risponde. Vi denuncio.",
            "Truffatori. Mi avete bloccato il conto da un mese senza motivo, ho fatto ricorso all'ABF.",
            "L'inchiesta accusa [ENTE_TARGET] di aver venduto ai clienti prodotti rischiosi nascondendo i costi.",
        ),
    },
    "negativo": {
        "definizione": "Lamentela, insoddisfazione o critica senza accusa grave né danno concreto "
                       "dichiarato: disservizi, attese, costi percepiti come alti, assistenza scadente.",
        "esempi": (
            "Da due giorni l'app di [ENTE_TARGET] non funziona, che pazienza.",
            "Ho chiamato tre volte il servizio clienti e ancora nessuna risposta sul mutuo.",
            "Commissioni aumentate di nuovo, sto pensando di cambiare banca.",
        ),
    },
    "neutro": {
        "definizione": "Nessun giudizio sull'ente: informazioni, domande, notizie fattuali, "
                       "annunci, testi misti in cui positivo e negativo si bilanciano.",
        "esempi": (
            "Qualcuno sa se [ENTE_TARGET] apre il sabato in via Roma?",
            "[ENTE_TARGET] ha pubblicato i risultati del terzo trimestre.",
            "Attenzione agli SMS falsi a nome di [ENTE_TARGET]: la banca ricorda di non cliccare sui link.",
        ),
    },
    "positivo": {
        "definizione": "Apprezzamento, soddisfazione, ringraziamento o giudizio favorevole "
                       "moderato sull'ente o su un suo servizio.",
        "esempi": (
            "Problema con la carta risolto in giornata, grazie [ENTE_TARGET].",
            "Mi trovo bene con l'app di [ENTE_TARGET], semplice e veloce.",
            "Buona iniziativa di [ENTE_TARGET] sull'educazione finanziaria nelle scuole.",
        ),
    },
    "fortemente positivo": {
        "definizione": "Entusiasmo esplicito, lode forte o raccomandazione convinta dell'ente, "
                       "gratitudine marcata per un aiuto concreto.",
        "esempi": (
            "[ENTE_TARGET] è la migliore banca che abbia mai avuto, la consiglio a tutti!",
            "Mi hanno rimborsato subito la truffa subita, personale eccezionale. Grazie di cuore [ENTE_TARGET]!",
        ),
    },
}

INTERLOCUTION_DEFINITION = {
    "definizione": "È un'interlocuzione (RF-SOCIAL-OBB-003) un post in cui l'utente manifesta un "
                   "PROBLEMA o una DIFFICOLTÀ personale nei confronti di [ENTE_TARGET] "
                   "(disservizio, reclamo, richiesta di aiuto su un proprio rapporto). "
                   "Non sono interlocuzioni: opinioni generiche, notizie, commenti su fatti di terzi.",
    "esempi_si": (
        "@[ENTE_TARGET] ho chiamato al call center senza ricevere risposte.",
        "[ENTE_TARGET] mi ha bloccato la carta all'estero e non riesco a sbloccarla.",
    ),
    "esempi_no": (
        "L'inchiesta giornalistica su [ENTE_TARGET] è molto interessante.",
        "[ENTE_TARGET] chiude 50 filiali nel 2026.",
    ),
    "esplicita_implicita": "Esplicita se l'utente si rivolge all'account dell'ente (tag/@); "
                           "implicita se l'ente è solo nominato nel testo. Si deduce "
                           "automaticamente dal testo originale: l'annotatore NON la marca.",
}

TOPIC_RULES: tuple[str, ...] = (
    "Topic primario = l'argomento del Dizionario Tematico su cui verte il testo (la lamentela, la "
    "domanda o la notizia principale). Uno solo.",
    "Topic secondari = altri argomenti del dizionario trattati in modo non marginale (0–2).",
    "\"Nessuno\" se nessun topic del dizionario è centrale nel testo: non forzare un topic "
    "solo perché compare una parola chiave.",
    "La parola chiave è un indizio, non la regola: \"non ho mai avuto truffe con loro\" non è il topic truffe.",
    "Nel dubbio tra due topic scegliere quello più specifico e indicarlo nelle note.",
)


def render_markdown() -> str:
    lines = [
        f"# Linee guida di annotazione RepTech ({VERSION})",
        "",
        "> Documento GENERATO da `backend/app/reptech/core/guidelines.py` (sorgente unica per annotatori e "
        "prompt LLM). Non modificare a mano: modificare il modulo e rigenerare.",
        "",
        "## Principi generali",
        "",
    ]
    lines += [f"{i}. {p}" for i, p in enumerate(GENERAL_PRINCIPLES, 1)]
    lines += ["", "## Sentiment verso l'ente (5 classi)", ""]
    for c in SENTIMENT_CLASSES:
        d = SENTIMENT_DEFINITIONS[c]
        lines += [f"### {c}", "", d["definizione"], "", "Esempi:", ""]
        lines += [f"- «{e}»" for e in d["esempi"]]
        lines.append("")
    lines += ["## Interlocuzione (sì/no)", "", INTERLOCUTION_DEFINITION["definizione"], "",
              "Sì:", ""]
    lines += [f"- «{e}»" for e in INTERLOCUTION_DEFINITION["esempi_si"]]
    lines += ["", "No:", ""]
    lines += [f"- «{e}»" for e in INTERLOCUTION_DEFINITION["esempi_no"]]
    lines += ["", INTERLOCUTION_DEFINITION["esplicita_implicita"], "", "## Topic", ""]
    lines += [f"{i}. {r}" for i, r in enumerate(TOPIC_RULES, 1)]
    lines += ["", "## Tono (solo post degli utenti)", "", TONE_DEFINITION, ""]
    for tid, d in TONES.items():
        lines += [f"### {d['label']} (`{tid}`)", "", d["definizione"], "", "Esempi:", ""]
        lines += [f"- «{e}»" for e in d["esempi"]]
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":  # pragma: no cover
    print(render_markdown(), end="")
