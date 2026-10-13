import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable


def to_jsonable(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def rows_to_csv(rows, columns=None, headers=None, include_header=True) -> str:
    rows = list(rows)
    if not rows and not columns:
        return ""
    if not columns:
        first = rows[0]
        if hasattr(first, "_mapping"):
            columns = list(first._mapping.keys())
        elif hasattr(first, "__dict__"):
            columns = [k for k in first.__dict__ if not k.startswith("_")]
        else:
            columns = ["value"]
    header_names = headers or columns
    buf = io.StringIO()
    writer = csv.writer(buf)
    if include_header:
        writer.writerow(header_names)
    for row in rows:
        writer.writerow([to_jsonable(getattr(row, c, None)) for c in columns])
    return buf.getvalue()


def timestamped_filename(prefix: str, ext: str = "csv") -> str:
    return f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{ext}"
