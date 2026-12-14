"""mirror mode: a full two-way local copy that works offline (rclone bisync, run by a
systemd timer)."""

import json
import shutil

from . import icon, system, systemd
from .console import die, info, warn

INTERVAL_DEFAULT = "5min"

# On a conflict the newer copy wins and the other is kept with a number suffix.
BISYNC_FLAGS = (
    "--create-empty-src-dirs", "--resilient", "--recover", "--max-lock", "2m",
    "--conflict-resolve", "newer", "--conflict-loser", "num", "--log-level", "NOTICE",
)

# Temporary and system files that are never synced.
FILTERS = """\
- .~lock.*#
- ~$*
- *.tmp
- *.part
- .Trash-*/**
- .directory
- .DS_Store
- desktop.ini
- Thumbs.db"""


def iec(size):
    """A size like numfmt --to=iec prints it: 512, 1.5K, 21G."""
    for unit in ("", "K", "M", "G", "T"):
        if size < 1024 or unit == "T":
            return f"{size:.0f}{unit}" if unit == "" or size >= 10 else f"{size:.1f}{unit}"
        size /= 1024


def setup(s):
    systemd.remove(s.stream_unit)
    icon.remove(s.remote)

    s.filters_file.parent.mkdir(parents=True, exist_ok=True)
    s.filters_file.write_text(f"# After editing this file, run the bisync once with --resync.\n{FILTERS}\n")
    args = [*BISYNC_FLAGS, *s.provider.bisync_flags, "--filters-file", s.filters_file, "--log-file", s.bisync_log]

    try:
        used = json.loads(system.output(["rclone", "size", s.src, "--json"]))["bytes"]
    except (ValueError, KeyError):
        used = 0
    free = shutil.disk_usage(s.local_dir).free
    if used >= free:
        die(f"{s.name} holds {iec(used)} but only {iec(free)} is free here. Use stream mode or --remote-path.")

    rclone_bin = shutil.which("rclone")
    systemd.write(f"{s.mirror_unit}.service", f"""\
[Unit]
Description={s.name} two-way sync ({s.src} <-> {s.local_dir})
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
ExecStart={rclone_bin} bisync "{s.src}" "{s.local_dir}"{systemd.unit_args(args)}
Nice=10
IOSchedulingClass=idle
""")
    systemd.write(f"{s.mirror_unit}.timer", f"""\
[Unit]
Description=Run {s.name} two-way sync every {s.interval}

[Timer]
OnBootSec=2min
OnUnitInactiveSec={s.interval}
Persistent=true

[Install]
WantedBy=timers.target
""")
    systemd.reload()

    if any(s.local_dir.iterdir()):
        warn(f"{s.local_dir} already has files. The first sync merges both sides (the newer copy wins).")
    info(f"First full sync, {iec(used)} to download")
    first = system.run(["rclone", "bisync", s.src, str(s.local_dir), *map(str, args),
                        "--resync", "--resync-mode", "newer", "--progress", "--log-file", ""])
    if first.returncode != 0:
        die("The first sync failed. Fix the error above and rerun rclone-drive.")
    systemd.systemctl("enable", "--now", f"{s.mirror_unit}.timer", quiet=False)
