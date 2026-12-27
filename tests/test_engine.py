"""Exercise the install and reuse paths with a disposable, file-only Git remote."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/manga-loader/scripts"))
import engine


INSTALLER = """\
import argparse, json, os, sys
from pathlib import Path
parser = argparse.ArgumentParser()
parser.add_argument('--features', choices=['desktop'], required=True)
parser.add_argument('--data-root', type=Path, required=True)
parser.add_argument('--tools-root', type=Path, required=True)
args = parser.parse_args()
args.data_root.mkdir(exist_ok=True, parents=True)
args.tools_root.mkdir(exist_ok=True, parents=True)
with Path(os.environ['KINDLETOOL_CONFIG']).open('x', encoding='utf-8') as f:
    json.dump(dict(data_root=str(args.data_root), tools_root=str(args.tools_root),
                   runtime_python=sys.executable), f)
"""


@unittest.skipUnless(os.name == "nt" and sys.version_info[:2] in {(3, 13), (3, 14)}, "Windows Python 3.13/14")
class EngineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.home = root / "中文 目录"
        self.repo = root / "后端"
        self.data = root / "测试 书库"
        self.config = root / "既有配置.json"
        self.enterContext(patch.object(os, "environ", {**os.environ,
            "MANGA_LOADER_HOME": str(self.home), "GIT_ALLOW_PROTOCOL": "file",
            "KINDLETOOL_HOME": "wrong", "KINDLETOOL_ROOT": "wrong", "KINDLETOOL_TOOLS": "wrong",
            "KINDLETOOL_CODE_ROOT": "wrong", "KINDLETOOL_CONFIG": "wrong",
        }))
        (self.repo / engine.ENTRY).parent.mkdir(parents=True)
        (self.repo / engine.ENTRY).write_text("import sys; print(sys.argv[1])", encoding="utf-8")
        (self.repo / "kindle.py").touch()
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts/bootstrap.py").write_text(INSTALLER, encoding="utf-8")
        git = ["git", "-C", self.repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "--no-gpg-sign", "-qm", "fixture"], check=True)
        commit = subprocess.check_output([*git, "rev-parse", "HEAD"], encoding="ascii").strip()
        lock = root / "lock.json"
        lock.write_text(json.dumps(dict(repository=self.repo.as_uri(), commit=commit, version="fixture")))
        self.enterContext(patch.object(engine, "LOCK", lock))

    def test_install_once_and_run_offline(self):
        with self.assertRaises(engine.EngineError):
            engine.resolve()
        self.assertFalse(self.home.exists())
        result = engine.bootstrap(data_root=self.data)
        self.assertEqual(result["state"], "installed")
        self.assertEqual(result["data_root"], str(self.data))
        self.assertTrue((self.home / "tools").is_dir())
        self.repo.rename(self.repo.with_name("offline"))
        self.assertEqual(engine.bootstrap()["state"], "ready")
        command, env = engine.resolve()
        self.assertEqual(command[1], str(Path(result["engine"]) / engine.ENTRY))
        self.assertEqual([k for k in env if k.startswith("KINDLETOOL_")], ["KINDLETOOL_CONFIG"])
        self.assertEqual(env["KINDLETOOL_CONFIG"], str(self.home / "settings.json"))
        actual = subprocess.check_output([*command, "第一 话"], env=env, encoding="utf-8")
        self.assertEqual(actual.strip(), "第一 话")
        with self.assertRaises(engine.EngineError):
            engine.bootstrap(data_root=self.home / "other")
        self.assertFalse((self.home / "other").exists())

    def test_explicit_library_is_only_bound(self):
        self.data.mkdir()
        expected = str(uuid4())
        (self.data / ".kindle-library-id").write_text(expected.upper() + "\n", encoding="ascii")
        original = json.dumps(dict(data_root=str(self.data), tools_root=str(self.home / "others"),
                                   runtime_python=sys.executable, library_id=expected))
        self.config.write_text(original, encoding="utf-8")
        receipt = engine.bootstrap(engine=self.repo, config=self.config)
        self.assertNotIn("library_id", receipt)
        self.assertFalse((self.home / "tools").exists())
        self.assertEqual(self.config.read_text(encoding="utf-8"), original)
        self.assertEqual(engine.resolve()[1]["KINDLETOOL_CONFIG"], str(self.config))
        for invalid in ("{", "{}", original.replace(expected, str(uuid4()))):
            self.config.write_text(invalid, encoding="utf-8")
            with self.assertRaises(engine.EngineError):
                engine.resolve()
        self.config.unlink()
        for action in (engine.resolve, engine.bootstrap):
            with self.assertRaises(engine.EngineError) as error:
                action()
            self.assertEqual(error.exception.code, "ENGINE_CONFIG")

    def test_library_identity_before_binding_and_after_drive_swap(self):
        self.data.mkdir()
        expected, wrong = str(uuid4()), str(uuid4())
        self.config.write_text(json.dumps(dict(data_root=str(self.data), library_id=expected)), encoding="utf-8")
        marker = self.data / ".kindle-library-id"
        binding = self.home / "binding.json"
        for value in (None, wrong, "invalid", expected + " " * 129):
            with self.subTest(value=value):
                if value:
                    marker.write_text(value, encoding="ascii")
                with self.assertRaises(engine.EngineError) as error:
                    engine.bootstrap(engine=self.repo, config=self.config)
                self.assertEqual(error.exception.code, "LIBRARY_MISMATCH")
                self.assertFalse(binding.exists())
        marker.write_text(expected, encoding="ascii")
        engine.bootstrap(engine=self.repo, config=self.config)
        previous = binding.read_bytes()
        marker.write_text(wrong, encoding="ascii")
        for code in ("LIBRARY_MISMATCH", "LIBRARY_OFFLINE"):
            if code == "LIBRARY_OFFLINE":
                self.data.rename(self.data.with_name("offline"))
            for action in (engine.bootstrap, engine.resolve):
                with self.assertRaises(engine.EngineError) as error:
                    action()
                self.assertEqual(error.exception.code, code)
                self.assertEqual(binding.read_bytes(), previous)

    def test_reject_existing_books_and_changed_engine(self):
        self.data.mkdir()
        (self.data / "book.epub").touch()
        with self.assertRaises(engine.EngineError):
            engine.bootstrap(engine=self.repo, data_root=self.data)
        self.assertFalse(self.home.exists())
        engine.bootstrap(engine=self.repo)
        (self.repo / engine.ENTRY).write_text("raise SystemExit(1)", encoding="utf-8")
        with self.assertRaises(engine.EngineError) as error:
            engine.resolve()
        self.assertEqual(error.exception.code, "ENGINE_VERSION")

    def test_config_selects_pinned_commit_before_installing(self):
        self.data.mkdir()
        settings = dict(code_root=str(self.repo), data_root=str(self.data))
        self.config.write_text(json.dumps(settings), encoding="utf-8")
        lock = json.loads(engine.LOCK.read_text(encoding="utf-8"))
        engine.LOCK.write_text(json.dumps(dict(lock, commit="0" * 40)), encoding="utf-8")
        with self.assertRaises(engine.EngineError) as error:
            engine.bootstrap(config=self.config)
        self.assertEqual(error.exception.code, "ENGINE_VERSION")
        self.assertFalse(self.home.exists())
        engine.LOCK.write_text(json.dumps(lock), encoding="utf-8")
        result = engine.bootstrap(config=self.config)
        self.assertEqual(result["engine"], str(self.repo))
        self.assertEqual(result["state"], "bound")
