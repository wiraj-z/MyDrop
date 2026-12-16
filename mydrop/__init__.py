"""MyDrop local file and clipboard sharing."""

from .config import Settings
from .server import MyDropServer

__all__ = ["MyDropServer", "Settings"]
