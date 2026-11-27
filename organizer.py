#!/usr/bin/env python3
"""File Organizer — organize files into folders based on their extensions.

Architecture
------------
This module is the **service layer**: pure functions that own the
organizing rules and validation (``build_extension_map``,
``folder_for`` and ``organize``). ``organize`` returns a structured
:class:`OrganizeResult` (the list of moves plus counts) instead of
printing, and raises :class:`OrganizerError` on bad input instead of
printing or exiting, so the command-line app and the Flask web app
(``app.py``) can both use it.

The ``cmd_organize`` function at the bottom is the thin command-line
wrapper: it turns parsed arguments into a service call and prints the
result. ``app.py`` does the same for HTTP requests.

Usage:
    python organizer.py organize [DIRECTORY] [--dry-run] [--recursive]
                                 [--mapping "jpg:Photos,pdf:Docs"]
"""

from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Default extension -> folder mapping (extensions are lowercase, no dot).
DEFAULT_MAPPING = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md"},
    "Audio": {".mp3", ".wav"},
    "Video": {".mp4", ".mkv", ".avi"},
    "Archives": {".zip", ".tar", ".gz", ".rar"},
    "Code": {".py", ".js", ".html", ".css", ".java", ".cpp"},
    "Spreadsheets": {".csv", ".xls", ".xlsx"},
}

OTHER_FOLDER = "Others"


class OrganizerError(ValueError):
    """Raised when an organize request is invalid (bad target, mapping)."""


@dataclass
class Move:
    """One planned (or completed) file move."""

    source: Path
    destination: Path


@dataclass
class OrganizeResult:
    """The structured result of an :func:`organize` run.

    ``moves`` lists every file that was (or, for a dry run, would be)
    moved; ``moved`` counts them and ``skipped`` counts files already
    sitting inside an organized folder.
    """

    moves: list[Move] = field(default_factory=list)
    moved: int = 0
    skipped: int = 0
    dry_run: bool = False

    def summary(self) -> str:
        """Return the one-line summary, as the CLI prints it."""
        verb = "Would move" if self.dry_run else "Moved"
        return (f"{verb} {self.moved} file(s)"
                f" ({self.skipped} already organized, skipped).")

    def lines(self) -> list[str]:
        """Return the move lines plus the summary, as the CLI prints them."""
        prefix = "[dry-run]" if self.dry_run else "Moved"
        lines = [f"{prefix} {move.source} -> {move.destination}"
                 for move in self.moves]
        lines.append(self.summary())
        return lines


# ---------------------------------------------------------------------------
# Service layer (pure rules; organize() moves files but never prints)
# ---------------------------------------------------------------------------

def build_extension_map(custom_mapping: str | None) -> dict[str, str]:
    """Return {extension: folder} from the default mapping plus overrides.

    Custom mapping format: "jpg:Photos,pdf:Docs" (dot on the extension is
    optional, folder names are used as given). A custom entry overrides the
    default folder for that extension.

    Raises :class:`OrganizerError` on a malformed mapping entry.
    """
    ext_to_folder: dict[str, str] = {}
    for folder, extensions in DEFAULT_MAPPING.items():
        for ext in extensions:
            ext_to_folder[ext] = folder
    if custom_mapping:
        for pair in custom_mapping.split(","):
            pair = pair.strip()
            if not pair:
                continue
            if ":" not in pair:
                raise OrganizerError(
                    f'Invalid --mapping entry {pair!r}: expected "ext:Folder".'
                )
            ext, folder = pair.split(":", 1)
            ext = ext.strip().lower()
            folder = folder.strip()
            if not ext or not folder:
                raise OrganizerError(
                    f'Invalid --mapping entry {pair!r}: expected "ext:Folder".'
                )
            if not ext.startswith("."):
                ext = "." + ext
            ext_to_folder[ext] = folder
    return ext_to_folder


def folder_for(file: Path, ext_to_folder: dict[str, str]) -> str:
    """Return the destination folder for ``file`` by its extension.

    Unknown extensions (and files with no extension) go to
    :data:`OTHER_FOLDER`.
    """
    return ext_to_folder.get(file.suffix.lower(), OTHER_FOLDER)


