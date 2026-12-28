"""Configure MyDrop for local file transfers."""

import argparse
import json
import math
import tomllib
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

from platformdirs import user_config_path, user_state_path

ROOT = Path(__file__).resolve().parent
SHARING_MODES = ("both", "send", "receive")


@dataclass(frozen=True)
class Settings:
    folder: Path = Path.home() / "MyDrop" / "shared"
    host: str = "auto"
    port: int = 0
    connections: int = 32
    uploads: int = 4
    expire: float = 1800
    approve: bool = False
    verbose: bool = False
    tray: bool = False
    folders: bool = False
    chunk_bytes: int = 4194304
    text_bytes: int = 65536
    mode: str = "both"
    cert: Path | None = None
    key: Path | None = None
    timeout: float = 30
    refresh: float = 5
    max_bytes: int | None = None
    reserve_bytes: int = 0

    @property
    def allow_downloads(self) -> bool:
        return self.mode in ("both", "send")

    @property
    def allow_uploads(self) -> bool:
        return self.mode in ("both", "receive")

    @property
    def clipboard_enabled(self) -> bool:
        return self.mode == "both" and self.text_bytes > 0


# TOML section and key names map to the same settings as CLI flags.
SECTIONS = {
    "server": {
        name: name
        for name in (
            "host",
            "port",
            "connections",
            "timeout",
            "refresh",
            "expire",
            "cert",
            "key",
            "verbose",
        )
    },
    "sharing": {
        "approval": "approve",
        "folder": "folder",
        "mode": "mode",
        "folders": "folders",
        "uploads": "uploads",
        "chunk_bytes": "chunk_bytes",
        "max_bytes": "max_bytes",
        "reserve_bytes": "reserve_bytes",
    },
    "clipboard": {"max_bytes": "text_bytes"},
    "desktop": {"tray": "tray"},
}


def config_path():
    return user_config_path("mydrop", appauthor=False) / "config.toml"


def state_dir():
    return user_state_path("mydrop", appauthor=False)


def load_settings(path):
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    values = {}
    for section, items in data.items():
        if section not in SECTIONS or not isinstance(items, dict):
            raise ValueError(f"unknown configuration section [{section}]")
        for key, value in items.items():
            if (section, key) == ("clipboard", "enabled"):
                if type(value) is not bool:
                    raise ValueError("clipboard.enabled must be true or false")
                continue
            field = SECTIONS[section].get(key)
            if not field:
                raise ValueError(f"unknown setting {section}.{key}")
            expected = Settings.__annotations__[field]
            if field in ("folder", "cert", "key"):
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{section}.{key} requires a path")
                value = (path.parent / Path(value).expanduser()).resolve()
            elif expected is float and type(value) in (float, int):
                value = float(value)
            elif type(value) is not (int if field == "max_bytes" else expected):
                raise ValueError(f"invalid type for {section}.{key}")
            values[field] = value
    if data.get("clipboard", {}).get("enabled") is False:
        values["text_bytes"] = 0
    return Settings(**values)


def format_settings(settings):
    lines = []
    for section, fields in SECTIONS.items():
        lines.append(f"[{section}]")
        for key, field in fields.items():
            value = getattr(settings, field)
            if value is not None:
                lines.append(f"{key} = {json.dumps(value, default=str, ensure_ascii=False)}")
        lines.append("")
    return "\n".join(lines)


def show_config(argv):
    parser = argparse.ArgumentParser(
        prog="mydrop config", description="Show effective TOML settings."
    )
    parser.add_argument(
        "--init",
        action=argparse.BooleanOptionalAction,
        help="Create a starter file without overwriting one",
    )
    args = parser.parse_args(argv)
    path = config_path()
    if args.init:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            config = path.open("x", encoding="utf-8")
        except FileExistsError:
            parser.error(f"{path} already exists")
        try:
            with config:
                config.write(format_settings(Settings()))
        except OSError:
            path.unlink(missing_ok=True)
            raise
    print(f"# Configuration: {path}")
    print(f"# State: {state_dir()}")
    print(format_settings(parse_args([])))


