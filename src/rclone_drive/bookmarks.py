"""Sidebar shortcuts in GNOME Files and other GTK file managers."""

import urllib.parse

from . import paths


def folder_uri(path):
    return "file://" + urllib.parse.quote(str(path))


def add(path, name):
    uri = folder_uri(path)
    lines = paths.BOOKMARKS.read_text().splitlines() if paths.BOOKMARKS.exists() else []
    if not any(line.startswith(uri + " ") for line in lines):
        paths.BOOKMARKS.parent.mkdir(parents=True, exist_ok=True)
        with paths.BOOKMARKS.open("a") as file:
            file.write(f"{uri} {name}\n")


def remove(path):
    if not paths.BOOKMARKS.exists():
        return
    uri = folder_uri(path) + " "
    lines = paths.BOOKMARKS.read_text().splitlines(keepends=True)
    paths.BOOKMARKS.write_text("".join(line for line in lines if not line.startswith(uri)))
