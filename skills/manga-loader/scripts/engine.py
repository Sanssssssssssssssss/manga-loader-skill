"""Bind a private Kindle runtime or an explicitly selected local installation."""

import json
import os
from pathlib import Path
from stat import S_ISDIR, S_ISREG
import subprocess
import sys
import tempfile
from uuid import UUID


LOCK = Path(__file__).resolve().parents[1] / "engine.lock.json"
ENTRY = Path("skills/kindle-scribe/scripts/kindle.py")
REPAIR = "请检查配置和路径，或设置新的 MANGA_LOADER_HOME 后运行 bootstrap。"


class EngineError(Exception):
    def __init__(self, code, message, hint):
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


def _home():
    if os.name != "nt" or sys.version_info[:2] not in {(3, 13), (3, 14)}:
        raise EngineError("ENGINE_PLATFORM", "运行环境不受支持。", "请在 Windows 使用 Python 3.13 或 3.14。")
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    return Path(os.environ.get("MANGA_LOADER_HOME") or base / "MangaLoader").expanduser().resolve()


def _environment(config):
    # Inherited roots can disable the storage identity check in the Kindle CLI.
    ignore = {"PYTHONHOME", "PYTHONPATH", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
              "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"}
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("KINDLETOOL_") and k.upper() not in ignore}
    env.update(KINDLETOOL_CONFIG=str(config), PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
               GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never",
               GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    return env


def _read(path, required, *, paths=True):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or any(
            not isinstance(data.get(key), str) or not data[key].strip()
            or (paths and not Path(data[key]).is_absolute()) for key in required
        ):
            raise ValueError
        return data
    except (OSError, ValueError) as exc:
        raise EngineError("ENGINE_CONFIG", f"无法读取有效配置 {path}", REPAIR) from exc


def _check_library(root, expected):
    """Apply the pinned Kindle storage rules before accepting a binding."""
    try:
        try:
            info = root.stat()
        except FileNotFoundError as exc:
            raise EngineError("LIBRARY_OFFLINE", "找不到书库目录。", "请接回原书库所在磁盘并核对路径。") from exc
        if not S_ISDIR(info.st_mode):
            raise EngineError("LIBRARY_OFFLINE", "书库路径指向文件。", "请选包含 ready 和 reading 的书库根目录。")
        if expected is None:
            return
        marker = root / ".kindle-library-id"
        try:
            info = marker.lstat()
            if not S_ISREG(info.st_mode) or info.st_size > 128:
                raise ValueError
            actual = str(UUID(marker.read_text(encoding="ascii").strip()))
        except FileNotFoundError as exc:
            raise EngineError("LIBRARY_MISMATCH", "没有找到原书库的标识文件。",
                              "核对磁盘和目录，确认迁移时已复制 .kindle-library-id。") from exc
        except ValueError as exc:
            raise EngineError("LIBRARY_MISMATCH", "书库标识文件无效。",
                              "核对目录，从原书库恢复 .kindle-library-id。") from exc
        if actual != expected:
            raise EngineError("LIBRARY_MISMATCH", "当前目录属于另一份书库。", "接回原书库所在磁盘，核对目录和盘符。")
    except PermissionError as exc:
        raise EngineError("LIBRARY_OFFLINE", "没有权限访问书库。", "检查书库目录和标识文件的访问权限。") from exc
    except OSError as exc:
        raise EngineError("LIBRARY_OFFLINE", "无法读写书库所在磁盘。", "检查磁盘连接和可用空间。") from exc


def _settings(config):
    settings = _read(config, ["data_root"])
    for key in ("runtime_python", "tools_root", "code_root"):
        if key in settings and (not isinstance(settings[key], str) or not Path(settings[key]).is_absolute()):
            raise EngineError("ENGINE_CONFIG", f"配置中的 {key} 无效。", REPAIR)
    if "library_id" in settings and (not isinstance(settings["library_id"], str) or not settings["library_id"].strip()):
        raise EngineError("ENGINE_CONFIG", "书库标识无效。", REPAIR)
    _check_library(Path(settings["data_root"]), settings.get("library_id"))
    if "runtime_python" in settings and not Path(settings["runtime_python"]).is_file():
        raise EngineError("ENGINE_CONFIG", "配置指定的 Python 已丢失。", REPAIR)
    return settings


def _run(command, env, *, capture=False):
    try:
        result = subprocess.run(command, env=env, check=True, encoding="utf-8", errors="replace",
                                stdout=subprocess.PIPE if capture else sys.stderr)
        return result.stdout.strip() if capture else None
    except (OSError, subprocess.CalledProcessError) as exc:
        raise EngineError("ENGINE_COMMAND", f"执行失败 {exc}", "请检查 Git、依赖安装日志和上方错误。") from exc


def _verify(engine, lock, env):
    git = ["git", "--no-optional-locks", "-C", engine]
    if (not (engine / ".git").exists() or not (engine / ENTRY).is_file()
            or not (engine / "kindle.py").is_file()
            or _run([*git, "rev-parse", "HEAD"], env, capture=True) != lock["commit"]
            or _run([*git, "diff", "--name-only", "HEAD", "--"], env, capture=True)):
        raise EngineError("ENGINE_VERSION", f"后端不匹配 {engine}",
                          f"请使用提交 {lock['commit']} 的干净 Git 工作区。")


def _fetch(engine, lock, env):
    engine.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=engine.parent) as stage:
        checkout = Path(stage) / "repo"
        git = ["git", "-C", checkout]
        _run(["git", "init", checkout], env)
        _run([*git, "fetch", "--depth=1", "--no-tags", lock["repository"], lock["commit"]], env)
        _run([*git, "checkout", "--detach", lock["commit"]], env)
        _verify(checkout, lock, env)
        checkout.rename(engine)


