from pydantic import BaseModel


class InsightOut(BaseModel):
    content: dict
    filters: dict | None
    created_at: str | None
    # mention su cui e' stata generata la sintesi (None per le sintesi salvate prima che lo registrassimo)
    # e mention che oggi rispondono agli stessi filtri: il frontend avvisa quando non coincidono
    mentions_saved: int | None = None
    mentions_now: int | None = None
