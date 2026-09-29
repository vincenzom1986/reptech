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


# ---------------------------------------------------------------------------------------------
# Dataset dimostrativo RepTech con thread (reclami, risposte dell'ente, reiterazioni, news)

_COMPLAINTS = {
    "conti": ["mi avete bloccato il conto da giorni e nessuno risponde", "il conto è bloccato, non riesco a pagare l'affitto",
              "chiusura del conto impossibile, è un mese che aspetto"],
    "app": ["l'app non funziona da ieri, non riesco a fare bonifici", "il codice otp non arriva, home banking inutilizzabile",
            "app down di nuovo, che pazienza", "complimenti, terzo giorno senza app. Bravissimi 👏",
            "ho paura di non riuscire a pagare l'affitto, l'app è bloccata da giorni"],
    "truffe": ["mi hanno truffato con un sms falso a nome vostro, rivoglio i miei soldi", "phishing a nome vostro, ho perso 800 euro, vergogna",
               "addebito non autorizzato sulla carta, vi denuncio", "se non mi rimborsate entro venerdì faccio ricorso all'ABF",
               "sono preoccupata, temo di aver perso i miei risparmi con quel link falso"],
    "commissioni": ["commissioni aumentate senza avviso, pessimo", "canone raddoppiato, sto pensando di chiudere il conto",
                    "grazie tante per le nuove commissioni, sempre generosi. Ancora una volta"],
    "mutui": ["la surroga del mutuo è ferma da tre mesi, nessuna risposta", "rata del mutuo sbagliata, chiedo un rimborso"],
}
_PRAISE = ["grazie, problema risolto in giornata", "app comoda e veloce, mi trovo bene", "personale gentile in filiale, bravi",
           "la migliore banca che abbia avuto, eccezionale"]
_QUESTIONS = ["qualcuno sa come posso aprire un conto online?", "come faccio a bloccare la carta dall'app?"]
_REPLIES = ["@{u} ci dispiace per il disagio, ci scriva in privato con i suoi dati così verifichiamo",
            "@{u} buongiorno, abbiamo preso in carico la segnalazione, la contattiamo a breve",
            "@{u} grazie della segnalazione, ci invii un messaggio diretto"]
# seguito dopo la risposta dell'ente (esito, RF-WEB-DASH-SOC-OBB-009)
_FOLLOW_OK = ["@{e} grazie, problema risolto!", "@{e} tutto a posto ora, grazie per l'aiuto", "@{e} sbloccato, gentilissimi"]
_FOLLOW_KO = ["@{e} ancora nulla, nessuna risposta in privato", "@{e} non è stato risolto niente, il problema persiste"]
_ENTITY_CONFIRM = ["@{u} siamo lieti che il problema sia stato risolto, a presto!"]
_INSTITUTIONAL = ["Nuova app più veloce e sicura: scoprila!", "Ricorda: non chiediamo mai codici via SMS. Attenzione al phishing.",
                  "Filiali aperte anche il sabato mattina in tutta Italia."]
_RT_NEWS = [("{n} multata per pratiche scorrette sui conti", "L'autorità ha sanzionato {n} per pratiche commerciali scorrette nella gestione dei conti correnti dei clienti."),
         ("{n}, boom di segnalazioni per un'ondata di phishing", "Numerosi clienti di {n} hanno segnalato SMS falsi: la banca invita alla prudenza."),
         ("{n} presenta i risultati: utile in crescita", "{n} ha chiuso il trimestre con utili in crescita e nuovi investimenti digitali."),
         ("Disservizio all'app di {n}, clienti senza bonifici", "Per diverse ore l'app di {n} non ha funzionato, generando proteste online."),
         ("{n} apre nuove filiali al Sud", "{n} ha annunciato l'apertura di nuove filiali e l'assunzione di consulenti per le famiglie."),
         ("Mutui, {n} taglia i tassi per i giovani", "{n} riduce il tasso dei mutui per gli under 36 e semplifica la surroga.")]
# ondata di articoli negativi su un ente in un mese (per mostrare le anomalie RF-NEWS-QUAN-002)
_RT_WAVE = [("Truffe via sms, i clienti di {n} denunciano: svuotati i conti",
             "Decine di clienti di {n} hanno denunciato truffe con sms falsi e phishing: conti svuotati, rimborsi negati e nessuna risposta dall'assistenza."),
            ("Phishing a nome di {n}: esposti e ricorsi dei clienti truffati",
             "Associazioni dei consumatori contro {n}: la banca non rimborsa i clienti truffati dal phishing, pioggia di esposti e ricorsi."),
            ("Clienti di {n} truffati, scandalo sui rimborsi negati",
             "Scandalo sui rimborsi negati da {n} ai clienti truffati: le frodi via sms si moltiplicano.")]
