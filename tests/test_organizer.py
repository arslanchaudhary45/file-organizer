"""Unit tests for the File Organizer service layer (organizer.py).

Run from the project folder with:

    pip install -r requirements-dev.txt
    pytest

Tests target the service layer only — no routes, no CLI printing.
All filesystem work uses ``tmp_path``; nothing real is ever touched.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import organizer


@pytest.fixture
def messy_dir(tmp_path):
    """A directory with one file of each kind to organize."""
    (tmp_path / "photo.jpg").write_text("img")
    (tmp_path / "notes.txt").write_text("text")
    (tmp_path / "song.mp3").write_text("audio")
    (tmp_path / "movie.mp4").write_text("video")
    (tmp_path / "data.zip").write_text("archive")
    (tmp_path / "script.py").write_text("code")
    (tmp_path / "sheet.csv").write_text("spreadsheet")
    (tmp_path / "mystery.xyz").write_text("unknown")
    (tmp_path / "noext").write_text("no extension")
    return tmp_path


def test_build_extension_map_defaults():
    """Default mapping sends known extensions to their folders."""
    mapping = organizer.build_extension_map(None)
    assert mapping[".jpg"] == "Images"
    assert mapping[".pdf"] == "Documents"
    assert mapping[".mp3"] == "Audio"
    assert mapping[".mp4"] == "Video"
    assert mapping[".zip"] == "Archives"
    assert mapping[".py"] == "Code"
    assert mapping[".csv"] == "Spreadsheets"


def test_build_extension_map_custom_overrides():
    """A custom entry overrides the default folder for that extension."""
    mapping = organizer.build_extension_map("jpg:Photos,pdf:Docs")
    assert mapping[".jpg"] == "Photos"
    assert mapping[".pdf"] == "Docs"
    assert mapping[".png"] == "Images"  # untouched defaults stay


def test_build_extension_map_dot_optional():
    """The dot on a custom extension is optional."""
    mapping = organizer.build_extension_map(".jpg:Photos")
    assert mapping[".jpg"] == "Photos"


def test_build_extension_map_rejects_bad_entry():
    """Mapping entries without 'ext:Folder' are refused."""
    with pytest.raises(organizer.OrganizerError, match="Invalid --mapping"):
        organizer.build_extension_map("jpgPhotos")
    with pytest.raises(organizer.OrganizerError, match="Invalid --mapping"):
        organizer.build_extension_map("jpg:")
    with pytest.raises(organizer.OrganizerError, match="Invalid --mapping"):
        organizer.build_extension_map(":Photos")


def test_folder_for_known_and_unknown():
    """Known extensions map to their folder; the rest go to Others."""
    mapping = organizer.build_extension_map(None)
    assert organizer.folder_for(Path("a.jpg"), mapping) == "Images"
    assert organizer.folder_for(Path("a.PDF"), mapping) == "Documents"
    assert organizer.folder_for(Path("a.xyz"), mapping) == "Others"
    assert organizer.folder_for(Path("noext"), mapping) == "Others"


def test_organize_moves_files(messy_dir):
    """A real run moves every file into its folder and reports the moves."""
    result = organizer.organize(messy_dir, dry_run=False, recursive=False,
                                custom_mapping=None)
    assert result.moved == 9
    assert result.skipped == 0
    assert (messy_dir / "Images" / "photo.jpg").exists()
    assert (messy_dir / "Documents" / "notes.txt").exists()
    assert (messy_dir / "Audio" / "song.mp3").exists()
    assert (messy_dir / "Video" / "movie.mp4").exists()
    assert (messy_dir / "Archives" / "data.zip").exists()
    assert (messy_dir / "Code" / "script.py").exists()
    assert (messy_dir / "Spreadsheets" / "sheet.csv").exists()
    assert (messy_dir / "Others" / "mystery.xyz").exists()
    assert (messy_dir / "Others" / "noext").exists()
    destinations = {move.destination.name for move in result.moves}
    assert destinations == {"photo.jpg", "notes.txt", "song.mp3",
                            "movie.mp4", "data.zip", "script.py",
                            "sheet.csv", "mystery.xyz", "noext"}


def test_organize_dry_run_moves_nothing(messy_dir):
    """A dry run lists the moves but leaves every file in place."""
    result = organizer.organize(messy_dir, dry_run=True, recursive=False,
                                custom_mapping=None)
    assert result.dry_run is True
    assert result.moved == 9
    assert (messy_dir / "photo.jpg").exists()
    assert not (messy_dir / "Images").exists()
    assert result.summary().startswith("Would move 9 file(s)")


def test_organize_second_run_skips_organized(messy_dir):
    """Running twice is safe: already-organized files are skipped.

    A non-recursive second run sees no loose files at all; a recursive
    second run collects the organized files and skips all of them.
    """
    organizer.organize(messy_dir, dry_run=False, recursive=False,
                       custom_mapping=None)
    plain = organizer.organize(messy_dir, dry_run=False, recursive=False,
                               custom_mapping=None)
    assert (plain.moved, plain.skipped) == (0, 0)
    result = organizer.organize(messy_dir, dry_run=False, recursive=True,
                                custom_mapping=None)
    assert result.moved == 0
    assert result.skipped == 9


def test_organize_custom_mapping(messy_dir):
    """A custom mapping sends files to the custom folders."""
    result = organizer.organize(messy_dir, dry_run=False, recursive=False,
                                custom_mapping="jpg:Photos,txt:Notes")
    assert (messy_dir / "Photos" / "photo.jpg").exists()
    assert (messy_dir / "Notes" / "notes.txt").exists()
    assert (messy_dir / "Images").exists() is False


def test_organize_name_collision_renames(tmp_path):
    """A collision in the destination renames to 'name (1).ext'."""
    (tmp_path / "Images").mkdir()
    (tmp_path / "Images" / "photo.jpg").write_text("old")
    (tmp_path / "photo.jpg").write_text("new")
    result = organizer.organize(tmp_path, dry_run=False, recursive=False,
                                custom_mapping=None)
    assert result.moved == 1
    assert result.skipped == 0  # the pre-existing file is already in place
    assert (tmp_path / "Images" / "photo (1).jpg").read_text() == "new"


def test_organize_recursive(tmp_path):
    """Recursive mode organizes nested files and drops empty folders."""
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "deep.jpg").write_text("img")
    (tmp_path / "top.txt").write_text("text")
    result = organizer.organize(tmp_path, dry_run=False, recursive=True,
                                custom_mapping=None)
    assert result.moved == 2
    assert (tmp_path / "Images" / "deep.jpg").exists()
    assert (tmp_path / "Documents" / "top.txt").exists()
    assert not sub.exists()  # left empty, so removed


def test_organize_rejects_missing_directory(tmp_path):
    """A target that is not a directory is an error."""
    with pytest.raises(organizer.OrganizerError, match="is not a directory"):
        organizer.organize(tmp_path / "nope", dry_run=False,
                           recursive=False, custom_mapping=None)
    with pytest.raises(organizer.OrganizerError, match="is not a directory"):
        organizer.organize(tmp_path / "photo.jpg", dry_run=False,
                           recursive=False, custom_mapping=None)


def test_organize_rejects_bad_mapping(messy_dir):
    """A malformed mapping is an error and nothing is moved."""
    with pytest.raises(organizer.OrganizerError, match="Invalid --mapping"):
        organizer.organize(messy_dir, dry_run=False, recursive=False,
                           custom_mapping="jpgPhotos")
    assert (messy_dir / "photo.jpg").exists()


def test_organize_empty_directory(tmp_path):
    """An empty directory organizes zero files."""
    result = organizer.organize(tmp_path, dry_run=False, recursive=False,
                                custom_mapping=None)
    assert result.moved == 0
    assert result.skipped == 0
    assert result.summary() == "Moved 0 file(s) (0 already organized, skipped)."


def test_result_lines_match_cli_output(messy_dir, capsys):
    """The CLI wrapper prints the move lines and the summary."""
    args = organizer.build_parser().parse_args(
        ["organize", str(messy_dir), "--dry-run"])
    assert organizer.cmd_organize(args) == 0
    out = capsys.readouterr().out
    assert "[dry-run]" in out
    assert "Would move 9 file(s) (0 already organized, skipped)." in out


def test_cmd_organize_bad_directory_returns_1(tmp_path, capsys):
    """The CLI wrapper prints the error to stderr and returns 1."""
    args = organizer.build_parser().parse_args(
        ["organize", str(tmp_path / "nope")])
    assert organizer.cmd_organize(args) == 1
    captured = capsys.readouterr()
    assert "is not a directory" in captured.err
    assert captured.out == ""


def test_cmd_organize_bad_mapping_returns_1(messy_dir, capsys):
    """The CLI wrapper refuses a bad mapping with exit code 1."""
    args = organizer.build_parser().parse_args(
        ["organize", str(messy_dir), "--mapping", "jpgPhotos"])
    assert organizer.cmd_organize(args) == 1
    assert "Invalid --mapping" in capsys.readouterr().err


def test_mapping_rows():
    """The mapping table rows cover every default folder plus Others."""
    rows = organizer.mapping_rows()
    folders = dict(rows)
    assert folders["Images"] == ".bmp .gif .jpeg .jpg .png .svg"
    assert folders["Others"] == "anything else"
