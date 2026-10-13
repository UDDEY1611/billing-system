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


def test_order_model_tracks_bill_metadata():
    order_model = (ROOT / 'models' / 'order.py').read_text(encoding='utf-8')
    assert 'bill_id' in order_model
    assert 'billed_at' in order_model
    assert 'bill_details' in order_model


def test_local_datetime_is_formatted_in_ist():
    value = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    assert format_local_datetime(value, '%H:%M') == '05:30'
