"""Installing and removing the transfer status icon of a stream setup.

The icon is `rclone-drive tray` (the rclone_drive.tray package), run by the system's python3,
which has PyGObject, in a unit that runs while you're logged in to the desktop.
"""

import os
import shutil
from pathlib import Path

from . import paths, system, systemd
from .config import socket_in_unit, tray_unit
from .console import info, warn

MARKER = "X-RcloneDrive=tray"  # in [Unit]: the unit is a status icon, not some setup's mount
OLD_MARKER = "rclone-tray.py"  # units written by version 0.1

EXTENSION = "appindicatorsupport@rgcjonas.gmail.com"
UBUNTU_EXTENSION = "ubuntu-appindicators@ubuntu.com"


def is_icon_unit(path):
    try:
        text = Path(path).read_text()
    except OSError:
        return False
    return MARKER in text or OLD_MARKER in text


def setup(s):
    python = shutil.which("python3")
    if not python or not system.ok([python, "-c", "import gi"]):
        info("Installing PyGObject for the status icon")
        if not (python and system.install_pkg("python3-gobject", "python3-gi", "python-gobject", "python3-gobject")):
            warn("Install PyGObject (python3-gobject) for the status icon; skipping it.")
            return
        python = shutil.which("python3")
    enable_extension()

    # The system python3 runs this package from wherever it's installed (a uv or pipx
    # environment, or a source checkout).
    package_root = Path(__file__).resolve().parent.parent
    sock = socket_in_unit(s.remote)
    systemd.write(s.tray_unit, f"""\
[Unit]
Description={s.name} transfer status in the top bar
PartOf=graphical-session.target
After=graphical-session.target
{MARKER}

[Service]
Environment="PYTHONPATH={package_root}"
ExecStart={python} -s -m rclone_drive tray{systemd.unit_args([
        "--socket", sock, "--name", s.name, "--dir", s.local_dir,
        "--log", s.mount_log, "--unit", s.stream_unit])}
Restart=on-failure
RestartSec=10

[Install]
WantedBy=graphical-session.target
""")
    shutil.rmtree(paths.OLD_TRAY_DIR, ignore_errors=True)
    systemd.reload()
    systemd.systemctl("enable", s.tray_unit, quiet=False)
    systemd.systemctl("restart", s.tray_unit)


def enable_extension():
    """GNOME shows such icons only with the AppIndicator extension (Ubuntu ships its own)."""
    if "GNOME" not in os.environ.get("XDG_CURRENT_DESKTOP", "") or not system.have("gnome-extensions"):
        return
    enabled = system.output(["gnome-extensions", "list", "--enabled"]).split()
    if EXTENSION in enabled or UBUNTU_EXTENSION in enabled:
        return
    if EXTENSION not in system.output(["gnome-extensions", "list"]).split():
        system.install_pkgs("gnome-shell-extension-appindicator")
    if not system.ok(["gnome-extensions", "enable", EXTENSION]):
        warn("Log out and back in, then turn on 'AppIndicator and KStatusNotifierItem Support' "
             "in the Extensions app to see the status icon.")


def remove(remote):
    """Removes the status icon of a setup. rclone-NAME-tray.service could also be the mount of
    a setup named NAME-tray, so only a unit with the marker is removed."""
    unit = systemd.unit_path(tray_unit(remote))
    if is_icon_unit(unit):
        systemd.remove(tray_unit(remote))
        systemd.reload()
    if not any(is_icon_unit(path) for path in paths.UNIT_DIR.glob("rclone-*-tray.service")):
        shutil.rmtree(paths.OLD_TRAY_DIR, ignore_errors=True)
