"""Configure MyDrop for local file transfers."""

import argparse
import math
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Settings:
    folder: Path = (
        Path.home() / "MyDrop" if getattr(sys, "frozen", False) else ROOT / "shared"
    )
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


def parse_args(argv=None):
    defaults = Settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    parser.add_argument(
        "--folder", type=Path, default=defaults.folder, help="Folder to share"
    )
    parser.add_argument(
        "--host",
        default=defaults.host,
        help="IPv4 address, auto selects the LAN interface",
    )
    parser.add_argument(
        "--port", type=int, default=defaults.port, help="TCP port, 0 picks a free port"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=defaults.timeout,
        help="Idle socket timeout in seconds",
    )
    parser.add_argument(
        "--refresh",
        type=float,
        default=defaults.refresh,
        help="File list refresh interval in seconds, 0 for manual updates",
    )
    parser.add_argument(
        "--max-bytes", type=int, help="Optional per-file upload limit in bytes"
    )
    parser.add_argument(
        "--reserve-bytes",
        type=int,
        default=defaults.reserve_bytes,
        help="Disk space to leave free in bytes",
    )
    parser.add_argument(
        "--connections",
        type=int,
        default=defaults.connections,
        help="Concurrent connections",
    )
    parser.add_argument(
        "--uploads", type=int, default=defaults.uploads, help="Concurrent uploads"
    )
    parser.add_argument(
        "--expire",
        type=float,
        default=defaults.expire,
        help="Idle session lifetime in seconds, 0 disables",
    )
    parser.add_argument(
        "--approve", action="store_true", help="Approve new browsers in the terminal"
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Log peer, method and status only"
    )
    parser.add_argument(
        "--mode",
        choices=["both", "send", "receive"],
        default=defaults.mode,
        help="Allow both directions, downloads only (send), or uploads only (receive)",
    )
    parser.add_argument("--cert", type=Path, help="TLS certificate chain in PEM format")
    parser.add_argument("--key", type=Path, help="TLS private key in PEM format")
    parser.add_argument(
        "--folders",
        action="store_true",
        help="Share subfolders and allow folder uploads",
    )
    parser.add_argument(
        "--chunk-bytes",
        type=int,
        default=defaults.chunk_bytes,
        help="Browser upload chunk size",
    )
    parser.add_argument("--tray", action="store_true", help="Add desktop tray controls and upload notifications")
    parser.add_argument(
        "--text-bytes", type=int, default=defaults.text_bytes,
        help="Shared clipboard limit in UTF-8 bytes, 0 disables text sharing",
    )
    args = parser.parse_args(argv)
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
    if args.text_bytes < 0 or args.reserve_bytes < 0 or (args.max_bytes is not None and args.max_bytes < 0):
        parser.error("byte limits cannot be negative")
    args.folder = args.folder.expanduser().resolve()
    for secret in (args.key, args.cert):
        if secret and secret.resolve().is_relative_to(args.folder):
            parser.error("store TLS files outside the shared directory")
    return Settings(**vars(args))
