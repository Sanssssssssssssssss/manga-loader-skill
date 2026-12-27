# 安装与恢复

`python $cli bootstrap` 首次联网抓取 [Kindle 3.5.4](https://github.com/Sanssssssssssssssss/kindle-scribe-toolchain/tree/1914d6fa871566b3059eb75f530f4bd52c95f764) 和桌面依赖，默认位置为 `%LOCALAPPDATA%/MangaLoader`。`MANGA_LOADER_HOME` 可提前设为独立短路径。首次安装可用 `--data-root` 选新目录。只在首次绑定时指定不同配置。切换书库用另一个 `MANGA_LOADER_HOME`，保留旧目录。

已有 Kindle 书库时用 `bootstrap --config <settings.json> --engine <后端仓库>`。配置中的书库必须可访问，Git 工作区要与 [engine.lock.json](../engine.lock.json) 对应且已跟踪文件干净。已有 `code_root` 时可省略 `--engine`。只复用配置，不升级原工具或改写原设置。Windows 的 Calibre 书目路径最多 88 个字符，建议书库根路径不超过 52 个字符。`doctor --require storage` 校验书库可用性。外接盘离线先恢复盘符与书库标识。

## 漫画与分册

```powershell
python $cli catalog --id $id --group $group
python $cli fetch --id $id --group $group --title $title --author $author --job $job
```

- `$id` 和 `$group` 均来自目录。搜索与目录会联网。仅处理可合法获取的内容。`--limit 1` 仅选此组开头一个条目。默认 8 个并发，`--image-workers` 范围 1 至 16。限流时等待。
- `fetch` 在任务旁的 `<job>.source` 中保留素材和断点。接收阶段先看终端的章节进度。尚未建任务时，保持参数与目录相同重新执行 `fetch`。生成任务后 `progress.html` 显示后续进度，重跑用 `resume --job $job`。`--progress events` 将进度写入标准错误流。
- `prepare` 的 `--selection` 指向 JSON 数组，例如 `[{"folder":"01","label":"第1话","first":1,"last":24}]`，按自然页序从 1 起算并包含结束页。默认每册上限 900 页、350 MiB，可用 `--max-pages` 和 `--max-mib` 修改。先确认每个章节自身符合预算。
- `--format native` 仅制作原生分册。先以 `doctor --require native` 检查现有 Kindle 工具环境。按机型选 `--profile KS|KS3|KSCS`，`--direction rtl` 仅按明确要求启用。超分使用 `--engine waifu2x|realcugan|realesrgan`，需对应依赖。默认安装只提供桌面能力，扩展安装见[后端说明](https://github.com/Sanssssssssssssssss/kindle-scribe-toolchain/blob/1914d6fa871566b3059eb75f530f4bd52c95f764/skills/kindle-scribe/references/setup.md)。
- `doctor --require calibre` 通过后，可用 `pack --input $pages --title $title --author $author --series $series --number 0` 生成 EPUB。编号与系列一起用，前传可用 0。核对 `file`、`receipt`、`calibre_verified`。同系列编号冲突时查 `audit --title`，保留已存版本。

## 错误处理

后端回执里的 `task resume`、`task watch` 和 `library audit` 可直接接在 `$cli` 后，也可省略 `task` 或 `library` 前缀。

| 结果 | 下一步 |
| --- | --- |
| `ENGINE_MISSING` | 运行首次安装或绑定已有配置 |
| `ENGINE_VERSION` / `ENGINE_CONFLICT` | 查锁定提交、工作区与绑定路径。用独立目录重建绑定 |
| `LIBRARY_OFFLINE` / `ENGINE_CONFIG` | 接回原盘或修复原配置，勿用临时根目录替代 |
| `FETCH_INCOMPLETE` | 查分组、访问条件与网络，保留 `.source` |
| `PLAN_CONFLICT` / `SCOPE_BLOCKED` | 先核对原计划。仅续做本机任务，新目标另建目录 |
| `VERIFY_FAILED` | 保留证据，核对源页与成品。用 `explain VERIFY_FAILED` 查后端说明 |
| `LEGACY_COMMAND` | 需要旧工作流时在独立目录切换到 [legacy/v1](https://github.com/Sanssssssssssssssss/manga-loader-skill/tree/legacy/v1) |
