# Demo di settembre 2026

Copia ripulita dei dati della demo RepTech usata per gli screenshot di settembre 2026.
Enti e contenuti sono **di fantasia**: nessun dato reale.

## Come ricaricarla

Servono Docker e Git.

```bash
cp demo/snapshot/env.example .env   # poi compila ADMIN_EMAIL e ADMIN_PASSWORD
scripts/load_demo_snapshot.sh
```

Apri http://localhost:5300 e accedi con le credenziali scritte in `.env`.

Se il database contiene già dei dati, lo script si ferma. Con `--force` li sostituisce.

## Cosa contiene

| Dato | Valore |
|---|---|
| Progetto | RepTech demo |
| Contenuti totali | 2.536 |
| Post degli utenti | 2.019 |
| Post degli enti | 414 |
| Articoli | 85 |
| Interlocuzioni | 1.253 |
| Modello di classificazione | `lexicon@v1`, il ripiego lessicale, senza AI |

## Cosa è stato tolto

Utenti reali e relative password, sessioni, token, inviti e registro di sicurezza.
L'unico utente è il proprietario: email e password vengono da `.env` al caricamento.

Il registro di sicurezza riparte quindi vuoto. Nella copia non ci sono topic generali calcolati:
non c'erano neanche nel database originale.

## Differenze dalla demo originale

- L'app parte dal codice di `main`, non dall'immagine Docker del 30 settembre.
- Porte 5300 e 8003 invece di 5210 e 8010.
- I dati sono gli stessi, ma aspetto e funzioni seguono il codice di `main`.
