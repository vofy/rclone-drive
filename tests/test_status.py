import json
import socketserver
import threading
from http.server import BaseHTTPRequestHandler

import pytest

from rclone_drive.tray.status import DOWN, human, read_status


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
    mount.answers = {"vfs/stats": stats()}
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
    assert status.count == "14"
    labels = [label for label, _ in status.files]
    assert labels[:3] == ["movie.mp4 — 10% · 12.5 MB/s", "report_final.pdf — 45% · 3.2 MB/s",
                          "IMG_0001.jpg — waiting"]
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
    assert status.files == [("notes.txt — failed 3×, retrying", "notes.txt")]


def test_full_cache(mount):
    mount.answers = {"vfs/stats": stats(full=True)}
    assert read_status(mount.path).state == "error"


def test_not_running(tmp_path):
    assert read_status(tmp_path / "missing.sock") == DOWN


def test_human():
    assert [human(n) for n in (999, 1000, 3_200_000, 5e12)] == ["999 B", "1.0 kB", "3.2 MB", "5.0 TB"]
