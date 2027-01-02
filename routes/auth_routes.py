import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from config.database import get_db, set_pg_auth_lookup, set_pg_tenant_context
from config.settings import settings
from dependencies.auth import (
    _extract_token,
    get_current_user,
    get_restaurant_id,
    get_tenant_id,
    require_login,
    require_role,
    role_home,
    resolve_authorized_membership,
)
from models.audit_log import AuditLog
from models.restaurant import Restaurant, RestaurantMembership
from models.subscription import RestaurantSubscription
from models.user import User
from schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    RefreshTokenRequest,
    StaffCreate,
    StaffUpdate,
    Token,
    UserCreate,
    UserLogin,
    UserOut,
    VerifyAccountRequest,
)
from services.google_oauth import (
    GoogleIdentity,
    GoogleOAuthError,
    OAUTH_STATE_MAX_AGE,
    PENDING_IDENTITY_MAX_AGE,
    create_google_authorization_request,
    create_google_pending_identity,
    exchange_google_authorization_code,
    read_google_pending_identity,
    validate_google_authorization_state,
)
from utils.audit import log_audit
from utils.rate_limit import client_ip, rate_limiter
from utils.security import (
    create_access_token,
    decode_token,
    get_password_hash,
    is_token_revoked,
    revoke_token,
    verify_password,
)

logger = logging.getLogger("snack_city.auth")
router = APIRouter(tags=["auth"])
templates = Jinja2Templates(directory="templates")

COOKIE_NAME = "access_token"
REFRESH_COOKIE_NAME = "refresh_token"
GOOGLE_STATE_COOKIE_NAME = "google_oauth_state"
GOOGLE_PENDING_COOKIE_NAME = "google_pending_identity"
DEFAULT_COOKIE_AGE = 60 * 60 * 24  # 1 day
REMEMBER_COOKIE_AGE = 60 * 60 * 24 * 30  # 30 days
REFRESH_COOKIE_AGE = 60 * 60 * 24 * settings.REFRESH_TOKEN_EXPIRE_DAYS
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,50}$")
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
_PHONE_RE = re.compile(r"^[0-9+\s().\-]{7,20}$")
_STAFF_ROLES = {"manager", "cashier", "staff", "kitchen"}


def _establish_authenticated_user_context(db: Session, user: User) -> None:
    if getattr(user, "is_super_admin", False):
        set_pg_tenant_context(
            db,
            tenant_id=get_tenant_id(user),
            restaurant_id=get_restaurant_id(user),
            is_super_admin=True,
            user_id=user.id,
        )
        return

    membership = resolve_authorized_membership(db, user)
    if membership is None:
        raise HTTPException(
            status_code=403,
            detail="No active restaurant membership is available.",
        )
    user.restaurant_id = membership.restaurant_id
    user.tenant_id = membership.tenant_id
    set_pg_tenant_context(
        db,
        tenant_id=membership.tenant_id,
        restaurant_id=membership.restaurant_id,
        user_id=user.id,
    )


def _password_strength_error(password: str) -> Optional[str]:
    if len(password) < 8:
        return "Password must be at least 8 characters"
    if not re.search(r"[A-Z]", password):
        return "Password must contain at least one uppercase letter"
    if not re.search(r"[a-z]", password):
        return "Password must contain at least one lowercase letter"
    if not re.search(r"[0-9]", password):
        return "Password must contain at least one number"
    if not re.search(r"[^\w\s]", password):
        return "Password must contain at least one special character"
    return None


def _normalize_phone(phone: str) -> str:
    return re.sub(r"[^\d+]", "", (phone or "").strip())


def _role_for_user(user: User) -> str:
    return getattr(user, "role", "staff") or "staff"


def _is_cookie_secure(request: Request) -> bool:
    if settings.COOKIE_SECURE is not None:
        return bool(settings.COOKIE_SECURE)
    proto = (request.headers.get("x-forwarded-proto") or "").lower()
    return request.url.scheme == "https" or proto == "https"


def _set_auth_cookie(response: Response, request: Request, token: str, max_age: int) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=_is_cookie_secure(request),
        path="/",
    )


def _set_refresh_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        max_age=REFRESH_COOKIE_AGE,
        httponly=True,
        samesite="lax",
        secure=_is_cookie_secure(request),
        path="/",
    )


def _delete_google_oauth_cookies(response: Response, request: Request) -> None:
    response.delete_cookie(
        key=GOOGLE_STATE_COOKIE_NAME,
        path="/api/auth/google",
        httponly=True,
        samesite="lax",
        secure=_is_cookie_secure(request),
    )
    response.delete_cookie(
        key=GOOGLE_PENDING_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_is_cookie_secure(request),
    )


def _delete_google_state_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        key=GOOGLE_STATE_COOKIE_NAME,
        path="/api/auth/google",
        httponly=True,
        samesite="lax",
        secure=_is_cookie_secure(request),
    )


def _delete_google_pending_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        key=GOOGLE_PENDING_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_is_cookie_secure(request),
    )


def _google_auth_page_redirect(mode: str, error: str) -> RedirectResponse:
    page = "/register" if mode == "register" else "/login"
    return RedirectResponse(
        url=page + "?" + urlencode({"error": error}),
        status_code=303,
    )


