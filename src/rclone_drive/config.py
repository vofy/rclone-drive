"""One setup: a cloud drive, the local folder it syncs with, and the names of its units."""

from dataclasses import dataclass
from pathlib import Path

from . import paths
from .providers import Provider


def stream_unit(remote):
    return f"rclone-{remote}.service"


def mirror_unit(remote):
    """Without suffix: there is a .service and a .timer."""
    return f"rclone-{remote}-bisync"


def tray_unit(remote):
    return f"rclone-{remote}-tray.service"


def socket_path(remote):
    """The stream mount's remote control socket."""
    return paths.runtime_dir() / f"rclone-{remote}.sock"


def socket_in_unit(remote):
    """The same socket as a systemd unit names it (%t is the runtime dir)."""
    return f"%t/rclone-{remote}.sock"


@dataclass
class Setup:
    provider: Provider
    remote: str  # the rclone remote, also the name of the setup
    mode: str  # stream or mirror
    local_dir: Path
    remote_path: str = ""  # one folder of the drive, "" for all of it
    cache_size: str = ""  # stream
    interval: str = ""  # mirror
    tray: bool = True  # stream: the status icon

    @property
    def name(self):
        return self.provider.name

    @property
    def src(self):
        return f"{self.remote}:{self.remote_path}"

    @property
    def stream_unit(self):
        return stream_unit(self.remote)

    @property
    def mirror_unit(self):
        return mirror_unit(self.remote)

    @property
    def tray_unit(self):
        return tray_unit(self.remote)

    @property
    def mount_log(self):
        return paths.LOG_DIR / f"{self.remote}-mount.log"

    @property
    def bisync_log(self):
        return paths.LOG_DIR / f"{self.remote}-bisync.log"

    @property
    def filters_file(self):
        return paths.RCLONE_CONFIG_DIR / f"{self.remote}-bisync-filters.txt"
