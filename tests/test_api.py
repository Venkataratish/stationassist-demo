import os
os.environ["TESTING"]="1"
from datetime import timedelta
from fastapi.testclient import TestClient
from sqlalchemy import update
from backend.main import app
from backend.database import SessionLocal
from backend.models import SupportRequest, utc_now

def test_workflow():
    with TestClient(app) as client:
        created=client.post("/api/scan/A12-04",json={"issue_type":"Calibration"}); assert created.status_code==201
        rid=created.json()["id"]
        accepted=client.post(f"/api/requests/{rid}/accept",json={"user_id":1}); assert accepted.status_code==200
        loser=client.post(f"/api/requests/{rid}/accept",json={"user_id":2}); assert loser.status_code==409
        resolved=client.post(f"/api/requests/{rid}/resolve"); assert resolved.json()["status"]=="RESOLVED"

def test_expiration():
    with TestClient(app) as client:
        created=client.post("/api/scan/B07-02",json={}).json()
        with SessionLocal() as db:
            db.execute(update(SupportRequest).where(SupportRequest.id==created["id"]).values(deadline_at=utc_now()-timedelta(seconds=1))); db.commit()
        assert client.get(f"/api/requests/{created['id']}").json()["status"]=="EXPIRED"
