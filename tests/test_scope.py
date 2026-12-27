"""Check the request boundary using a CLI double with no book or device access."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class ScopeTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.job = self.root / "reading/jobs/book"
        self.cli = self.root / "manga_loader.py"
        shutil.copyfile(Path(__file__).resolve().parents[1] /
                        "skills/manga-loader/scripts/manga_loader.py", self.cli)
        (self.root / "config.json").write_text(json.dumps({"data_root": str(self.root)}))
        (self.root / "engine.py").write_text("""
import os, sys
from pathlib import Path
class EngineError(Exception):
    def __init__(self, code, message, hint):
        self.code, self.message, self.hint = code, message, hint
def resolve():
    return [sys.executable, 'fake.py'], dict(os.environ, KINDLETOOL_CONFIG='config.json')
""", encoding="utf-8")
        (self.root / "fake.py").write_text("""
import json, sys
from pathlib import Path
with open('calls', 'a', encoding='utf8') as out:
    print(json.dumps(sys.argv[1:]), file=out)
if sys.argv[1:4] == ['manga', 'pipeline', 'fetch']:
    print('[1/2] sample')
    if Path('interrupt').exists():
        print('incomplete')
        sys.exit(1)
    print(json.dumps({'state':'ready_local'}))
elif sys.argv[1:3] == ['task', 'run']:
    print(json.dumps({'state':'failed','error':{'code':'VERIFY_FAILED'}}))
    sys.exit(4)
else:
    print(json.dumps({'state':'completed'}))
""", encoding="utf-8")

    def invoke(self, *args):
        result = subprocess.run([sys.executable, self.cli, *args], cwd=self.root,
                                capture_output=True, encoding="utf-8", timeout=30)
        return result.returncode, json.loads(result.stdout)

    def calls(self):
        return [json.loads(line) for line in (self.root / "calls").read_text().splitlines()]

    def test_resume_hints_cannot_expand_authorization(self):
        self.job.mkdir(parents=True)
        plan = self.job / "task-plan.json"
        for name in ("archive_only", "remove", "install", "tags", "cleanup_tags", "device_id"):
            plan.write_text(json.dumps({"schema_version": 1, "options": {name: True}}))
            for command in (["resume"], ["task", "resume"]):
                result, data = self.invoke(*command, "--job", self.job)
                self.assertEqual((result, data["error"]["code"]), (5, "SCOPE_BLOCKED"))
        self.assertFalse((self.root / "calls").exists())
        plan.write_text(json.dumps({"schema_version": 1, "options": {"format": "pdf"}}))
        self.assertEqual(self.invoke("task", "resume", "--job", self.job)[0], 0)
        self.assertEqual(self.calls()[0][:2], ["task", "resume"])

    def test_fetch_stops_before_unverified_delivery(self):
        args = ["fetch", "--id", "book", "--group", "volumes", "--job", self.job,
                "--title", "星港", "--author", "林舟", "--progress", "events"]
        (self.root / "interrupt").touch()
        code, failure = self.invoke(*args)
        self.assertNotEqual(code, 0)
        self.assertEqual(failure["error"]["code"], "FETCH_INCOMPLETE")
        self.assertEqual(len(self.calls()), 1)
        (self.root / "interrupt").unlink()
        code, failure = self.invoke(*args)
        self.assertEqual((code, failure["error"]["code"]), (4, "VERIFY_FAILED"))
        first, retry, verify = self.calls()
        self.assertEqual(first, retry)
        self.assertEqual(first[first.index("--job")+1], verify[verify.index("--from-job")+1])
        self.assertIn("--group=volumes", first)
        self.assertNotIn("--install", first + verify)

    def test_only_local_inventory_and_no_silent_format_change(self):
        self.assertEqual(self.invoke("find", "星港")[0], 0)
        self.assertIn("--local-only", self.calls()[0])
        self.assertEqual(self.invoke("download-full", "--query", "星港")[1]["error"]["code"],
                         "LEGACY_COMMAND")
        self.assertEqual(self.invoke("task", "run", "--install")[0], 2)
        self.assertEqual(self.invoke("fetch", "--id", "book", "--limit", "0")[0], 2)
        self.assertEqual(len(self.calls()), 1)
