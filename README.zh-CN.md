<h1 align="center">
  <img src="docs/assets/manga-loader.svg" width="534" alt="manga-loader"><br>
  <sub>漫画装订室</sub>
</h1>

<p align="center"><strong>简体中文</strong>　·　<a href="README.md">English</a></p>

<p align="center">
  <a href="#制作第一本"><img src="docs/assets/bookbinder.jpg" width="100%" alt="黑白猫把漫画页送进手摇装订机，另一端排着三册装订好的漫画。"></a>
</p>

<p align="center">
  <strong>记住读到第几话就好。</strong><br>
  散页装订成册，输入话数就能查到分册和页码。
</p>

<p align="center"><strong><a href="#在-windows-上安装">安装</a></strong>&emsp;<a href="#制作第一本">做第一本</a>&emsp;<a href="skills/manga-loader/SKILL.md">Skill</a>&emsp;<a href="docs/migration.md">迁移</a>&emsp;<a href="https://github.com/Sanssssssssssssssss/manga-loader/tree/legacy/v1">旧版</a></p>

## 在 Windows 上安装

准备好 Git 和 Python 3.13 或 3.14。首次安装会联网获取[锁定版本的 Kindle 后端](skills/manga-loader/engine.lock.json)和桌面依赖，默认使用独立目录。已有 Kindle 书库时请先看[绑定方法](docs/migration.md)。

```powershell
git clone https://github.com/Sanssssssssssssssss/manga-loader.git
cd manga-loader
$cli = (Resolve-Path scripts/manga_loader.py).Path
python $cli bootstrap
python $cli doctor --require desktop
```

给 Agent 使用时，完整安装 [skills/manga-loader](skills/manga-loader/) 目录。把 `$cli` 指向该目录下的 `scripts/manga_loader.py` 即可。

<details>
<summary>安装 Codex 插件</summary>

在刚克隆的仓库里执行。用解压目录注册插件，缓存里只会复制发布文件。保留该目录，供后续更新使用。

```powershell
python scripts/build_release.py --output dist
Expand-Archive dist/manga-loader-2.0.1.zip -DestinationPath dist/plugin
codex plugin marketplace add ./dist/plugin/manga-loader
codex plugin add manga-loader@manga-loader-local
```

</details>

## 制作第一本

把页图放进 `pages/第1话/`、`pages/第2话/` 等目录。章节和页码按数字排序。每个新版本使用独立任务名。

```powershell
$library = (python $cli doctor | ConvertFrom-Json).data_root
$job = Join-Path $library 'reading/jobs/starport'
python $cli prepare --input ./pages --title '星港' --author '林舟' --job $job
python $cli locate --job $job --chapter '第10话'
```

打开结果里的 `reading_page` 即可阅读。默认制作带书签的本机 PDF，保留页边，关闭超分。中断后用 `resume --job $job` 继续。

## 常用操作

| 想做什么 | 接在 `python $cli` 后面 |
| --- | --- |
| 找书或浏览本机书架 | `find '星港'` · `shelf --details` |
| 核对有权使用的书源 | `search --query '星港'` · `catalog --id $id` |
| 用 Calibre 制作 EPUB | `pack --input ./pages --title '星港' --author '林舟'` |
| 主动查一次更新 | `updates check --title '星港'` |

[分组、原生分册与恢复](skills/manga-loader/references/workflow.md) · [验收说明](docs/verification.md) · [项目来源](THIRD_PARTY_NOTICES.md)

[![Windows CI](https://github.com/Sanssssssssssssssss/manga-loader/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/Sanssssssssssssssss/manga-loader/actions/workflows/verify.yml) · Python 3.13 / 3.14 · [MIT](LICENSE)
