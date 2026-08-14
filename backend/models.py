from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

def utc_now():
    """Return UTC as a naive value for consistent SQLite storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

class Station(Base):
    __tablename__ = "stations"
    id: Mapped[int] = mapped_column(primary_key=True)
    station_code: Mapped[str] = mapped_column(String, unique=True, index=True)
    aisle: Mapped[str] = mapped_column(String)
    row: Mapped[str] = mapped_column(String)
    scanner_number: Mapped[str] = mapped_column(String)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class Worker(Base):
    __tablename__ = "workers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    employee_id: Mapped[str] = mapped_column(String, unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class BookJob(Base):
    __tablename__ = "book_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[str] = mapped_column(String, unique=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    worker_id: Mapped[int] = mapped_column(ForeignKey("workers.id"))
    status: Mapped[str] = mapped_column(String, default="PROCESSING")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    deadline_at: Mapped[datetime] = mapped_column(DateTime)
    station: Mapped[Station] = relationship()
    worker: Mapped[Worker] = relationship()

class SupportUser(Base):
    __tablename__ = "support_users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="AVAILABLE")

class SupportRequest(Base):
    __tablename__ = "support_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    worker_id: Mapped[int] = mapped_column(ForeignKey("workers.id"))
    book_job_id: Mapped[int] = mapped_column(ForeignKey("book_jobs.id"))
    issue_type: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="PENDING", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    deadline_at: Mapped[datetime] = mapped_column(DateTime)
    accepted_by: Mapped[int | None] = mapped_column(ForeignKey("support_users.id"), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    station: Mapped[Station] = relationship()
    worker: Mapped[Worker] = relationship()
    book_job: Mapped[BookJob] = relationship()
    assignee: Mapped[SupportUser | None] = relationship()
