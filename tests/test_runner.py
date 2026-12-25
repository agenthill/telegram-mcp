import asyncio

import pytest

from telegram_mcp import runner


class _FakeClient:
    def __init__(self, *, authorized: bool):
        self.authorized = authorized
        self.connected = False
        self.started = False

    async def connect(self):
        self.connected = True

    async def is_user_authorized(self):
        return self.authorized

    async def start(self):
        self.started = True


@pytest.mark.asyncio
async def test_connect_authorized_client_uses_existing_session_without_interactive_start():
    client = _FakeClient(authorized=True)

    await runner._connect_authorized_client("default", client)

    assert client.connected is True
    assert client.started is False


@pytest.mark.asyncio
async def test_connect_authorized_client_rejects_unauthorized_session():
    client = _FakeClient(authorized=False)

    with pytest.raises(RuntimeError, match="Interactive phone login is disabled"):
        await runner._connect_authorized_client("default", client)

    assert client.connected is True
    assert client.started is False


@pytest.mark.asyncio
@pytest.mark.parametrize("warm_fails", [False, True])
async def test_server_starts_without_waiting_for_cache_warming(monkeypatch, warm_fails):
    """A slow or failed dialog fetch must not delay or stop the MCP handshake."""
    warm_started = asyncio.Event()
    served = asyncio.Event()
    disconnected = asyncio.Event()

    class _SlowClient(_FakeClient):
        async def get_dialogs(self):
            warm_started.set()
            if warm_fails:
                raise RuntimeError("flood")
            await asyncio.Event().wait()

        async def disconnect(self):
            disconnected.set()

    async def _serve():
        await warm_started.wait()
        served.set()

    monkeypatch.setattr(runner, "clients", {"default": _SlowClient(authorized=True)})
    monkeypatch.setattr(runner.mcp, "run_stdio_async", _serve)

    await asyncio.wait_for(runner._main(), timeout=2)

    assert served.is_set()
    assert disconnected.is_set()
