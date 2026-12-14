"""What a stream mount is doing, read from its remote control socket: vfs/stats for the
counts, vfs/queue for the files still to upload and core/stats for their progress."""

import os
from dataclasses import dataclass, field

from ..rclone import RC_ERRORS, rc

MAX_FILES = 10  # files listed in the menu, the rest are counted


@dataclass
class Status:
    state: str  # done, busy, error or down
    summary: str
    count: str = ""  # shown next to the icon
    files: list = field(default_factory=list)  # (menu label, path inside the drive)
    more: int = 0  # files to upload that aren't listed


DOWN = Status("down", "Not running")


def human(size):
    """A size in the decimal units file managers show."""
    for unit in ("B", "kB", "MB", "GB"):
        if size < 1000:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1000
    return f"{size:.1f} TB"


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def read_status(socket_path):
    """The mount's Status; DOWN when it doesn't answer."""
    try:
        return _read(socket_path)
    except RC_ERRORS:
        return DOWN


def _read(socket_path):
    cache = rc(socket_path, "vfs/stats")["diskCache"]
    pending = cache["uploadsQueued"] + cache["uploadsInProgress"]
    errors = cache["erroredFiles"]
    files, more, left = [], 0, 0

    if pending:
        try:
            queue = rc(socket_path, "vfs/queue")["queue"]  # rclone 1.68 and newer
        except RC_ERRORS:
            queue = []
        progress = {t.get("name"): t for t in rc(socket_path, "core/stats").get("transferring") or []}
        queue.sort(key=lambda item: (not item.get("uploading"), item.get("expiry", 0)))
        for item in queue:
            done = progress.get(item["name"], {}).get("bytes", 0)
            left += max(item.get("size", 0) - done, 0)
        for item in queue[:MAX_FILES]:
            files.append((f"{os.path.basename(item['name'])} — {_detail(item, progress.get(item['name']))}",
                          item["name"]))
        more = max(len(queue), pending) - len(files)

    if cache.get("outOfSpace"):
        state, summary = "error", "The cache disk is full, uploads wait"
    elif errors:
        state, summary = "error", f"{plural(errors, 'upload')} failed, retrying"
    elif pending:
        state = "busy"
        summary = f"Uploading {plural(pending, 'file')}" + (f", {human(left)} left" if left else "")
    else:
        state, summary = "done", "All files are uploaded"
    return Status(state, summary, str(pending) if pending else "", files, more)


def _detail(item, transfer):
    if item.get("uploading") and transfer:
        return f"{transfer.get('percentage', 0)}% · {human(transfer.get('speed', 0))}/s"
    if item.get("uploading"):
        return "uploading"
    if item.get("tries"):
        return f"failed {item['tries']}×, retrying"
    return "waiting"
