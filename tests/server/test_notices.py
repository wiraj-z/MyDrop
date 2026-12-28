import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.notices import python_notices, text


class NoticeTests(unittest.TestCase):
    def test_missing_and_empty_materials_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "LICENSE"
            with self.assertRaises(FileNotFoundError):
                text(path)
            path.write_text("  ")
            with self.assertRaises(ValueError):
                text(path)

    def test_distribution_version_and_all_pystray_terms_are_required(self):
        dist = SimpleNamespace(
            name="pystray", version="1", files=[Path("pystray.dist-info/COPYING")]
        )
        with patch("scripts.notices.distribution", return_value=dist):
            with self.assertRaisesRegex(ValueError, "Unreviewed"):
                list(python_notices("pystray", {}))
            with self.assertRaisesRegex(ValueError, "Missing"):
                list(python_notices("pystray", {"pystray": "1"}))
