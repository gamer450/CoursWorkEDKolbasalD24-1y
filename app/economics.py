from sqlalchemy.orm import Session
from app.models import Measurement

# Удельные показатели (обосновать в ПЗ)
ENERGY_PER_CONNECTION_WATT = 0.5   # Вт на активное соединение
COST_PER_GB_MONTH = 2.5            # ₽ за ГБ/мес
AVG_DATA_SIZE_PER_RECORD_KB = 4    # КБ на запись


def compute_economics(db: Session) -> dict:
    rows = db.query(Measurement).all()
    if not rows:
        return {"energy_kwh": 0, "cost_rub": 0, "wasted_energy_pct": 0}

    slow = [r for r in rows if r.is_slow]
    total_wait_sec = sum(r.elapsed_ms for r in rows) / 1000.0
    slow_wait_sec = sum(r.elapsed_ms for r in slow) / 1000.0

    energy_kwh = round(total_wait_sec * ENERGY_PER_CONNECTION_WATT / 3600 / 1000, 6)
    wasted_kwh = round(slow_wait_sec * ENERGY_PER_CONNECTION_WATT / 3600 / 1000, 6)

    total_gb = len(rows) * AVG_DATA_SIZE_PER_RECORD_KB / 1024 / 1024
    cost_rub = round(total_gb * COST_PER_GB_MONTH, 4)
    wasted_gb = len(slow) * AVG_DATA_SIZE_PER_RECORD_KB / 1024 / 1024
    wasted_cost = round(wasted_gb * COST_PER_GB_MONTH, 4)

    return {
        "total_records": len(rows),
        "energy_kwh": energy_kwh,
        "wasted_energy_kwh": wasted_kwh,
        "wasted_energy_pct": round(wasted_kwh / energy_kwh * 100, 1) if energy_kwh else 0,
        "cost_rub": cost_rub,
        "wasted_gb": round(wasted_gb, 4),
        "wasted_cost_rub": wasted_cost,
    }