def _complete_google_login(request: Request, db: Session, user: User) -> Response:
    if not getattr(user, "is_active", True):
        return _google_auth_page_redirect("login", "This account has been deactivated.")

    next_url = role_home(user)
    if getattr(user, "is_super_admin", False):
        _establish_authenticated_user_context(db, user)
        next_url = "/admin"
    else:
        rest = db.query(Restaurant).filter(Restaurant.tenant_id == get_tenant_id(user)).first()
        if rest and (getattr(rest, "status", "active") or "active").lower() == "suspended":
            return _google_auth_page_redirect("login", "This restaurant account is suspended.")
        if (
            rest
            and (getattr(user, "role", "") or "").lower() == "owner"
            and not getattr(rest, "setup_completed", False)
        ):
            next_url = "/setup"
        try:
            _establish_authenticated_user_context(db, user)
        except HTTPException:
            return _google_auth_page_redirect("login", "No active restaurant membership is available.")

    user.is_verified = True
    user.last_login = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()

    token = _issue_session_token(user)
    refresh_token = _issue_refresh_token(user)
    log_audit(db, "GOOGLE_LOGIN_SUCCESS", user=user, resource="user", resource_id=user.id, request=request)
    response = RedirectResponse(url=next_url, status_code=303)
    _set_auth_cookie(response, request, token, DEFAULT_COOKIE_AGE)
    _set_refresh_cookie(response, request, refresh_token)
    return response


def _session_token_data(user: User) -> dict:
    return {
        "sub": str(user.id),
        "uid": user.id,
        "tid": get_tenant_id(user),
        "restaurant_id": get_restaurant_id(user),
        "email": user.email,
        "role": _role_for_user(user),
        "tv": getattr(user, "token_version", 1) or 1,
    }


def _issue_session_token(user: User, expires_delta: Optional[timedelta] = None) -> str:
    return create_access_token(
        data=_session_token_data(user),
        expires_delta=expires_delta,
        token_type="access",
    )


def _issue_refresh_token(user: User) -> str:
    return create_access_token(
        data=_session_token_data(user),
        expires_delta=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        token_type="refresh",
    )


