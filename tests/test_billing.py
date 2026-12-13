from datetime import datetime, timezone
from pathlib import Path

from utils.timezone import format_local_datetime

ROOT = Path(__file__).resolve().parents[1]


def test_payment_modal_has_kitchen_kot_option():
    modal = (ROOT / 'templates' / 'components' / 'payment_modal.html').read_text(encoding='utf-8')
    assert 'Print kitchen KOT' in modal
    assert 'kitchen-kot-print' in modal


def test_dashboard_has_bluetooth_connect_ui():
    dashboard = (ROOT / 'templates' / 'dashboard.html').read_text(encoding='utf-8')
    assert 'Connect Bluetooth device' in dashboard
    assert 'navigator.bluetooth' in dashboard
    assert 'Up to 3 devices' in dashboard


def test_sqlite_bill_schema_upgrade_adds_status_without_losing_rows(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, text
    import config.database as database

    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE bills (id INTEGER PRIMARY KEY, bill_number VARCHAR(30), total NUMERIC)"
        ))
        connection.execute(text(
            "INSERT INTO bills (id, bill_number, total) VALUES (7, 'B-001', 125.00)"
        ))

    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "is_sqlite", True)
    database.ensure_order_bill_columns()
    database.ensure_order_bill_columns()

    with engine.connect() as connection:
        bill = connection.execute(
            text("SELECT id, bill_number, total, status FROM bills")
        ).one()
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(bills)"))}

    assert tuple(bill) == (7, "B-001", 125, "active")
    assert {"cancelled_at", "cancel_reason", "cancelled_by", "idempotency_key"} <= columns
    engine.dispose()


def test_sqlite_operation_schema_upgrade_adds_report_fields(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, text
    import config.database as database

    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE suppliers (id INTEGER PRIMARY KEY, created_at DATETIME)"
        ))
        connection.execute(text(
            "CREATE TABLE purchase_records (id INTEGER PRIMARY KEY, created_at DATETIME)"
        ))
        connection.execute(text(
            "CREATE TABLE expenses (id INTEGER PRIMARY KEY, amount NUMERIC, category VARCHAR(80), created_at DATETIME)"
        ))
        connection.execute(text(
            "INSERT INTO suppliers (id, created_at) VALUES (1, '2026-01-02 03:04:05')"
        ))
        connection.execute(text(
            "INSERT INTO purchase_records (id, created_at) VALUES (1, '2026-01-02 03:04:05')"
        ))
        connection.execute(text(
            "INSERT INTO expenses (id, amount, category, created_at) VALUES (1, 25, 'Food', '2026-01-02 03:04:05')"
        ))

    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "is_sqlite", True)
    database.ensure_business_operation_columns()
    database.ensure_business_operation_columns()

    with engine.connect() as connection:
        supplier_active = connection.execute(
            text("SELECT is_active FROM suppliers WHERE id = 1")
        ).scalar_one()
        purchase = connection.execute(
            text("SELECT amount_paid, payment_status, purchase_date FROM purchase_records WHERE id = 1")
        ).one()
        expense = connection.execute(
            text("SELECT payment_method, status, updated_at FROM expenses WHERE id = 1")
        ).one()
        expense_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(expenses)"))
        }

    assert supplier_active == 1
    assert tuple(purchase) == (0, "unpaid", "2026-01-02 03:04:05")
    assert tuple(expense) == ("cash", "posted", "2026-01-02 03:04:05")
    assert {"voided_at", "void_reason", "voided_by"} <= expense_columns
    engine.dispose()


def test_order_model_tracks_bill_metadata():
    order_model = (ROOT / 'models' / 'order.py').read_text(encoding='utf-8')
    assert 'bill_id' in order_model
    assert 'billed_at' in order_model
    assert 'bill_details' in order_model


def test_local_datetime_is_formatted_in_ist():
    value = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    assert format_local_datetime(value, '%H:%M') == '05:30'
