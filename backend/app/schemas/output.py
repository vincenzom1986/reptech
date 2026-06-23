from pydantic import BaseModel


class InsightOut(BaseModel):
    content: dict
    filters: dict | None
    created_at: str | None
