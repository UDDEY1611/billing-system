from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from models.bill import Bill


def daily_revenue_forecast(db: Session, tenant_id: str, days: int = 14) -> dict:
    days = min(max(days, 7), 90)
    end = datetime.utcnow()
    start = end - timedelta(days=90)
    bills = (
        db.query(Bill)
        .filter(Bill.tenant_id == tenant_id, Bill.created_at >= start, Bill.created_at <= end)
        .all()
    )

    by_day = {}
    for bill in bills:
        key = bill.created_at.strftime("%Y-%m-%d")
        by_day[key] = by_day.get(key, 0.0) + float(bill.total or 0.0)

    points = sorted(
        (
            datetime.strptime(key, "%Y-%m-%d").toordinal(),
            revenue,
        )
        for key, revenue in by_day.items()
    )

    forecast = []
    if len(points) >= 2:
        try:
            import numpy as np
            from sklearn.linear_model import LinearRegression

            x = np.asarray([[point[0]] for point in points], dtype=float)
            y = np.asarray([point[1] for point in points], dtype=float)
            model = LinearRegression().fit(x, y)
            last_ordinal = points[-1][0]
            for offset in range(1, days + 1):
                ordinal = last_ordinal + offset
                value = float(model.predict([[ordinal]])[0])
                forecast.append({
                    "date": (datetime.fromordinal(ordinal)).strftime("%Y-%m-%d"),
                    "predicted_revenue": round(max(value, 0.0), 2),
                })
        except ImportError:
            points = []

    if not forecast:
        for offset in range(1, days + 1):
            date = (datetime.utcnow() + timedelta(days=offset)).strftime("%Y-%m-%d")
            forecast.append({"date": date, "predicted_revenue": 0.0})

    return {
        "tenant_id": tenant_id,
        "method": "linear_regression" if len(points) >= 2 else "insufficient_data",
        "history_days": len(points),
        "forecast": forecast,
    }
