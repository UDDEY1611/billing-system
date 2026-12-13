"""
UH Billing System — Local Print Server

Runs on the POS PC. Accepts HTTP print requests from the browser app
and forwards them to Bluetooth / USB / network ESC-POS printers.

Start:
    python print_server.py

Listens on: http://127.0.0.1:9111
"""
import json
import time
from pathlib import Path
from typing import Optional

import serial
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "printers.json"

# ------------------------------------------------------------------
# ESC/POS command bytes
# ------------------------------------------------------------------
ESC = b"\x1b"
GS  = b"\x1d"
INIT = ESC + b"@"
CUT  = GS + b"V\x00"
ALIGN_LEFT   = ESC + b"a\x00"
ALIGN_CENTER = ESC + b"a\x01"
BOLD_ON      = ESC + b"E\x01"
BOLD_OFF     = ESC + b"E\x00"
BIG_TEXT     = GS  + b"!\x11"   # double width + height
NORMAL_TEXT  = GS  + b"!\x00"
FEED         = b"\n\n\n"


# ------------------------------------------------------------------
# Config loader
# ------------------------------------------------------------------
def load_config():
    if not CONFIG_FILE.exists():
        return {"printers": {}}
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))


def open_printer(printer_cfg: dict):
    """Return an open serial port. Supports:
       - serial COM port (Bluetooth paired via Windows, USB, virtual)
       - TCP socket (network printer) — TODO
    """
    port = printer_cfg.get("port")
    baud = printer_cfg.get("baud", 9600)
    if not port:
        raise ValueError("Printer has no 'port' configured")
    return serial.Serial(port=port, baudrate=baud, timeout=2, write_timeout=2)


def write_bytes(printer_cfg: dict, data: bytes) -> bool:
    """Write raw bytes to the printer."""
    ser = None
    try:
        ser = open_printer(printer_cfg)
        time.sleep(0.1)
        ser.write(data)
        ser.flush()
        time.sleep(0.3)
        return True
    except Exception as e:
        print(f"[print] ERROR on {printer_cfg.get('name')}: {e}")
        return False
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass


# ------------------------------------------------------------------
# Server
# ------------------------------------------------------------------
app = FastAPI(title="UH Billing Print Server")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "http://localhost:8001",
        "http://127.0.0.1:8001",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class PrintJob(BaseModel):
    printer: str            # logical name: "kot1", "kot2", "bill"
    text: Optional[str] = None
    cut: bool = True
    big: bool = False
    align: str = "left"     # left | center


class PrintKOT(BaseModel):
    order_number: str
    order_type: str
    table: Optional[str] = None
    time_str: str
    items: list              # [{item_name, quantity, notes}]
    printer: str = "kot1"
    notes: Optional[str] = None


@app.get("/")
def root():
    cfg = load_config()
    return {
        "status": "running",
        "printers": list(cfg.get("printers", {}).keys()),
    }


@app.get("/printers")
def list_printers():
    return load_config().get("printers", {})


@app.post("/test/{printer_name}")
def test_printer(printer_name: str):
    cfg = load_config()
    p = cfg.get("printers", {}).get(printer_name)
    if not p:
        raise HTTPException(404, f"Printer '{printer_name}' not in config")

    data = (INIT + ALIGN_CENTER + BIG_TEXT + BOLD_ON
            + b"TEST PRINT\n" + NORMAL_TEXT + BOLD_OFF
            + f"Printer: {printer_name}\nPort: {p.get('port')}\n".encode()
            + f"Time: {time.strftime('%d-%b-%Y %I:%M %p')}\n".encode()
            + FEED + CUT)
    ok = write_bytes(p, data)
    return {"success": ok, "printer": printer_name}


@app.post("/print")
def print_text(job: PrintJob):
    cfg = load_config()
    p = cfg.get("printers", {}).get(job.printer)
    if not p:
        raise HTTPException(404, f"Printer '{job.printer}' not in config")

    data = INIT
    data += ALIGN_CENTER if job.align == "center" else ALIGN_LEFT
    data += BIG_TEXT + BOLD_ON if job.big else NORMAL_TEXT
    if job.text:
        data += job.text.encode("utf-8", errors="replace")
    data += NORMAL_TEXT
    data += FEED
    if job.cut:
        data += CUT
    ok = write_bytes(p, data)
    return {"success": ok, "printer": job.printer}


@app.post("/print-kot")
def print_kot(kot: PrintKOT):
    """Format a Kitchen Order Ticket and send it to the target printer."""
    cfg = load_config()
    p = cfg.get("printers", {}).get(kot.printer)
    if not p:
        raise HTTPException(404, f"Printer '{kot.printer}' not in config")

    def line(text=""):
        return text + "\n"

    data = INIT + ALIGN_CENTER + BOLD_ON + BIG_TEXT
    data += b"** KITCHEN ORDER **\n"
    data += NORMAL_TEXT + BOLD_OFF
    data += f"Order : {kot.order_number}\n".encode()
    data += f"Type  : {kot.order_type.upper()}\n".encode()
    if kot.table:
        data += f"Table : {kot.table}\n".encode()
    data += f"Time  : {kot.time_str}\n".encode()
    data += b"--------------------------------\n"
    data += ALIGN_LEFT + BIG_TEXT
    for it in kot.items:
        qty = it.get("quantity", 0)
        name = it.get("item_name", "Item")
        data += f"{qty} x {name}\n".encode("utf-8", errors="replace")
        if it.get("notes"):
            data += f"    * {it['notes']}\n".encode("utf-8", errors="replace")
    data += NORMAL_TEXT
    if kot.notes:
        data += b"--------------------------------\n"
        data += f"Notes: {kot.notes}\n".encode("utf-8", errors="replace")
    data += b"--------------------------------\n"
    data += ALIGN_CENTER + b"UH Billing System\n"
    data += FEED + CUT
    ok = write_bytes(p, data)
    return {"success": ok, "printer": kot.printer, "order": kot.order_number}


if __name__ == "__main__":
    import uvicorn
    cfg = load_config()
    print("=" * 60)
    print(" UH Billing Print Server")
    print("=" * 60)
    print(f" Config: {CONFIG_FILE}")
    print(f" Printers: {list(cfg.get('printers', {}).keys())}")
    print(f" Listening on: http://127.0.0.1:9111")
    print("=" * 60)
    uvicorn.run(app, host="127.0.0.1", port=9111)
