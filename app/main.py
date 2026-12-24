import os
import shutil
import hashlib
from datetime import datetime
from fastapi import FastAPI, Depends, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from passlib.context import CryptContext

from app.database import engine, get_db
from app.models import Base, User, Measurement, AuditLog
from app.analytics import compute_metrics
from app.economics import compute_economics
from app.cache import cache_set, cache_get, cache_stats

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Logistics Data Access Time")
templates = Jinja2Templates(directory="templates")
pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_user(request: Request, db: Session):
    uid = request.cookies.get("user_id")
    if not uid:
        return None
    return db.query(User).filter(User.id == int(uid)).first()


def require_role(user, roles):
    if not user or user.role not in roles:
        raise HTTPException(status_code=403, detail="Доступ запрещён")


@app.get("/", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...),
          db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username).first()
    if not user or not pwd.verify(password, user.password_hash):
        return templates.TemplateResponse("login.html",
            {"request": request, "error": "Неверный логин или пароль"})
    resp = RedirectResponse("/dashboard", status_code=302)
    resp.set_cookie("user_id", str(user.id), httponly=True)
    return resp


@app.get("/logout")
def logout():
    resp = RedirectResponse("/", status_code=302)
    resp.delete_cookie("user_id")
    return resp


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_user(request, db)
    if not user:
        return RedirectResponse("/")
    metrics = compute_metrics(db)
    return templates.TemplateResponse("dashboard.html", {
        "request": request, "user": user, "m": metrics
    })


@app.get("/api/metrics")
def api_metrics(db: Session = Depends(get_db)):
    cached = cache_get("metrics")
    if cached is not None:
        return cached
    m = compute_metrics(db)
    cache_set("metrics", m, ttl_seconds=60)
    return m


@app.get("/api/cache")
def api_cache():
    return cache_stats()


@app.get("/api/economics")
def api_economics(db: Session = Depends(get_db)):
    return compute_economics(db)


@app.get("/api/recent")
def api_recent(db: Session = Depends(get_db)):
    rows = db.query(Measurement).order_by(Measurement.created_at.desc()).limit(15).all()
    return [{"id": r.id, "data_type": r.data_type, "source": r.source,
             "elapsed_ms": r.elapsed_ms, "is_slow": r.is_slow,
             "created_at": r.created_at.isoformat() if r.created_at else None}
            for r in rows]


@app.get("/measurements", response_class=HTMLResponse)
def measurements_page(request: Request, db: Session = Depends(get_db),
                      data_type: str = "", source: str = "",
                      sort: str = "created_at", order: str = "desc"):
    user = get_user(request, db)
    if not user:
        return RedirectResponse("/")
    q = db.query(Measurement)
    if data_type:
        q = q.filter(Measurement.data_type == data_type)
    if source:
        q = q.filter(Measurement.source == source)
    col = getattr(Measurement, sort, Measurement.created_at)
    q = q.order_by(col.desc() if order == "desc" else col.asc())
    rows = q.limit(200).all()
    return templates.TemplateResponse("measurements.html", {
        "request": request, "user": user, "rows": rows,
        "data_type": data_type, "source": source,
        "sort": sort, "order": order
    })


@app.post("/measurements/add")
def add_measurement(request: Request, data_type: str = Form(...),
                    source: str = Form(...), elapsed_ms: float = Form(...),
                    db: Session = Depends(get_db)):
    user = get_user(request, db)
    require_role(user, ["admin", "dispatcher", "analyst"])
    m = Measurement(data_type=data_type, source=source, elapsed_ms=elapsed_ms,
                    threshold_ms=200.0, is_slow=1 if elapsed_ms > 200 else 0,
                    user_id=user.id)
    db.add(m)
    db.add(AuditLog(user_id=user.id, action="add_measurement",
                    details=f"{data_type} {elapsed_ms}ms"))
    db.commit()
    return RedirectResponse("/measurements", status_code=302)


@app.post("/measurements/delete/{mid}")
def delete_measurement(mid: int, request: Request, db: Session = Depends(get_db)):
    user = get_user(request, db)
    require_role(user, ["admin"])
    m = db.query(Measurement).filter(Measurement.id == mid).first()
    if m:
        db.delete(m)
        db.add(AuditLog(user_id=user.id, action="delete_measurement", details=f"id={mid}"))
        db.commit()
    return RedirectResponse("/measurements", status_code=302)


