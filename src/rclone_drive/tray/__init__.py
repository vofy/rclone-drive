"""The transfer status icon: what a stream mount still has to upload and download.

It reads the mount's remote control socket (status.py) and shows a StatusNotifierItem with a
menu (app.py), which KDE shows by itself and GNOME with the AppIndicator extension. Needs
PyGObject; stream setups run it as rclone-NAME-tray.service:

    rclone-drive tray --socket /run/user/1000/rclone-gdrive.sock --name "Google Drive" \\
        --dir ~/GoogleDrive --log ~/.cache/rclone/gdrive-mount.log --unit rclone-gdrive.service
"""

import argparse


def main(argv=None):
    p = argparse.ArgumentParser(prog="rclone-drive tray",
                                description="Top-bar icon showing the uploads and downloads of an rclone stream mount.")
    p.add_argument("--socket", required=True, help="the mount's remote control socket (--rc-addr unix://PATH)")
    p.add_argument("--name", default="Cloud drive", help="name shown in the menu")
    p.add_argument("--dir", help="the mounted folder, for 'Open'")
    p.add_argument("--log", help="the mount's log file, for 'Show log'")
    p.add_argument("--unit", help="the mount's systemd user unit, for 'Start'")
    args = p.parse_args(argv)

    from gi.repository import GLib

    from .app import Tray

    Tray(args)
    try:
        GLib.MainLoop().run()
    except KeyboardInterrupt:
        pass
    return 0
