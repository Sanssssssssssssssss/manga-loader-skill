#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "scripts"))

from manga_common import (  # noqa: E402
    runtime_downloader_path,
    runtime_kcc_python_path,
    runtime_kcc_wrapper_path,
    runtime_python_path,
    vendor_downloader_binary_path,
)


class PlatformPathTest(unittest.TestCase):
    def test_runtime_paths_match_current_platform(self) -> None:
        if sys.platform.startswith("win"):
            self.assertEqual(runtime_python_path().parts[-2:], ("Scripts", "python.exe"))
            self.assertEqual(runtime_kcc_python_path().parts[-2:], ("Scripts", "python.exe"))
            self.assertEqual(runtime_downloader_path().name, "copymanga-headless-rs.exe")
            self.assertEqual(vendor_downloader_binary_path().name, "copymanga-headless-rs.exe")
            self.assertEqual(runtime_kcc_wrapper_path().name, "kcc-c2e.cmd")
        else:
            self.assertEqual(runtime_python_path().parts[-2:], ("bin", "python3"))
            self.assertEqual(runtime_kcc_python_path().parts[-2:], ("bin", "python3"))
            self.assertEqual(runtime_downloader_path().name, "copymanga-headless-rs")
            self.assertEqual(vendor_downloader_binary_path().name, "copymanga-headless-rs")
            self.assertEqual(runtime_kcc_wrapper_path().name, "kcc-c2e")


if __name__ == "__main__":
    unittest.main()
