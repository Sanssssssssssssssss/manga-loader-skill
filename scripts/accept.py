"""Exercise the packaged CLI and a standalone skill against nine generated pages."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
ENTRY = Path("scripts/manga_loader.py")


class CheckFailed(Exception):
    pass


def check(condition, message):
    if not condition:
        raise CheckFailed(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(engine, work, native):
    check(not work.exists(), "Choose a new work directory")
    grader = engine / "scripts/accept.py"
    check(grader.is_file() and grader.resolve() != Path(__file__).resolve(), "Missing Kindle acceptance script")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("KINDLETOOL_", "MANGA_LOADER_", "PYTHONPATH"))}
    env.update(MANGA_LOADER_HOME=str(work / "home"), PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
               PYTHONDONTWRITEBYTECODE="1")
    cwd = work / "other directory"

    def invoke(entry, command, *args, fail=False, events=None):
        proc = subprocess.run([sys.executable, entry, command, *args], env=env,
                              cwd=engine if command == "fixture" else cwd, timeout=600,
                              capture_output=True, encoding="utf-8")
        try:
            result = json.loads(proc.stdout)
            if events is not None:
                events.extend(json.loads(line) for line in proc.stderr.splitlines())
        except ValueError:
            raise CheckFailed(f"{command} returned invalid JSON (exit {proc.returncode})") from None
        check(isinstance(result, dict) and (proc.returncode != 0) == fail,
              f"Unexpected result from {command} (exit {proc.returncode})")
        return result

    check(invoke(grader, "fixture", "--work", work)["state"] == "ready", "Fixture failed")
    cwd.mkdir()
    data = work / "data"
    data.mkdir()
    config = work / "settings.json"
    settings = json.loads(config.read_text(encoding="utf-8"))
    check(Path(settings["data_root"]).resolve() == data, "Unexpected fixture data root")
    if native:
        tools = Path(os.environ.get("KINDLETOOL_TOOLS") or engine / ".tools").resolve()
        settings["tools_root"] = str(tools)
        config.write_text(json.dumps(settings), encoding="utf-8")
    skill = shutil.copytree(ROOT / "skills/manga-loader", work / "standalone",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc")) / ENTRY
    binding = invoke(ROOT / ENTRY, "bootstrap", "--engine", engine, "--config", config)
    check(Path(binding["config"]) == config and Path(binding["data_root"]) == data
          and Path(binding["engine"]) == engine, "Unexpected bootstrap binding")
    doctor = invoke(skill, "doctor", "--require", "desktop")
    check(Path(doctor["data_root"]).resolve() == data and Path(doctor["code_root"]).resolve() == engine
          and doctor["device_accessed"] is False, "Wrong engine or isolated library")

    pages = work / "pages"
    sources = {p: digest(p) for p in pages.rglob("*.png")}
    check(len(sources) == 9, "Expected nine input images")
    job = data / "reading/jobs/starport"
    events = []

    def prepare(target, title, folder):
        result = invoke(ROOT / ENTRY, "prepare", "--input", pages, "--title", title, "--author", "林舟",
                        "--max-pages", "6", "--format", target, "--no-upscale", "--job", folder,
                        "--progress", "events", events=events if target == "pdf" else None)
        check(result["state"] == "completed" and result["title"] == title and result["engine"] is None
              and not any(result["scope"].values()) and set(result["receipts"]) == {target}
              and Path(result["job"]).resolve() == folder, f"Unexpected {target} task scope")
        receipt = folder / f"verify-{target}.json"
        check(Path(result["receipts"][target]["path"]) == receipt, "Unexpected receipt path")
        proof = json.loads(receipt.read_text(encoding="utf-8"))
        check(proof["state"] == "passed" and proof["target"] == target and proof["series"] == title
              and proof["pages"] == 9 and proof["chapters"] == 3
              and [b["pages"] for b in proof["books"]] == [6, 3]
              and not proof["live_device_accessed"] and not proof["live_account_accessed"],
              f"Unexpected {target} verification")
        for book in proof["books"]:
            path = Path(book["file"]).resolve()
            check(path.is_relative_to(data / "ready") and digest(path) == book["sha256"],
                  f"Unexpected {target} output")
        return result, proof["books"]

    def grade():
        report = invoke(grader, "grade", "--work", work)
        check(report["state"] == "passed" and report["rendered_pages"] == 9
              and report["volumes"] == 2 and report["bookmarks"] == 3, "PDF grade failed")
        return {k: report[k] for k in ("volumes", "rendered_pages", "bookmarks", "sha256")}

    task, books = prepare("pdf", "星港", job)
    done = [e["done"] for e in events if e["stage"] == "pdf" and e["done"]]
    check(sorted(set(done)) == [1, 2, 3] and done == sorted(done) and events[-1]["state"] == "completed",
          "Incomplete PDF progress events")
    pdf = grade()
    check(pdf["sha256"] == [b["sha256"] for b in books], "PDF receipts disagree with independent grade")
    location = invoke(skill, "locate", "--job", job, "--chapter", "第10话")["locations"]["pdf"]
    check((location["volume"], location["page"], location["file"]) == (2, 1, books[1]["file"]),
          "Wrong chapter location")
    status = invoke(skill, "status", "--job", job)
    check(status["state"] == "completed" and status["task_id"] == task["task_id"], "Wrong task status")
    replay = invoke(skill, "resume", "--job", job)
    check(replay["state"] == "completed" and replay["attempts"] == status["attempts"] + 1
          and grade() == pdf, "Replay changed the PDF")

    damaged = Path(books[0]["file"])
    original = damaged.read_bytes()
    try:
        damaged.write_bytes(original[:512])
        failure = invoke(skill, "resume", "--job", job, fail=True)
        check(failure["state"] == "blocked" and failure["error"]["code"] == "VERIFY_FAILED"
              and "reading_page" not in failure, "Damaged PDF was not blocked")
    finally:
        damaged.write_bytes(original)
    restored = invoke(skill, "resume", "--job", job)
    check(restored["state"] == "completed" and grade() == pdf, "PDF recovery failed")
    shelf = invoke(skill, "shelf", "--details")
    check(shelf["state"] == "completed" and not shelf["refreshed"] and shelf["counts"]["pdf"] == 2
          and len(shelf["series"]) == 1 and shelf["series"][0]["title"] == "星港"
          and Path(shelf["series"][0]["reading_pages"][0]["job"]) == job, "Missing restored shelf entry")
    result = dict(pdf=pdf, continuation=[2, 1], replay=True, corrupt_pdf_blocked=True,
                  recovered=True, shelf=True, standalone_skill=True)
    if native:
        _, built = prepare("native", "星河", job.with_name("galaxy"))
        check(grade() == pdf, "Native preparation affected PDF or delivery scope")
        result["native"] = dict(volumes=len(built), pages=sum(b["pages"] for b in built),
                                sha256=[b["sha256"] for b in built])
    check(sources == {p: digest(p) for p in pages.rglob("*.png")}, "Input images changed")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True, help="New scratch directory")
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    try:
        result = run(args.engine.resolve(), args.work.resolve(), args.native)
    except Exception as exc:
        error = str(exc) if isinstance(exc, CheckFailed) else type(exc).__name__
        print(json.dumps(dict(schema_version=1, state="failed", error=error)))
        return 1
    print(json.dumps(dict(schema_version=1, state="passed", **result)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
