from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import select, update

from server.db.models.refresh_token import RefreshToken
from server.db.store import create_user, issue_tokens, validate_user_login
from server.dependencies import DatabaseDep
from server.errors import InvalidToken, TokenExpired
from server.schemas.user import (
    TokenPair,
    TokenRefresh,
    UserCreate,
    UserLogin,
    UserResponse,
)
from server.security import hash_token

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", status_code=201, response_model=UserResponse)
def register(body: UserCreate, db: DatabaseDep):
    user = create_user(db, body.username, body.password)
    return {
        "username": user.username,
        "user_id": user.user_id,
        "created_at": user.created_at,
    }


@router.post("/login", response_model=TokenPair)
def login(body: UserLogin, db: DatabaseDep):
    user = validate_user_login(db, body.username, body.password)
    return issue_tokens(db, user.user_id)


@router.post("/logout", status_code=204)
def logout(body: TokenRefresh, db: DatabaseDep):
    row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.token))
    )
    if row:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id)
            .values(revoked=True)
        )
        db.commit()


@router.post("/refresh", response_model=TokenPair)
def refresh_token(body: TokenRefresh, db: DatabaseDep):
    old = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(body.token))
        .with_for_update()
    )
    if not old:
        raise InvalidToken()
    if old.revoked:  # reuse detected, kill the whole family
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == old.family_id)
            .values(revoked=True)
        )
        db.commit()
        raise InvalidToken()
    if old.expires_at < datetime.now(UTC):
        raise TokenExpired()
    old.revoked = True
    return issue_tokens(db, old.user_id, old.family_id)
