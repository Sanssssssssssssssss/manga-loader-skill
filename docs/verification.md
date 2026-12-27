# Release checks · 发布验收

Run from a clean clone on Windows with Python 3.13 or 3.14. Set `$engine` to a clean Git checkout of the [pinned engine](../skills/manga-loader/engine.lock.json), with the runtime and desktop requirements available to Python.

```powershell
python -X utf8 -B -m unittest discover -s tests
python scripts/build_release.py --output dist
Expand-Archive -LiteralPath dist/manga-loader-2.0.0.zip -DestinationPath unpacked
python unpacked/manga-loader/scripts/accept.py --engine $engine --work ./sample
```

The harness creates a new work directory. It sends nine original grayscale pages through the root CLI and a copy of the standalone skill. The backend grader renders every page and checks the title, byline, page order, two volumes of six and three pages, three bookmarks and the absence of delivery receipts. The harness checks progress events, chapter 10 at volume 2 page 1, identical output on replay, a deliberately truncated PDF and recovery after restoring the original.

Only add `--native` when the local engine has native tools. Set `KINDLETOOL_TOOLS` to that installation for the harness. CI covers the desktop path. Account, physical reader and external catalogue behavior require separate evidence.

发布前请独立的 `kindle_reviewer` 用隔离书库验证新环境安装、制书、定位和失败恢复。发现问题时记录复现步骤，修复后重放，核对验收代码与实际提交。只在生成的测试目录模拟损坏。设备、账号和在线书目各自单独验收。
