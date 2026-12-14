"""The cloud services and their rclone settings."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    key: str  # --provider, and the default setup name
    name: str
    type: str  # rclone backend
    create_args: tuple = ()  # for rclone config create
    mount_flags: tuple = ()  # stream mode
    bisync_flags: tuple = ()  # mirror mode


# Google Drive: bigger upload chunks and, since rclone-drive requires your own client ID, a
# higher request rate. Google Docs become .html links in stream mode (like .gdoc files) and
# are skipped in mirror mode, because they have no size or hash.
_GDRIVE_FLAGS = (
    "--drive-acknowledge-abuse", "--drive-chunk-size", "64M",
    "--drive-pacer-min-sleep", "10ms", "--drive-pacer-burst", "200",
)

PROVIDERS = {
    "gdrive": Provider(
        key="gdrive",
        name="Google Drive",
        type="drive",
        create_args=("scope=drive",),
        mount_flags=(*_GDRIVE_FLAGS, "--drive-export-formats", "link.html"),
        bisync_flags=(*_GDRIVE_FLAGS, "--drive-skip-gdocs"),
    ),
    "onedrive": Provider(key="onedrive", name="OneDrive", type="onedrive"),
}
