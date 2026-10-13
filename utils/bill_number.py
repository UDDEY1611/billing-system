from datetime import datetime
import secrets


def generate_bill_number() -> str:
    """Generate a unique bill number: SC-YYYYMMDDHHMMSS-XXXX.

    The four random hex chars prevent collisions when two checkouts
    happen in the same second (previously: UNIQUE constraint error).
    """
    now = datetime.now()
    return f"SC-{now.strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2)}"
