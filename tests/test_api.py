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

def test_station_assignment_prevents_double_booking():
    with TestClient(app) as client:
        workers=client.get("/api/workers").json()
        stations=client.get("/api/stations").json()[:70]
        active=client.get("/api/assignments").json()
        used_workers={a["worker"]["id"] for a in active}; used_stations={a["station"]["id"] for a in active}
        worker=next(w for w in workers if w["id"] not in used_workers)
        station=next(s for s in stations if s["id"] not in used_stations)
        created=client.post("/api/assignments",json={"worker_id":worker["id"],"station_id":station["id"],"assigned_by":1})
        assert created.status_code==201
        duplicate=client.post("/api/assignments",json={"worker_id":workers[-1]["id"],"station_id":station["id"],"assigned_by":1})
        assert duplicate.status_code==409
        assert client.post(f"/api/assignments/{created.json()['id']}/release").status_code==200

def test_overtime_approval():
    with TestClient(app) as client:
        pending=next((o for o in client.get("/api/overtime").json() if o["status"]!="APPROVED"),None)
        if pending:
            approved=client.post(f"/api/overtime/{pending['id']}/approve",json={"user_id":4})
            assert approved.status_code==200
            assert approved.json()["status"]=="APPROVED"

def test_downtime_slip_submission():
    with TestClient(app) as client:
        created=client.post("/api/downtime-slips",json={"worker_name":"John Smith","slip_date":"2026-08-14","reasons":["Station change","Waiting for books"],"notes":"Moved from A12-04"})
        assert created.status_code==201
        assert created.json()["reasons"]==["Station change","Waiting for books"]
        slips=client.get("/api/downtime-slips")
        assert slips.status_code==200
        assert any(s["id"]==created.json()["id"] for s in slips.json())
