"""What a stream mount is doing, read from its remote control socket: vfs/stats for the
upload counts, vfs/queue for the files still to upload, and core/stats for the progress of
uploads and for the downloads (files being read from the drive into the cache)."""

import os
from dataclasses import dataclass, field

from ..rclone import RC_ERRORS, rc

MAX_FILES = 10  # files listed in the menu, the rest are counted
UP, DOWN_ARROW = "↑", "↓"


@dataclass
class Status:
    state: str  # done, busy, error or down
    summary: str
    count: str = ""  # shown next to the icon, like "↑3 ↓1"
    files: list = field(default_factory=list)  # (menu label, path inside the drive)
    more: int = 0  # transfers that aren't listed
    uploads: int = 0
    downloads: int = 0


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
    transfers = rc(socket_path, "core/stats").get("transferring") or []

    queue = []
    if pending:
        try:
            queue = rc(socket_path, "vfs/queue")["queue"]  # rclone 1.68 and newer
        except RC_ERRORS:
            pass
    queued = {item["name"] for item in queue}
    progress = {t.get("name"): t for t in transfers}
    # Uploads copy from the cache to the drive (dstFs); reads of files not yet cached are
    # transfers from the drive with no destination.
    downloads = [t for t in transfers if t.get("name") not in queued and not t.get("dstFs")]

    queue.sort(key=lambda item: (not item.get("uploading"), item.get("expiry", 0)))
    up_left = sum(max(item.get("size", 0) - progress.get(item["name"], {}).get("bytes", 0), 0) for item in queue)
    down_left = sum(max((t.get("size") or 0) - t.get("bytes", 0), 0) for t in downloads)

    entries = [(f"{UP} {os.path.basename(item['name'])} — {_detail(item, progress.get(item['name']))}",
                item["name"]) for item in queue]
    entries += [(f"{DOWN_ARROW} {os.path.basename(t['name'])} — {_progress(t)}", t["name"]) for t in downloads]
    files = entries[:MAX_FILES]
    more = max(len(queue), pending) + len(downloads) - len(files)

    parts = []
    if cache.get("outOfSpace"):
        state, parts = "error", ["The cache disk is full, uploads wait"]
    elif errors:
        state, parts = "error", [f"{plural(errors, 'upload')} failed, retrying"]
    elif pending or downloads:
        state = "busy"
    else:
        state = "done"
    if pending and state != "error":
        parts.append(f"Uploading {plural(pending, 'file')}" + (f", {human(up_left)} left" if up_left else ""))
    if downloads:
        parts.append(f"Downloading {plural(len(downloads), 'file')}"
                     + (f", {human(down_left)} left" if down_left else ""))
    summary = " · ".join(parts) or "All files are uploaded"
    count = f"{UP}{pending} {DOWN_ARROW}{len(downloads)}" if pending or downloads else ""
    return Status(state, summary, count, files, more, pending, len(downloads))


def _progress(transfer):
    return f"{transfer.get('percentage', 0)}% · {human(transfer.get('speed', 0))}/s"


def _detail(item, transfer):
    if item.get("uploading") and transfer:
        return _progress(transfer)
    if item.get("uploading"):
        return "uploading"
    if item.get("tries"):
        return f"failed {item['tries']}×, retrying"
    return "waiting"