def _existing(binding, lock):
    if not binding.is_file():
        raise EngineError("ENGINE_MISSING", "尚未绑定后端。", "请先运行 bootstrap。")
    saved = _read(binding, ["engine", "config", "data_root"])
    config = Path(saved["config"])
    settings = _settings(config)
    if (saved.get("commit") != lock["commit"] or saved.get("version") != lock["version"]
            or Path(saved["data_root"]) != Path(settings["data_root"])
            or saved.get("library_id") != settings.get("library_id")):
        raise EngineError("ENGINE_CONFLICT", "书库或后端与已保存的绑定不同。", REPAIR)
    _verify(Path(saved["engine"]), lock, _environment(config))
    return saved


def _receipt(saved, state):
    fields = ("version", "commit", "engine", "config", "data_root")
    return {"state": state, "exit_code": 0, **{key: saved[key] for key in fields}}


def resolve() -> tuple[list[str], dict[str, str]]:
    """Resolve offline. Only bootstrap may install or write configuration."""
    saved = _existing(_home() / "binding.json", _read(LOCK, ["version", "commit"], paths=False))
    return [sys.executable, str(Path(saved["engine"]) / ENTRY)], _environment(saved["config"])


def bootstrap(*, engine: Path | None = None, config: Path | None = None,
              data_root: Path | None = None) -> dict:
    home = _home()
    lock = _read(LOCK, ["repository", "commit", "version"], paths=False)
    binding = home / "binding.json"
    if config and data_root:
        raise EngineError("ENGINE_CONFLICT", "--config 与 --data-root 不能同时使用。", "请仅指定其中一个。")
    if binding.exists():
        saved = _existing(binding, lock)
        for key, value in (("engine", engine), ("config", config), ("data_root", data_root)):
            if value and value.expanduser().resolve() != Path(saved[key]):
                raise EngineError("ENGINE_CONFLICT", f"{key} 与已有绑定冲突。", REPAIR)
        return _receipt(saved, "ready")

    cfg = config.expanduser().resolve() if config else home / "settings.json"
    env = _environment(cfg)
    if config:
        settings = _settings(cfg)
        data = Path(settings["data_root"])
        if not engine and settings.get("code_root"):
            engine = Path(settings["code_root"])
    else:
        data = (data_root or home / "data").expanduser().resolve()
        if home.is_relative_to(data) or any(data.is_relative_to(home / d) for d in ("tools", "engine")):
            raise EngineError("ENGINE_CONFLICT", "书库路径与安装目录重叠。", "请为 --data-root 选择独立目录。")
        if os.path.lexists(cfg) or (data.exists() and (not data.is_dir() or any(data.iterdir()))):
            raise EngineError("ENGINE_CONFLICT", "目标配置或书库已有内容。", "请用 --config 绑定原配置或选择空目录。")
    code = (engine or home / "engine" / lock["commit"]).expanduser().resolve()
    try:
        if not engine and not code.exists():
            _fetch(code, lock, env)
        else:
            _verify(code, lock, env)
        home.mkdir(parents=True, exist_ok=True)
        if not config:
            _run([sys.executable, code / "scripts/bootstrap.py", "--features", "desktop",
                  "--data-root", data, "--tools-root", home / "tools"], env)
        # The library may have changed while fetching the pinned checkout.
        current = _settings(cfg)
        if Path(current["data_root"]) != data or (config and settings != current):
            raise EngineError("ENGINE_CONFIG", "安装期间书库配置发生变化。", REPAIR)
        saved = dict(version=lock["version"], commit=lock["commit"], engine=str(code),
                     config=str(cfg), data_root=str(data), library_id=current.get("library_id"))
        with tempfile.TemporaryDirectory(dir=home) as stage:
            temp = Path(stage) / "binding.json"
            temp.write_text(json.dumps(saved, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temp.rename(binding)
        return _receipt(saved, "bound" if config else "installed")
    except OSError as exc:
        raise EngineError("ENGINE_IO", f"无法安装后端 {exc}", REPAIR) from exc
