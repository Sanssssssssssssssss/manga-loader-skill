# Manga Loader

先读 [SKILL.md](SKILL.md)。仓库入口为 `python scripts/manga_loader.py`。实现位于 `skills/manga-loader`，复制该目录仍需能独立运行。

- 固定后端提交和版本。新增能力优先调用已公开的 CLI，禁止把用户数据、可执行文件或运行环境打入版本库。
- 调试设独立 `MANGA_LOADER_HOME`，仅用合成样本。保护旧版书库、配置和账号。保留分支 `legacy/v1`。
- 行为变更执行相关单测和[发布验收](docs/verification.md)。由 `kindle_reviewer` 独立复核，阻断项修复后重放。
