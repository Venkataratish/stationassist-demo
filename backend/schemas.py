from pydantic import BaseModel

class ScanIn(BaseModel):
    issue_type: str | None = None

class AcceptIn(BaseModel):
    user_id: int