def _provision_new_restaurant_owner(
    db: Session,
    username: str,
    email: str,
    password: str,
    full_name: Optional[str] = None,
    phone: Optional[str] = None,
    restaurant_name: Optional[str] = None,
    restaurant_address: Optional[str] = None,
) -> User:
    """Create a brand-new isolated restaurant tenant, subscription trial, and its owner user."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        result = db.execute(
            text(
                """
                SELECT *
                FROM app_private.register_restaurant_owner(
                    :username, :email, :password_hash, :full_name, :phone,
                    :restaurant_name, :restaurant_address
                )
                """
            ),
            {
                "username": username,
                "email": email,
                "password_hash": get_password_hash(password),
                "full_name": (full_name or "").strip() or None,
                "phone": (phone or "").strip() or None,
                "restaurant_name": (restaurant_name or "").strip()
                or f"{(full_name or username).strip()}'s Restaurant",
                "restaurant_address": (restaurant_address or "").strip() or None,
            },
        ).mappings().one()
        owner = db.query(User).filter(User.id == result["created_user_id"]).one()
        set_pg_tenant_context(
            db,
            tenant_id=result["created_tenant_id"],
            restaurant_id=result["created_restaurant_id"],
            user_id=owner.id,
        )
        owner.is_verified = not settings.REQUIRE_EMAIL_VERIFICATION
        db.commit()
        db.refresh(owner)
        return owner

    tenant_id = f"rest_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    trial_end = now + timedelta(days=14)

    owner = User(
        tenant_id=tenant_id,
        username=username,
        email=email,
        full_name=(full_name or "").strip() or None,
        phone=(phone or "").strip() or None,
        hashed_password=get_password_hash(password),
        role="owner",
        is_active=True,
        is_verified=not settings.REQUIRE_EMAIL_VERIFICATION,
        token_version=1,
    )
    db.add(owner)
    db.flush()

    rest_title = (restaurant_name or "").strip() or f"{(full_name or username).strip()}'s Restaurant"
    restaurant = Restaurant(
        tenant_id=tenant_id,
        owner_id=owner.id,
        name=rest_title[:100],
        address=(restaurant_address or "").strip() or None,
        email=email,
        phone=(phone or "").strip() or None,
        tax_percent=5.0,
        service_charge_percent=0.0,
        parcel_charge_default=0.0,
        currency_symbol="₹",
        receipt_footer="Thank you! Visit again.",
        is_open=True,
        status="active",
        setup_completed=False,
        setup_step=1,
        plan_code="free_trial",
        subscription_status="trial",
        trial_ends_at=trial_end,
    )
    db.add(restaurant)
    db.flush()

    owner.restaurant_id = restaurant.id
    db.add(
        RestaurantMembership(
            user_id=owner.id,
            restaurant_id=restaurant.id,
            tenant_id=tenant_id,
            role="owner",
            is_active=True,
        )
    )
    db.flush()
    set_pg_tenant_context(
        db,
        tenant_id=tenant_id,
        restaurant_id=restaurant.id,
        user_id=owner.id,
    )

    sub = RestaurantSubscription(
        restaurant_id=restaurant.id,
        tenant_id=tenant_id,
        plan_code="free_trial",
        status="trial",
        started_at=now,
        trial_ends_at=trial_end,
        current_period_end=trial_end,
    )
    db.add(sub)
    db.commit()
    db.refresh(owner)
    return owner


def _user_out(user: User, db: Optional[Session] = None) -> UserOut:
    setup_done = None
    if db is not None and not getattr(user, "is_super_admin", False):
        rest = db.query(Restaurant).filter(Restaurant.tenant_id == get_tenant_id(user)).first()
        if rest is not None:
            setup_done = bool(getattr(rest, "setup_completed", False))
    return UserOut(
        id=user.id,
        tenant_id=get_tenant_id(user),
        restaurant_id=get_restaurant_id(user),
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=_role_for_user(user),
        is_admin=getattr(user, "is_admin", False),
        is_super_admin=bool(getattr(user, "is_super_admin", False)),
        is_active=getattr(user, "is_active", True),
        is_verified=getattr(user, "is_verified", True),
        setup_completed=setup_done,
    )


# ===========================================================================
# HTML pages
# ===========================================================================
@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(request: Request, current_user: Optional[User] = Depends(get_current_user)):
    if current_user:
        return RedirectResponse(role_home(current_user), status_code=302)

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "error": request.query_params.get("error"),
            "registered": request.query_params.get("registered") == "1",
            "email": request.query_params.get("email", ""),
        },
    )


@router.get("/register", response_class=HTMLResponse, include_in_schema=False)
def register_page(request: Request, current_user: Optional[User] = Depends(get_current_user)):
    if current_user:
        return RedirectResponse("/dashboard", status_code=302)

    google_identity = read_google_pending_identity(
        request.cookies.get(GOOGLE_PENDING_COOKIE_NAME)
    )
    form = None
    if google_identity:
        form = {
            "full_name": google_identity.full_name,
            "email": google_identity.email,
        }
    response = templates.TemplateResponse(
        request=request,
        name="register.html",
        context={
            "error": request.query_params.get("error"),
            "form": form,
            "google_email": google_identity.email if google_identity else None,
            "google_notice": (
                "Your Google account is verified. Complete the details below to create your BizFlow account."
                if google_identity and request.query_params.get("google") == "1"
                else None
            ),
        },
    )
    if request.cookies.get(GOOGLE_PENDING_COOKIE_NAME) and not google_identity:
        _delete_google_pending_cookie(response, request)
    return response


@router.get("/api/auth/google/start", include_in_schema=False)
def google_auth_start(request: Request, mode: str = "login"):
    rate_limiter.check(f"google-oauth-start:{client_ip(request)}", max_requests=10, window_seconds=300)
    try:
        authorization_url, state_cookie = create_google_authorization_request(mode)
    except GoogleOAuthError as exc:
        return _google_auth_page_redirect(mode, str(exc))

    response = RedirectResponse(url=authorization_url, status_code=302)
    _delete_google_pending_cookie(response, request)
    response.set_cookie(
        key=GOOGLE_STATE_COOKIE_NAME,
        value=state_cookie,
        max_age=OAUTH_STATE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=_is_cookie_secure(request),
        path="/api/auth/google",
    )
    return response


@router.get("/api/auth/google/callback", include_in_schema=False)
def google_auth_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"google-oauth-callback:{client_ip(request)}", max_requests=20, window_seconds=300)
    try:
        flow_state = validate_google_authorization_state(
            request.cookies.get(GOOGLE_STATE_COOKIE_NAME),
            state,
        )
    except GoogleOAuthError as exc:
        response = _google_auth_page_redirect("login", str(exc))
        _delete_google_state_cookie(response, request)
        return response

    if error:
        message = (
            "Google sign-in was cancelled."
            if error == "access_denied"
            else "Google sign-in could not be completed. Please try again."
        )
        response = _google_auth_page_redirect(flow_state.mode, message)
        _delete_google_state_cookie(response, request)
        return response
    if not code:
        response = _google_auth_page_redirect(
            flow_state.mode,
            "Google did not return an authorization code. Please try again.",
        )
        _delete_google_state_cookie(response, request)
        return response

    try:
        identity = exchange_google_authorization_code(code, flow_state)
    except GoogleOAuthError as exc:
        response = _google_auth_page_redirect(flow_state.mode, str(exc))
        _delete_google_state_cookie(response, request)
        return response

    set_pg_auth_lookup(db)
    user = db.query(User).filter(func.lower(User.email) == identity.email).first()
    if user:
        response = _complete_google_login(request, db, user)
        _delete_google_oauth_cookies(response, request)
        return response

    if not settings.ALLOW_SELF_REGISTRATION:
        response = _google_auth_page_redirect(
            flow_state.mode,
            "No BizFlow account uses this Google email, and public registration is disabled.",
        )
        _delete_google_state_cookie(response, request)
        return response

    response = RedirectResponse(url="/register?google=1", status_code=303)
    response.set_cookie(
        key=GOOGLE_PENDING_COOKIE_NAME,
        value=create_google_pending_identity(identity),
        max_age=PENDING_IDENTITY_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=_is_cookie_secure(request),
        path="/",
    )
    _delete_google_state_cookie(response, request)
    return response


@router.get("/forgot-password", response_class=HTMLResponse, include_in_schema=False)
def forgot_password_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="forgot_password.html",
        context={"error": None, "sent": False},
    )


@router.post("/forgot-password", response_class=HTMLResponse, include_in_schema=False)
def forgot_password_form(request: Request, email: str = Form(...), db: Session = Depends(get_db)):
    rate_limiter.check(f"forgot:{client_ip(request)}", max_requests=5, window_seconds=300)
    set_pg_auth_lookup(db)
    clean_email = email.strip().lower()
    user = db.query(User).filter(User.email.ilike(clean_email)).first()
    if user:
        log_audit(db, "PASSWORD_RESET_REQUESTED", user=user, resource="user", resource_id=user.id, request=request)
    return templates.TemplateResponse(
        request=request,
        name="forgot_password.html",
        context={"sent": True, "email": clean_email},
    )


@router.get("/reset-password", response_class=HTMLResponse, include_in_schema=False)
def reset_password_page(request: Request):
    token = request.query_params.get("token", "")
    return templates.TemplateResponse(
        request=request,
        name="reset_password.html",
        context={"token": token, "error": None},
    )


@router.get("/logout", include_in_schema=False)
def logout(request: Request, db: Session = Depends(get_db)):
    token = _extract_token(request)
    if token:
        revoke_token(db, token)
    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if refresh_token:
        revoke_token(db, refresh_token)
    response = templates.TemplateResponse(
        request=request,
        name="logout.html",
        context={},
    )
    response.delete_cookie(key=COOKIE_NAME, path="/", httponly=True, samesite="lax")
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/", httponly=True, samesite="lax")
    return response


# ===========================================================================
# HTML Form Handlers
# ===========================================================================
@router.post("/login", include_in_schema=False)
def login_form(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    remember_me: bool = Form(False),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"login:{client_ip(request)}", max_requests=10, window_seconds=300)
    set_pg_auth_lookup(db)
    identifier = email.strip().lower()
    user = db.query(User).filter(
        (User.email.ilike(identifier)) | (func.lower(User.username) == identifier)
    ).first()

    if not user or not verify_password(password, getattr(user, "hashed_password", "")):
        log_audit(db, "LOGIN_FAILED", resource="auth", details=f"identifier={identifier}", request=request)
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Invalid email/username or password", "email": email},
            status_code=400,
        )

    if not getattr(user, "is_active", True):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Your account has been deactivated. Please contact your restaurant owner."},
            status_code=403,
        )

    if settings.REQUIRE_EMAIL_VERIFICATION and not getattr(user, "is_verified", True):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Please verify your account before signing in."},
            status_code=403,
        )

    next_url = role_home(user)
    if getattr(user, "is_super_admin", False):
        _establish_authenticated_user_context(db, user)
        next_url = "/admin"
    else:
        rest = db.query(Restaurant).filter(Restaurant.tenant_id == get_tenant_id(user)).first()
        if rest and (getattr(rest, "status", "active") or "active").lower() == "suspended":
            return templates.TemplateResponse(
                request=request,
                name="login.html",
                context={"error": "This restaurant account is suspended. Please contact platform support."},
                status_code=403,
            )
        if rest and (getattr(user, "role", "") or "").lower() == "owner" and not getattr(rest, "setup_completed", False):
            next_url = "/setup"
        try:
            _establish_authenticated_user_context(db, user)
        except HTTPException:
            return templates.TemplateResponse(
                request=request,
                name="login.html",
                context={"error": "No active restaurant membership is available.", "email": email},
                status_code=403,
            )

    user.last_login = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()

    expire_delta = timedelta(days=30) if remember_me else timedelta(days=1)
    token = _issue_session_token(user, expires_delta=expire_delta)
    refresh_token = _issue_refresh_token(user)
    log_audit(db, "LOGIN_SUCCESS", user=user, resource="user", resource_id=user.id, request=request)

    response = RedirectResponse(url=next_url, status_code=303)
    max_age = REMEMBER_COOKIE_AGE if remember_me else DEFAULT_COOKIE_AGE
    _set_auth_cookie(response, request, token, max_age)
    _set_refresh_cookie(response, request, refresh_token)
    return response


@router.post("/register", include_in_schema=False)
def register_form(
    request: Request,
    full_name: str = Form(""),
    username: str = Form(...),
    email: str = Form(...),
    phone: str = Form(""),
    password: str = Form(...),
    confirm_password: str = Form(...),
    restaurant_name: str = Form(""),
    restaurant_address: str = Form(""),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"register:{client_ip(request)}", max_requests=10, window_seconds=300)
    set_pg_auth_lookup(db)
    google_identity = read_google_pending_identity(
        request.cookies.get(GOOGLE_PENDING_COOKIE_NAME)
    )
    if google_identity:
        email = google_identity.email

    def render_register_error(message: str, status_code: int, form_data: Optional[dict] = None):
        form_values = dict(form_data or {})
        google_email = google_identity.email if google_identity else None
        if google_identity:
            form_values["email"] = google_identity.email
            form_values.setdefault("full_name", full_name)
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={
                "error": message,
                "form": form_values,
                "google_email": google_email,
                "google_notice": (
                    "Your Google account is verified. Complete the details below to create your BizFlow account."
                    if google_identity
                    else None
                ),
            },
            status_code=status_code,
        )

    if not settings.ALLOW_SELF_REGISTRATION:
        return render_register_error(
            "Public registration is disabled. Contact your administrator.",
            403,
        )

    if password != confirm_password:
        return render_register_error(
            "Passwords do not match",
            400,
            {"username": username, "email": email, "full_name": full_name},
        )

    password_error = _password_strength_error(password)
    if password_error:
        return render_register_error(
            password_error,
            400,
            {"username": username, "email": email, "full_name": full_name},
        )

    if not full_name.strip():
        return render_register_error(
            "Owner name is required",
            400,
            {"username": username, "email": email},
        )

    if not restaurant_name.strip():
        return render_register_error(
            "Restaurant name is required",
            400,
            {"username": username, "email": email, "full_name": full_name},
        )

    clean_phone = _normalize_phone(phone)
    if not _PHONE_RE.match(phone or "") or len(clean_phone) < 7:
        return render_register_error(
            "Valid phone number is required",
            400,
            {"username": username, "email": email, "full_name": full_name, "restaurant_name": restaurant_name},
        )

    clean_email = email.strip().lower()
    clean_username = username.strip()

    if not _EMAIL_RE.match(clean_email):
        return render_register_error(
            "Invalid email address",
            400,
            {"username": username, "email": email, "full_name": full_name},
        )

    if not _USERNAME_RE.match(clean_username):
        return render_register_error(
            "Username must be 3-50 characters (letters, numbers, _, ., -)",
            400,
            {"username": username, "email": email, "full_name": full_name},
        )

    if db.query(User).filter(User.email.ilike(clean_email)).first():
        return render_register_error(
            "Email already registered",
            400,
            {"username": username, "email": email, "full_name": full_name},
        )

    if db.query(User).filter(User.username == clean_username).first():
        return render_register_error(
            "Username already taken",
            400,
            {"username": username, "email": email, "full_name": full_name},
        )

    if db.query(User).filter(User.phone == clean_phone).first() or db.query(Restaurant).filter(Restaurant.phone == clean_phone).first():
        return render_register_error(
            "Phone number already registered",
            400,
            {"username": username, "email": email, "full_name": full_name, "restaurant_name": restaurant_name},
        )

    try:
        clean_phone = _normalize_phone(phone)
        owner = _provision_new_restaurant_owner(
            db=db,
            username=clean_username,
            email=clean_email,
            password=password,
            full_name=full_name,
            phone=clean_phone,
            restaurant_name=restaurant_name,
            restaurant_address=restaurant_address,
        )
        if google_identity:
            owner.is_verified = True
            db.commit()
        log_audit(db, "RESTAURANT_OWNER_REGISTERED", user=owner, resource="restaurant", resource_id=owner.tenant_id, request=request)
        if settings.REQUIRE_EMAIL_VERIFICATION and not owner.is_verified:
            query = urlencode({"registered": "1", "email": clean_email})
            response = RedirectResponse(f"/login?{query}", status_code=303)
            if google_identity:
                _delete_google_pending_cookie(response, request)
            return response
        token = _issue_session_token(owner)
        refresh_token = _issue_refresh_token(owner)
        response = RedirectResponse("/setup", status_code=303)
        _set_auth_cookie(response, request, token, DEFAULT_COOKIE_AGE)
        _set_refresh_cookie(response, request, refresh_token)
        if google_identity:
            _delete_google_pending_cookie(response, request)
        return response
    except IntegrityError:
        db.rollback()
        return render_register_error(
            "Email or username already registered",
            400,
            {"username": username, "email": email, "full_name": full_name, "restaurant_name": restaurant_name, "restaurant_address": restaurant_address},
        )
    except Exception:
        db.rollback()
        logger.exception("Registration failed")
        return render_register_error(
            "Registration failed. Please try again.",
            500,
        )


# ===========================================================================
# JSON REST API Endpoints
# ===========================================================================
@router.post("/api/auth/login", response_model=Token)
def api_login(payload: UserLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_limiter.check(f"login:{client_ip(request)}", max_requests=10, window_seconds=300)
    set_pg_auth_lookup(db)
    identifier = (payload.email or payload.username or "").strip().lower()
    if not identifier:
        raise HTTPException(status_code=400, detail="Email or username is required")

    user = db.query(User).filter(
        (User.email.ilike(identifier)) | (func.lower(User.username) == identifier)
    ).first()

    if not user or not verify_password(payload.password, getattr(user, "hashed_password", "")):
        log_audit(db, "API_LOGIN_FAILED", resource="auth", details=f"identifier={identifier}", request=request)
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not getattr(user, "is_active", True):
        raise HTTPException(status_code=403, detail="Account disabled")

    if settings.REQUIRE_EMAIL_VERIFICATION and not getattr(user, "is_verified", True):
        raise HTTPException(status_code=403, detail="Account not verified")

    if not getattr(user, "is_super_admin", False):
        rest = db.query(Restaurant).filter(Restaurant.tenant_id == get_tenant_id(user)).first()
        if rest and (getattr(rest, "status", "active") or "active").lower() == "suspended":
            raise HTTPException(status_code=403, detail="Restaurant account is suspended. Please contact platform support.")
        membership = resolve_authorized_membership(
            db,
            user,
            requested_tenant_id=payload.tenant_id,
            requested_restaurant_id=payload.restaurant_id,
        )
        if membership is None:
            raise HTTPException(status_code=403, detail="Restaurant membership is not authorized")
        user.restaurant_id = membership.restaurant_id
        user.tenant_id = membership.tenant_id
        set_pg_tenant_context(
            db,
            tenant_id=membership.tenant_id,
            restaurant_id=membership.restaurant_id,
            user_id=user.id,
        )
    else:
        set_pg_tenant_context(
            db,
            tenant_id=get_tenant_id(user),
            restaurant_id=get_restaurant_id(user),
            is_super_admin=True,
            user_id=user.id,
        )

    user.last_login = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()

    expire_delta = timedelta(days=30) if payload.remember_me else timedelta(days=1)
    token = _issue_session_token(user, expires_delta=expire_delta)
    refresh_token = _issue_refresh_token(user)
    log_audit(db, "API_LOGIN_SUCCESS", user=user, resource="user", resource_id=user.id, request=request)

    max_age = REMEMBER_COOKIE_AGE if payload.remember_me else DEFAULT_COOKIE_AGE
    _set_auth_cookie(response, request, token, max_age)
    _set_refresh_cookie(response, request, refresh_token)

    return Token(
        access_token=token,
        refresh_token=refresh_token,
        token_type="bearer",
        user=_user_out(user, db=db),
    )


@router.post("/api/auth/register", response_model=Token)
def api_register(payload: UserCreate, request: Request, response: Response, db: Session = Depends(get_db)):
    """Provision a new isolated restaurant tenant and its owner account (never platform admin)."""
    rate_limiter.check(f"register:{client_ip(request)}", max_requests=10, window_seconds=300)
    set_pg_auth_lookup(db)

    if not settings.ALLOW_SELF_REGISTRATION:
        raise HTTPException(status_code=403, detail="Self-registration is disabled.")

    clean_email = payload.email.strip().lower()
    clean_username = payload.username.strip()

    if not payload.full_name or not payload.full_name.strip():
        raise HTTPException(status_code=400, detail="Owner name is required")

    if not payload.restaurant_name or not payload.restaurant_name.strip():
        raise HTTPException(status_code=400, detail="Restaurant name is required")

    clean_phone = _normalize_phone(payload.phone or "")
    if not payload.phone or not _PHONE_RE.match(payload.phone) or len(clean_phone) < 7:
        raise HTTPException(status_code=400, detail="Valid phone number is required")

    if not _EMAIL_RE.match(clean_email):
        raise HTTPException(status_code=400, detail="Invalid email address")

    if not _USERNAME_RE.match(clean_username):
        raise HTTPException(status_code=400, detail="Invalid username format")

    if not payload.confirm_password:
        raise HTTPException(status_code=400, detail="Confirm password is required")
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    password_error = _password_strength_error(payload.password)
    if password_error:
        raise HTTPException(status_code=400, detail=password_error)

    if db.query(User).filter(User.email.ilike(clean_email)).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    if db.query(User).filter(User.username == clean_username).first():
        raise HTTPException(status_code=400, detail="Username already taken")

    if db.query(User).filter(User.phone == clean_phone).first() or db.query(Restaurant).filter(Restaurant.phone == clean_phone).first():
        raise HTTPException(status_code=400, detail="Phone number already registered")

    try:
        owner = _provision_new_restaurant_owner(
            db=db,
            username=clean_username,
            email=clean_email,
            password=payload.password,
            full_name=payload.full_name,
            phone=clean_phone,
            restaurant_name=payload.restaurant_name,
            restaurant_address=payload.restaurant_address,
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Email or username already registered")

    token = _issue_session_token(owner)
    refresh_token = _issue_refresh_token(owner)
    _set_auth_cookie(response, request, token, DEFAULT_COOKIE_AGE)
    _set_refresh_cookie(response, request, refresh_token)
    log_audit(db, "API_RESTAURANT_OWNER_REGISTERED", user=owner, resource="restaurant", resource_id=owner.tenant_id, request=request)

    return Token(
        access_token=token,
        refresh_token=refresh_token,
        token_type="bearer",
        user=_user_out(owner, db=db),
    )


@router.post("/api/auth/verify-account")
def api_verify_account(payload: VerifyAccountRequest, request: Request, db: Session = Depends(get_db)):
    set_pg_auth_lookup(db)
    decoded = decode_token(payload.token)
    if (
        not decoded
        or decoded.get("scope") != "verify_email"
        or decoded.get("type") != "verify_email"
        or is_token_revoked(db, decoded.get("jti"))
    ):
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")

    try:
        user_id = int(decoded.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid verification token")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    _establish_authenticated_user_context(db, user)
    user.is_verified = True
    db.commit()
    revoke_token(db, payload.token)
    log_audit(db, "ACCOUNT_VERIFIED", user=user, resource="user", resource_id=user.id, request=request)
    return {"status": "success", "message": "Account verified successfully", "is_verified": True}


@router.post("/api/auth/logout")
def api_logout(
    request: Request,
    response: Response,
    payload: Optional[RefreshTokenRequest] = None,
    db: Session = Depends(get_db),
):
    token = _extract_token(request)
    if token:
        revoke_token(db, token)
    refresh_token = (
        payload.refresh_token
        if payload and payload.refresh_token
        else request.cookies.get(REFRESH_COOKIE_NAME)
    )
    if refresh_token:
        revoke_token(db, refresh_token)
    response.delete_cookie(key=COOKIE_NAME, path="/", httponly=True, samesite="lax")
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/", httponly=True, samesite="lax")
    return {"status": "success", "message": "Logged out"}


@router.post("/api/auth/refresh", response_model=Token)
def api_refresh(
    request: Request,
    response: Response,
    payload: Optional[RefreshTokenRequest] = None,
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"refresh:{client_ip(request)}", max_requests=20, window_seconds=300)
    set_pg_auth_lookup(db)
    refresh_token = (
        payload.refresh_token
        if payload and payload.refresh_token
        else request.cookies.get(REFRESH_COOKIE_NAME)
    )
    decoded = decode_token(refresh_token) if refresh_token else None
    if (
        not decoded
        or decoded.get("type") != "refresh"
        or decoded.get("scope") is not None
        or not decoded.get("jti")
        or is_token_revoked(db, decoded.get("jti"))
    ):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    try:
        user_id = int(decoded.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    user = db.query(User).filter(User.id == user_id).first()
    if (
        not user
        or not getattr(user, "is_active", True)
        or decoded.get("tv") != (getattr(user, "token_version", 1) or 1)
    ):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    if settings.REQUIRE_EMAIL_VERIFICATION and not getattr(user, "is_verified", True):
        raise HTTPException(status_code=403, detail="Account not verified")

    if not getattr(user, "is_super_admin", False):
        rest = db.query(Restaurant).filter(Restaurant.tenant_id == get_tenant_id(user)).first()
        if rest and (getattr(rest, "status", "active") or "active").lower() == "suspended":
            raise HTTPException(status_code=403, detail="Restaurant account is suspended.")
        membership = resolve_authorized_membership(
            db,
            user,
            requested_tenant_id=(payload.tenant_id if payload else None) or decoded.get("tid"),
            requested_restaurant_id=(payload.restaurant_id if payload else None) or decoded.get("restaurant_id"),
        )
        if membership is None:
            raise HTTPException(status_code=403, detail="Restaurant membership is not authorized")
        user.restaurant_id = membership.restaurant_id
        user.tenant_id = membership.tenant_id
        set_pg_tenant_context(
            db,
            tenant_id=membership.tenant_id,
            restaurant_id=membership.restaurant_id,
            user_id=user.id,
        )
    else:
        _establish_authenticated_user_context(db, user)

    if not revoke_token(db, refresh_token):
        raise HTTPException(status_code=401, detail="Refresh token has already been used")

    access_token = _issue_session_token(user)
    rotated_refresh_token = _issue_refresh_token(user)
    _set_auth_cookie(response, request, access_token, DEFAULT_COOKIE_AGE)
    _set_refresh_cookie(response, request, rotated_refresh_token)
    log_audit(db, "TOKEN_REFRESHED", user=user, resource="user", resource_id=user.id, request=request)
    return Token(
        access_token=access_token,
        refresh_token=rotated_refresh_token,
        token_type="bearer",
        user=_user_out(user, db=db),
    )


@router.get("/api/auth/me", response_model=UserOut)
def api_me(user: User = Depends(require_login)):
    return _user_out(user)


@router.post("/api/auth/change-password")
def api_change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: User = Depends(require_login),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, getattr(user, "hashed_password", "")):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    if len(payload.new_password.strip()) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    user.hashed_password = get_password_hash(payload.new_password)
    user.token_version = (getattr(user, "token_version", 1) or 1) + 1
    db.commit()

    old_token = _extract_token(request)
    if old_token:
        revoke_token(db, old_token)

    new_token = _issue_session_token(user)
    new_refresh_token = _issue_refresh_token(user)
    _set_auth_cookie(response, request, new_token, DEFAULT_COOKIE_AGE)
    _set_refresh_cookie(response, request, new_refresh_token)
    log_audit(db, "PASSWORD_CHANGED", user=user, resource="user", resource_id=user.id, request=request)
    return {
        "status": "success",
        "message": "Password changed successfully",
        "access_token": new_token,
        "refresh_token": new_refresh_token,
    }


@router.post("/api/auth/forgot-password")
def api_forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    rate_limiter.check(f"forgot:{client_ip(request)}", max_requests=5, window_seconds=300)
    set_pg_auth_lookup(db)
    email = payload.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Valid email is required")

    user = db.query(User).filter(User.email.ilike(email)).first()
    if user:
        log_audit(db, "PASSWORD_RESET_REQUESTED", user=user, resource="user", resource_id=user.id, request=request)

    return {
        "status": "success",
        "message": "If an account is registered with that email, password reset instructions have been issued.",
    }


@router.post("/api/auth/reset-password")
def api_reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    rate_limiter.check(f"reset:{client_ip(request)}", max_requests=10, window_seconds=300)
    set_pg_auth_lookup(db)
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    if len(payload.password.strip()) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    decoded = decode_token(payload.token)
    if (
        not decoded
        or decoded.get("scope") != "pwd_reset"
        or decoded.get("type") != "pwd_reset"
        or is_token_revoked(db, decoded.get("jti"))
    ):
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    try:
        user_id = int(decoded.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not getattr(user, "is_active", True):
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    _establish_authenticated_user_context(db, user)
    if decoded.get("tv") is not None and decoded.get("tv") != (getattr(user, "token_version", 1) or 1):
        raise HTTPException(status_code=400, detail="Reset token has already been used or invalidated")

    user.hashed_password = get_password_hash(payload.password)
    user.token_version = (getattr(user, "token_version", 1) or 1) + 1
    db.commit()
    revoke_token(db, payload.token)
    log_audit(db, "PASSWORD_RESET_COMPLETED", user=user, resource="user", resource_id=user.id, request=request)
    return {"status": "success", "message": "Password updated successfully"}


# ===========================================================================
# Tenant-Scoped Staff Provisioning & Audit Logs (Owner/Admin only)
# ===========================================================================
@router.get("/api/staff", response_model=list[UserOut])
def api_list_staff(user: User = Depends(require_role("owner", "admin")), db: Session = Depends(get_db)):
    tid = get_tenant_id(user)
    rows = db.query(User).filter(User.tenant_id == tid).order_by(User.id.asc()).all()
    return [_user_out(r) for r in rows]


@router.post("/api/staff", response_model=UserOut)
def api_create_staff(
    payload: StaffCreate,
    request: Request,
    user: User = Depends(require_role("owner", "admin")),
    db: Session = Depends(get_db),
):
    if getattr(user, "is_super_admin", False):
        raise HTTPException(
            status_code=403,
            detail="Platform administrators cannot create restaurant staff memberships.",
        )

    tid = get_tenant_id(user)
    restaurant_id = get_restaurant_id(user)
    restaurant = (
        db.query(Restaurant)
        .filter(
            Restaurant.id == restaurant_id,
            Restaurant.tenant_id == tid,
        )
        .first()
    )
    if not restaurant or (restaurant.status or "").strip().lower() != "active":
        raise HTTPException(
            status_code=403,
            detail="Staff cannot be added to an inactive restaurant.",
        )

    clean_role = (payload.role or "cashier").strip().lower()
    if clean_role not in _STAFF_ROLES:
        raise HTTPException(status_code=400, detail=f"Staff role must be one of: {', '.join(sorted(_STAFF_ROLES))}")

    if bool(payload.password) == bool(payload.password_hash):
        raise HTTPException(status_code=400, detail="Provide exactly one password credential.")
    if payload.password_hash and (user.role or "").strip().lower() not in ("admin", "owner"):
        raise HTTPException(status_code=403, detail="Pre-hashed credentials are only accepted for approved admin requests.")

    clean_email = payload.email.strip().lower()
    clean_username = payload.username.strip()
    if not _EMAIL_RE.match(clean_email):
        raise HTTPException(status_code=400, detail="Invalid email address")
    if not _USERNAME_RE.match(clean_username):
        raise HTTPException(status_code=400, detail="Invalid username format")
    if payload.password is not None and len(payload.password.strip()) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    if db.query(User).filter(User.email.ilike(clean_email)).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    if db.query(User).filter(User.username == clean_username).first():
        raise HTTPException(status_code=400, detail="Username already taken")

    staff = User(
        tenant_id=tid,
        restaurant_id=restaurant_id,
        username=clean_username,
        email=clean_email,
        full_name=payload.full_name.strip() if payload.full_name else None,
        phone=payload.phone.strip() if payload.phone else None,
        hashed_password=payload.password_hash or get_password_hash(payload.password),
        role=clean_role,
        is_active=True,
        is_verified=True,
        token_version=1,
    )
    try:
        db.add(staff)
        db.flush()
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            db.execute(
                text(
                    "SELECT app_private.create_staff_membership(:user_id, :role)"
                ),
                {"user_id": staff.id, "role": clean_role},
            )
        else:
            db.add(
                RestaurantMembership(
                    user_id=staff.id,
                    restaurant_id=restaurant_id,
                    tenant_id=tid,
                    role=clean_role,
                    is_active=True,
                )
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Account or restaurant membership already exists.",
        )
    except DBAPIError as exc:
        db.rollback()
        sqlstate = getattr(exc.orig, "sqlstate", None) or getattr(
            exc.orig, "pgcode", None
        )
        if sqlstate == "42501":
            raise HTTPException(
                status_code=403,
                detail="Manager is not authorized to create this membership.",
            ) from exc
        if sqlstate == "22023":
            raise HTTPException(
                status_code=400,
                detail="Invalid staff membership request.",
            ) from exc
        raise
    db.refresh(staff)
    log_audit(db, "STAFF_CREATED", user=user, resource="user", resource_id=staff.id, details=f"role={clean_role}", request=request)
    return _user_out(staff)


@router.patch("/api/staff/{staff_id}", response_model=UserOut)
def api_update_staff(
    staff_id: int,
    payload: StaffUpdate,
    request: Request,
    user: User = Depends(require_role("owner", "admin")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    target = db.query(User).filter(User.id == staff_id, User.tenant_id == tid).first()
    if not target:
        raise HTTPException(status_code=404, detail="Staff account not found")
    if target.id == user.id and payload.is_active is False:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own owner account")

    if payload.role is not None:
        clean_role = payload.role.strip().lower()
        if clean_role not in _STAFF_ROLES:
            raise HTTPException(status_code=400, detail="Invalid staff role")
        if target.id == user.id:
            raise HTTPException(status_code=400, detail="Cannot downgrade your own owner role")
        if db.get_bind() is not None and db.get_bind().dialect.name == "postgresql":
            try:
                db.execute(
                    text("SELECT app_private.update_staff_membership_role(:user_id, :role)"),
                    {"user_id": target.id, "role": clean_role},
                )
            except DBAPIError as exc:
                db.rollback()
                sqlstate = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
                if sqlstate == "42501":
                    raise HTTPException(status_code=403, detail="The database blocked this role change.") from exc
                raise HTTPException(status_code=409, detail="Could not update the staff membership role.") from exc
        else:
            memberships = db.query(RestaurantMembership).filter(
                RestaurantMembership.user_id == target.id,
                RestaurantMembership.tenant_id == tid,
            ).all()
            for membership in memberships:
                membership.role = clean_role
        target.role = clean_role
    if payload.is_active is not None:
        target.is_active = bool(payload.is_active)
        if not target.is_active:
            target.token_version = (getattr(target, "token_version", 1) or 1) + 1
    if payload.full_name is not None:
        target.full_name = payload.full_name.strip() or None

    db.commit()
    db.refresh(target)
    log_audit(db, "STAFF_UPDATED", user=user, resource="user", resource_id=target.id, request=request)
    return _user_out(target)


@router.delete("/api/staff/{staff_id}")
def api_delete_staff(
    staff_id: int,
    request: Request,
    user: User = Depends(require_role("owner", "admin")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    target = db.query(User).filter(User.id == staff_id, User.tenant_id == tid).first()
    if not target:
        raise HTTPException(status_code=404, detail="Staff account not found")
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")
    if (target.role or "").strip().lower() not in _STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Only staff, cashier, kitchen, and manager accounts can be removed here")

    removed_id = target.id
    removed_name = target.username

    # Keep historical business and audit rows while removing the login account.
    # These attribution columns are nullable and do not carry the user's login data.
    try:
        for table_name, column_name in (
            ("orders", "created_by"),
            ("payments", "processed_by"),
            ("stock_movements", "recorded_by"),
            ("expenses", "voided_by"),
            ("bills", "cancelled_by"),
            ("audit_logs", "user_id"),
        ):
            db.execute(
                text(
                    f"UPDATE {table_name} SET {column_name} = NULL "
                    f"WHERE {column_name} = :staff_id AND tenant_id = :tenant_id"
                ),
                {"staff_id": removed_id, "tenant_id": tid},
            )

        db.delete(target)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        logger.warning(
            "Staff removal blocked by a database reference: user_id=%s tenant_id=%s",
            removed_id,
            tid,
            exc_info=True,
        )
        raise HTTPException(
            status_code=409,
            detail="This account is still referenced by a record. No changes were saved.",
        ) from exc
    except DBAPIError as exc:
        db.rollback()
        sqlstate = getattr(exc.orig, "sqlstate", None) or getattr(
            exc.orig, "pgcode", None
        )
        logger.exception(
            "Staff removal failed: user_id=%s tenant_id=%s sqlstate=%s",
            removed_id,
            tid,
            sqlstate,
        )
        if sqlstate == "42501":
            raise HTTPException(
                status_code=403,
                detail="The database blocked this removal. No changes were saved; contact support.",
            ) from exc
        raise HTTPException(
            status_code=500,
            detail="Could not remove this account. No changes were saved; please try again.",
        ) from exc
    log_audit(
        db, "STAFF_REMOVED", user=user, resource="user", resource_id=removed_id,
        details=f"username={removed_name}", request=request,
    )
    return {"status": "success", "message": "Staff account permanently removed"}


@router.get("/api/auth/audit-logs")
def api_audit_logs(
    limit: int = 100,
    user: User = Depends(require_role("admin", "owner")),
    db: Session = Depends(get_db),
):
    tid = get_tenant_id(user)
    safe_limit = max(1, min(limit, 500))
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.tenant_id == tid)
        .order_by(AuditLog.id.desc())
        .limit(safe_limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "tenant_id": r.tenant_id,
            "user_id": r.user_id,
            "username": r.username,
            "action": r.action,
            "resource": r.resource,
            "resource_id": r.resource_id,
            "details": r.details,
            "ip_address": r.ip_address,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
