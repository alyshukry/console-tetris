import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from server.config import settings
from server.db.models.refresh_token import RefreshToken
from server.db.models.user import User
from server.errors import InvalidCredentials, UsernameTaken, UserNotFound
from server.schemas.common import Username
from server.security import hash_password, hash_token, sign_token, verify_password

_DUMMY_HASH = hash_password("dummy hash")


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise UserNotFound()
    return user


def validate_user_login(db: Session, username: Username, password: str) -> User:
    user = db.scalar(select(User).where(User.username == username))
    password_ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok:
        raise InvalidCredentials()
    return user


def create_user(db: Session, username: Username, password: str) -> User:
    user = User(username=username, password_hash=hash_password(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise UsernameTaken() from None
    db.refresh(user)
    return user


def issue_tokens(db, user_id: int, family_id: UUID | None = None) -> dict:
    raw = secrets.token_urlsafe(32)
    db.add(
        RefreshToken(
            user_id=user_id,
            token_hash=hash_token(raw),
            family_id=family_id or uuid4(),  # new family on login, same on refresh
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
    )
    db.commit()
    return {
        "access_token": sign_token(user_id, settings.access_secret, 15),
        "refresh_token": raw,
    }
