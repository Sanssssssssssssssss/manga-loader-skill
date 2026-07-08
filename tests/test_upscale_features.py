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

    def test_patch_upscale_automation_tolerates_native_stderr(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            script = Path(temp_dir) / "Invoke-EpubUpscalePipeline.ps1"
            script.write_text(
                """
function Invoke-BackendUpscaleGroup {
    $entries = Convert-ToObjectArray -Value $imageInfo.Entries
    $groupEntries = Convert-ToObjectArray -Value $groups[$fmt]
    $lines = New-Object 'System.Collections.Generic.List[string]'
    & $PythonExe $BackendScript --settings $runtimePath 2>&1 | ForEach-Object {
        $line = [string]$_
        $lines.Add($line) | Out-Null
        [System.IO.File]::AppendAllText($LogPath, $line + [Environment]::NewLine, [System.Text.UTF8Encoding]::new($false))
        if ($null -ne $ProgressLineCallback) {
            try {
                & $ProgressLineCallback $line
            }
            catch {
                if (Test-DebugLog) {
                    Write-DebugLine ("Progress callback failed: {0}" -f $_.Exception.Message)
                }
            }
        }
        if (Test-DebugLog) { Write-Host $line }
    }
    $exitCode = $LASTEXITCODE
}
""",
                encoding="utf-8",
            )
            original = mc.upscale_automation_script_path
            try:
                mc.upscale_automation_script_path = lambda: script  # type: ignore[assignment]
                mc.patch_upscale_automation_script()
            finally:
                mc.upscale_automation_script_path = original  # type: ignore[assignment]

            patched = script.read_text(encoding="utf-8")
            self.assertIn("$ErrorActionPreference = 'Continue'", patched)
            self.assertIn("$previousErrorActionPreference = $ErrorActionPreference", patched)
            self.assertIn("$entries = @(Convert-ToObjectArray -Value $imageInfo.Entries)", patched)

    def test_patch_mangajanai_backend_disables_cpu_fp16(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            backend = Path(temp_dir) / "current" / "backend" / "src"
            auto_split = backend / "nodes" / "impl" / "pytorch" / "auto_split.py"
            load_model = backend / "packages" / "chaiNNer_pytorch" / "pytorch" / "io" / "load_model.py"
            run_upscale = backend / "run_upscale.py"
            for path in (auto_split, load_model, run_upscale):
                path.parent.mkdir(parents=True, exist_ok=True)
            auto_split.write_text(
                "def pytorch_auto_split(device, use_fp16):\n"
                "    dtype = torch.float32\n"
                "    if use_fp16:\n"
                "        dtype = torch.float16\n"
                "    def upscale():\n"
                "            autocast_enabled = is_device_type_supported_for_autocast(device) and use_fp16\n"
                "            \n"
                "            with torch.autocast(device_type=autocast_device_type, dtype=dtype, enabled=autocast_enabled):\n"
                "                output_tensor = model(input_tensor)\n",
                encoding="utf-8",
            )
            load_model.write_text(
                "def load_model_node(exec_options, pytorch_device, model_descriptor):\n"
                "        if exec_options.use_fp16:\n"
                "            if model_descriptor.supports_half:\n"
                "                model_descriptor.model.half()\n",
                encoding="utf-8",
            )
            run_upscale.write_text(
                "import time\n"
                "from collections.abc import Callable\n"
                "def upscale_worker(postprocess_queue):\n"
                "        if is_image:\n"
                "            image = ai_upscale_image(image, model_tile_size, model)\n"
                "\n"
                "            # convert back to grayscale\n",
                encoding="utf-8",
            )
            original = mc.runtime_mangajanai_dir
            try:
                mc.runtime_mangajanai_dir = lambda: Path(temp_dir)  # type: ignore[assignment]
                mc.patch_mangajanai_backend()
            finally:
                mc.runtime_mangajanai_dir = original  # type: ignore[assignment]

            patched_auto_split = auto_split.read_text(encoding="utf-8")
            self.assertIn('str(device) == "cpu"', patched_auto_split)
            self.assertIn('autocast_device_type == "cpu"', patched_auto_split)
            self.assertIn("autocast_dtype = dtype", patched_auto_split)
            self.assertIn("if autocast_enabled:", patched_auto_split)
            self.assertIn('str(pytorch_device) == "cpu"', load_model.read_text(encoding="utf-8"))
            patched_run = run_upscale.read_text(encoding="utf-8")
            self.assertIn("import traceback", patched_run)
            self.assertIn("os._exit(1)", patched_run)


if __name__ == "__main__":
    unittest.main()
