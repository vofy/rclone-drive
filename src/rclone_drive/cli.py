"""The rclone-drive command."""

import argparse
import os
import sys

from . import __version__, console, paths
from .mirror import INTERVAL_DEFAULT
from .stream import CACHE_SIZE_DEFAULT


def parser():
    p = argparse.ArgumentParser(
        prog="rclone-drive",
        description="Set up Google Drive or OneDrive with rclone. Anything not given is asked for.",
        epilog="rclone-drive tray --help: the transfer status icon, which stream setups run by themselves.",
    )
    p.add_argument("--provider", choices=["gdrive", "onedrive"], help="cloud service (default: gdrive)")
    p.add_argument("--mode", choices=["stream", "mirror"], help="sync mode (default: stream)")
    p.add_argument("--path", metavar="DIR", help="local folder (default: ~/GoogleDrive or ~/OneDrive)")
    p.add_argument("--remote-path", metavar="PATH", help="only this folder of the drive (default: whole drive)")
    p.add_argument("--cache-size", metavar="SIZE", help=f"stream: max local cache (default: {CACHE_SIZE_DEFAULT})")
    p.add_argument("--no-tray", action="store_true", help="stream: no transfer status icon in the top bar")
    p.add_argument("--interval", metavar="TIME", help=f"mirror: time between syncs (default: {INTERVAL_DEFAULT})")
    p.add_argument("--client-id", metavar="ID",
                   help=f"your own OAuth client ID, required for Google Drive: {paths.CLIENT_ID_DOC}")
    p.add_argument("--client-secret", metavar="SECRET")
    p.add_argument("--token", metavar="JSON", help="token from 'rclone authorize' (machines without a browser)")
    p.add_argument("--name", "--remote", metavar="NAME",
                   help="name of this setup (its rclone remote), to set up the same service more than once "
                        "(default: gdrive or onedrive)")
    p.add_argument("--uninstall", nargs="?", const="", metavar="NAME",
                   help="remove the setup NAME (asks which if not given)")
    p.add_argument("-y", "--yes", action="store_true", help="don't ask, use the defaults")
    p.add_argument("--version", action="version", version=f"rclone-drive {__version__}")
    return p


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["tray"]:
        from .tray import main as tray_main  # needs PyGObject, which only the icon does

        return tray_main(argv[1:])

    opts = parser().parse_args(argv)
    console.assume_yes = opts.yes
    try:
        if os.geteuid() == 0:
            console.die("Run this as your normal user, not root (it uses sudo when needed).")
        if opts.uninstall is not None:
            from . import uninstall

            uninstall.run(opts.uninstall)
        else:
            from . import configure

            configure.run(opts)
    except console.Fatal as e:
        console.error(str(e))
        return 1
    except KeyboardInterrupt:
        print()
        return 130
    return 0
