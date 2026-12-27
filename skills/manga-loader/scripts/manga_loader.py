"""Manga Loader. Keep the local and remote actions separate, including on resume."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

import engine

VERSION = "2.0.0"
LEGACY = "https://github.com/Sanssssssssssssssss/manga-loader-skill/tree/legacy/v1"
OLD = {"download-full", "subscribe", "list-subscriptions", "unsubscribe", "run-subscriptions",
       "rebuild-merged", "rebuild-split", "validate-epub", "compare-pages"}
LOCAL_OPTIONS = {"input", "from_job", "selection", "title", "author", "format", "profile",
                 "direction", "crop", "max_pages", "max_mib", "workers", "engine", "upscale",
                 "no_upscale"}


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        flags = " ".join(dict.fromkeys(re.findall(r"--[\w-]+", message)))
        raise engine.EngineError("INVALID_OPTIONS", f"参数缺失或不兼容 {flags}".strip(),
                                 f"请用 {self.prog} --help 核对可用参数。")


def spec():
    root = Parser(prog="manga-loader", description="Make and verify local manga editions.")
    root.add_argument("--version", action="version", version=VERSION)
    commands = root.add_subparsers(dest="action", required=True)
    add = commands.add_parser
    setup = add("bootstrap", help="Install the pinned engine or bind a configured library")
    setup.add_argument("--engine", type=Path, help="Clean Git checkout of the pinned Kindle commit")
    group = setup.add_mutually_exclusive_group()
    group.add_argument("--data-root", type=Path, help="New or empty library directory")
    group.add_argument("--config", type=Path, help="Existing Kindle settings.json to use in place")
    add("doctor", help="Check dependencies and library identity").add_argument(
        "--require", choices=["storage", "desktop", "source", "native", "calibre", "waifu2x",
                              "realcugan", "realesrgan"])
    add("find", help="Find a local edition and cached device matches").add_argument("title")
    search = add("search", help="Search the online catalogue")
    search.add_argument("--query", required=True)
    search.add_argument("--limit", type=int)
    catalog = add("catalog", help="Inspect an ID or the ordered entries of a selected group")
    catalog.add_argument("--id", required=True)
    catalog.add_argument("--group")
    for name, desc in [("prepare", "Turn local chapter folders into verified volumes"),
                       ("fetch", "Build one confirmed catalogue group and verify it")]:
        cmd = add(name, help=desc)
        cmd.add_argument("--job", type=Path, required=True)
        cmd.add_argument("--title", required=True)
        cmd.add_argument("--author", required=True)
        if name == "prepare":
            cmd.add_argument("--input", type=Path, required=True)
            cmd.add_argument("--selection", type=Path)
        else:
            cmd.add_argument("--id", required=True)
            cmd.add_argument("--group", required=True)
            cmd.add_argument("--limit", type=int)
            cmd.add_argument("--image-workers", type=int, choices=range(1, 17))
        cmd.add_argument("--format", choices=["pdf", "native"], default="pdf")
        cmd.add_argument("--direction", choices=["ltr", "rtl"], default="ltr")
        cmd.add_argument("--profile", choices=["KS", "KS3", "KSCS"])
        for flag in ("max-pages", "max-mib", "workers"):
            cmd.add_argument("--" + flag, type=int)
        up = cmd.add_mutually_exclusive_group()
        up.add_argument("--no-upscale", action="store_true")
        up.add_argument("--engine", choices=["waifu2x", "realcugan", "realesrgan"])
        cmd.add_argument("--progress", choices=["events", "bar", "auto", "off"])
    for name in ("resume", "status", "watch", "locate"):
        cmd = add(name, help="Read an existing job" if name != "resume" else "Recheck or continue a local job")
        cmd.add_argument("--job", type=Path, required=True)
        if name == "locate":
            cmd.add_argument("--chapter", required=True)
        if name in ("resume", "watch"):
            cmd.add_argument("--progress", choices=["events", "bar", "auto", "off"])
    for name in ("list", "shelf", "audit", "index"):
        cmd = add(name, help={"list":"List tasks", "shelf":"Build a local bookshelf",
                              "audit":"Inspect files", "index":"Preview or build a Calibre catalogue"}[name])
        cmd.add_argument("--title")
        if name != "list":
            flag = {"shelf": "details", "audit": "hashes", "index": "apply"}[name]
            cmd.add_argument("--" + flag, action="store_true")
    add("protect", help="Verify the local integrity baseline").add_argument("--deep", action="store_true")
    book = add("pack", help="Build an EPUB and read its metadata back with Calibre")
    for flag in ("input", "title", "author"):
        book.add_argument("--" + flag, required=True)
    book.add_argument("--series")
    book.add_argument("--number", type=float)
    book.add_argument("--direction", choices=["ltr", "rtl"])
    updates = add("updates", help="Read the last report offline or explicitly check online")
    updates.add_argument("mode", choices=["last", "check"])
    updates.add_argument("--title")
    add("explain", help="Explain an engine task error").add_argument("code")
    return root


def flags(args, names):
    # Pass each flag together with its value, even if a title starts with '--'.
    result = []
    for name in names.split():
        value = getattr(args, name, None)
        if value is not None and value is not False:
            key = "--" + name.replace("_", "-")
            result.append(key if value is True else f"{key}={value}")
    return result


def resume_guard(job, env):
    """Never replay a delivery or archive plan through a local command."""
    plan = job.resolve() / "task-plan.json"
    try:
        settings = json.loads(Path(env["KINDLETOOL_CONFIG"]).read_text(encoding="utf-8-sig"))
        data = json.loads(plan.read_text(encoding="utf-8-sig"))
        options = data["options"]
        # An old absolute path can be relocated by the engine to a different plan.
        root = Path(settings["data_root"]).resolve()
        if not plan.is_relative_to(root) and any(
                plan.is_relative_to(Path(p).resolve()) for p in settings.get("library_roots", [])):
            raise ValueError
        if not isinstance(options, dict) or data.get("schema_version") != 1:
            raise ValueError
    except FileNotFoundError as exc:
        raise engine.EngineError("TASK_MISSING", "找不到原任务计划。", "请用 list 确认任务目录。") from exc
    except (KeyError, OSError, TypeError, ValueError) as exc:
        raise engine.EngineError("TASK_RECORD_INVALID", "原任务或书库路径无效。", "请从 list 选取当前书库的任务。") from exc
    if options.keys() - LOCAL_OPTIONS:
        raise engine.EngineError("SCOPE_BLOCKED", "此计划包含本机制作范围之外的操作。",
                                 "请用 Kindle Scribe 核对原计划和设备授权。")


def fetch(args, command, env):
    # Keep the resumable acquisition separate from the task that verifies the edition.
    job = args.job.resolve()
    if not job.name or (job.exists() and (not job.is_dir() or any(job.iterdir()))):
        raise engine.EngineError("PLAN_CONFLICT", "阅读任务目录已占用。",
                                 "任务已建立时用 resume 复核，其他版本用新目录。")
    work = job.with_name(job.name + ".source")
    request = ["manga", "pipeline", "fetch", args.id, "--job", str(work),
               *flags(args, "group title author format profile direction limit image_workers "
                            "max_pages max_mib workers engine")]
    with subprocess.Popen([*command, *request], env=env, stdout=subprocess.PIPE,
                          text=True, encoding="utf8", errors="replace") as child:
        last = ""
        for raw in child.stdout:
            if raw.strip():
                last = raw.strip()
            progress = re.match(r"^\[(\d+)/(\d+)\]", raw)
            if progress and args.progress != "off":
                step, total = map(int, progress.groups())
                message = {"stage": "fetch", "done": step - 1, "total": total, "unit": "chapters"}
                print(json.dumps(message) if args.progress == "events" else raw.rstrip(), file=sys.stderr, flush=True)
        result = child.wait()
        child.stdout.close()
    try:
        response = json.loads(last)
    except ValueError:
        response = {}
    if result or not isinstance(response, dict) or response.get("state") != "ready_local":
        if result and isinstance(response, dict) and response.get("error") and response.get("next_action"):
            print(json.dumps(response, ensure_ascii=False))
            return result
        raise engine.EngineError("FETCH_INCOMPLETE", "尚未取得完整的本机成品。",
                                 "核对目录分组、网络和访问权限，保留 .source 目录并按原参数重试。")
    return subprocess.call([*command, "task", "run", "--from-job", str(work), "--job", str(job),
                            *flags(args, "format progress")], env=env)


def dispatch(args):
    action = args.action
    if action == "bootstrap":
        result = engine.bootstrap(engine=args.engine, config=args.config, data_root=args.data_root)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    if action in {"catalog", "fetch"}:
        if any(not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", v) or ".." in v
               for v in (args.id, args.group) if v is not None):
            raise engine.EngineError("INVALID_OPTIONS", "目录标识无效。", "请复制目录中的 path_word。")
    for key in ("title", "query", "author", "chapter"):
        if hasattr(args, key) and getattr(args, key) is not None and not getattr(args, key).strip():
            raise engine.EngineError("INVALID_OPTIONS", f"--{key} 不能为空。", "请填入有效文字。")
    for key in ("max_pages", "max_mib", "workers", "limit"):
        if (value := getattr(args, key, None)) is not None and value < 1:
            raise engine.EngineError("INVALID_OPTIONS", f"--{key.replace('_', '-')} 需要正整数。", "请核对数量限制。")
    if action == "updates" and args.mode == "last" and args.title:
        raise engine.EngineError("INVALID_OPTIONS", "last 仅适用于整库报告。", "单书离线查询请用 shelf --title。")
    command, env = engine.resolve()
    if action == "fetch":
        return fetch(args, command, env)
    if action == "doctor":
        argv = ["doctor", *flags(args, "require")]
    elif action == "find":
        argv = ["reading", "find", "--local-only", "--", args.title]
    elif action == "search":
        argv = ["manga", "search", *flags(args, "limit"), "--", args.query]
    elif action == "catalog":
        argv = ["manga", "source", "chapters" if args.group else "comic", args.id,
                *flags(args, "group"), "--json"]
    elif action == "prepare":
        argv = ["task", "run", *flags(args, "job input title author selection format direction profile "
                                      "max_pages max_mib workers engine no_upscale progress")]
    elif action in {"resume", "status", "watch", "locate", "list"}:
        if action == "resume":
            resume_guard(args.job, env)
        argv = ["task", action, *flags(args, "job chapter title progress")]
    elif action == "explain":
        argv = ["task", "explain", "--", args.code]
    elif action == "updates":
        argv = ["updates", args.mode, *flags(args, "title")]
    else:
        argv = ["library", "overview" if action == "shelf" else action,
                *flags(args, "input title author number series direction details hashes apply deep")]
    return subprocess.call([*command, *argv], env=env)


def command_line(args):
    # Recovery hints in engine receipts use these qualified command names.
    aliases = {
        "task": {"run": "prepare", **{x: x for x in ("resume", "status", "watch", "list", "locate", "explain")}},
        "library": {"overview": "shelf", **{x: x for x in ("audit", "pack", "index", "protect")}},
    }
    if len(args) >= 2 and (target := aliases.get(args[0], {}).get(args[1])):
        return [target, *args[2:]]
    return args


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = command_line(sys.argv[1:])
    parsed = None
    try:
        if args and args[0] in OLD:
            raise engine.EngineError("LEGACY_COMMAND", "该命令属于旧版 EPUB 工作流。",
                                     f"请在独立目录使用 legacy/v1，或用 catalog 和 fetch 建新任务。{LEGACY}")
        parsed = spec().parse_args(args)
        return dispatch(parsed)
    except engine.EngineError as exc:
        code, message, hint = exc.code, exc.message, exc.hint
    except (OSError, KeyboardInterrupt) as exc:
        code = "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else "LOCAL_IO"
        message, hint = "操作已中断。", "核对书库与任务目录，保留回执后继续。"
    invalid = code in {"INVALID_OPTIONS", "LEGACY_COMMAND", "TASK_MISSING"}
    status = 2 if invalid else 5
    print(json.dumps(dict(schema_version=1, state="waiting_for_input" if invalid else "blocked",
                          exit_code=status, reply=message + " " + hint,
                          error=dict(code=code, message=message, retryable=False, stage=getattr(parsed, "action", "cli")),
                          next_action=dict(owner="agent", retry="after_fix", message=hint)), ensure_ascii=False))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
