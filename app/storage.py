from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from .config import DATABASE_URL
from .models import Base, MessageDB

# Global engine
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
Base.metadata.create_all(bind=engine)  # Table create

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def insert_message(db: Session, msg: MessageDB):
    """Insert or return duplicate (idempotent)"""
    try:
        db.add(msg)
        db.commit()
        db.refresh(msg)
        return "created"
    except Exception:
        db.rollback()
        return "duplicate"

def ping_db(db: Session):
    """Health check"""
    db.execute(text("SELECT 1"))
