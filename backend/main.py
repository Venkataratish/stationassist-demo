from contextlib import asynccontextmanager
from datetime import timedelta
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
from .models import Station, Worker, BookJob, SupportUser, SupportRequest, utc_now
from .schemas import ScanIn, AcceptIn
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
    job=db.scalar(select(BookJob).where(BookJob.station_id==s.id).options(joinedload(BookJob.worker)))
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
