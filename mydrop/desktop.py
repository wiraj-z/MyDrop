"""Optional tray controls. Import native GUI libraries only on request."""

import threading
import webbrowser


def run_tray(server, url):
    try:
        from PIL import Image, ImageDraw
        from pystray import Icon, Menu, MenuItem
    except ImportError as exc:
        raise SystemExit(
            "Tray requires a desktop and the desktop extra: uv tool install --reinstall '.[desktop]'"
        ) from exc

    image = Image.new("RGB", (64, 64), "#5845da")
    draw = ImageDraw.Draw(image)
    draw.line([(14, 30), (32, 12), (50, 30)], "white", 5)
    draw.line([(32, 12), (32, 45)], "white", 5)
    draw.line([(10, 42), (10, 54), (54, 54), (54, 42)], "white", 5)

    def devices(_item):
        with server.events:
            peers = sorted(server.peers.values())
        return "Live browsers: " + (", ".join(peers) or "none")

    icon = Icon(
        "MyDrop",
        image,
        "MyDrop",
        Menu(
            MenuItem("Open MyDrop", lambda: webbrowser.open(url), default=True),
            MenuItem(devices, None, enabled=False),
            MenuItem(
                "Open shared folder", lambda: webbrowser.open(server.settings.folder.as_uri())
            ),
            MenuItem("Stop sharing", lambda: icon.stop()),
        ),
    )
    if icon.HAS_NOTIFICATION:
        server.notify = lambda name: icon.notify(f"Received {name}", "MyDrop")
    server.stop_tray = icon.stop
    worker = threading.Thread(target=server.serve_forever)
    worker.start()
    try:
        icon.run()
    finally:
        server.stop_tray = None
        server.notify = None
        server.shutdown()
        worker.join()
