from contextlib import asynccontextmanager
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
import qrcode
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Request as HttpRequest
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session, joinedload
from .database import Base, engine, SessionLocal
from .models import Station, Worker, BookJob, SupportUser, SupportRequest, StationAssignment, OvertimeRecord, DowntimeSlip, utc_now
from .schemas import ScanIn, AcceptIn, AssignmentIn, OvertimeActionIn, DowntimeSlipIn, LoginIn, CheckInIn
from .seed import seed

class Hub:
    def __init__(self): self.clients=[]
    async def broadcast(self, event):
        for ws in self.clients.copy():
            try: await ws.send_json(event)
            except Exception: self.clients.remove(ws)
hub=Hub()

def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()

def serialize(r):
    return {"id":r.id,"station":{"station_code":r.station.station_code,"aisle":r.station.aisle,"row":r.station.row,"scanner_number":r.station.scanner_number},"worker":{"name":r.worker.name},"book_job":{"book_id":r.book_job.book_id},"issue_type":r.issue_type,"status":r.status,"created_at":r.created_at.isoformat()+"Z","deadline_at":r.deadline_at.isoformat()+"Z","accepted_at":r.accepted_at.isoformat()+"Z" if r.accepted_at else None,"resolved_at":r.resolved_at.isoformat()+"Z" if r.resolved_at else None,"assignee":{"id":r.assignee.id,"name":r.assignee.name,"role":r.assignee.role} if r.assignee else None}

def query_request(db,id):
    return db.scalar(select(SupportRequest).where(SupportRequest.id==id).options(joinedload(SupportRequest.station),joinedload(SupportRequest.worker),joinedload(SupportRequest.book_job),joinedload(SupportRequest.assignee)))

def serialize_assignment(a):
    return {"id":a.id,"status":a.status,"assigned_at":a.assigned_at.isoformat()+"Z","station":{"id":a.station.id,"station_code":a.station.station_code,"aisle":a.station.aisle,"row":a.station.row,"scanner_number":a.station.scanner_number},"worker":{"id":a.worker.id,"name":a.worker.name,"employee_id":a.worker.employee_id},"assigned_by":{"id":a.assigner.id,"name":a.assigner.name}}

def serialize_overtime(o):
    return {"id":o.id,"worker":{"id":o.worker.id,"name":o.worker.name,"employee_id":o.worker.employee_id},"shift":o.shift,"regular_hours":o.regular_hours,"overtime_hours":o.overtime_hours,"reason":o.reason,"status":o.status,"approved_by":{"id":o.approver.id,"name":o.approver.name} if o.approver else None}

def serialize_downtime(s):
    return {"id":s.id,"worker_name":s.worker_name,"slip_date":s.slip_date.isoformat(),"reasons":s.reasons.split("|") if s.reasons else [],"notes":s.notes,"submitted_at":s.submitted_at.isoformat()+"Z"}

def expire(db):
    changed=db.execute(update(SupportRequest).where(SupportRequest.status.in_(["PENDING","ASSIGNED","IN_PROGRESS"]),SupportRequest.deadline_at<=utc_now()).values(status="EXPIRED")).rowcount
    if changed: db.commit()

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with SessionLocal() as db: seed(db)
    yield

