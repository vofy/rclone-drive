"""Removing a setup, and optionally its local data."""

import glob
import os
import re

from . import bookmarks, icon, paths, system, systemd
from .config import mirror_unit, stream_unit
from .console import ask, can_ask, confirm, die, info, warn
from .stream import wait_for_uploads


def installed_names():
    """Names of the setups that have units (rclone-NAME.service, rclone-NAME-bisync.*), not
    counting the status icons."""
    names = set()
    units = [*paths.UNIT_DIR.glob("rclone-*.service"), *paths.UNIT_DIR.glob("rclone-*-bisync.timer")]
    for path in units:
        if icon.is_icon_unit(path):
            continue
        name = path.name.removeprefix("rclone-").removesuffix(".service").removesuffix(".timer")
        names.add(name.removesuffix("-bisync"))
    return sorted(names)


def local_dir_of(unit_text):
    """The local folder: the second quoted argument of ExecStart (rclone mount|bisync "SRC" "DIR")."""
    match = re.search(r'^ExecStart=[^"]*"[^"]*" "([^"]*)"', unit_text, re.MULTILINE)
    return match.group(1) if match else ""


def run(remote=None):
    names = installed_names()
    if not names:
        die("No cloud storage is set up.")
    listed = " ".join(names)
    if not remote:
        if can_ask():
            print(f"Set up: {listed}")
        remote = ask("Name to remove", names[0] if len(names) == 1 else "")
    if not remote:
        die(f"Say which one to remove: --uninstall NAME. Set up: {listed}")
    if remote not in names:
        die(f"'{remote}' isn't set up. Set up: {listed}")

    unit, mirror = systemd.unit_path(stream_unit(remote)), False
    if systemd.unit_path(f"{mirror_unit(remote)}.service").exists():
        unit, mirror = systemd.unit_path(f"{mirror_unit(remote)}.service"), True
    try:
        local_dir = local_dir_of(unit.read_text())
    except OSError:
        local_dir = ""

    if mirror and can_ask():
        print(f"{local_dir or 'The local folder'} holds a full copy of the files; they stay in the cloud.")
    where = f"{local_dir}, " if local_dir else ""
    delete = confirm(f"Delete the local data of '{remote}' ({where}cache and logs)?", default=False)
    if delete and mirror:
        info("Syncing once more so no local changes are lost")
        if not systemd.systemctl("start", f"{mirror_unit(remote)}.service", quiet=False):
            die(f"The last sync failed, so nothing was removed. See: journalctl --user -u {mirror_unit(remote)}")
    elif delete:
        wait_for_uploads(remote)

    info(f"Removing '{remote}'")
    icon.remove(remote)
    systemd.remove(stream_unit(remote), f"{mirror_unit(remote)}.timer", f"{mirror_unit(remote)}.service")
    systemd.reload()
    if local_dir:
        bookmarks.remove(local_dir)

    if not delete:
        print(f"Done. {where}the cache and the account were kept.")
        return
    info("Deleting the local data")
    log_dir, name = str(paths.LOG_DIR), glob.escape(remote)
    for path in [*glob.glob(f"{log_dir}/vfs*/{name}{{*"), *glob.glob(f"{log_dir}/bisync/{name}_*"),
                 *glob.glob(f"{log_dir}/{name}-*.log"), str(paths.RCLONE_CONFIG_DIR / f"{remote}-bisync-filters.txt")]:
        if os.path.isdir(path):
            system.run(["rclone", "purge", path])
        elif os.path.exists(path):
            system.run(["rclone", "deletefile", path])
    if local_dir and os.path.isdir(local_dir):
        # A folder that is still mounted shows the cloud files: deleting it would delete those.
        if os.path.ismount(local_dir):
            die(f"{local_dir} is still mounted, so it was kept. Unmount it with: fusermount3 -uz '{local_dir}'")
        if mirror:
            if local_dir not in (str(paths.HOME), "/"):
                system.run(["rclone", "purge", local_dir])
        elif not system.ok(["rclone", "rmdir", local_dir]):  # removes only an empty folder
            warn(f"{local_dir} isn't empty, so it was kept.")
    print(f"Done. The account was kept; to remove it: rclone config delete {remote}")
