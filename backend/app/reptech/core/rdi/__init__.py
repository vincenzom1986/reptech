"""Prova RDI (Sentiment Analysis, Topic Analysis, Topic Modeling): motore condiviso da app e CLI.

Tutto è parametrico: training set, dataset di test e tassonomia arrivano solo il giorno della
prova, quindi nessun nome di etichetta, colonna o campo è cablato qui. Moduli puri (niente DB):
- `taxonomy`  lettura tollerante della TASSONOMIA JSON, propagazione, limite di 5 etichette;
- `dataset`   lettura di training/test (CSV, Excel, JSON) con riconoscimento delle colonne;
- `writer`    i tre CSV di consegna (UTF-8, `;`, ogni campo tra doppi apici);
- `validate`  i controlli preliminari del §7 rieseguiti sui file scritti;
- `metrics`   le misure del §8 (F1 macro, P/R negativi, Hamming Loss, Unclassified Rate).
"""
