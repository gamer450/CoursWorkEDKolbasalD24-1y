from fastapi import FastAPI, Depends
from sqlalchemy.orm import Session
from app.database import engine, get_db
from app.models import Base, Measurement

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Logistics Data Access Time")

@app.get("/")
def root():
    return {"status": "ok", "message": "Система измерения времени доступа"}

@app.get("/measurements")
def list_measurements(db: Session = Depends(get_db)):
    rows = db.query(Measurement).all()
    return [
        {"id": r.id, "data_type": r.data_type, "source": r.source,
         "elapsed_ms": r.elapsed_ms, "is_slow": r.is_slow,
         "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows
    ]