"""Command-line entry point for MyDrop."""
import sys
from contextlib import suppress

from .config import parse_args, show_config
from .server import ASSETS, MyDropServer, local_ip


def show_qr(url):
    try:
        import qrcode
    except ImportError:
        print("For a QR code, run:  python -m pip install qrcode")
        return
    code = qrcode.QRCode(border=4)
    code.add_data(url)
    try:
        code.print_ascii(invert=True)  # suits a dark terminal
    except UnicodeError:
        print("This terminal can't draw the QR code. Type the address instead.")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["config"]:
        return show_config(args[1:])
    settings = parse_args(args)
    if not all(asset.is_file() for asset, _ in ASSETS.values()):
        raise SystemExit(
            "Build the TypeScript client first with: npm ci && npm run build"
        )
    with MyDropServer(settings) as server:
        ip, port = server.server_address
        if ip == "0.0.0.0":
            ip = local_ip()
        scheme = "https" if settings.cert else "http"
        url = f"{scheme}://{ip}:{port}/{server.key}/"
        show_qr(url)
        print(f"Scan the code or open this on your phone:  {url}", flush=True)
        if ip == "127.0.0.1":
            print(
                "Loopback address. Use your LAN interface to connect from another device."
            )
        print(
            f"Use a trusted network. Mode: {settings.mode}. Keep the session link private."
        )
        if settings.approve:
            print("Give the matching one-time code only to browsers you approve.")
        print(f"Files are kept in: {settings.folder}\nPress Ctrl+C to stop.")
        with suppress(KeyboardInterrupt):
            if settings.tray:
                from .desktop import run_tray
                run_tray(server, url)
            else:
                server.serve_forever()
