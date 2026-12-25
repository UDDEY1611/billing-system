"""Proxy endpoints for the local print server."""
import json
import re
import urllib.request
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from dependencies.auth import require_work_role

router = APIRouter(prefix="/printers", tags=["printers"])

PRINT_SERVER = "http://127.0.0.1:9111"
_PRINTER_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def _ping(path, method="GET", body=None, timeout=3):
    url = PRINT_SERVER + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except Exception as e:
        return 0, {"error": str(e)}


@router.get("/status")
def printer_status(user: dict = Depends(require_work_role("cashier", "staff", "kitchen", "manager", "owner", "admin"))):
    """Is the local print server running, and which printers does it know?"""
    code, data = _ping("/")
    if code == 200:
        return {"online": True, "printers": data.get("printers", [])}
    return {"online": False, "error": data.get("error", "print server offline"),
            "printers": []}


@router.post("/test/{name}")
def printer_test(name: str, user: dict = Depends(require_work_role("manager", "owner", "admin"))):
    """Send a test page to printer `name` (kot1/kot2/kot3/bill)."""
    if not _PRINTER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Invalid printer name")
    code, data = _ping(f"/test/{name}", method="POST")
    if code == 200:
        return data
    raise HTTPException(502, data.get("error", "print failed"))


@router.post("/print-kot")
def proxy_print_kot(payload: dict, user: dict = Depends(require_work_role("cashier", "staff", "kitchen", "manager", "owner", "admin"))):
    """Forward a KOT payload to the local print server."""
    code, data = _ping("/print-kot", method="POST", body=payload)
    if code == 200:
        return data
    return JSONResponse({"success": False, "error": data.get("error", "print server unreachable")}, status_code=200)
