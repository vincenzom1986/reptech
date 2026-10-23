# UI Polish + Dashboard Interattiva — Design Spec

**Data:** 2026-10-23
**Autore:** Vincenzo Alberto Marrari + Claude

---

## Obiettivo

Rendere Research.Insight visivamente professionale e immediatamente comprensibile a un collega EY che lo vede per la prima volta, e trasformare la Dashboard da vista statica a strumento di esplorazione interattiva.

## Contesto

Il design system è già solido (shadcn/ui, palette Violet premium, token CSS in `index.css`, redesign D1 + cut-2 già completati). L'ottimizzazione non ricostruisce da zero: rifina ciò che esiste e aggiunge interattività mancante.

**Utenti target:** Vincenzo (uso quotidiano EY) + colleghi EY (demo occasionali) + portfolio professionale.

**Non in perimetro:** nuove funzioni analytics, nuovi endpoint backend, billing (M5.3), connettori dati.

---

## Blocco 1 — UX Audit (fase C)

### Scopo
Produrre una lista precisa di problemi reali nell'app live (:5200) con screenshot annotati, prima di scrivere codice. Evita di "inventare" problemi.

### Tool
Skill `/uxaudit` disponibile nell'ambiente. Punta a `http://localhost:5200`.

### Schermate da auditare
1. Login / Register
2. Dashboard (progetto con dati)
3. Flusso upload + wizard mapping
4. Tab Dati (MentionsTable)
5. Tab Report (InsightPanel + ExportPanel)
6. Tab Temi (ThemesPanel + ThemeNetwork)
7. Impostazioni (SettingsPanel)
8. Sidebar + navigazione

### Output atteso
- Lista problemi per categoria con priorità (Alta / Media / Bassa)
- Screenshot annotati per ogni problema
- Report salvato in `docs/superpowers/uxaudit/`

### Categorie di problemi attese
| Categoria | Descrizione |
|-----------|-------------|
| Empty states | Cosa vede l'utente quando non ci sono dati |
| Skeleton loader | Feedback visivo durante il caricamento |
| Micro-interazioni | Hover, focus, transizioni, feedback click |
| Tipografia e spaziatura | Inconsistenze di dimensioni, padding, line-height |
| Messaggi di feedback | Toast, errori, conferme dopo un'azione |
| Orientamento | Breadcrumb, titoli di sezione, tab label |

---

## Blocco 2 — Polish Pass (fase A)

### Scopo
Sistemare i problemi trovati dall'audit schermata per schermata. Nessuna nuova funzione.

