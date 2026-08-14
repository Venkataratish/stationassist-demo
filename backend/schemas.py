from datetime import date
from pydantic import BaseModel, Field

class ScanIn(BaseModel):
    issue_type: str | None = None

class AcceptIn(BaseModel):
    user_id: int

class AssignmentIn(BaseModel):
    worker_id: int
    station_id: int
    assigned_by: int

class OvertimeActionIn(BaseModel):
    user_id: int

class DowntimeSlipIn(BaseModel):
    worker_name: str = Field(min_length=2, max_length=100)
    slip_date: date
    reasons: list[str] = Field(min_length=1)
    notes: str = Field(default="", max_length=500)
