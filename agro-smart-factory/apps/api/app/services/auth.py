"""Authentication: login with lockout, refresh-token rotation with reuse detection, logout."""

import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import RateLimited, Unauthorized, ValidationFailed
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.models.identity import RefreshToken, User
from app.services.common import audit

# Dummy hash to keep timing similar when the email is unknown (user enumeration resistance).
_DUMMY_HASH = hash_password("dummy-password-for-timing")


class SlidingWindowLimiter:
    """In-process limiter (per worker). Combined with per-account lockout stored in DB."""

    def __init__(self, max_hits: int, window_s: int) -> None:
        self.max_hits = max_hits
        self.window_s = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window_s:
                q.popleft()
            if len(q) >= self.max_hits:
                raise RateLimited("Trop de tentatives, réessayez plus tard")
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


login_limiter = SlidingWindowLimiter(max_hits=20, window_s=60)


def _issue_tokens(db: Session, user: User, user_agent: str | None) -> tuple[str, str, RefreshToken]:
    s = get_settings()
    plain, hashed = new_refresh_token()
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hashed,
        expires_at=datetime.now(UTC) + timedelta(days=s.refresh_token_days),
        user_agent=(user_agent or "")[:255] or None,
    )
    db.add(rt)
    db.flush()
    return create_access_token(user.id), plain, rt


def login(db: Session, email: str, password: str, ip: str | None, user_agent: str | None) -> tuple[str, str]:
    s = get_settings()
    login_limiter.hit(f"ip:{ip}")
    user = db.scalars(select(User).where(User.email == email.lower())).first()
    now = datetime.now(UTC)
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise Unauthorized("Identifiants invalides")
    if user.locked_until and user.locked_until > now:
        raise Unauthorized("Compte temporairement verrouillé après plusieurs échecs")
    if not verify_password(password, user.password_hash) or not user.is_active:
        user.failed_login_count += 1
        if user.failed_login_count >= s.login_max_attempts:
            user.locked_until = now + timedelta(minutes=s.login_lock_minutes)
            user.failed_login_count = 0
            audit(db, "auth.locked", tenant_id=None, user_id=user.id, ip_address=ip)
        db.commit()
        raise Unauthorized("Identifiants invalides")
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    access, refresh, _ = _issue_tokens(db, user, user_agent)
    audit(db, "auth.login", tenant_id=None, user_id=user.id, ip_address=ip)
    return access, refresh


def refresh(db: Session, token: str, user_agent: str | None) -> tuple[str, str]:
    rt = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == hash_token(token)).with_for_update()).first()
    now = datetime.now(UTC)
    if rt is None:
        raise Unauthorized("Session invalide")
    if rt.revoked_at is not None:
        # Reuse of a rotated token: likely theft → revoke the whole family for this user.
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == rt.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        audit(db, "auth.refresh_reuse_detected", tenant_id=None, user_id=rt.user_id)
        db.commit()
        raise Unauthorized("Session révoquée")
    if rt.expires_at < now:
        raise Unauthorized("Session expirée")
    user = db.get(User, rt.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Compte inactif")
    access, plain, new_rt = _issue_tokens(db, user, user_agent)
    rt.revoked_at = now
    rt.replaced_by_id = new_rt.id
    return access, plain


def logout(db: Session, token: str) -> None:
    rt = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == hash_token(token))).first()
    if rt is not None and rt.revoked_at is None:
        rt.revoked_at = datetime.now(UTC)


def change_password(db: Session, user: User, current: str, new: str) -> None:
    if not verify_password(current, user.password_hash):
        raise ValidationFailed("Mot de passe actuel incorrect")
    if current == new:
        raise ValidationFailed("Le nouveau mot de passe doit être différent")
    user.password_hash = hash_password(new)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    audit(db, "auth.password_changed", tenant_id=None, user_id=user.id)


def user_id_from(value: str) -> uuid.UUID:
    return uuid.UUID(value)
