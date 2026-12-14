"""Setting up a drive: asks for what the options don't say, then installs it."""

import os
from pathlib import Path

from . import bookmarks, mirror, paths, rclone, stream, systemd
from .config import Setup
from .console import ask, ask_secret, can_ask, confirm, die, info, prompt
from .providers import PROVIDERS


def ask_client_id(remote, client_id, client_secret):
    """Google is retiring rclone's shared client ID (the drive then stops syncing), so Google
    Drive always needs your own. Keeping the remote's current one needs no new sign-in.
    Returns ("", secret) when the client ID stays as it is."""
    current = rclone.client_id_of(remote)
    if not client_id and can_ask():
        print()
        print("Google Drive needs your own Google client ID; rclone's shared one stops working in 2026.")
        print(f"How to create one (about 5 minutes): {paths.CLIENT_ID_DOC}")
        while not client_id:
            client_id = prompt(f"Client ID [{current or 'required'}]: ") or current
    client_id = client_id or current
    if not client_id:
        die(f"Google Drive needs your own client ID (--client-id, --client-secret): {paths.CLIENT_ID_DOC}")
    if client_id == current:
        return "", client_secret
    if not client_secret and can_ask():
        client_secret = ask_secret("Client secret")
    return client_id, client_secret


def run(opts):
    if can_ask():
        print("Press Enter to accept the [default].")
    provider = PROVIDERS.get(opts.provider or ask("Cloud service, gdrive or onedrive", "gdrive"))
    if not provider:
        die("--provider must be gdrive or onedrive")
    remote = opts.name or provider.key

    mode = opts.mode or ask("Mode, stream (files download when opened) or mirror (full offline copy)", "stream")
    if mode not in ("stream", "mirror"):
        die("--mode must be stream or mirror")
    local = opts.path or ask("Local folder", str(paths.HOME / provider.name.replace(" ", "")))
    local_dir = Path(os.path.abspath(os.path.expanduser(local)))
    remote_path = opts.remote_path or ask(f"Folder of {provider.name} to sync, / for all of it", "/")
    s = Setup(provider, remote, mode, local_dir, remote_path.removeprefix("/"), tray=not opts.no_tray)
    if mode == "stream":
        s.cache_size = opts.cache_size or ask("Maximum cache size", stream.CACHE_SIZE_DEFAULT)
    else:
        s.interval = opts.interval or ask("Time between syncs", mirror.INTERVAL_DEFAULT)

    client_id, client_secret = opts.client_id or "", opts.client_secret or ""
    if provider.key == "gdrive":
        client_id, client_secret = ask_client_id(remote, client_id, client_secret)
    if client_id and not client_secret:
        die("--client-id needs --client-secret")

    print()
    info(f"'{remote}' ({s.name}): {s.remote_path or 'whole drive'} -> {local_dir}")
    if mode == "stream":
        print(f"    stream mode, cache up to {s.cache_size}")
    else:
        print(f"    mirror mode: downloads everything now, then syncs every {s.interval}")
    if provider.key == "gdrive":
        print(f"    client ID: {client_id or 'unchanged'}")
    if not confirm("Continue?"):
        die("Aborted.")

    rclone.install(stream=mode == "stream")
    rclone.setup_remote(s, client_id, client_secret, opts.token or "")
    for folder in (paths.UNIT_DIR, paths.LOG_DIR, local_dir):
        folder.mkdir(parents=True, exist_ok=True)
    (stream if mode == "stream" else mirror).setup(s)
    bookmarks.add(local_dir, s.name)

    print()
    info(f"Done: '{remote}' ({s.name}, {mode}) at {local_dir}")
    if mode == "stream":
        print(f"  Status:   systemctl --user status {s.stream_unit}")
        print(f"  Log:      {s.mount_log}")
        if systemd.unit_path(s.tray_unit).exists():
            print(f"  Icon:     systemctl --user status {s.tray_unit.removesuffix('.service')}")
    else:
        print(f"  Status:   systemctl --user list-timers {s.mirror_unit}.timer")
        print(f"  Sync now: systemctl --user start {s.mirror_unit}.service")
        print(f"  Log:      {s.bisync_log}")
    print(f"  Remove:   rclone-drive --uninstall {remote}")
