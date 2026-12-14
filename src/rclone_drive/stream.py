"""stream mode: the drive mounted as a folder (rclone mount in a systemd service). Files
download when opened and stay cached; changes upload in the background."""

import os
import shutil
import time

from . import icon, rclone, systemd
from .config import socket_in_unit, socket_path, stream_unit
from .console import die, info

CACHE_SIZE_DEFAULT = "20G"

# Opened files stay cached for 30 days, changes upload after 5 s, and the folder list is kept
# in memory and refreshed by polling every 15 s.
MOUNT_FLAGS = (
    "--vfs-cache-mode", "full", "--vfs-cache-max-age", "720h", "--vfs-cache-min-free-space", "10G",
    "--vfs-write-back", "5s", "--vfs-read-ahead", "128M", "--vfs-fast-fingerprint",
    "--dir-cache-time", "1000h", "--poll-interval", "15s", "--attr-timeout", "10s",
    "--transfers", "8", "--umask", "077", "--log-level", "NOTICE",
)


def setup(s):
    systemd.remove(f"{s.mirror_unit}.timer", f"{s.mirror_unit}.service")
    if not os.path.ismount(s.local_dir) and any(s.local_dir.iterdir()):
        die(f"{s.local_dir} isn't empty. Stream mode mounts over it, so pick an empty --path.")

    rclone_bin = shutil.which("rclone")
    fusermount = shutil.which("fusermount3") or shutil.which("fusermount")
    sock = socket_in_unit(s.remote)
    flags = [
        *MOUNT_FLAGS, *s.provider.mount_flags,
        "--vfs-cache-max-size", s.cache_size, "--volname", s.name, "--log-file", s.mount_log,
        "--rc", "--rc-addr", f"unix://{sock}", "--rc-no-auth",
    ]
    # ExecStartPost pre-loads the folder tree through the socket, so folders don't each take
    # a second or two to open the first time after boot.
    changed = systemd.write(s.stream_unit, f"""\
[Unit]
Description={s.name} stream mount ({s.src} -> {s.local_dir})
Wants=network-online.target
After=network-online.target

[Service]
Type=notify
ExecStartPre=-{fusermount} -uz "{s.local_dir}"
ExecStartPre=-rm -f "{sock}"
ExecStart={rclone_bin} mount "{s.src}" "{s.local_dir}"{systemd.unit_args(flags)}
ExecStartPost={rclone_bin} rc --unix-socket "{sock}" vfs/refresh recursive=true _async=true
ExecStop={fusermount} -uz "{s.local_dir}"
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
""")
    systemd.reload()
    systemd.systemctl("enable", s.stream_unit, quiet=False)
    # A restart unmounts the folder under open files, so only when the unit changed.
    if changed or not systemd.systemctl("is-active", s.stream_unit):
        systemd.systemctl("restart", s.stream_unit)
        time.sleep(2)
    if not systemd.systemctl("is-active", "--quiet", s.stream_unit):
        die(f"Mount failed: journalctl --user -u {s.stream_unit}")

    if not s.tray:
        icon.remove(s.remote)
    elif os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY") \
            or systemd.systemctl("is-active", "graphical-session.target"):
        icon.setup(s)


def wait_for_uploads(remote):
    """Changes wait in the cache until they're uploaded, so the cache may only be deleted once
    the mount has nothing left to upload. Starting the mount (a no-op when it runs) also
    uploads what a stopped mount left in the cache."""
    if not systemd.systemctl("start", stream_unit(remote)):
        die(f"Can't start '{remote}' to upload pending changes, so nothing was removed.")
    last = None
    while True:
        try:
            cache = rclone.rc(socket_path(remote), "vfs/stats")["diskCache"]
            pending = cache["uploadsInProgress"] + cache["uploadsQueued"]
        except rclone.RC_ERRORS:
            die(f"Can't check '{remote}' for pending uploads, so nothing was removed.\n"
                "       Rerun the setup to update its service, or keep the local data.")
        if pending == 0:
            return
        if pending != last:
            info(f"Waiting for {pending} upload(s) to finish (Ctrl+C cancels, nothing has been removed yet)")
        last = pending
        time.sleep(2)
