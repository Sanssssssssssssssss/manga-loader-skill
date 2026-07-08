#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "scripts"))

import manga_common as mc  # noqa: E402


class UpscaleFeatureTest(unittest.TestCase):
    def test_upscale_is_off_by_default(self) -> None:
        self.assertFalse(mc.DEFAULT_SETTINGS["upscale"]["enabled"])

    def test_run_epub_upscale_builds_power_shell_command(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_epub = root / "book.epub"
            input_epub.write_bytes(b"epub")
            script = root / "Invoke-EpubUpscalePipeline.ps1"
            config = root / "manga_epub_automation.config.json"
            deps = root / "deps.json"
            for path in (script, config, deps):
                path.write_text("", encoding="utf-8")

            calls: list[list[str]] = []
            originals = {
                "upscale_status": mc.upscale_status,
                "runtime_upscale_deps_path": mc.runtime_upscale_deps_path,
                "runtime_manga_epub_automation_dir": mc.runtime_manga_epub_automation_dir,
                "run_command": mc.run_command,
                "validate_epub": mc.validate_epub,
                "audit_epub": mc.audit_epub,
            }

            def fake_run_command(cmd, **kwargs):  # type: ignore[no-untyped-def]
                calls.append([str(item) for item in cmd])
                (root / "out" / input_epub.name).write_bytes(b"upscaled")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            try:
                mc.upscale_status = lambda check_imports=False: {  # type: ignore[assignment]
                    "ready": True,
                    "powershell": "powershell",
                    "automation_script": str(script),
                    "automation_config": str(config),
                }
                mc.runtime_upscale_deps_path = lambda: deps  # type: ignore[assignment]
                mc.runtime_manga_epub_automation_dir = lambda: root  # type: ignore[assignment]
                mc.run_command = fake_run_command  # type: ignore[assignment]
                mc.validate_epub = lambda path: {"valid": True, "path": str(path)}  # type: ignore[assignment]
                mc.audit_epub = lambda path, **kwargs: {"reader_ready": True}  # type: ignore[assignment]

                report = mc.run_epub_upscale(input_epub, root / "out", factor=2, lossy_quality=80)
            finally:
                for name, value in originals.items():
                    setattr(mc, name, value)

            self.assertEqual(report["output_epub"], str(root / "out" / input_epub.name))
            command = calls[0]
            self.assertIn("-NoOutputSuffix", command)
            self.assertIn("-OverwriteOutputEpub", command)
            self.assertIn("-UpscaleFactor", command)
            self.assertIn("2", command)


if __name__ == "__main__":
    unittest.main()
