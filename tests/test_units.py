import pytest

from rclone_drive import icon, paths
from rclone_drive.mirror import iec
from rclone_drive.rclone import version_ge
from rclone_drive.systemd import unit_args
from rclone_drive.uninstall import installed_names, local_dir_of


def test_unit_args_puts_each_flag_on_its_own_line():
    assert unit_args(["--rc", "--volname", "Google Drive", "--transfers", 8]) == (
        ' \\\n    --rc \\\n    --volname "Google Drive" \\\n    --transfers 8')


@pytest.fixture
def unit_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "UNIT_DIR", tmp_path)
    return tmp_path


def test_installed_names_skips_icons(unit_dir):
    (unit_dir / "rclone-gdrive.service").write_text('ExecStart=/usr/bin/rclone mount "gdrive:" "/x"')
    (unit_dir / "rclone-gdrive-tray.service").write_text(f"[Unit]\n{icon.MARKER}\n")
    (unit_dir / "rclone-old-tray.service").write_text('ExecStart=/usr/bin/python3 -I "/y/rclone-tray.py"')
    (unit_dir / "rclone-work-bisync.service").write_text("")
    (unit_dir / "rclone-work-bisync.timer").write_text("")
    # a setup named "x-tray" is a setup, not an icon
    (unit_dir / "rclone-x-tray.service").write_text('ExecStart=/usr/bin/rclone mount "x-tray:" "/z"')
    assert installed_names() == ["gdrive", "work", "x-tray"]


def test_icon_remove_leaves_a_lookalike_mount(unit_dir, monkeypatch):
    monkeypatch.setattr("rclone_drive.systemd.systemctl", lambda *args, **kw: True)
    mount = unit_dir / "rclone-x-tray.service"
    mount.write_text('ExecStart=/usr/bin/rclone mount "x-tray:" "/z"')
    icon_unit = unit_dir / "rclone-gdrive-tray.service"
    icon_unit.write_text(f"[Unit]\n{icon.MARKER}\n")
    icon.remove("x")
    icon.remove("gdrive")
    assert mount.exists() and not icon_unit.exists()


def test_local_dir_of():
    text = '[Service]\nExecStart=/usr/bin/rclone mount "gdrive:" "/home/me/Google Drive" \\\n    --rc\n'
    assert local_dir_of(text) == "/home/me/Google Drive"
    assert local_dir_of("[Service]\n") == ""


def test_version_ge():
    assert version_ge("1.76.1", "1.66.0") and version_ge("1.66.0", "1.66.0")
    assert not version_ge("1.65.2", "1.66.0")


def test_iec():
    assert [iec(n) for n in (512, 1536, 21 * 1024**3)] == ["512", "1.5K", "21G"]
