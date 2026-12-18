from __future__ import annotations

import asyncio

import pytest

from telegram_library.health import start_health_server


async def _read_health_response(port: int, path: str) -> bytes:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"GET {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode())
    await writer.drain()
    response = await reader.read()
    writer.close()
    await writer.wait_closed()
    return response


@pytest.mark.asyncio
async def test_health_endpoint_returns_only_safe_liveness_response() -> None:
    server = await start_health_server("127.0.0.1", 0)
    assert server.sockets
    port = int(server.sockets[0].getsockname()[1])
    try:
        response = await _read_health_response(port, "/healthz")
    finally:
        server.close()
        await server.wait_closed()

    assert b"200 OK" in response
    assert response.endswith(b"ok\n")
    assert b"DATABASE_URL" not in response
    assert b"TELEGRAM_BOT_TOKEN" not in response


@pytest.mark.asyncio
async def test_health_server_does_not_expose_other_paths() -> None:
    server = await start_health_server("127.0.0.1", 0)
    assert server.sockets
    port = int(server.sockets[0].getsockname()[1])
    try:
        response = await _read_health_response(port, "/")
    finally:
        server.close()
        await server.wait_closed()

    assert b"404 Not Found" in response
    assert b"ok\n" not in response
