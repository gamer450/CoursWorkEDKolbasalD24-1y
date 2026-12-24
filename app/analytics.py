from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models import Measurement

THRESHOLD_MS = 200.0

def compute_metrics(db: Session) -> dict:
    rows = db.query(Measurement.elapsed_ms).all()
    if not rows:
        return {
            "total": 0, "avg_ms": 0, "p95_ms": 0, "max_ms": 0,
            "slow_count": 0, "slow_pct": 0, "toxicity_index": 0.0,
            "by_type": [], "by_source": []
        }
    values = sorted(r[0] for r in rows)
    n = len(values)
    avg = sum(values) / n
    p95 = values[int(n * 0.95) - 1] if n > 1 else values[0]
    max_v = values[-1]
    slow = sum(1 for v in values if v > THRESHOLD_MS)
    slow_pct = slow / n * 100

    # Нормированные компоненты (0..2)
    avg_norm = min(avg / THRESHOLD_MS, 2.0)
    p95_norm = min(p95 / (THRESHOLD_MS * 2), 2.0)
    slow_norm = min(slow_pct / 50.0, 2.0)

    # Интегральный индекс токсичности (0..10)
    toxicity_index = round(
        0.35 * avg_norm * 2.5 +
        0.35 * p95_norm * 2.5 +
        0.30 * slow_norm * 2.5,
        2
    )

    by_type = db.query(
        Measurement.data_type,
        func.count(Measurement.id),
        func.avg(Measurement.elapsed_ms),
        func.max(Measurement.elapsed_ms)
    ).group_by(Measurement.data_type).all()

    by_source = db.query(
        Measurement.source,
        func.count(Measurement.id),
        func.avg(Measurement.elapsed_ms)
    ).group_by(Measurement.source).all()

    return {
        "total": n,
        "avg_ms": round(avg, 2),
        "p95_ms": round(p95, 2),
        "max_ms": round(max_v, 2),
        "slow_count": slow,
        "slow_pct": round(slow_pct, 1),
        "toxicity_index": toxicity_index,
        "by_type": [
            {"type": r[0], "count": r[1], "avg_ms": round(r[2], 2), "max_ms": round(r[3], 2)}
            for r in by_type
        ],
        "by_source": [
            {"source": r[0], "count": r[1], "avg_ms": round(r[2], 2)}
            for r in by_source
        ],
    }