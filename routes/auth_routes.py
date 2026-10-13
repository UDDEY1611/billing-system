"""Authentication routes: register, login, logout, me."""

import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from config.database import get_db
from models.user import User
from schemas.user import Token, UserLogin, UserOut, UserRegister
from utils.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)

logger = logging.getLogger("snack_city.auth")
router = APIRouter(tags=["auth"])
templates = Jinja2Templates(directory="templates")

COOKIE_NAME = "access_token"
COOKIE_MAX_AGE = 60 * 60 * 24  # 1 day
REMEMBER_MAX_AGE = 60 * 60 * 24 * 30
REMEMBER_TOKEN_EXPIRE_MINUTES = 60 * 24 * 30


def _role_for_user(user: User) -> str:
    return "admin" if user.is_admin else (user.role or "staff")


# ===========================================================================
# HTML pages
# ===========================================================================
@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(request: Request):
    # If already logged in, go to dashboard
    token = request.cookies.get(COOKIE_NAME)
    if token:
        from utils.security import decode_token
        if decode_token(token):
            return RedirectResponse("/dashboard", status_code=302)

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "error": None,
            "registered": request.query_params.get("registered") == "1",
            "email": "",
        },
    )


@router.get("/register", response_class=HTMLResponse, include_in_schema=False)
def register_page(request: Request):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        from utils.security import decode_token
        if decode_token(token):
            return RedirectResponse("/dashboard", status_code=302)

    return templates.TemplateResponse(
        request=request, name="register.html", context={"error": None}
    )


# ===========================================================================
# HTML form POST handlers
# ===========================================================================
@router.post("/login", include_in_schema=False)
def login_form(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    remember_me: bool = Form(False),
    db: Session = Depends(get_db),
):
    email = email.strip().lower()
    user = db.query(User).filter(User.email == email).first()

    if not user or not verify_password(password, user.hashed_password):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Invalid email or password", "email": "", "registered": False},
            status_code=401,
        )

    if not user.is_active:
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Account is disabled. Contact admin.", "email": "", "registered": False},
            status_code=403,
        )

    token = create_access_token({
        "sub": str(user.id),
        "uid": user.id,
        "email": user.email,
        "role": _role_for_user(user),
    }, expires_minutes=REMEMBER_TOKEN_EXPIRE_MINUTES if remember_me else None)
    response = RedirectResponse("/dashboard", status_code=302)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=REMEMBER_MAX_AGE if remember_me else None,
        httponly=True,
        samesite="lax",
        secure=False,  # set True behind HTTPS
    )
    return response


