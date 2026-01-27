import os
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# Default to sqlite for local dev without docker, but prefer env var
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./localmash.db")

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def create_tables():
    # Import ORM models to register them with Base.metadata
    from . import orm_models  # noqa: F401
    Base.metadata.create_all(bind=engine)
