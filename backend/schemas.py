from pydantic import BaseModel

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
