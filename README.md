**English**　|　[简体中文](README.zh-CN.md)

<img src="docs/assets/bookbinder.jpg" width="100%" alt="A cat feeds illustrated pages through a hand press that binds three manga volumes.">

# Manga Loader

Turn chapter folders into verified manga volumes. Jump from a chapter number to the right book and page.

[![Windows CI](https://github.com/Sanssssssssssssssss/manga-loader-skill/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/Sanssssssssssssssss/manga-loader-skill/actions/workflows/verify.yml) · Python 3.13 / 3.14 · [MIT](LICENSE)

[Agent skill](skills/manga-loader/SKILL.md) · [Switching from v1](docs/migration.md) · [Original EPUB workflow](https://github.com/Sanssssssssssssssss/manga-loader-skill/tree/legacy/v1)

## 📚 Start on Windows

Use Git and Python 3.13 or 3.14. Setup fetches the [pinned Kindle engine](skills/manga-loader/engine.lock.json) and desktop dependencies into a separate workspace. Already have a Kindle library? [Bind it first](docs/migration.md).

```powershell
git clone https://github.com/Sanssssssssssssssss/manga-loader-skill.git manga-loader
cd manga-loader
$cli = (Resolve-Path scripts/manga_loader.py).Path
python $cli bootstrap
python $cli doctor --require desktop
```

For an agent, install the whole [skills/manga-loader](skills/manga-loader/) directory. Run the same commands using its own `scripts/manga_loader.py`.

<details>
<summary>Install the Codex plugin</summary>

Run from a clean checkout. Register the extracted package so the plugin cache only receives the release files. Keep the extracted folder for updates.

```powershell
python scripts/build_release.py --output dist
Expand-Archive dist/manga-loader-2.0.0.zip -DestinationPath dist/plugin
codex plugin marketplace add ./dist/plugin/manga-loader
codex plugin add manga-loader@manga-loader-local
```

</details>

## 📖 Make a book

Put page images in `pages/第1话/`, `pages/第2话/` and so on. Pages and chapters sort numerically. Use a fresh job name each time you start a different edition.

```powershell
$library = (python $cli doctor | ConvertFrom-Json).data_root
$job = Join-Path $library 'reading/jobs/starport'
python $cli prepare --input ./pages --title '星港' --author '林舟' --job $job
python $cli locate --job $job --chapter '第10话'
```

Open `reading_page` in the result. The default is local PDF with bookmarks, original page edges and no upscaling. Use `resume --job $job` to continue a job.

## 🧭 Other ways in

| Goal | After `python $cli` |
| --- | --- |
| Find a book or browse offline | `find '星港'` · `shelf --details` |
| Inspect an authorized source | `search --query '星港'` · `catalog --id $id` |
| Make an EPUB with Calibre | `pack --input ./pages --title '星港' --author '林舟'` |
| Check a chapter list on demand | `updates check --title '星港'` |

[Source groups, optional native editions and recovery](docs/migration.md) · [What CI verifies](docs/verification.md) · [Credits](THIRD_PARTY_NOTICES.md)
