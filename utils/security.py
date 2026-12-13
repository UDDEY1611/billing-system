from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid

import jwt
from jwt import InvalidTokenError
from passlib.context import CryptContext
from sqlalchemy.exc import IntegrityError

from config.settings import settings

SECRET_KEY = settings.SECRET_KEY
ALGORITHM = "HS256"
DEFAULT_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES

pwd_context = CryptContext(schemes=["argon2", "pbkdf2_sha256", "bcrypt"], deprecated="auto")


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


# Backward-compatible alias
hash_password = get_password_hash


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not plain_password or not hashed_password:
        return False
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        return False


def create_access_token(
    data: dict,
    expires_delta: Optional[timedelta] = None,
    token_type: str = "access",
) -> str:
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta if expires_delta else timedelta(minutes=DEFAULT_EXPIRE_MINUTES))
    to_encode.setdefault("jti", uuid.uuid4().hex)
    to_encode.setdefault("type", token_type)
    to_encode.update({"iat": int(now.timestamp()), "exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    if not token or token == "dummy_token":
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
        return payload if isinstance(payload, dict) else None
    except InvalidTokenError:
        return None


def revoke_token(db, token: str) -> bool:
    """Persistently revoke a token's jti; return False if it was already revoked."""
    if not token or db is None:
        return False
    payload = decode_token(token)
    if not payload:
        return False
    jti = payload.get("jti")
    if not jti:
        return False
    from models.audit_log import RevokedToken
    if db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        return False
    exp_ts = payload.get("exp")
    expires_at = (
        datetime.fromtimestamp(exp_ts, tz=timezone.utc).replace(tzinfo=None)
        if isinstance(exp_ts, (int, float))
        else None
    )
    db.add(RevokedToken(jti=jti, expires_at=expires_at))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    except Exception:
        db.rollback()
        raise
    return True


def is_token_revoked(db, jti: Optional[str]) -> bool:
    if not jti or db is None:
        return False
    from models.audit_log import RevokedToken
    return db.query(RevokedToken.id).filter(RevokedToken.jti == jti).first() is not None
