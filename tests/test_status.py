import json
import socketserver
import threading
from http.server import BaseHTTPRequestHandler

import pytest

from rclone_drive.tray import status as status_module
from rclone_drive.tray.status import DOWN, Monitor, human, read_status


@pytest.fixture
def mount(tmp_path):
    """A fake remote control socket; set .answers to what each command returns."""
    path = tmp_path / "rc.sock"

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            body = json.dumps(server.answers[self.path.strip("/")]).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

        def address_string(self):
            return "unix"

    server = socketserver.UnixStreamServer(str(path), Handler)
    server.path = path
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def stats(queued=0, uploading=0, errors=0, full=False):
    return {"diskCache": {"uploadsQueued": queued, "uploadsInProgress": uploading,
                          "erroredFiles": errors, "outOfSpace": full}}


def test_done(mount):
    mount.answers = {"vfs/stats": stats(), "core/stats": {"transferring": None}}
    status = read_status(mount.path)
    assert (status.state, status.summary, status.count, status.files) == ("done", "All files are uploaded", "", [])


def test_uploading_lists_files_with_progress(mount):
    mount.answers = {
        "vfs/stats": stats(queued=12, uploading=2),
        "vfs/queue": {"queue": [
            {"name": "docs/report_final.pdf", "size": 5_000_000, "uploading": True, "expiry": -1},
            {"name": "photos/IMG_0001.jpg", "size": 3_000_000, "uploading": False, "expiry": 2.5},
            {"name": "a/movie.mp4", "size": 900_000_000, "uploading": True, "expiry": -2},
        ] + [{"name": f"batch/file{i}.txt", "size": 1000, "uploading": False, "expiry": 4 + i} for i in range(11)]},
        "core/stats": {"transferring": [
            {"name": "docs/report_final.pdf", "bytes": 2_250_000, "percentage": 45, "speed": 3_200_000},
            {"name": "a/movie.mp4", "bytes": 90_000_000, "percentage": 10, "speed": 12_500_000},
        ]},
    }
    status = read_status(mount.path)
    assert status.state == "busy"
    assert status.summary == "Uploading 14 files, 815.8 MB left"
    assert status.count == "↑14"
    labels = [label for label, _ in status.files]
    assert labels[:3] == ["↑ movie.mp4 — 10% · 12.5 MB/s", "↑ report_final.pdf — 45% · 3.2 MB/s",
                          "↑ IMG_0001.jpg — waiting"]
    assert len(labels) == 10 and status.more == 4
    assert status.files[1][1] == "docs/report_final.pdf"


def test_failed_upload(mount):
    mount.answers = {
        "vfs/stats": stats(queued=1, errors=1),
        "vfs/queue": {"queue": [{"name": "notes.txt", "size": 1200, "uploading": False, "tries": 3}]},
        "core/stats": {"transferring": None},
    }
    status = read_status(mount.path)
    assert (status.state, status.summary) == ("error", "1 upload failed, retrying")
    assert status.count == "⚠ ↑1"
    assert status.files == [("↑ notes.txt — failed 3×, retrying", "notes.txt")]


def test_downloading(mount):
    mount.answers = {
        "vfs/stats": stats(),
        "core/stats": {"transferring": [
            {"name": "videos/talk.mp4", "size": 36_000_000, "bytes": 9_000_000, "percentage": 25,
             "speed": 4_000_000, "srcFs": "gdrive{0aDLy}:"},
        ]},
    }
    status = read_status(mount.path)
    assert (status.state, status.count) == ("busy", "↓1")
    assert status.summary == "Downloading 1 file, 27.0 MB left"
    assert status.files == [("↓ talk.mp4 — 25% · 4.0 MB/s", "videos/talk.mp4")]


def test_uploading_and_downloading(mount):
    mount.answers = {
        "vfs/stats": stats(queued=1, uploading=1),
        "vfs/queue": {"queue": [
            {"name": "new.odt", "size": 2_000_000, "uploading": True},
            {"name": "draft.odt", "size": 1_000_000, "uploading": False},
        ]},
        "core/stats": {"transferring": [
            {"name": "new.odt", "size": 2_000_000, "bytes": 1_000_000, "percentage": 50, "speed": 1000,
             "srcFs": "/home/u/.cache/rclone/vfs/gdrive", "dstFs": "gdrive:"},
            {"name": "big.iso", "size": 5_000_000_000, "bytes": 0, "percentage": 0, "speed": 0,
             "srcFs": "gdrive:"},
            {"name": "pic.jpg", "size": 3_000_000, "bytes": 1_000_000, "percentage": 33, "speed": 0,
             "srcFs": "gdrive:"},
        ]},
    }
    status = read_status(mount.path)
    assert (status.uploads, status.downloads, status.count) == (2, 2, "↑2 ↓2")
    assert status.summary == "Uploading 2 files, 2.0 MB left · Downloading 2 files, 5.0 GB left"
    assert [label[0] for label, _ in status.files] == ["↑", "↑", "↓", "↓"]


def test_full_cache(mount):
    mount.answers = {"vfs/stats": stats(full=True), "core/stats": {}}
    assert (read_status(mount.path).state, read_status(mount.path).count) == ("error", "⚠")


def test_not_running(tmp_path):
    assert read_status(tmp_path / "missing.sock") == DOWN
    assert DOWN.count == "off"


def test_human():
    assert [human(n) for n in (999, 1000, 3_200_000, 5e12)] == ["999 B", "1.0 kB", "3.2 MB", "5.0 TB"]


def test_moving(mount):
    mount.answers = {"vfs/stats": stats(), "core/stats": {"checking": ["photos/old/a.jpg"], "renames": 3}}
    status = read_status(mount.path)
    assert (status.state, status.count, status.summary) == ("busy", "⟳1", "Moving 1 item")
    assert status.files == [("⟳ a.jpg — moving", "photos/old/a.jpg")]


def test_finished_moves_stay_shown_for_a_while(mount, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(status_module.time, "monotonic", lambda: clock[0])
    monitor = Monitor(mount.path)
    mount.answers = {"vfs/stats": stats(queued=1), "vfs/queue": {"queue": []}, "core/stats": {"renames": 5}}
    assert monitor.read().count == "↑1"  # the first read only learns the counter
    mount.answers["core/stats"] = {"renames": 7}
    clock[0] += 2
    status = monitor.read()
    assert (status.count, status.moves) == ("↑1 ⟳2", 2)
    assert status.summary == "Uploading 1 file · Moved 2 items"
    clock[0] += status_module.MOVE_HOLD
    assert monitor.read().count == "↑1"


def test_restarted_mount_resets_the_counter(mount):
    monitor = Monitor(mount.path)
    mount.answers = {"vfs/stats": stats(), "core/stats": {"renames": 9}}
    monitor.read()
    mount.answers["core/stats"] = {"renames": 0}
    assert monitor.read().state == "done"
