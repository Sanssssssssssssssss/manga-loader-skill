---
name: manga-loader
description: 按书名核对本机漫画、搜索授权来源和章节组，把页图或已选漫画制成带阅读目录的 PDF、EPUB 或 Kindle 本机分册。用于查看进度、续做、按话定位、查更新和整理 Calibre 目录。Local manga library, chapter lookup and verified editions.
---

# Manga Loader

完整仓库使用 `python scripts/manga_loader.py`。先读[操作规则](skills/manga-loader/SKILL.md)，入口和参数在两个目录下通用。只复制技能时取整个 [skills/manga-loader](skills/manga-loader/) 目录。

请将命令限定在本机阅读。首次运行选 `bootstrap` 或显式绑定旧配置，搜索结果仅作候选。交付前核对实际范围和回执。旧版订阅与合订接口见[迁移说明](docs/migration.md)。
