# Materiali RepTech su Google Drive

Questo repo contiene il software. I documenti della gara Banca d'Italia G001/26 stanno su Google
Drive e **non vanno copiati qui**: contengono dati dell'offerta e materiale riservato.

I link funzionano solo per chi ha accesso al Drive di Vincenzo Marrari.
Mappa aggiornata al 2026-10-31.

## Versione di riferimento

Il documento `05 - App RepTech/00 - LEGGIMI.txt` indica come riferimento il commit `fe825e0`
(30/09/2026), lo stesso da cui parte questo repo.

## Versioni del codice in questo repo

| Dove | Cosa contiene |
|---|---|
| `main` | RepTech dalla PR #3 (`fe825e0`), reso autonomo: è la versione da usare |
| branch `archivio/ultimo-sviluppo-reptech`, tag `archivio-reptech-2026-10-30` | Copia di `research-insight` fino a `5b9d7ad` (30/10/2026), l'ultimo commit che ha toccato RepTech. Solo archivio: contiene anche Research.Insight e dipende dai suoi moduli |

Le differenze RepTech tra le due versioni sono 6 commit su 18 file, soprattutto AI opzionale.
Per vederle: `git diff fe825e0 archivio-reptech-2026-10-30 -- backend/app/reptech frontend/src/components/reptech ml`.

## Da dove partire

| Materiale | Contenuto |
|---|---|
| [Progetto Banca d'Italia - RepTech](https://drive.google.com/drive/folders/1anLE5qkkKxC-M5UbEsjp6wlMqAzSyOWc) | Cartella madre del progetto |
| [Risposta Banca d'Italia](https://drive.google.com/drive/folders/1lHGXgE_1ZOaZrknqJ8ALVq_jwkooHr_h) | Le quattro buste dell'offerta, con il proprio `00 - LEGGIMI.txt` |
| [Appunti riunione del 24/09/2026](https://docs.google.com/document/d/1HlPOOoC3KKhsMKmLEEAfRNsqPHrPArR_2PPfnxtKi78/edit) | Riepilogo automatico e trascrizione: possono contenere errori |

## Sottocartelle di «Progetto Banca d'Italia - RepTech»

| Cartella | Contenuto |
|---|---|
| [01 - Documentazione ufficiale di gara](https://drive.google.com/drive/folders/1nZIgIBp1wPgbYawnDtzsMHikDCiDEEM7) | Documenti ufficiali della gara |
| [02 - Offerta da caricare](https://drive.google.com/drive/folders/1HHW0g3wONMgSZ2pNwCvNbFdxbPcH8Be3) | Versioni di lavoro dell'offerta |
| [03 - Evidenze e materiali di supporto](https://drive.google.com/drive/folders/1Rr4oak3gyHZwh6qwGX92Z9I_9UtFgP26) | Screenshot della demo, report del test end-to-end, documenti sulle fonti social |
| [05 - App RepTech](https://drive.google.com/drive/folders/1wtsOSCM2P0nTy8Lp3ujWD3zRh2eU1JgC) | Istruzioni, documentazione e configurazione della demo |
| [06 - Sorgenti per rigenerare i documenti](https://drive.google.com/drive/folders/1pqh6jKi-zfpnPJ1ztHapbGPRl1_PrQyf) | File e script da cui vengono generati gli allegati |

## Copie di lavoro

| Cartella | Contenuto |
|---|---|
| [RepTech - Offerta tecnica e allegati_01](https://drive.google.com/drive/folders/1uASg0J8xPpTtfqTWGr2Cjte7JB1N2SqP) | Archivio del 30/09/2026 |
| [Banca d'Italia_01](https://drive.google.com/drive/folders/1_CPQIjBJErRFLIGSAjDK4FvTEnjb5biq) | Copia del 02/10/2026 della risposta |
| [Backup codice: RepTech](https://drive.google.com/drive/folders/1CIGcPcozm8Wxe9zS43xvePezi1ToNIjh) | Copia di una vecchia cartella di lavoro, 24/10/2026 |
| [Backup codice: RI-reptech](https://drive.google.com/drive/folders/1wJEkqJcE1OTR7HfAhTeuBbVAEleaaU1D) | Copia di una vecchia cartella di lavoro, 24/10/2026 |

Il riferimento per il codice resta questo repo.

## Da non confondere

Su Drive ci sono anche `Capitolato tecnico Servizio Comunicazione Istituzionale` e
`Relazione_Tecnica_Iren`: dal nome sono altri lavori, non questa gara.

## Non verificato

- Se l'offerta sia stata presentata: il `LEGGIMI` è fermo al 02/10/2026 e non è stata trovata una ricevuta.
- Il contenuto dei backup del codice non è stato confrontato con questo repo.
- Lavoro di Luigi Spiguzza: nessun commit a suo nome nei repo controllati.
- Eventuale lavoro non inviato su GitHub dai computer di Emiliano e Luigi.
