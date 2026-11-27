# File Organizer

Automatically organize files into folders based on their extensions.

## Setup

```bash
cd file-organizer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Web app

```bash
cd file-organizer
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The web app covers the
full command line: directory, dry-run preview, recursive mode and custom
mappings, and shows every move on a results page with the default
extension-to-folder mapping in a table. Set the `PORT` environment
variable to run on a different port.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests in `tests/` cover the service layer in `organizer.py`:
extension mapping (defaults, overrides, malformed entries), folder
selection, real and dry-run organizing, second-run skipping, name
collisions, recursive mode, missing directories and the CLI wrapper's
exit codes. All filesystem work uses temporary directories.

## Architecture

- `organizer.py` — the service layer: extension mapping, folder rules
  and organizing (typed functions, `OrganizerError` on bad input).
  `organize()` returns a structured `OrganizeResult` (moves + counts)
  instead of printing. The `cmd_organize` function at the bottom is a
  thin command-line wrapper around it.
- `app.py` — the Flask web UI: thin routes that validate HTTP input
  and call the service. No organizing rules live in the routes.
- `templates/` + `static/` — the web pages and the shared design
  system (same layout, colors and components as the other projects).

## What it does

`organizer.py` moves every file in a directory into a subfolder named after
its type. Files whose extension is not recognized go to `Others`.

| Folder | Extensions |
| --- | --- |
| Images | `.jpg` `.jpeg` `.png` `.gif` `.bmp` `.svg` |
| Documents | `.pdf` `.doc` `.docx` `.txt` `.md` |
| Audio | `.mp3` `.wav` |
| Video | `.mp4` `.mkv` `.avi` |
| Archives | `.zip` `.tar` `.gz` `.rar` |
| Code | `.py` `.js` `.html` `.css` `.java` `.cpp` |
| Spreadsheets | `.csv` `.xls` `.xlsx` |
| Others | anything else (including files with no extension) |

- **Name collisions** are handled by renaming: if `photo.jpg` already exists
  in `Images/`, the new file becomes `photo (1).jpg`, then `photo (2).jpg`, etc.
- Running it twice is safe: files already inside an organized folder are skipped.
- `--recursive` also organizes files in subfolders (into the top-level
  category folders) and removes subfolders left empty.

## Requirements

- Python 3.12+
- No third-party packages — standard library only.

## Usage

```bash
python organizer.py organize [DIRECTORY] [OPTIONS]
```

Options:

- `--dry-run` — preview the moves without changing anything.
- `--recursive` — also organize files in subfolders.
- `--mapping "jpg:Photos,pdf:Docs"` — custom extension mapping
  (extension without the dot, colon, folder name; comma-separated).
  A custom entry overrides the default folder for that extension.

## Examples

```bash
# Organize the current directory
python organizer.py organize

# Organize ~/Downloads, preview first
python organizer.py organize ~/Downloads --dry-run

# Organize a folder and its subfolders
python organizer.py organize ~/Downloads --recursive

# Send JPGs to Photos and PDFs to Docs instead of the defaults
python organizer.py organize ~/Downloads --mapping "jpg:Photos,pdf:Docs"
```