### Principi
- Ogni fix è piccolo e indipendente (l'app funziona sempre)
- Si segue la priorità Alta → Media → Bassa dall'audit
- Si usa il design system esistente (shadcn/ui + token CSS) — mai colori o spaziature hardcoded

### Categorie di fix (basate su audit)

**1. Empty states**
- Ogni schermata/pannello che può essere vuoto deve avere: icona neutra + titolo + azione suggerita
- Componente riusabile `EmptyState` in `components/ui/`
- Esempio: "Nessuna menzione trovata — importa dei dati per iniziare"

**2. Skeleton loader**
- Pannelli Dashboard: skeleton durante il caricamento iniziale
- MentionsTable: righe skeleton (5 righe) mentre i dati arrivano
- IndexCard: rettangolo placeholder al posto dei numeri
- Usa `Skeleton` di shadcn/ui già disponibile

**3. Micro-interazioni**
- Tutti i pulsanti: `transition-colors duration-150`
- Card cliccabili: `hover:shadow-md transition-shadow`
- Link e voci di navigazione: feedback hover coerente
- Nessuna animazione complessa — solo transizioni CSS semplici

**4. Tipografia e spaziatura**
- Titoli di sezione: `text-sm font-semibold text-foreground` uniforme
- Label di dati: `text-xs text-muted-foreground` uniforme
- Gap tra sezioni Dashboard: `gap-6` uniforme
- Padding card: `p-4` uniforme (attualmente misto)

**5. Messaggi di feedback**
- Import completato → toast "✓ N menzioni importate"
- Salvataggio impostazioni → toast "✓ Salvato"
- Errore generico → toast rosso con messaggio leggibile
- Usa `sonner` (già in dipendenze shadcn) o il toast esistente

**6. Orientamento**
- Topbar: mostra il nome del progetto attivo sempre visibile
- Tab: label più descrittive (es. "Dati" → "Menzioni", "Report" → "Insight & Export")
- Sezioni Dashboard: intestazioni di gruppo per raggruppare pannelli correlati

---

## Blocco 3 — Dashboard Interattiva ("tutto cliccabile")

### Scopo
Ogni elemento della Dashboard che mostra un dato diventa cliccabile e applica un filtro. La Dashboard diventa uno strumento di esplorazione, non solo di lettura.

### Stato attuale
I filtri esistono già: `filters: { channel, dateFrom, dateTo, excludeSpam, excludeDuplicates, brand }` in `App.tsx`, passati a tutti i pannelli via `Dashboard.tsx`. Il componente `Filters` li gestisce già. **Il lavoro è cablare i click dei componenti a `setFilters`.**

### Elementi cliccabili e filtro applicato

| Componente | Elemento cliccabile | Filtro applicato |
|------------|---------------------|-----------------|
| `ChannelList` | Nome canale (es. "Instagram") | `channel = "Instagram"` |
| `SentimentOverTime` | Colonna settimana | `dateFrom`, `dateTo` della settimana |
| `VolumePeaks` | Card picco | `dateFrom`, `dateTo` della settimana del picco |
| `InteractionsOverTime` | Colonna settimana | `dateFrom`, `dateTo` |
| `TopInfluencers` | Riga autore | futuro: filtro per autore (M6) |
| `EntityList` | Hashtag o @menzione | futuro: filtro testuale (M6) |
| `ThemeBubble` | Bolla tema | futuro: filtro tema (M6) |

**MVP (questo piano):** canali + settimane (date). Autori/hashtag/temi rimandati a M6 (richiedono nuovo campo filtro backend).

### Implementazione tecnica

**Pattern:** ogni componente cliccabile riceve una prop `onFilter?: (patch: Partial<Filters>) => void`. Quando l'utente clicca, chiama `onFilter({ channel: "Instagram" })`. La Dashboard passa `setFilters` come `onFilter`.

**Feedback visivo:** l'elemento selezionato mostra un bordo o sfondo `bg-primary/10` per indicare che il filtro è attivo. Il chip filtro esistente in `Filters.tsx` appare automaticamente (già funziona per i filtri manuali).

**Reset:** clic su elemento già selezionato → rimuove il filtro (toggle). Il pulsante "Reset" in `Filters` già esiste.

### File coinvolti
- `frontend/src/components/dashboard/ChannelList.tsx` — aggiungi `onFilter` prop
- `frontend/src/components/dashboard/SentimentOverTime.tsx` — click su colonna
- `frontend/src/components/dashboard/VolumePeaks.tsx` — click su card picco
- `frontend/src/components/dashboard/InteractionsOverTime.tsx` — click su colonna
- `frontend/src/components/dashboard/Dashboard.tsx` — passa `onFilter` ai componenti
- `frontend/src/App.tsx` — `setFilters` già disponibile, nessuna modifica

---

## Criteri di successo

1. Aprire il tool davanti a un collega EY senza dover spiegare dove guardare
2. Ogni pannello mostra uno stato durante il caricamento (skeleton o spinner)
3. Ogni azione mostra un feedback (toast)
4. Cliccare su un canale nella Dashboard aggiorna tutti i pannelli
5. Cliccare su una settimana nel grafico aggiorna tutti i pannelli
6. Il chip del filtro attivo appare e può essere rimosso

---

## Ordine di esecuzione

1. **UX Audit** (`/uxaudit` su :5200) → produce lista problemi
2. **Polish pass** (blocco 2) → fix in ordine Alta → Media → Bassa
3. **Dashboard interattiva** (blocco 3) → ChannelList + SentimentOverTime + VolumePeaks + InteractionsOverTime

---

## Stack e vincoli

- **Frontend:** React + TS + Vite + Tailwind + shadcn/ui
- **Design system:** token CSS in `index.css`, mai colori hardcoded
- **Backend:** nessuna modifica per questo piano (i filtri esistono già)
- **Test:** `vitest` per helper puri; nessun component test (no jsdom)
- **Nessuna nuova dipendenza** salvo `sonner` se non già presente
