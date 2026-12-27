# Moving to Manga Loader 2 · 迁移到新版

**Windows · Python 3.13 / 3.14 · Git**. Version 2 keeps the CLI path and skill name. It uses the [Kindle Scribe engine](https://github.com/Sanssssssssssssssss/kindle-scribe-toolchain/tree/1914d6fa871566b3059eb75f530f4bd52c95f764) for local reading. Keep the old checkout and library while you try the new version in a different folder.

在新目录试用新版，保留原来的订阅、配置和成品。两个版本的回执独立。旧工作流使用 [legacy/v1](https://github.com/Sanssssssssssssssss/manga-loader-skill/tree/legacy/v1) 分支，支持原来的 Linux 环境与 EPUB 功能。

```sh
git clone --branch legacy/v1 --single-branch https://github.com/Sanssssssssssssssss/manga-loader-skill.git manga-loader-v1
```

| v1 | v2 |
| --- | --- |
| `search --query TITLE` | Same syntax. Inspect `catalog --id ID`, then `catalog --id ID --group GROUP` |
| `download-full` | `fetch --id ID --group GROUP --title TITLE --author AUTHOR --job JOB` for verified local PDF or native editions |
| Chapter, omnibus and split EPUB | Use `pack` for one local EPUB with Calibre. Keep v1 for the original multi-EPUB workflow |
| `subscribe` | `updates check` on demand. Existing subscriptions stay on v1 |
| `library/`, `runs/` | `doctor` returns `data_root`. Books live in `ready/` and tasks under `reading/jobs/` by convention |

## Use an existing library · 绑定已有书库

Choose **one** first installation. To use an existing Kindle library, replace the plain `bootstrap` step with the following. Use absolute paths. The original settings stay in place. This binding reads and writes the selected library.

已有书库时，用下方命令替换快速开始里的首次安装步骤。将两个示例路径换成实际位置。配置文件沿用原件，制书和建目录写入所选书库。若已建立其他绑定，先将 `MANGA_LOADER_HOME` 设为另一个独立目录。

```powershell
$env:MANGA_LOADER_HOME = Join-Path $HOME 'MangaLoaderBound'
$settings = Join-Path $env:LOCALAPPDATA 'KindleTool/settings.json'
python $cli bootstrap --engine ./kindle-scribe-toolchain --config $settings
python $cli doctor --require storage
```

The backend checkout must match [the lock](../skills/manga-loader/engine.lock.json) with no tracked changes. Omit `--engine` if settings already point to that checkout. The default standalone installation uses `%LOCALAPPDATA%/MangaLoader`. For Calibre, pick an empty `--data-root` of at most 52 characters so the generated database path fits within 88 characters. Use the same `MANGA_LOADER_HOME` on subsequent runs.

## Reading jobs · 制书与续读

Confirm the ID, author, language and group before using `fetch`. Use content you have permission to obtain. A group may contain chapters, volumes or extras. `--limit 1` selects one entry. To resume an interrupted acquisition, keep the sibling `.source` folder and repeat the same command. After the task plan exists, use `resume --job JOB`.

`prepare` and `fetch` default to local PDF. For native editions use `doctor --require native` and `--format native` with a configured engine. For optional enhancement choose `--engine waifu2x`, `realcugan` or `realesrgan` during book creation. See [engine setup](https://github.com/Sanssssssssssssssss/kindle-scribe-toolchain/blob/1914d6fa871566b3059eb75f530f4bd52c95f764/skills/kindle-scribe/references/setup.md). Use the Kindle Scribe skill separately for an explicitly requested device operation.

中文命令与恢复步骤见[操作说明](../skills/manga-loader/references/workflow.md)。
