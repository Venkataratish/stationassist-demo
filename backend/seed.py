from datetime import timedelta
from sqlalchemy import select
from .models import Station, Worker, BookJob, SupportUser, StationAssignment, OvertimeRecord, utc_now

PEOPLE = [("Sarah Johnson","TEAM_LEAD","AVAILABLE"),("Michael Brown","TEAM_LEAD","AVAILABLE"),("David Wilson","TEAM_LEAD","BUSY"),("Alex Miller","SHIFT_LEAD","AVAILABLE"),("Jessica Davis","SHIFT_LEAD","OFFLINE"),("Robert Smith","MANAGER","AVAILABLE"),("Emily Anderson","MANAGER","AVAILABLE")]
FEATURED = {"A12-04": ("John Smith","BK-10452"), "B07-02": ("Maria Garcia","BK-10718"), "C03-05": ("Kevin Lee","BK-10903")}

def seed(db):
    if not db.scalar(select(Station.id).limit(1)):
        stations=[]
        # 100 known demo stations; the first 70 are assignable during this shift.
        for ai, aisle in enumerate("ABCDEFGHIJ", 1):
            for scanner in range(1,11):
                row=((ai-1)*3+scanner-1)%12+1
                code=f"{aisle}{row:02d}-{scanner:02d}"
                stations.append(Station(station_code=code, aisle=aisle, row=f"{row:02d}", scanner_number=f"{scanner:02d}"))
        for code, idx in [("A12-04",0),("B07-02",11),("C03-05",22)]:
            aisle=code[0]; row=code[1:3]; scanner=code[4:]
            if not any(s.station_code==code for s in stations): stations[idx]=Station(station_code=code,aisle=aisle,row=row,scanner_number=scanner)
        db.add_all(stations); db.flush()
        for i,s in enumerate(stations,1):
            name,book=FEATURED.get(s.station_code,(f"Demo Worker {i:03d}",f"BK-{11000+i}"))
            w=Worker(name=name,employee_id=f"DEMO-{i:03d}"); db.add(w); db.flush()
            db.add(BookJob(book_id=book,station_id=s.id,worker_id=w.id,started_at=utc_now(),deadline_at=utc_now()+timedelta(minutes=5)))
        db.add_all([SupportUser(name=n,role=r,status=s) for n,r,s in PEOPLE]); db.commit()

    # Add operational demo records to both fresh and pre-existing local databases.
    if not db.scalar(select(StationAssignment.id).limit(1)):
        for i in range(1,7):
            db.add(StationAssignment(station_id=i,worker_id=i,assigned_by=1,status="ACTIVE"))
    if not db.scalar(select(OvertimeRecord.id).limit(1)):
        samples=[(1,"Morning",1.5,"Coverage gap","PENDING_APPROVAL"),(2,"Morning",0.5,"Book completion","APPROVED"),(3,"Evening",2.0,"Volume increase","PROJECTED"),(4,"Evening",1.0,"Late handoff","PENDING_APPROVAL"),(5,"Night",0.75,"Equipment delay","APPROVED")]
        for worker_id,shift,hours,reason,status in samples:
            db.add(OvertimeRecord(worker_id=worker_id,shift=shift,overtime_hours=hours,reason=reason,status=status,approved_by=1 if status=="APPROVED" else None))
    db.commit()
