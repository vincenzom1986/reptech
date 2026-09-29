# RepTech MVP — Ondata 7: requisiti non funzionali di accessibilità e usabilità

Obiettivo: chiudere i requisiti OBBLIGATORI non funzionali ancora scoperti prima della demo.

| Requisito | Cosa | Dove |
|---|---|---|
| RNF-ACC-OBB-001 (WCAG 2.0 AA) + QUAN-001 (2.1) | Audit automatico axe-core + correzioni | `scripts/a11y_audit.py`, `index.css`, `lib/reptechFormat.ts`, `ChartA11y.tsx` |
| RNF-ACC-OBB-002 (screen reader) | Alternative testuali dei grafici, landmark, skip link, focus | `ChartA11y.tsx`, `AppShell.tsx`, `HelpPanel.tsx` |
| RNF-ACC-OBB-003 (help online configurabile) | Help per sezione e ruolo, modificabile dal Supervisor | `app/help/defaults.py`, `api/ui_config.py`, `HelpPanel.tsx`, `config/HelpEditor.tsx` |
| RNF-ACC-OBB-004 (lingua italiana) | Messaggi di errore del server in italiano, pass sulle etichette inglesi | `main.py`, `deps.py`, componenti |
| RNF-ACC-OBB-005 (controlli sui campi) | Regole configurabili, verificate nel browser e sul server | `reptech/field_rules.py`, `lib/fieldRules.ts`, `useFieldRules.ts`, `config/FieldRulesEditor.tsx` |

## Passi

1. **Baseline accessibilità.** `axe-core` come devDependency del frontend; `scripts/a11y_audit.py`
   (Playwright + axe, criteri wcag2a/2aa/21a/21aa, viewport alta perché axe ignora ciò che è fuori
   dall'area visibile dei contenitori che scorrono). Prima misura: 4 tipi di violazione.
2. **Correzioni.** Contrasto: token `--pos-text`/`--neg-text` per il testo verde/rosso, chip con
   testo scuro (`chipStyle`), colore del sarcasmo più scuro; link sottolineati; area scorrevole della
   tabella focalizzabile con nome; skip link «Vai al contenuto»; ogni grafico Recharts in una
   `<figure>` con nome e tabella equivalente per screen reader (`chartRows`, testato); `FileInput`
   in italiano al posto dell'input file nativo (il testo del browser dipende dalla lingua del sistema).
   Verifica che il rilevatore funzioni: regressione volontaria (testo bianco sulle chip) → 10 nodi.
3. **Help online.** Tabella `help_entry` (org, sezione, pubblico tutti/utente/supervisor; UNIQUE),
   testi predefiniti in `app/help/defaults.py`; `GET /help`, `GET /help/{sezione}` (filtrato per
   ruolo), `PUT`/`DELETE /help/{sezione}/{pubblico}` solo Supervisor. Pulsante «Aiuto» nella barra in
   alto → pannello modale (Esc chiude, focus intrappolato e restituito, formato paragrafi/elenchi con
   `parseHelpBody` testato).
4. **Controlli sui campi.** Tabella `field_rule` (progetto, campo, regola JSON; in
   `delete_project_cascade`); 8 campi con regola predefinita; `validate_rule` (chiavi, min≤max,
   regex compilabile e ≤200 caratteri, valori ammessi ≤200), `check_value` con messaggi italiani o
   il messaggio del Supervisor; `enforce` → 422 con lo stesso messaggio. Applicato su filtri score
   (dipendenza `checked_filters` su 10 endpoint), nuova ricerca libera `search` nel lettore dei
   contenuti, anno dei report, nota dei dizionari, testo del playground, URL e intervallo delle fonti.
   Nel browser lo stesso controllo (`checkField`, testato in parallelo al Python) blocca l'invio e
   mostra il messaggio accanto al campo (`role="alert"`, `aria-invalid`, `aria-describedby`).
5. **Sezione Configurazione** (solo Supervisor): tab «Help online» (sezione → editor per pubblico,
   Salva/Ripristina) e «Controlli sui campi» (obbligatorio, minimo, massimo, formato, valori ammessi,
   messaggio; Salva/Ripristina; le regole valgono subito nelle altre schermate).
6. **Italiano.** Errori di validazione FastAPI tradotti (422 «Dati non validi — …»), 401/403 in
   italiano, etichette inglesi residue tradotte (Upload/Download, Diversity, Run, Confidence,
   Mentions, Export, Executive summary, ruoli).
7. **Verifica.** Suite backend SQLite + sottoinsieme Postgres (ui_config, reptech, sources);
   migrazione `x4b5c6d7e8f9` su DB vergine (upgrade/downgrade/upgrade); vitest + build; audit
   0 violazioni su tutte le sezioni + Configurazione + pannello Aiuto; smoke Playwright del flusso
   Supervisor → regola → messaggio all'utente → ripristino.

## Fuori da questa ondata (dichiarato)

- Prova manuale con JAWS e con Firefox/Edge: non eseguibile in questo ambiente (solo Chromium).
- PDF accessibili (tagged PDF, RNF-ACC-QUAN-002, migliorativo).
- SAML 2.0 (RNF-ID): da descrivere nell'offerta.
