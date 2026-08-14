import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

TESTING = os.getenv("TESTING") == "1"
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite://" if TESTING else "sqlite:///./stationassist.db")
engine_options = {"connect_args": {"check_same_thread": False}}
if TESTING and DATABASE_URL == "sqlite://":
    # All TestClient sessions share one isolated in-memory database.
    engine_options["poolclass"] = StaticPool
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass
