import asyncio
from urllib.parse import urlencode

import websockets
from websockets import ConnectionClosed, ConnectionClosedOK, InvalidStatus

from client.api import fresh_access_token
from client.config import WS_BASE
from client.loops.gravity import gravity_loop
from client.loops.ping import ping_loop
from client.loops.receive import receive_loop
from client.menu.controller import handle_error, set_menu
from client.menu.types import MenuName
from client.state.client import ClientState
from client.state.game import PlayerState
from client.state.menu import set_message

from client.errors import ClientError, Disconnected, ServerUnreachable, SessionExpired


async def connect_to_room(state: ClientState, host: str, password: str | None = None):

    token = await fresh_access_token(state)
    if token is None:
        raise SessionExpired()

    params = {"host": host}
    if password is not None:
        params["password"] = password

    try:
        async with websockets.connect(
            f"{WS_BASE}/ws?{urlencode(params)}",
            additional_headers={"Authorization": f"Bearer {token}"},
        ) as ws:
            player_state = PlayerState(ws)
            state.player_state = player_state
            await set_menu(state, MenuName.LOBBY)
            tasks = [
                asyncio.create_task(c)
                for c in (
                    ping_loop(ws, player_state),
                    receive_loop(ws, state),
                    gravity_loop(player_state),
                )
            ]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in done:
                    t.result()
            finally:
                state.player_state = None
                for t in tasks:
                    t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    except ConnectionClosedOK:
        pass
    except ConnectionClosed as e:
        if e.rcvd and e.rcvd.code == 4401:  # server's 4000 + 401
            raise SessionExpired() from None
        raise Disconnected(e.rcvd.reason if e.rcvd and e.rcvd.reason else None) from None
    except InvalidStatus as e:
        if e.response.status_code == 401:
            raise SessionExpired() from None
        raise ClientError("Server rejected the connection") from None
    except OSError:
        raise ServerUnreachable() from None


async def run_room(state: ClientState, host: str, password: str | None = None):
    try:
        await connect_to_room(state, host, password)
    except ClientError as e:
        await handle_error(state, e, default_menu=MenuName.MAIN)
    else:
        await set_menu(state, MenuName.MAIN)
