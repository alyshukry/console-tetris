import asyncio
import base64
import json
import time

import requests

from client.config import HTTP_BASE
from client.errors import RequestFailed, ServerUnreachable, SessionExpired

_refresh_lock = asyncio.Lock()


async def send(state, method, path, auth, **kw):
    headers = {}
    if auth:
        headers["Authorization"] = f"Bearer {state.require_session().access_token}"
    return await asyncio.to_thread(
        requests.request,
        method,
        f"{HTTP_BASE}{path}",
        headers=headers,
        timeout=30,
        **kw,
    )


async def api(state, method, path, *, auth=False, **kw) -> requests.Response:
    try:
        res = await send(state, method, path, auth, **kw)

        if res.status_code == 401 and auth:
            if not await refresh_session(state):
                raise SessionExpired()
            res = await send(state, method, path, auth, **kw)  # retry once
    except requests.RequestException:
        raise ServerUnreachable() from None
    if not res.ok:
        raise RequestFailed(res)
    return res


async def refresh_session(state) -> bool:
    session = state.require_session()
    used = session.refresh_token
    async with _refresh_lock:
        if session.refresh_token != used:  # someone else already refreshed
            return True
        try:
            res = await asyncio.to_thread(
                requests.post,
                f"{HTTP_BASE}/auth/refresh",
                json={"token": used},
                timeout=30,
            )
        except requests.RequestException:
            raise ServerUnreachable() from None
        if res.status_code == 401:
            raise SessionExpired()
        if not res.ok:
            raise RequestFailed(res)
        data = res.json()
        session.access_token = data["access_token"]
        session.refresh_token = data["refresh_token"]
        return True


def expires_soon(token: str, margin: int = 60) -> bool:
    payload = token.split(".")[1]
    exp = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))[
        "exp"
    ]
    return exp - time.time() < margin


async def fresh_access_token(state) -> str | None:
    session = state.require_session()
    if expires_soon(session.access_token) and not await refresh_session(state):
        return None
    return session.access_token
