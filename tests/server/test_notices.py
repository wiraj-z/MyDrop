import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.notices import library_credits, python_notices, text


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

    def test_core_fallback_only_applies_to_reviewed_source(self):
        core = SimpleNamespace(name="pyobjc-core", version="13.1", files=[])
        with patch("scripts.notices.distribution", return_value=core):
            notices = list(python_notices(core.name, {core.name: core.version}))
            self.assertIn("Ronald Oussoren", notices[-1])
            with (
                patch("pathlib.Path.read_bytes", return_value=b"modified"),
                self.assertRaisesRegex(ValueError, "Unexpected PyObjC"),
            ):
                list(python_notices(core.name, {core.name: core.version}))
            core.version = "13.2"
            with self.assertRaisesRegex(ValueError, "Missing"):
                list(python_notices(core.name, {core.name: core.version}))

    def test_credits_include_additional_authors_once(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "lib.py"
            source.write_text("# Copyright (C) A\n#    Copyright (C) B\n# Copyright (C) A\n")
            dist = SimpleNamespace(files=[source], name="library", locate_file=lambda p: p)
            self.assertEqual(library_credits(dist), "Copyright (C) A\nCopyright (C) B")
            source.write_text("pass")
            with self.assertRaisesRegex(ValueError, "Missing source credits"):
                library_credits(dist)
