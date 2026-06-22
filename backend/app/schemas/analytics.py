from pydantic import BaseModel


class IndexConfigOut(BaseModel):
    project_id: int
    config: dict


class IndexConfigUpdate(BaseModel):
    config: dict