@router.post("/register", include_in_schema=False)
def register_form(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    full_name: str = Form(""),
    password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    email = email.strip().lower()
    username = username.strip()

    # validation
    if password != confirm_password:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Passwords do not match", "form": None},
            status_code=400,
        )
    if len(password) < 6:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Password must be at least 6 characters", "form": None},
            status_code=400,
        )

    if db.query(User).filter(User.email == email).first():
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Email already registered", "form": None},
            status_code=400,
        )
    if db.query(User).filter(User.username == username).first():
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Username already taken", "form": None},
            status_code=400,
        )

    # First user becomes admin
    # First user becomes admin; also promotes the next user if no admin exists
    is_first_user = db.query(User).filter(User.is_admin == True).count() == 0

    user = User(
        username=username,
        email=email,
        full_name=full_name or None,
        hashed_password=hash_password(password),
        role="admin" if is_first_user else "staff",
        is_active=True,
        is_admin=is_first_user,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("New user registered: %s (admin=%s)", user.email, user.is_admin)

    query = urlencode({"registered": "1", "email": email})
    return RedirectResponse(f"/login?{query}", status_code=303)


@router.get("/logout", include_in_schema=False)
def logout(request: Request):
    response = templates.TemplateResponse(
        request=request,
        name="logout.html",
        context={},
    )
    response.delete_cookie(key=COOKIE_NAME, path="/", httponly=True, samesite="lax")
    return response


# ===========================================================================
# JSON API (for AJAX / mobile clients)
# ===========================================================================
@router.post("/api/auth/register", response_model=Token)
def api_register(payload: UserRegister, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        return JSONResponse({"detail": "Email already registered"}, status_code=400)
    if db.query(User).filter(User.username == payload.username).first():
        return JSONResponse({"detail": "Username already taken"}, status_code=400)

    # First user becomes admin; also promotes the next user if no admin exists
    is_first_user = db.query(User).filter(User.is_admin == True).count() == 0
    user = User(
        username=payload.username,
        email=email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role="admin" if is_first_user else "staff",
        is_active=True,
        is_admin=is_first_user,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({
        "sub": str(user.id),
        "uid": user.id,
        "email": user.email,
        "role": _role_for_user(user),
    })
    return Token(access_token=token, user=UserOut.model_validate(user))


@router.post("/api/auth/login", response_model=Token)
def api_login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        return JSONResponse({"detail": "Invalid email or password"}, status_code=401)
    if not user.is_active:
        return JSONResponse({"detail": "Account disabled"}, status_code=403)

    token = create_access_token({
        "sub": str(user.id),
        "uid": user.id,
        "email": user.email,
        "role": _role_for_user(user),
    })

    body = Token(access_token=token, user=UserOut.model_validate(user))
    resp = JSONResponse(content=body.model_dump(mode="json"))
    resp.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=False,
    )
    return resp


@router.get("/api/auth/me", response_model=UserOut)
def api_me(current: User = Depends(get_current_user)):
    return current

# ===========================================================================
# Password reset (no email server — token shown on screen)
# ===========================================================================
RESET_TOKEN_TTL_MINUTES = 15


@router.get("/forgot-password", response_class=HTMLResponse, include_in_schema=False)
def forgot_password_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="forgot_password.html",
        context={"error": None, "reset_url": None},
    )


@router.post("/api/auth/forgot-password")
def api_forgot_password(payload: dict, db: Session = Depends(get_db)):
    email = (payload.get("email") or "").strip().lower()
    if not email:
        return JSONResponse({"detail": "Email is required"}, status_code=400)

    user = db.query(User).filter(User.email == email).first()

    # Same response whether or not the account exists (no user enumeration)
    generic = "If an account with that email exists, a reset link has been generated."

    if not user:
        return {"message": generic, "reset_url": None}

    token = secrets.token_urlsafe(32)
    user.reset_token = token
    user.reset_expires = datetime.now(timezone.utc) + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)
    db.commit()

    reset_url = f"/reset-password?token={token}"
    # In production you would email `reset_url`. For now we return it so the
    # page can show it. Remove the "reset_url" key from the response when you
    # add an email provider.
    return {"message": generic, "reset_url": reset_url, "expires_minutes": RESET_TOKEN_TTL_MINUTES}


@router.get("/reset-password", response_class=HTMLResponse, include_in_schema=False)
def reset_password_page(request: Request, token: str = ""):
    return templates.TemplateResponse(
        request=request,
        name="reset_password.html",
        context={"error": None, "token": token},
    )


@router.post("/api/auth/reset-password")
def api_reset_password(payload: dict, db: Session = Depends(get_db)):
    token = (payload.get("token") or "").strip()
    new_password = payload.get("password") or ""
    confirm = payload.get("confirm_password") or ""

    if not token:
        return JSONResponse({"detail": "Reset token is missing"}, status_code=400)
    if len(new_password) < 6:
        return JSONResponse({"detail": "Password must be at least 6 characters"}, status_code=400)
    if new_password != confirm:
        return JSONResponse({"detail": "Passwords do not match"}, status_code=400)

    user = db.query(User).filter(User.reset_token == token).first()
    if not user:
        return JSONResponse({"detail": "Invalid or already used reset link"}, status_code=400)

    # expiry check — SQLite has no tz info, so compare naively in UTC
    exp = user.reset_expires
    if exp is None:
        return JSONResponse({"detail": "Reset link has expired"}, status_code=400)
    if exp.tzinfo is None:
        exp_cmp = exp
        now_cmp = datetime.utcnow()
    else:
        exp_cmp = exp
        now_cmp = datetime.now(timezone.utc)
    if now_cmp > exp_cmp:
        user.reset_token = None
        user.reset_expires = None
        db.commit()
        return JSONResponse({"detail": "Reset link has expired. Please request a new one."}, status_code=400)

    user.hashed_password = hash_password(new_password)
    user.reset_token = None
    user.reset_expires = None
    db.commit()

    return {"message": "Password updated. You can sign in now."}
