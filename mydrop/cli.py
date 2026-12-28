"""Command-line entry point for MyDrop."""

import argparse
import os
import sys
import time
import webbrowser
from contextlib import suppress

from .config import parse_args, show_config
from .http.handler import ASSETS
from .server import MyDropServer, local_ip
from .session import manage, query, sessions, start_background


def show_qr(url):
    import qrcode

    code = qrcode.QRCode(border=4)
    code.add_data(url)
    try:
        code.print_ascii(invert=True)
    except UnicodeError:
        print("This terminal can't draw the QR code. Type the address instead.")


def show_link(url):
    show_qr(url)
    print(f"Scan the code or open this on your phone:  {url}", flush=True)


def guidance(settings, bound, url):
    if bound == "0.0.0.0":
        print("Warning: listening on all IPv4 interfaces, including reachable VPN adapters.")
    else:
        print(f"Listening on {bound}.")
    if url.startswith("http://127."):
        print("Loopback address. Use your LAN interface to connect from another device.")
    print(
        "HTTPS enabled. Verify certificate trust."
        if settings.cert
        else "HTTP is unencrypted. Use a trusted network or configure trusted HTTPS."
    )
    print(f"Mode: {settings.mode}. Keep the reusable session link private.")
    if settings.approve:
        print("Give each browser its matching one-time code only. Approval lasts for this session.")
    else:
        print("Approval is off. Anyone with the link and network access can connect.")
    print(
        f"Idle expiry: {settings.expire:g} seconds." if settings.expire else "Idle expiry disabled."
    )


def control(command, args):
    parser = argparse.ArgumentParser(prog=f"mydrop {command}")
    parser.add_argument("--pid", type=int, help="Choose a session from mydrop status")
    selected = sessions(parser.parse_args(args).pid)
    if not selected:
        if command == "status":
            print("No running MyDrop session.")
            return
        raise SystemExit("No running MyDrop session.")
    if command == "status":
        for _, info in selected:
            kind = "background" if info["background"] else "foreground"
            state = "expired" if info["expired"] else "running"
            if info["stopping"]:
                state = "stopping"
            print(f"PID {info['pid']}  {kind}  {state}  {info['mode']}  {info['folder']}")
        return
    if len(selected) != 1:
        parser.error("multiple sessions, use --pid with the PID from mydrop status")
    record, _ = selected[0]
    info = query(record, "link" if command in ("open", "qr") else command)
    if not info:
        raise SystemExit("Session is no longer available.")
    if command == "stop":
        deadline = time.monotonic() + 5
        while record.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        print(
            "Stopping MyDrop. Active transfers may still finish. Check mydrop status."
            if record.exists()
            else "MyDrop stopped."
        )
    elif info["stopping"]:
        raise SystemExit("Session is stopping.")
    elif info["expired"]:
        raise SystemExit("Session expired. Stop it and start a new session.")
    elif command == "qr":
        show_link(info["url"])
    elif command == "open":
        if not webbrowser.open(info["url"]):
            print(f"Open this link in a browser: {info['url']}")
    elif command == "devices":
        print("Live browsers:", ", ".join(info["peers"]) or "none")
        for request in info["pending"]:
            print("Pending request and one-time code:", request)


def run(settings, detached):
    if not all(asset.is_file() for asset, _ in ASSETS.values()):
        raise SystemExit(
            "Missing browser assets. Reinstall MyDrop or run npm run build in the checkout."
        )
    with MyDropServer(settings) as server:
        server.detached = detached
        ip, port = server.server_address
        if ip == "0.0.0.0":
            ip = local_ip()
        scheme = "https" if settings.cert else "http"
        url = f"{scheme}://{ip}:{port}/{server.key}/"
        if not detached:
            show_link(url)
            guidance(settings, server.server_address[0], url)
            print(f"Files are kept in: {settings.folder}\nPress Ctrl+C to stop.")
        with manage(server, url, detached), suppress(KeyboardInterrupt):
            if settings.tray:
                from .desktop import run_tray

                run_tray(server, url)
            else:
                server.serve_forever()


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    command = args.pop(0) if args and not args[0].startswith("-") else "start"
    if command == "config":
        return show_config(args)
    if command in ("status", "stop", "qr", "devices", "open"):
        return control(command, args)
    if command != "start":
        raise SystemExit(f"Unknown command {command!r}. Run mydrop --help.")
    detached = os.environ.pop("MYDROP_DETACHED", "") == "1"
    background = "--background" in args
    if background:
        args.remove("--background")
    settings = parse_args(args)
    try:
        if background and not detached:
            if settings.tray:
                raise SystemExit(
                    "Use --no-tray with --background. The tray runs in the foreground."
                )
            info = start_background(args)
            show_link(info["url"])
            guidance(settings, info["bound"], info["url"])
            print(f"Background PID {info['pid']}. Files are kept in: {info['folder']}")
            print("Use mydrop devices for approval codes and mydrop stop to stop sharing.")
        else:
            run(settings, detached)
    except OSError as exc:
        raise SystemExit(f"MyDrop: {exc}") from exc
