"""
Table service — dining table management for UH Billing System.

Handles:
    - CRUD for DiningTable
    - Status transitions (free / occupied / reserved / cleaning / out_of_service)
    - Aggregates (status counts, occupancy %)
"""

from sqlalchemy.orm import Session

from models.table import DiningTable


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
VALID_STATUSES = {"free", "occupied", "reserved", "cleaning", "out_of_service"}


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------
def list_tables(
    db: Session,
    status: str | None = None,
    location: str | None = None,
):
    """List active tables, optionally filtered by status and/or location."""
    q = db.query(DiningTable).filter(DiningTable.is_active == True)
    if status:
        q = q.filter(DiningTable.status == status)
    if location:
        q = q.filter(DiningTable.location == location)
    return q.order_by(DiningTable.table_number).all()


def list_all_tables(db: Session):
    """List every table including inactive ones (admin view)."""
    return db.query(DiningTable).order_by(DiningTable.table_number).all()


def list_available(db: Session):
    """Return only tables with status == 'free'."""
    return (
        db.query(DiningTable)
        .filter(
            DiningTable.is_active == True,
            DiningTable.status == "free",
        )
        .order_by(DiningTable.table_number)
        .all()
    )


def get_table(db: Session, table_id: int):
    return db.query(DiningTable).filter(DiningTable.id == table_id).first()


def get_table_by_number(db: Session, table_number: str):
    return (
        db.query(DiningTable)
        .filter(DiningTable.table_number == table_number)
        .first()
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------
def create_table(db: Session, data: dict):
    """Create a new dining table."""
    number = (data.get("table_number") or "").strip()
    if not number:
        raise ValueError("table_number is required")

    existing = get_table_by_number(db, number)
    if existing:
        raise ValueError(f"Table number '{number}' already exists")

    t = DiningTable(**data)
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


def update_table(db: Session, table_id: int, data: dict):
    """Update an existing table (partial updates allowed)."""
    t = get_table(db, table_id)
    if not t:
        return None

    # Prevent duplicate table_number on update
    new_number = data.get("table_number")
    if new_number and new_number != t.table_number:
        existing = get_table_by_number(db, new_number)
        if existing and existing.id != t.id:
            raise ValueError(f"Table number '{new_number}' already exists")

    for k, v in data.items():
        setattr(t, k, v)
    db.commit()
    db.refresh(t)
    return t


def delete_table(db: Session, table_id: int):
    """Hard delete a table."""
    t = get_table(db, table_id)
    if t:
        db.delete(t)
        db.commit()
    return t


def deactivate_table(db: Session, table_id: int):
    """Soft delete: mark table inactive."""
    t = get_table(db, table_id)
    if not t:
        return None
    t.is_active = False
    db.commit()
    db.refresh(t)
    return t


# ---------------------------------------------------------------------------
# Status management
# ---------------------------------------------------------------------------
def set_status(db: Session, table_id: int, status: str):
    """Set a table's status. Validates against VALID_STATUSES."""
    if status not in VALID_STATUSES:
        raise ValueError(
            f"Invalid status '{status}'. "
            f"Must be one of: {', '.join(sorted(VALID_STATUSES))}"
        )
    t = get_table(db, table_id)
    if not t:
        return None
    t.status = status
    db.commit()
    db.refresh(t)
    return t


def mark_occupied(db: Session, table_id: int):
    return set_status(db, table_id, "occupied")


def mark_free(db: Session, table_id: int):
    return set_status(db, table_id, "free")


def mark_reserved(db: Session, table_id: int):
    return set_status(db, table_id, "reserved")


def mark_cleaning(db: Session, table_id: int):
    return set_status(db, table_id, "cleaning")


def mark_out_of_service(db: Session, table_id: int):
    return set_status(db, table_id, "out_of_service")


# ---------------------------------------------------------------------------
# Aggregates
# ---------------------------------------------------------------------------
def status_counts(db: Session) -> dict:
    """Return counts for each status plus a total."""
    tables = db.query(DiningTable).filter(DiningTable.is_active == True).all()
    counts = {s: 0 for s in VALID_STATUSES}
    for t in tables:
        if t.status in counts:
            counts[t.status] += 1
    counts["total"] = len(tables)
    return counts


def occupancy_percent(db: Session) -> float:
    """Return the % of active tables currently occupied."""
    counts = status_counts(db)
    total = counts.get("total", 0)
    if total == 0:
        return 0.0
    occupied = counts.get("occupied", 0)
    return round(occupied / total * 100, 1)


def tables_by_location(db: Session) -> dict:
    """Group tables by their location string."""
    tables = db.query(DiningTable).filter(DiningTable.is_active == True).all()
    grouped: dict[str, list] = {}
    for t in tables:
        key = t.location or "Unassigned"
        grouped.setdefault(key, []).append(t)
    return grouped