app=FastAPI(title="StationAssist Demo API",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173","http://127.0.0.1:5173"],allow_methods=["*"],allow_headers=["*"])

@app.get("/api/health")
def health(): return {"status":"ok","mode":"DEMO"}

@app.post("/api/auth/login")
def login(body:LoginIn,db:Session=Depends(get_db)):
    identifier=body.identifier.strip().upper()
    if body.role=="employee":
        if identifier.isdigit() and len(identifier)==4:
            worker=db.get(Worker,int(identifier)-1000)
        else:
            worker=db.scalar(select(Worker).where(Worker.employee_id==identifier,Worker.active==True))
        if not worker or not worker.active or body.pin!=f"{1000+worker.id:04d}": raise HTTPException(401,"Badge code is incorrect")
        return {"role":"employee","id":worker.id,"name":worker.name,"identifier":worker.employee_id}
    if body.role=="admin":
        try: user_id=int(identifier.removeprefix("LEAD-"))
        except ValueError: raise HTTPException(401,"Lead ID or demo PIN is incorrect")
        user=db.get(SupportUser,user_id)
        if not user or body.pin!=f"{2000+user.id:04d}": raise HTTPException(401,"Lead ID or demo PIN is incorrect")
        return {"role":"admin","id":user.id,"name":user.name,"identifier":f"LEAD-{user.id:03d}","title":user.role}
    raise HTTPException(400,"Choose employee or admin login")

@app.get("/api/stations")
def stations(db:Session=Depends(get_db)):
    return [{"id":s.id,"station_code":s.station_code,"aisle":s.aisle,"row":s.row,"scanner_number":s.scanner_number,"active":s.active} for s in db.scalars(select(Station).order_by(Station.station_code))]

@app.get("/api/stations/{code}")
def station(code:str,db:Session=Depends(get_db)):
    s=db.scalar(select(Station).where(Station.station_code==code));
    if not s: raise HTTPException(404,"Station not found")
    return {"id":s.id,"station_code":s.station_code,"aisle":s.aisle,"row":s.row,"scanner_number":s.scanner_number,"active":s.active}

@app.get("/api/stations/{code}/barcode")
def barcode(code:str,http_request:HttpRequest,db:Session=Depends(get_db)):
    if not db.scalar(select(Station).where(Station.station_code==code)): raise HTTPException(404,"Station not found")
    scan_url=f"{str(http_request.base_url).rstrip('/')}" + "/scan/" + code
    image=qrcode.make(scan_url); buf=BytesIO(); image.save(buf,"PNG"); buf.seek(0)
    return StreamingResponse(buf,media_type="image/png")

@app.post("/api/scan/{code}",status_code=201)
async def scan(code:str,body:ScanIn,db:Session=Depends(get_db)):
    s=db.scalar(select(Station).where(Station.station_code==code,Station.active==True))
    if not s: raise HTTPException(404,"Active station not found")
    existing=db.scalar(select(SupportRequest).where(SupportRequest.station_id==s.id,SupportRequest.status.in_(["PENDING","ASSIGNED","IN_PROGRESS"])))
    if existing: return serialize(query_request(db,existing.id))
    # FUTURE INTEGRATION: An authorized scanner/book integration could provide real station, worker, job, and timing data here.
    assignment=db.scalar(select(StationAssignment).where(StationAssignment.station_id==s.id,StationAssignment.status=="ACTIVE").options(joinedload(StationAssignment.worker)))
    job=db.scalar(select(BookJob).where(BookJob.worker_id==assignment.worker_id).options(joinedload(BookJob.worker))) if assignment else db.scalar(select(BookJob).where(BookJob.station_id==s.id).options(joinedload(BookJob.worker)))
    if not job: raise HTTPException(409,"No worker or active job is associated with this station")
    issues={"A12-04":"Calibration","B07-02":"Blue Paper","C03-05":"Focus Check"}
    deadline=utc_now()+timedelta(minutes=5)
    r=SupportRequest(station_id=s.id,worker_id=job.worker_id,book_job_id=job.id,issue_type=body.issue_type or issues.get(code,"Scanner Issue"),deadline_at=deadline)
    db.add(r); db.commit(); data=serialize(query_request(db,r.id)); await hub.broadcast({"type":"request_created","request":data}); return data

@app.get("/api/requests")
def requests(db:Session=Depends(get_db)):
    expire(db); rows=db.scalars(select(SupportRequest).options(joinedload(SupportRequest.station),joinedload(SupportRequest.worker),joinedload(SupportRequest.book_job),joinedload(SupportRequest.assignee)).order_by(SupportRequest.deadline_at)).unique()
    return [serialize(r) for r in rows]

@app.get("/api/requests/{id}")
def request(id:int,db:Session=Depends(get_db)):
    expire(db); r=query_request(db,id)
    if not r: raise HTTPException(404,"Request not found")
    return serialize(r)

@app.post("/api/requests/{id}/accept")
async def accept(id:int,body:AcceptIn,db:Session=Depends(get_db)):
    user=db.get(SupportUser,body.user_id)
    if not user or user.status!="AVAILABLE": raise HTTPException(403,"Only available support users can accept requests")
    # Atomic compare-and-set: only the first concurrent transaction can change PENDING.
    won=db.execute(update(SupportRequest).where(SupportRequest.id==id,SupportRequest.status=="PENDING").values(status="ASSIGNED",accepted_by=user.id,accepted_at=utc_now())).rowcount
    if not won:
        db.rollback(); current=query_request(db,id)
        if not current: raise HTTPException(404,"Request not found")
        name=current.assignee.name if current.assignee else "another support user"
        raise HTTPException(409,f"This request has already been assigned to {name}.")
    db.commit(); data=serialize(query_request(db,id)); await hub.broadcast({"type":"request_updated","request":data}); return data

@app.post("/api/requests/{id}/start")
async def start(id:int,db:Session=Depends(get_db)):
    changed=db.execute(update(SupportRequest).where(SupportRequest.id==id,SupportRequest.status=="ASSIGNED").values(status="IN_PROGRESS")).rowcount
    if not changed: raise HTTPException(409,"Request must be assigned first")
    db.commit(); data=serialize(query_request(db,id)); await hub.broadcast({"type":"request_updated","request":data}); return data

@app.post("/api/requests/{id}/resolve")
async def resolve(id:int,db:Session=Depends(get_db)):
    changed=db.execute(update(SupportRequest).where(SupportRequest.id==id,SupportRequest.status.in_(["ASSIGNED","IN_PROGRESS"])).values(status="RESOLVED",resolved_at=utc_now())).rowcount
    if not changed: raise HTTPException(409,"Only assigned requests can be resolved")
    db.commit(); data=serialize(query_request(db,id)); await hub.broadcast({"type":"request_updated","request":data}); return data

@app.get("/api/support-users")
def users(db:Session=Depends(get_db)): return [{"id":u.id,"name":u.name,"role":u.role,"status":u.status} for u in db.scalars(select(SupportUser))]

@app.get("/api/workers")
def workers(db:Session=Depends(get_db)):
    return [{"id":w.id,"name":w.name,"employee_id":w.employee_id,"active":w.active} for w in db.scalars(select(Worker).where(Worker.active==True).order_by(Worker.name))]

@app.get("/api/workers/{id}/metrics")
def worker_metrics(id:int,period:str="today",selected_date:str|None=None,db:Session=Depends(get_db)):
    worker=db.get(Worker,id)
    if not worker or not worker.active: raise HTTPException(404,"Active worker not found")
    # Deterministic fake shift data for the employer demo. Replace only through an approved production integration.
    if period not in {"today","yesterday","week","month","date"}: raise HTTPException(400,"Choose a valid metrics period")
    base_pages=1180+(id*137)%920
    factor={"today":1,"yesterday":0.91,"week":5.4,"month":21.6,"date":0.84+(sum(ord(c) for c in (selected_date or ""))%25)/100}[period]
    pages=round(base_pages*factor); books=max(1,round((5+(id*3)%8)*factor)); bad_books=max(0,round(((id%3)+1)*factor/2.7)); quality=round(96.1+(id%7)*0.43-(0.2 if period=="month" else 0),1); idle=round((8+(id*7)%34)*factor); target=round(1800*factor)
    today_date=utc_now().date()
    try: chosen_date=date.fromisoformat(selected_date) if period=="date" and selected_date else today_date
    except ValueError: raise HTTPException(400,"Choose a valid date")
    def workdays(end:date,count:int):
        days=[]; current=end
        while len(days)<count:
            if current.weekday()<5: days.append(current)
            current-=timedelta(days=1)
        return list(reversed(days))
    dates=workdays(today_date,5 if period=="week" else 20) if period in {"week","month"} else [today_date-timedelta(days=1) if period=="yesterday" else chosen_date]
    attendance=[]
    for day in dates:
        seed_value=day.toordinal()+id*7; clock_in=7*60+(seed_value%13); clock_out=15*60+30+(seed_value%19)
        system_login=clock_in+4+(seed_value%5); system_logout=clock_out-3-(seed_value%4)
        format_time=lambda minutes:f"{(minutes//60-1)%12+1}:{minutes%60:02d} {'AM' if minutes<720 else 'PM'}"
        attendance.append({"date":day.isoformat(),"clock_in":format_time(clock_in),"clock_out":format_time(clock_out),"system_login":format_time(system_login),"system_logout":format_time(system_logout),"worked_hours":round((clock_out-clock_in-30)/60,2)})
    labels={"today":"Today","yesterday":"Yesterday","week":"This week","month":"This month","date":selected_date or "Selected date"}
    return {"worker_id":worker.id,"shift":"Morning","period":period,"period_label":labels[period],"pages_scanned":pages,"books_completed":books,"bad_books":bad_books,"quality_percent":min(99.6,quality),"idle_minutes":idle,"target_pages":target,"target_percent":round(min(100,pages/target*100),1),"updated_at":utc_now().isoformat()+"Z","trend":[max(0,round(pages*x)) for x in (0.53,0.67,0.78,0.9,1)],"attendance":attendance}

@app.get("/api/assignments")
def assignments(db:Session=Depends(get_db)):
    rows=db.scalars(select(StationAssignment).where(StationAssignment.status=="ACTIVE").options(joinedload(StationAssignment.station),joinedload(StationAssignment.worker),joinedload(StationAssignment.assigner)).order_by(StationAssignment.assigned_at.desc())).unique()
    return [serialize_assignment(a) for a in rows]

@app.post("/api/assignments",status_code=201)
async def assign_station(body:AssignmentIn,db:Session=Depends(get_db)):
    station=db.get(Station,body.station_id); worker=db.get(Worker,body.worker_id); lead=db.get(SupportUser,body.assigned_by)
    if not station or not station.active: raise HTTPException(400,"Choose one of the 100 active stations")
    if not worker or not worker.active: raise HTTPException(404,"Active worker not found")
    if not lead or lead.role not in ["TEAM_LEAD","SHIFT_LEAD","MANAGER"]: raise HTTPException(403,"A lead or manager must assign the station")
    if db.scalar(select(StationAssignment.id).where(StationAssignment.station_id==station.id,StationAssignment.status=="ACTIVE")): raise HTTPException(409,"This station is already assigned")
    if db.scalar(select(StationAssignment.id).where(StationAssignment.worker_id==worker.id,StationAssignment.status=="ACTIVE")): raise HTTPException(409,"This worker already has a station")
    assignment=StationAssignment(station_id=station.id,worker_id=worker.id,assigned_by=lead.id)
    db.add(assignment)
    job=db.scalar(select(BookJob).where(BookJob.worker_id==worker.id))
    if job: job.station_id=station.id
    db.commit()
    assignment=db.scalar(select(StationAssignment).where(StationAssignment.id==assignment.id).options(joinedload(StationAssignment.station),joinedload(StationAssignment.worker),joinedload(StationAssignment.assigner)))
    data=serialize_assignment(assignment); await hub.broadcast({"type":"assignment_updated","assignment":data}); return data

@app.post("/api/check-in",status_code=201)
async def employee_check_in(body:CheckInIn,db:Session=Depends(get_db)):
    station=db.get(Station,body.station_id); worker=db.get(Worker,body.worker_id)
    if not station or not station.active or not worker or not worker.active: raise HTTPException(404,"Worker or station not found")
    occupied=db.scalar(select(StationAssignment).where(StationAssignment.station_id==station.id,StationAssignment.status=="ACTIVE"))
    if occupied and occupied.worker_id!=worker.id: raise HTTPException(409,"This station is already occupied")
    current=db.scalar(select(StationAssignment).where(StationAssignment.worker_id==worker.id,StationAssignment.status=="ACTIVE"))
    if current and current.station_id==station.id: return serialize_assignment(db.scalar(select(StationAssignment).where(StationAssignment.id==current.id).options(joinedload(StationAssignment.station),joinedload(StationAssignment.worker),joinedload(StationAssignment.assigner))))
    if current: current.status="RELEASED"
    assignment=StationAssignment(station_id=station.id,worker_id=worker.id,assigned_by=1,status="ACTIVE")
    db.add(assignment)
    job=db.scalar(select(BookJob).where(BookJob.worker_id==worker.id))
    if job: job.station_id=station.id
    db.commit()
    assignment=db.scalar(select(StationAssignment).where(StationAssignment.id==assignment.id).options(joinedload(StationAssignment.station),joinedload(StationAssignment.worker),joinedload(StationAssignment.assigner)))
    data=serialize_assignment(assignment); await hub.broadcast({"type":"worker_checked_in","assignment":data,"books_required":True}); return data

@app.post("/api/assignments/{id}/release")
async def release_station(id:int,db:Session=Depends(get_db)):
    changed=db.execute(update(StationAssignment).where(StationAssignment.id==id,StationAssignment.status=="ACTIVE").values(status="RELEASED")).rowcount
    if not changed: raise HTTPException(409,"Assignment is no longer active")
    db.commit(); await hub.broadcast({"type":"assignment_released","assignment_id":id}); return {"id":id,"status":"RELEASED"}

@app.get("/api/overtime")
def overtime(db:Session=Depends(get_db)):
    rows=db.scalars(select(OvertimeRecord).options(joinedload(OvertimeRecord.worker),joinedload(OvertimeRecord.approver)).order_by(OvertimeRecord.id)).unique()
    return [serialize_overtime(o) for o in rows]

@app.post("/api/overtime/{id}/approve")
async def approve_overtime(id:int,body:OvertimeActionIn,db:Session=Depends(get_db)):
    lead=db.get(SupportUser,body.user_id)
    if not lead or lead.role not in ["SHIFT_LEAD","MANAGER"]: raise HTTPException(403,"Only a shift lead or manager can approve overtime")
    changed=db.execute(update(OvertimeRecord).where(OvertimeRecord.id==id,OvertimeRecord.status.in_(["PROJECTED","PENDING_APPROVAL"])).values(status="APPROVED",approved_by=lead.id)).rowcount
    if not changed: raise HTTPException(409,"Overtime is already finalized")
    db.commit(); record=db.scalar(select(OvertimeRecord).where(OvertimeRecord.id==id).options(joinedload(OvertimeRecord.worker),joinedload(OvertimeRecord.approver))); data=serialize_overtime(record); await hub.broadcast({"type":"overtime_updated","overtime":data}); return data

@app.get("/api/downtime-slips")
def downtime_slips(db:Session=Depends(get_db)):
    return [serialize_downtime(s) for s in db.scalars(select(DowntimeSlip).order_by(DowntimeSlip.submitted_at.desc()))]

@app.post("/api/downtime-slips",status_code=201)
async def create_downtime_slip(body:DowntimeSlipIn,db:Session=Depends(get_db)):
    allowed={"No downtime","Lead help","Meetings","Aborted books","Unscannables","Waiting for books","Station issue","Coupon","Station change","Blue paper issue","Meeting","Equipment issue","End of shift","Other"}
    reasons=list(dict.fromkeys(body.reasons))
    if any(reason not in allowed for reason in reasons): raise HTTPException(400,"Choose a valid downtime reason")
    slip=DowntimeSlip(worker_name=body.worker_name.strip(),slip_date=body.slip_date,reasons="|".join(reasons),notes=body.notes.strip())
    db.add(slip); db.commit(); db.refresh(slip); data=serialize_downtime(slip)
    await hub.broadcast({"type":"downtime_created","downtime":data}); return data

@app.get("/api/analytics")
def analytics(db:Session=Depends(get_db)):
    expire(db); rows=list(db.scalars(select(SupportRequest)))
    counts={s:sum(r.status==s for r in rows) for s in ["PENDING","ASSIGNED","IN_PROGRESS","RESOLVED","EXPIRED"]}
    response=[(r.accepted_at-r.created_at).total_seconds() for r in rows if r.accepted_at]
    resolution=[(r.resolved_at-r.created_at).total_seconds() for r in rows if r.resolved_at]
    issues=[{"issue":name,"count":count} for name,count in db.execute(select(SupportRequest.issue_type,func.count()).group_by(SupportRequest.issue_type).order_by(func.count().desc()))]
    return {"total":len(rows),"counts":counts,"average_response_seconds":sum(response)/len(response) if response else 0,"average_resolution_seconds":sum(resolution)/len(resolution) if resolution else 0,"issues":issues}

@app.websocket("/ws/support")
async def websocket(ws:WebSocket):
    await ws.accept(); hub.clients.append(ws)
    try:
        while True: await ws.receive_text()
    except WebSocketDisconnect: hub.clients.remove(ws)

frontend=Path(__file__).resolve().parents[1]/"frontend"/"dist"
if frontend.exists():
    assets = frontend / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    def frontend_home():
        return FileResponse(frontend / "index.html")

    @app.get("/scan/{code}", include_in_schema=False)
    def scan_page(code: str):
        return FileResponse(frontend / "index.html")

    @app.get("/{frontend_path:path}", include_in_schema=False)
    def frontend_fallback(frontend_path: str):
        return FileResponse(frontend / "index.html")
