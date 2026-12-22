# CHM to Markdown Converter

Turns any Compiled HTML Help (`.chm`) file into clean Markdown, one file per page, with an index for search and AI tools.

It works with help files from any generator — it is checked against the Python, PuTTY, AutoHotkey and 7-Zip manuals — and has an extra profile for Autodesk Revit API documentation.

## Features

- **Every page is kept** — pages with the same name in different folders do not overwrite each other, and a page that fails to convert is reported
- **Links between pages keep working** — including links with an `#anchor`, different letter case, `\` separators and `ms-its:` addresses
- **Encoding detection** — byte-order mark, UTF-8, the charset the page declares, then `chardet`; covers Chinese, Japanese, Korean, Cyrillic, Vietnamese and Western code pages
- **Code blocks** — kept exactly as written, with the language read from class names
- **Tables** — data tables become Markdown tables; tables used only for page layout become normal text
- **Images** — copied from the CHM, stored once each
- **Index files** — `file_index.json`, `id_lookup.json` and `index.md`
- **Large files** — bounded concurrency; tried on a CHM with 28,796 pages
- **Profiles** — `generic` for any CHM, `revit` for Autodesk Revit API docs, or your own

## Output

```
output/
└── <name>/
    ├── core/
    │   ├── file_index.json   # id → {title, filename, version}
    │   ├── id_lookup.json    # lowercase id → {title, filename, keywords, version}
    │   └── index.md          # alphabetical navigation page
    ├── data/
    │   ├── Topic1.md
    │   ├── Topic2.md
    │   └── ...
    └── images/
```

By default all pages go into one folder. When two pages share a name, each is named after its folder path, for example `library-index.md`. Use `--preserve-structure` to keep the folders of the CHM.

## Requirements

- Python 3.10+
- [7-Zip](https://www.7-zip.org/) — `7z` must be reachable via the default install path or `PATH`
  - Windows: installs to `C:\Program Files\7-Zip\7z.exe` by default, or add to `PATH`
  - Linux: `sudo apt install p7zip-full`
  - macOS: `brew install p7zip`

## Installation

```bash
pip install git+https://github.com/DTDucas/chm-converter.git
```

Or from a checkout:

```bash
git clone https://github.com/DTDucas/chm-converter.git
cd chm-converter
pip install -r requirements.txt
```

## Usage

```bash
# Convert one or more files into output/
chm-converter docs.chm

# Choose the output folder and keep the folders of the CHM
chm-converter docs.chm --output docs-md --preserve-structure

# Convert every CHM file in resources/, or pick one from a menu
chm-converter --all
chm-converter

# Revit API documentation
chm-converter RevitAPI.chm --profile revit
```

From a checkout, use `python chm_to_markdown.py` instead of `chm-converter`.

The exit code is 0 only when every page was converted.

### CLI arguments

| Argument               | Short | Default   | Description                                         |
| ---------------------- | ----- | --------- | --------------------------------------------------- |
| `FILE ...`             | —     | —         | CHM files to convert                                |
| `--single FILE`        | `-s`  | —         | Same as `FILE`                                      |
| `--all`                | `-a`  | —         | Convert all CHM files in `resources/`               |
| `--output DIR`         | `-o`  | `output`  | Folder for the Markdown files                       |
| `--profile`            | `-p`  | `generic` | Conversion profile: `generic` or `revit`            |
| `--preserve-structure` | —     | off       | Keep the folders of the CHM in `data/`              |
| `--no-remote-images`   | —     | off       | Do not download images that pages load from the web |
| `--keep-html`          | `-k`  | off       | Keep the extracted HTML in `extracted/`             |
| `--workers N`          | `-w`  | `8`       | Thread-pool size for CPU-bound conversion           |
| `--batch-size N`       | `-b`  | `50`      | Files processed per async batch                     |
| `--semaphore N`        | —     | `20`      | Max concurrent I/O operations                       |

## Profiles

| Profile   | Description                                                                                     |
| --------- | ----------------------------------------------------------------------------------------------- |
| `generic` | Works with any CHM file                                                                         |
| `revit`   | Removes the Autodesk Revit help-viewer controls and turns its section titles into real headings |

Custom profiles can be created programmatically:

```python
from chm_converter.config import ConversionConfig
from chm_converter.pipeline import process_chm_file
import asyncio

cfg = ConversionConfig(
    classes_to_remove=["my-nav-bar", "site-footer"],
    heading_classes={"section-title": 2},
    ids_to_remove=["cookie-banner"],
    cleanup_patterns=[
        (r"Rate this article.*?---", "---"),
    ],
)

asyncio.run(process_chm_file("docs.chm", "extracted", "output", cfg=cfg))
```

## Using the output with AI tools

Point the tool at `output/<name>/`. Editors such as Cursor and assistants such as Claude Code can search the files once the folder is inside the project they work on.

- `file_index.json` — maps every page id to its title, filename, and version
- `id_lookup.json` — lowercase-keyed with keywords taken from the titles
- `index.md` — human-readable alphabetical index

## Checking a conversion

```bash
python tools/check_conversion.py docs.chm
```

Compares the Markdown with the HTML inside the CHM: pages written, words kept, links that point nowhere. It prints counts only, so you can attach the result to an issue even when the file itself is confidential.

## Troubleshooting

| Problem               | Solution                                                                                       |
| --------------------- | ---------------------------------------------------------------------------------------------- |
| `7z not found`        | Install 7-Zip and ensure it is on `PATH`; see Requirements above                               |
| `No HTML files found` | The CHM holds no HTML pages; run with `--keep-html` and look in `extracted/`                   |
| Garbled text          | Open an issue with the output of `tools/check_conversion.py` and the charset the page declares |
| Memory errors         | Reduce `--workers` and `--batch-size`                                                          |

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

The tests use small hand-written pages and do not need 7-Zip. Please do not add vendor documentation to the repository.

## License

MIT License

## Author

**Duong Tran Quang (DTDucas)**
baymax.contact@gmail.com
[github.com/DTDucas](https://github.com/DTDucas)
Author: [dtducas.com](https://dtducas.com)

### Contributors

- **Jiangxumin** — Chinese encoding support, cross-platform 7-Zip detection, memory-safe batch processing ([PR #11](https://github.com/DTDucas/chm-converter/pull/11))
- **GRMagic** — Image extraction ([PR #12](https://github.com/DTDucas/chm-converter/pull/12))
- **k4kfh** — Proposed recursive folder traversal and the preserved folder structure ([PR #6](https://github.com/DTDucas/chm-converter/pull/6))