def unique_destination(destination: Path) -> Path:
    """If `destination` exists, return `name (1).ext`, `name (2).ext`, ..."""
    if not destination.exists():
        return destination
    stem = destination.stem
    suffix = destination.suffix
    counter = 1
    while True:
        candidate = destination.with_name(f"{stem} ({counter}){suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def collect_files(target: Path, recursive: bool) -> list[Path]:
    """Return the files directly in ``target`` (or in all subfolders)."""
    if recursive:
        return [p for p in target.rglob("*") if p.is_file()]
    return [p for p in target.iterdir() if p.is_file()]


def organize(target: Path, dry_run: bool, recursive: bool,
             custom_mapping: str | None) -> OrganizeResult:
    """Organize the files in ``target`` into per-type folders.

    In a dry run nothing is moved; the result still lists every move
    that would happen. Raises :class:`OrganizerError` when ``target``
    is not a directory or the custom mapping is malformed.
    """
    if not target.is_dir():
        raise OrganizerError(f"{target} is not a directory.")
    ext_to_folder = build_extension_map(custom_mapping)

    # Folders we will create/use as destinations — never move files that are
    # already inside one of them (avoids re-moving organized files, and
    # avoids moving a file into the folder it already sits in).
    destination_folders = set(ext_to_folder.values()) | {OTHER_FOLDER}

    files = collect_files(target, recursive)
    result = OrganizeResult(dry_run=dry_run)
    for file in sorted(files):
        # Skip files already sitting in a destination folder (top level or
        # nested, e.g. Images/photo.jpg when run a second time).
        if any(part in destination_folders
               for part in file.relative_to(target).parts[:-1]):
            result.skipped += 1
            continue
        folder = folder_for(file, ext_to_folder)
        dest_dir = target / folder
        dest = unique_destination(dest_dir / file.name)
        if not dry_run:
            dest_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(file), str(dest))
        result.moves.append(Move(source=file, destination=dest))
        result.moved += 1

    # Clean up subfolders left empty by a recursive run.
    if recursive and not dry_run:
        for sub in sorted(target.rglob("*"), key=lambda p: len(p.parts),
                          reverse=True):
            if sub.is_dir() and sub.name not in destination_folders:
                try:
                    sub.rmdir()  # only removes empty directories
                except OSError:
                    pass

    return result


def mapping_rows(custom_mapping: str | None = None) -> list[tuple[str, str]]:
    """Return ``(folder, extensions)`` rows for the mapping table.

    Raises :class:`OrganizerError` on a malformed custom mapping.
    """
    ext_to_folder = build_extension_map(custom_mapping)
    folders: dict[str, list[str]] = {}
    for ext, folder in ext_to_folder.items():
        folders.setdefault(folder, []).append(ext)
    rows = [(folder, " ".join(sorted(exts)))
            for folder, exts in sorted(folders.items())]
    rows.append((OTHER_FOLDER, "anything else"))
    return rows


# ---------------------------------------------------------------------------
# Command-line wrapper (thin: arguments -> service -> printed output)
# ---------------------------------------------------------------------------

def cmd_organize(args: argparse.Namespace) -> int:
    """Organize a directory from parsed CLI arguments."""
    try:
        result = organize(Path(args.directory), args.dry_run,
                          args.recursive, args.mapping)
    except OrganizerError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    for line in result.lines():
        print(line)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="organizer",
        description="Organize files into folders based on their extensions.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    org = subparsers.add_parser(
        "organize",
        help="Organize the files in a directory (default: current directory).",
    )
    org.add_argument(
        "directory", nargs="?", default=".",
        help="Directory to organize (default: current directory).",
    )
    org.add_argument(
        "--dry-run", action="store_true",
        help="Preview the moves without changing anything.",
    )
    org.add_argument(
        "--recursive", action="store_true",
        help="Also organize files in subfolders.",
    )
    org.add_argument(
        "--mapping", default=None, metavar="EXT:FOLDER,...",
        help='Custom extension mapping, e.g. "jpg:Photos,pdf:Docs". '
             "Overrides the default folder for those extensions.",
    )
    org.set_defaults(func=cmd_organize)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the command-line app."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
