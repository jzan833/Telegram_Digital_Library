"""Private-data-free HTTP health endpoint for hosted bot processes."""

from __future__ import annotations

import asyncio
from asyncio import StreamReader, StreamWriter

_HEALTH_PATH = "/healthz"
_OK_BODY = b"ok\n"
_NOT_FOUND_BODY = b"not found\n"
_BAD_REQUEST_BODY = b"bad request\n"


def _http_response(status: str, body: bytes) -> bytes:
    return (
        f"HTTP/1.1 {status}\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Connection: close\r\n"
        "\r\n"
    ).encode("ascii") + body


async def _handle_request(reader: StreamReader, writer: StreamWriter) -> None:
    """Answer only the health path without reading or returning private data."""
    response = _http_response("400 Bad Request", _BAD_REQUEST_BODY)
    try:
        request_line = await asyncio.wait_for(reader.readline(), timeout=5)
        parts = request_line.decode("ascii", errors="replace").split()
        if len(parts) == 3 and parts[0] == "GET" and parts[1] == _HEALTH_PATH:
            response = _http_response("200 OK", _OK_BODY)
        elif len(parts) == 3:
            response = _http_response("404 Not Found", _NOT_FOUND_BODY)
        writer.write(response)
        await writer.drain()
    except (TimeoutError, ConnectionError, OSError):
        try:
            writer.write(response)
            await writer.drain()
        except (ConnectionError, OSError):
            pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except (ConnectionError, OSError):
            pass


async def start_health_server(host: str, port: int) -> asyncio.Server:
    """Start the liveness endpoint used by Render and future monitoring."""
    return await asyncio.start_server(_handle_request, host, port)


__all__ = ["start_health_server"]
