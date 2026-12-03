from client.menu.types import MenuName


class ClientError(Exception):
    message = "Something went wrong"
    menu: MenuName | None = None  # None = stay on the current menu

    def __init__(self, message: str | None = None):
        self.message = message or self.message
        super().__init__(self.message)

    async def cleanup(self, state) -> None:
        pass


class ServerUnreachable(ClientError):
    message = "Can't reach server"


class RequestFailed(ClientError):
    def __init__(self, res, fallback="Request failed"):
        try:
            detail = res.json().get("detail", fallback)
        except ValueError:
            detail = fallback
        super().__init__(f"{detail} (HTTP {res.status_code})")


class SessionExpired(ClientError):
    message = "Session expired, please log in again"
    menu = MenuName.LOGIN

    async def cleanup(self, state):
        state.session = None


class Disconnected(ClientError):
    message = "Disconnected"
