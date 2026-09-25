# RepTech MVP — piano ondata 6 (pronti per la demo)

Branch `claude/relaxed-mendel-1myn3z`, PR vincenzom1986/research-insight#1. Chiude i punti lato codice
emersi dalla verifica "cosa manca per la demo" (requisiti del capitolato confrontati col codice).

## Task

1. **Preparazione demo in un comando** — `ml/reptech_ml/demo_seed.py`: crea/ricrea (`--reset`) il
   progetto dimostrativo su un'istanza in esecuzione passando dalle API (dizionari demo + export
   sintetico → preview → confirm → arricchimento); password da env; test end-to-end contro l'app.
   Runbook + copione della demo in `docs/reptech/demo.md`.
2. **Marchio configurabile** — `BRAND_NAME`/`BRAND_TAGLINE` → `GET /branding` (pubblico), usato da
   accesso, barra laterale e titolo della pagina: nessuna ricompilazione per installazione.
3. **Topic generali sulle interlocuzioni** (RF-SOCIAL-OBB-009: sistema/ente × post/interlocuzioni).
4. **Anomalie social** (RF-SOCIAL-QUAN-002, migliorativo): crescita repentina di interlocuzioni,
   repost e like per ente e mese; in Social, file indicatori social, report periodico.
5. **Dati sintetici** — l'ondata negativa del primo ente si vede anche sui social (picco di
   interlocuzioni + post virale).

Criteri: test SQLite e Postgres verdi, smoke con lo script su Postgres + UI col marchio configurato.