def _start_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mydrop",
        description=__doc__,
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        epilog="Commands: start [--background], status, devices, qr, open, stop, config [--init]. "
        "With no command, start sharing in the foreground.",
    )
    parser.add_argument("--version", action="version", version=f"mydrop {version('mydrop')}")
    parser.add_argument("--folder", type=Path, help="Folder to share")
    parser.add_argument(
        "--host",
        help="IPv4 address, auto selects the LAN interface",
    )
    parser.add_argument("--port", type=int, help="TCP port, 0 picks a free port")
    parser.add_argument(
        "--timeout",
        type=float,
        help="Idle socket timeout in seconds",
    )
    parser.add_argument(
        "--refresh",
        type=float,
        help="File list refresh interval in seconds, 0 for manual updates",
    )
    parser.add_argument("--max-bytes", type=int, help="Optional per-file upload limit in bytes")
    parser.add_argument(
        "--reserve-bytes",
        type=int,
        help="Disk space to leave free in bytes",
    )
    parser.add_argument(
        "--connections",
        type=int,
        help="Concurrent connections",
    )
    parser.add_argument("--uploads", type=int, help="Concurrent uploads")
    parser.add_argument(
        "--expire",
        type=float,
        help="Idle session lifetime in seconds, 0 disables",
    )
    parser.add_argument(
        "--approve",
        action=argparse.BooleanOptionalAction,
        help="Approve new browsers in the terminal",
    )
    parser.add_argument(
        "--verbose", action=argparse.BooleanOptionalAction, help="Log peer, method and status only"
    )
    parser.add_argument(
        "--mode",
        choices=SHARING_MODES,
        help="Allow both directions, downloads only (send), or uploads only (receive)",
    )
    parser.add_argument("--cert", type=Path, help="TLS certificate chain in PEM format")
    parser.add_argument("--key", type=Path, help="TLS private key in PEM format")
    parser.add_argument(
        "--folders",
        action=argparse.BooleanOptionalAction,
        help="Share subfolders and allow folder uploads",
    )
    parser.add_argument(
        "--chunk-bytes",
        type=int,
        help="Browser upload chunk size",
    )
    parser.add_argument(
        "--tray",
        action=argparse.BooleanOptionalAction,
        help="Add desktop tray controls and upload notifications",
    )
    parser.add_argument(
        "--text-bytes",
        type=int,
        help="Shared clipboard limit in UTF-8 bytes, 0 disables text sharing",
    )
    return parser


def parse_args(argv=None) -> Settings:
    parser = _start_parser()
    try:
        defaults = load_settings(config_path())
    except (ValueError, OSError) as exc:
        parser.error(f"{config_path()}: {exc}")
    parser.set_defaults(**vars(defaults))
    args = parser.parse_args(argv)
    if args.mode not in SHARING_MODES:
        parser.error("mode must be both, send or receive")
    if bool(args.cert) != bool(args.key):
        parser.error("provide both --cert and --key for HTTPS")
    if min(args.connections, args.uploads, args.chunk_bytes) < 1:
        parser.error("connection and upload limits must be positive")
    if not math.isfinite(args.expire) or args.expire < 0:
        parser.error("expiry must be nonnegative and finite")
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("timeout must be positive and finite")
    if not math.isfinite(args.refresh) or args.refresh < 0:
        parser.error("refresh must be nonnegative and finite")
    if (
        args.text_bytes < 0
        or args.reserve_bytes < 0
        or (args.max_bytes is not None and args.max_bytes < 0)
    ):
        parser.error("byte limits cannot be negative")
    args.folder = args.folder.expanduser().resolve()
    if args.folder.is_relative_to(state_dir().resolve()) or args.folder.is_relative_to(
        config_path().parent.resolve()
    ):
        parser.error("the shared folder cannot be inside MyDrop's state or configuration directory")
    for name in ("key", "cert"):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.expanduser().resolve())
    for secret in (args.key, args.cert):
        if secret and secret.resolve().is_relative_to(args.folder):
            parser.error("store TLS files outside the shared directory")
    return Settings(**vars(args))
