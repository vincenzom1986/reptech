"""Fonti automatiche: raccolta continua da fonti conformi dietro un'interfaccia unica (`Source`).

Ogni connettore trasforma ciò che scarica in record canonici (stessi campi di `FIELD_TYPES`); il
runner li deduplica e li inserisce come un caricamento di file, con gli stessi passaggi successivi.
Connettori: RSS/Atom (feed pubblici delle testate) e GDELT DOC 2.0 (metadati degli articoli).
Nessuno scraping di piattaforme social: i connettori a pagamento/licenziati si aggiungono qui.
"""
from app.ingest.sources.base import SOURCES, FetchError, Source, get_source  # noqa: F401
