"""Issue and redeem one-time pairing codes for the current session."""

from __future__ import annotations

import secrets
import time
from http.cookies import SimpleCookie
from typing import TYPE_CHECKING
from urllib.parse import parse_qs

if TYPE_CHECKING:
    from .handler import Handler


def authorized(request: Handler) -> bool:
    cookies = SimpleCookie()
    cookies.load(request.headers.get("Cookie", ""))
    token = cookies.get("mydrop")
    if token and token.value in request.server.devices:
        request.server.devices[token.value] = (
            request.client_address[0],
            time.monotonic(),
        )
        return True
    return False


def challenge_browser(request: Handler) -> None:
    # Bind the one-time code to this specific browser's request.
    challenge = secrets.token_urlsafe()
    code = secrets.token_hex(4)
    with request.server.approval_lock:
        pending = request.server.pairings
        if len(pending) >= request.server.settings.connections:
            pending.pop(next(iter(pending)))
        pending[challenge] = (code, time.monotonic())
    if not request.server.detached:
        print(f"Pair {request.client_address[0]} ({challenge[:6]}) with code {code}", flush=True)
    request.respond(
        f"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
        <title>Pair with MyDrop</title><h1>Pair with MyDrop</h1>
        <p>Ask the computer owner for the code matching request {challenge[:6]}.</p>
        <form method=post><input type=hidden name=id value="{challenge}">
        <label>One-time code <input name=code required autocomplete=off></label>
        <button>Connect</button></form>""".encode(),
        "text/html",
    )


def approve_browser(request: Handler) -> None:
    if request.path != f"/{request.server.key}/" or not request.server.settings.approve:
        return request.send_error(404)
    length = request.headers.get("Content-Length", "")
    if not length.isdecimal() or len(length) > 4 or int(length) > 1024:
        return request.send_error(400)
    fields = parse_qs(request.rfile.read(int(length)).decode(errors="replace"))
    with request.server.approval_lock:
        entry = request.server.pairings.pop(fields.get("id", [""])[0], None)
    if (
        not entry
        or request.server.expired()
        or time.monotonic() - entry[1] > request.server.settings.timeout
        or fields.get("code") != [entry[0]]
    ):
        return request.send_error(403, "Invalid or expired code. Reopen the original session link.")
    request.new_token = secrets.token_urlsafe()
    request.server.devices[request.new_token] = (request.client_address[0], time.monotonic())
    request.send_response(303)
    request.send_header("Location", request.path)
    request.end_headers()