@app.get("/recommendations", response_class=HTMLResponse)
def recommendations(request: Request, db: Session = Depends(get_db)):
    user = get_user(request, db)
    if not user:
        return RedirectResponse("/")
    m = compute_metrics(db)
    recs = []
    for t in m["by_type"]:
        if t["avg_ms"] > 200:
            recs.append(f"Тип «{t['type']}»: среднее {t['avg_ms']} мс — добавить индекс или кэш.")
    if m["slow_pct"] > 20:
        recs.append(f"Доля медленных {m['slow_pct']}% — пересмотреть схему хранения.")
    effect = {
        "saved_pct": "30–40%",
        "saved_ms": round(sum(t["avg_ms"] for t in m["by_type"] if t["avg_ms"] > 200), 2)
    }
    return templates.TemplateResponse("recommendations.html", {
        "request": request, "user": user, "recs": recs, "effect": effect
    })


@app.get("/admin/backup")
def make_backup(request: Request, db: Session = Depends(get_db)):
    user = get_user(request, db)
    require_role(user, ["admin"])
    os.makedirs("backups", exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    src = "logistics.db"
    dst = f"backups/backup_{ts}.db"
    shutil.copy(src, dst)
    sha = hashlib.sha256(open(dst, "rb").read()).hexdigest()
    open(f"backups/backup_{ts}.sha256", "w").write(sha)
    db.add(AuditLog(user_id=user.id, action="backup",
                    details=f"{dst} sha256={sha[:12]}..."))
    db.commit()
    return {"backup": dst, "sha256": sha}


@app.get("/admin/users", response_class=HTMLResponse)
def admin_users(request: Request, db: Session = Depends(get_db)):
    user = get_user(request, db)
    require_role(user, ["admin"])
    users = db.query(User).all()
    return templates.TemplateResponse("users.html", {
        "request": request, "user": user, "users": users
    })


@app.post("/admin/users/change_role")
def change_role(request: Request, user_id: int = Form(...), role: str = Form(...),
                db: Session = Depends(get_db)):
    admin = get_user(request, db)
    require_role(admin, ["admin"])
    u = db.query(User).filter(User.id == user_id).first()
    if u:
        u.role = role
        db.add(AuditLog(user_id=admin.id, action="change_role",
                        details=f"user {u.username} -> {role}"))
        db.commit()
    return RedirectResponse("/admin/users", status_code=302)


@app.get("/about", response_class=HTMLResponse)
def about(request: Request, db: Session = Depends(get_db)):
    user = get_user(request, db)
    if not user:
        return RedirectResponse("/")
    return templates.TemplateResponse("about.html", {"request": request, "user": user})


@app.exception_handler(404)
async def not_found(request: Request, exc):
    return templates.TemplateResponse("404.html", {"request": request}, status_code=404)
import glob

@app.get("/admin/backups", response_class=HTMLResponse)
def backups_page(request: Request, db: Session = Depends(get_db)):
    user = get_user(request, db)
    require_role(user, ["admin"])
    files = sorted(glob.glob("backups/backup_*.db"), reverse=True)
    items = []
    for f in files[:20]:
        sha_file = f.replace(".db", ".sha256")
        sha = open(sha_file).read().strip() if os.path.exists(sha_file) else "—"
        items.append({"name": os.path.basename(f), "sha": sha[:16] + "..."})
    return templates.TemplateResponse("backups.html", {
        "request": request, "user": user, "items": items
    })


@app.post("/admin/restore")
def restore_backup(request: Request, filename: str = Form(...),
                   db: Session = Depends(get_db)):
    user = get_user(request, db)
    require_role(user, ["admin"])
    src = os.path.join("backups", os.path.basename(filename))
    if not os.path.exists(src):
        raise HTTPException(status_code=404, detail="Бэкап не найден")
    shutil.copy(src, "logistics.db")
    db.add(AuditLog(user_id=user.id, action="restore_backup", details=filename))
    db.commit()
    return RedirectResponse("/admin/backups", status_code=302)


@app.get("/audit", response_class=HTMLResponse)
def audit_page(request: Request, db: Session = Depends(get_db)):
    user = get_user(request, db)
    require_role(user, ["admin", "auditor"])
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(200).all()
    return templates.TemplateResponse("audit.html", {
        "request": request, "user": user, "logs": logs
    })
from datetime import timedelta

@app.post("/admin/cleanup")
def cleanup_old(request: Request, days: int = Form(90), db: Session = Depends(get_db)):
    user = get_user(request, db)
    require_role(user, ["admin"])
    cutoff = datetime.utcnow() - timedelta(days=days)
    old = db.query(Measurement).filter(Measurement.created_at < cutoff).all()
    count = len(old)
    for m in old:
        db.delete(m)
    db.add(AuditLog(user_id=user.id, action="retention_cleanup",
                    details=f"deleted {count} records older than {days} days"))
    db.commit()
    return RedirectResponse("/admin/backups", status_code=302)