"""Bluetooth device discovery + COM port detection.

Two scan modes:
  • BLE scan (via bleak) — modern low-energy devices
  • Classic scan (via PowerShell/WMI) — audio devices, older printers

Prints go through print_server.py using the COM port Windows assigns
to a paired Bluetooth thermal printer.
"""
from pathlib import Path
import json
import re as _bt_re
import subprocess
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from dependencies.auth import get_tenant_id, require_work_role

router = APIRouter(prefix="/bluetooth", tags=["bluetooth"])

BASE = Path(__file__).resolve().parent.parent
SAVED = BASE / "bluetooth_devices.json"


def _saved_path(tenant_id: str = "default") -> Path:
    if tenant_id == "default":
        return SAVED
    safe = _bt_re.sub(r"[^A-Za-z0-9_-]", "_", tenant_id)
    cfg_dir = BASE / "device_configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    return cfg_dir / f"bt_{safe}.json"


def _load(tenant_id: str = "default"):
    p = _saved_path(tenant_id)
    if not p.exists():
        return {"devices": []}
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return {"devices": []}


def _save(data, tenant_id: str = "default"):
    _saved_path(tenant_id).write_text(json.dumps(data, indent=2), encoding="utf-8")


# ============================================================
# Classic Bluetooth: PowerShell queries
# ============================================================
def _run_ps(script: str) -> str:
    """Run a PowerShell one-liner and return stdout."""
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=15,
        )
        return res.stdout
    except Exception as e:
        return f"ERROR: {e}"


def _classic_devices():
    """Return all paired Bluetooth devices Windows knows about."""
    script = (
        "Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | "
        "Where-Object { $_.Status -eq 'OK' } | "
        "Select-Object FriendlyName, InstanceId, Status | "
        "ConvertTo-Json -Compress"
    )
    out = _run_ps(script).strip()
    if not out or out.startswith("ERROR"):
        return []
    try:
        data = json.loads(out)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    devices = []
    for d in data:
        name = (d.get("FriendlyName") or "").strip()
        if not name:
            continue
        devices.append({
            "name": name,
            "instance_id": d.get("InstanceId", ""),
            "status": d.get("Status", ""),
        })
    return devices


def _com_ports():
    """Return every COM port with its friendly name."""
    script = (
        "Get-WmiObject Win32_PnPEntity | "
        "Where-Object { $_.Name -match 'COM[0-9]+' } | "
        "Select-Object Name, DeviceID | "
        "ConvertTo-Json -Compress"
    )
    out = _run_ps(script).strip()
    if not out or out.startswith("ERROR"):
        return []
    try:
        data = json.loads(out)
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    ports = []
    for p in data:
        name = p.get("Name") or ""
        m = re.search(r"\((COM\d+)\)", name) if (re := __import__("re")) else None
        # simpler: find COM\d+ in name
        import re as _re
        mm = _re.search(r"(COM\d+)", name)
        if mm:
            ports.append({
                "port": mm.group(1),
                "friendly_name": name,
                "device_id": p.get("DeviceID", ""),
            })
    return ports


# ============================================================
# Endpoints
# ============================================================
@router.get("/status")
def bt_status(user: dict = Depends(require_work_role("manager", "owner", "admin"))):
    try:
        import bleak  # noqa
        available = True
    except ImportError:
        available = False
    return {"available": available, "saved": _load(get_tenant_id(user)).get("devices", [])}


@router.get("/ble-scan")
async def ble_scan(seconds: int = 8, user: dict = Depends(require_work_role("manager", "owner", "admin"))):
    """BLE-only scan (modern low-energy devices)."""
    try:
        from bleak import BleakScanner
    except ImportError:
        return JSONResponse({"error": "bleak not installed"}, status_code=500)
    try:
        devices = await BleakScanner.discover(timeout=max(3, min(20, seconds)))
    except Exception as e:
        return JSONResponse({"error": f"scan failed: {e}"}, status_code=500)
    found = [{"name": d.name or "(unnamed)", "address": d.address,
              "rssi": getattr(d, "rssi", None), "kind": "BLE"} for d in devices]
    found.sort(key=lambda x: -(x.get("rssi") or -999))
    return {"devices": found, "count": len(found), "mode": "BLE"}


@router.get("/classic-scan")
def classic_scan(user: dict = Depends(require_work_role("manager", "owner", "admin"))):
    """Classic Bluetooth: list every paired device + COM ports."""
    devices = _classic_devices()
    ports = _com_ports()

    # attach COM ports to devices whose names contain the port name, or vice versa
    for d in devices:
        dname = d["name"].lower()
        matched_ports = []
        for p in ports:
            pname = p["friendly_name"].lower()
            if dname and (dname in pname or pname.startswith(dname.split()[0])):
                matched_ports.append(p["port"])
        d["com_ports"] = matched_ports

    return {
        "devices": devices,
        "all_com_ports": ports,
        "count": len(devices),
        "mode": "Classic",
    }


@router.post("/save")
def bt_save(payload: dict, user: dict = Depends(require_work_role("manager", "owner", "admin"))):
    addr = payload.get("address") or payload.get("name")
    if not addr:
        raise HTTPException(400, "address or name required")
    tid = get_tenant_id(user)
    data = _load(tid)
    if not any((d.get("address") == addr or d.get("name") == addr) for d in data["devices"]):
        data["devices"].append({
            "name": payload.get("name") or addr,
            "address": payload.get("address") or "",
            "com_port": payload.get("com_port") or "",
            "kind": payload.get("kind") or "BLE",
        })
        _save(data, tid)
    return {"saved": data["devices"]}


@router.post("/remove")
def bt_remove(payload: dict, user: dict = Depends(require_work_role("manager", "owner", "admin"))):
    addr = payload.get("address") or payload.get("name")
    tid = get_tenant_id(user)
    data = _load(tid)
    data["devices"] = [d for d in data["devices"]
                       if d.get("address") != addr and d.get("name") != addr]
    _save(data, tid)
    return {"saved": data["devices"]}
