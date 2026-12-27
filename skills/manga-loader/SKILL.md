---
name: manga-loader
description: 按书名核对本机漫画、搜索授权来源和章节组，把页图或已选漫画制成带阅读目录的 PDF、EPUB 或 Kindle 本机分册。用于查看进度、续做、按话定位、查更新和整理 Calibre 目录。Local manga library, chapter lookup and verified editions.
---

# Manga Loader

把 `$cli` 设为本技能目录中 `scripts/manga_loader.py` 的绝对路径。使用 CLI。Windows、Git、Python 3.13 或 3.14。先用 `python $cli doctor --require storage` 核对库身份，再用 `doctor --require desktop` 检查制书环境。出现 `ENGINE_MISSING` 时看[安装与恢复](references/workflow.md)，先确认需要复用已有书库还是建立新库。

## 选择入口

- 给了本机页图就用 `prepare`。默认保留原页序、不裁边、左划前进、关闭超分。未指定格式时做本机 PDF。一次只创建一个目标版本。
- 只给书名先用 `find "书名"` 和 `list --title "书名"`。`result.local` 是本机候选，`matched` 指设备缓存，名下多个版本须核对路径与卷话。已完成的任务可用 `locate` 续读。
- 只询问资源时停在书目候选。缺书且要找资源，用 `search --query "书名"`，再 `catalog --id ID`，以实际返回的 `path_word` 列出分组和章节。核对作者、语言、完结范围及可用权限后才 `fetch`。全套优先连续单行本或完整正篇，核对番外、编号和重复条目。禁止自行补号。
- 查看书架用 `shelf --details`。只看上次追更结果用 `updates last`，要求主动查新才 `updates check`。`audit` 和 `protect` 可检查文件及既有基线，`index` 预览 Calibre 目录，明确需要建库时才 `index --apply`。
- 只制作本机文件。设备写入、账号标签、删除与归档请交给 Kindle Scribe，另核对授权范围。

## 本机制作与验收

```powershell
$homeDir = (python $cli doctor | ConvertFrom-Json).data_root
$job = Join-Path $homeDir 'reading/jobs/starport'
python $cli prepare --input $pages --title '星港' --author '林舟' --job $job --format pdf --no-upscale
python $cli locate --job $job --chapter '第10话'
```

`$pages` 是每章一目录的输入根，`$job` 放在输入之外。显式给定任务目录时用原路径。需要书架聚合时优先用 `data_root/reading/jobs/<唯一名称>`。分册预算、原生版、EPUB 和 `fetch` 见[工作流](references/workflow.md)。

- 制作中给出 `progress.html`。单次查看用 `status --job $job`。已有任务运行时用 `watch`，中断后用 `resume`。已有任务的参数已锁定。
- 只有 `state=completed` 且 `receipts` 含所需目标才报告完成。给出 `reading_page` 或实际文件，注明册数、页数、覆盖范围和未决项。`locate` 的 `range` 指向合并条目的起始页。
- 出错时先读 `reply`、`error.code` 和 `next_action`。保留原始文件和回执。只有必要条件发生变化才重试。
