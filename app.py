#!/usr/bin/env python3
"""File Organizer — web UI (Flask).

Thin routes only: each handler parses and validates its HTTP input,
calls one service function from :mod:`organizer`, then renders a page
or redirects. All rules (extension mapping, destinations, moves)
live in ``organizer.py``; nothing about organizing is decided here.

Run it with:

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Set the PORT environment variable to use a different port.
The command-line app still works exactly as before:
python3 organizer.py organize --help
"""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import organizer

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")

APP_NAME = "File Organizer"
APP_TAGLINE = "Sort files into folders by extension, with a dry-run preview"

# token -> {"directory": str, "dry_run": bool, "recursive": bool,
#            "mapping": str, "moves": [{"source": str, "destination": str}],
#            "moved": int, "skipped": int, "return_code": int, "output": str}
RESULTS: dict[str, dict[str, Any]] = {}


def mapping_rows(custom_mapping: str | None = None) -> list[tuple[str, str]]:
    """Return the mapping-table rows, falling back to the default mapping."""
    try:
        return organizer.mapping_rows(custom_mapping)
    except organizer.OrganizerError:
        return organizer.mapping_rows(None)


def run_organize(target: Path, dry_run: bool, recursive: bool,
                 custom_mapping: str) -> dict[str, Any]:
    """Run the service's organize() and shape its result for the page.

    Raises :class:`organizer.OrganizerError` on a bad target or mapping.
    """
    result = organizer.organize(target, dry_run, recursive,
                                custom_mapping or None)
    return {"directory": str(target), "dry_run": dry_run,
            "recursive": recursive, "mapping": custom_mapping,
            "moves": [{"source": str(move.source),
                       "destination": str(move.destination)}
                      for move in result.moves],
            "moved": result.moved, "skipped": result.skipped,
            "return_code": 0, "output": "\n".join(result.lines())}


@app.context_processor
def inject_globals() -> dict:
    """Make the app name and tagline available to every template."""
    return {"app_name": APP_NAME, "app_tagline": APP_TAGLINE}


@app.route("/")
def index() -> str:
    """Dashboard: the organize form and the default mapping table."""
    return render_template("index.html", mapping_rows=mapping_rows(),
                           directory="", dry_run=True, recursive=False,
                           mapping="")


@app.route("/organize", methods=["POST"])
def organize_route() -> str:
    """Organize a directory from the dashboard form, then show results."""
    directory = (request.form.get("directory") or "").strip() or "."
    dry_run = request.form.get("dry_run") == "on"
    recursive = request.form.get("recursive") == "on"
    mapping = (request.form.get("mapping") or "").strip()

    try:
        result = run_organize(Path(directory).expanduser(), dry_run,
                              recursive, mapping)
    except organizer.OrganizerError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    if dry_run:
        flash(f"Dry run: {result['moved']} file(s) would move "
              f"({result['skipped']} already organized).", "success")
    else:
        flash(f"Moved {result['moved']} file(s) "
              f"({result['skipped']} already organized).", "success")
    token = secrets.token_urlsafe(12)
    RESULTS[token] = result
    return redirect(url_for("results", token=token))


@app.route("/results/<token>")
def results(token: str) -> str:
    """Show the moves (or dry-run preview) of one organize run."""
    result = RESULTS.get(token)
    if result is None:
        flash("That result is no longer available; run an organize first.",
              "error")
        return redirect(url_for("index"))
    return render_template("results.html", result=result)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port)
