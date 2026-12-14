"""Where rclone-drive keeps things."""

import os
from pathlib import Path

HOME = Path.home()
UNIT_DIR = HOME / ".config/systemd/user"
LOG_DIR = HOME / ".cache/rclone"  # logs, and rclone's own cache (vfs*, bisync)
RCLONE_CONFIG_DIR = HOME / ".config/rclone"
BOOKMARKS = HOME / ".config/gtk-3.0/bookmarks"
OLD_TRAY_DIR = HOME / ".local/share/rclone-drive"  # where version 0.1 wrote the icon program

CLIENT_ID_DOC = "https://github.com/vofy/rclone-drive#own-google-client-id-do-this-for-google-drive"


def runtime_dir():
    return Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