REPTECH_HEADER = ["Id", "Author", "Message", "Date", "Channel", "Parent Post Id", "Title", "Likes", "Shares", "Language", "Url"]


def synthetic_reptech_export(path, entities: list[Entity], n_users: int = 400, *, months: int = 12,
                             end=(2026, 9), seed: int = 0) -> Path:
    """Export in stile Brandwatch con thread: reclami espliciti/impliciti, risposte dell'ente (con
    parent id o solo @menzione), casi senza risposta, reiterazioni, post istituzionali, articoli.
    Solo per demo e test: testi e numeri inventati."""
    import datetime as dt

    rng = random.Random(seed)
    ey, em = end
    start = dt.datetime(ey - (1 if months >= em else 0), ((em - months) % 12) + 1, 1)
    span = (dt.datetime(ey, em, 20) - start).total_seconds()   # fine periodo: 20 del mese finale
    rows, seq = [], [0]

    def nid():
        seq[0] += 1
        return f"P{seq[0]:06d}"

    def when():
        return start + dt.timedelta(seconds=rng.random() * span)

    def handle(e):
        return next(iter(e.accounts.values()))[0]

    def emit(author, text, t, channel="Twitter", parent="", title="", likes=0, shares=0):
        i = nid()
        rows.append({"Id": i, "Author": author, "Message": text, "Date": t.strftime("%Y-%m-%d %H:%M"),
                     "Channel": channel, "Parent Post Id": parent, "Title": title, "Likes": likes, "Shares": shares,
                     "Language": "it", "Url": f"https://example.org/{channel.lower()}/{i}"})
        return i

    weights = [6, 4, 3, 3, 2, 1][:len(entities)] + [1] * max(0, len(entities) - 6)
    for u in range(n_users):
        user = f"utente{u:04d}"
        e = rng.choices(entities, weights=weights)[0]
        kind = rng.random()
        t = when()
        explicit = rng.random() < 0.55
        target = f"@{handle(e)}" if explicit else e.name.replace(" S.p.A.", "")
        if kind < 0.55:                                   # reclamo (interlocuzione)
            topic = rng.choice(list(_COMPLAINTS))
            text = f"{target} {rng.choice(_COMPLAINTS[topic])}" if explicit else f"Con {target} {rng.choice(_COMPLAINTS[topic])}"
            pid = emit(user, text, t, channel=rng.choice(["Twitter", "Twitter", "Facebook"]),
                       likes=rng.randint(0, 40), shares=rng.randint(0, 12))
            r = rng.random()
            reply = None
            if explicit and r < 0.55:                     # risposta con metadati di thread
                rt = t + dt.timedelta(minutes=rng.randint(12, 2880))
                reply = (emit(handle(e), rng.choice(_REPLIES).format(u=user), rt, parent=pid, channel=rows[-1]["Channel"]), rt)
            elif explicit and r < 0.75:                   # risposta senza parent id (euristica)
                rt = t + dt.timedelta(minutes=rng.randint(30, 4000))
                reply = (emit(handle(e), rng.choice(_REPLIES).format(u=user), rt, channel=rows[-1]["Channel"]), rt)
            if reply:                                     # seguito: esito positivo, negativo o nessuno
                f, ch = rng.random(), rows[-1]["Channel"]
                ft = reply[1] + dt.timedelta(minutes=rng.randint(60, 5 * 1440))
                if f < 0.4:
                    emit(user, rng.choice(_FOLLOW_OK).format(e=handle(e)), ft, parent=reply[0], channel=ch)
                elif f < 0.55:
                    emit(user, rng.choice(_FOLLOW_KO).format(e=handle(e)), ft, parent=reply[0], channel=ch)
                elif f < 0.65:
                    emit(handle(e), rng.choice(_ENTITY_CONFIRM).format(u=user), ft, channel=ch)
            if rng.random() < 0.2:                        # reiterazione entro 7 giorni
                emit(user, f"{target} ancora: {rng.choice(_COMPLAINTS[topic])}", t + dt.timedelta(days=rng.randint(1, 6)),
                     likes=rng.randint(0, 20), shares=rng.randint(0, 5))
        elif kind < 0.8:
            emit(user, f"{target} {rng.choice(_PRAISE)}", t, likes=rng.randint(0, 25), shares=rng.randint(0, 4))
        else:
            emit(user, f"{target} {rng.choice(_QUESTIONS)}", t, channel="Facebook")
    for e in entities:                                     # post istituzionali
        for _ in range(rng.randint(4, 10)):
            emit(handle(e), rng.choice(_INSTITUTIONAL), when(), likes=rng.randint(5, 200), shares=rng.randint(0, 40))
    testate = ["Il Quotidiano Economico", "Corriere Finanza", "Notizie Oggi", "La Gazzetta del Risparmio",
               "Il Foglio dei Consumatori"]
    names = [e.name.replace(" S.p.A.", "") for e in entities]
    cities = ["Milano", "Roma", "Napoli", "Torino", "Bologna", "Bari", "Firenze", "Palermo", "Verona", "Genova"]

    def detail() -> str:   # ogni articolo ha un dettaglio proprio: solo le riprese volute sono duplicati
        return f" Il caso è stato segnalato a {rng.choice(cities)}, con {rng.randint(3, 900)} clienti coinvolti."
    for name in names:                                     # articoli
        for _ in range(rng.randint(8, 18)):
            title, body = rng.choice(_RT_NEWS)
            at, text = when(), body.format(n=name) + detail()
            emit(rng.choice(testate), text, at, channel="News", title=title.format(n=name))
            if rng.random() < 0.15:                        # ripreso identico da un'altra testata → duplicato
                emit(rng.choice(testate), text, at + dt.timedelta(hours=rng.randint(1, 30)),
                     channel="News", title=title.format(n=name))
    wave_m = dt.datetime(ey, em, 1) - dt.timedelta(days=45)  # ~un mese e mezzo prima della fine
    for _ in range(9):
        title, body = rng.choice(_RT_WAVE)
        emit(rng.choice(testate), body.format(n=names[0]) + detail(), wave_m.replace(day=rng.randint(1, 27), hour=rng.randint(7, 20)),
             channel="News", title=title.format(n=names[0]))
    # stessa ondata sui social: picco di interlocuzioni e un post virale (anomalie RF-SOCIAL-QUAN-002)
    h0 = handle(entities[0])
    for k in range(40):
        emit(f"utente_onda{k:02d}", f"@{h0} {rng.choice(_COMPLAINTS['truffe'])}",
             wave_m.replace(day=rng.randint(1, 27), hour=rng.randint(7, 22)),
             likes=rng.randint(5, 60), shares=rng.randint(1, 15))
    emit("utente_virale", f"@{h0} ATTENZIONE: sms falsi a nome vostro, a me hanno svuotato il conto. Condividete!",
         wave_m.replace(day=3, hour=9), likes=4200, shares=1300)
    for _ in range(max(2, months // 2)):                   # rassegne (da escludere)
        cited = ", ".join(rng.sample(names, min(len(names), 5)))
        emit("Notizie Oggi", f"Rassegna stampa: oggi si parla di {cited}.", when(), channel="News",
             title="Rassegna stampa del giorno")
    # generatore separato: le aggiunte non spostano la sequenza casuale (e i numeri) di quanto sopra
    r2 = random.Random(seed + 1)
    for e in entities:                                     # repost degli enti (RF-SOCIAL-OBB-014)
        for _ in range(r2.randint(1, 3)):
            src = r2.choice(testate).replace(" ", "")
            emit(handle(e), f"RT @{src}: {r2.choice(_INSTITUTIONAL)}", start + dt.timedelta(seconds=r2.random() * span),
                 likes=r2.randint(0, 30), shares=r2.randint(0, 5))
    if len(entities) > 1:                                  # utenti che scrivono a più enti (RF-SOCIAL-OBB-015)
        for u in range(0, n_users, 25):
            a, b = r2.sample(entities, 2)
            t = start + dt.timedelta(seconds=r2.random() * span)
            topic = r2.choice(list(_COMPLAINTS))
            for k, e in enumerate((a, b)):
                emit(f"utente{u:04d}", f"@{handle(e)} {r2.choice(_COMPLAINTS[topic])}", t + dt.timedelta(days=k * 3),
                     likes=r2.randint(0, 15), shares=r2.randint(0, 3))
    rows.sort(key=lambda r: r["Date"])
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=REPTECH_HEADER)
        w.writeheader()
        w.writerows(rows)
    return p
