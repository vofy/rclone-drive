"""rclone itself: installing it, its remotes, and the remote control socket of a mount."""

import http.client
import json
import os
import socket
import subprocess

from . import system
from .console import die, info, warn

MIN_VERSION = "1.66.0"  # bisync --resync-mode / --conflict-resolve need this


# ---------------------------------------------------------------- install
def version():
    """The installed version, like "1.76.1", or None."""
    fields = system.output(["rclone", "version"]).split()
    return fields[1].lstrip("v").split("-")[0] if len(fields) > 1 else None


def version_ge(have, need):
    def parts(v):
        return [int(p) for p in v.split(".") if p.isdigit()]

    return parts(have) >= parts(need)


def install(stream):
    """rclone (MIN_VERSION or newer) and, for stream mode, FUSE."""
    if not system.have("rclone"):
        info("Installing rclone")
        system.install_pkgs("rclone")
    current = version()
    if not current or not version_ge(current, MIN_VERSION):
        info(f"Installing the official rclone build ({MIN_VERSION} or newer is needed)")
        for tool in ("curl", "unzip"):
            system.have(tool) or system.install_pkgs(tool)
        system.run("curl -fsSL https://rclone.org/install.sh | sudo bash", shell=True)
        if not system.have("rclone"):
            die("Installing rclone failed.")
    if stream and not (system.have("fusermount3") or system.have("fusermount")):
        info("Installing FUSE")
        system.install_pkgs("fuse3") or system.install_pkgs("fuse") or die("Install FUSE (fuse3) manually")
    synced = system.output(["timedatectl", "show", "-p", "NTPSynchronized", "--value"]).strip()
    if synced and synced != "yes":
        warn("The system clock isn't NTP-synchronized; a wrong clock breaks sign-in and sync. "
             "See 'Clock' in the README.")


# ---------------------------------------------------------------- remotes
def remote_type(remote):
    """The backend of a configured remote, like "drive", or None."""
    for line in system.output(["rclone", "listremotes", "--long"]).splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] == f"{remote}:":
            return fields[1]
    return None


def client_id_of(remote):
    for line in system.output(["rclone", "config", "show", remote]).splitlines():
        if line.startswith("client_id = "):
            return line.removeprefix("client_id = ").strip()
    return ""


def config_file():
    return system.output(["rclone", "config", "file"]).strip().splitlines()[-1]


def setup_remote(setup, client_id="", client_secret="", token=""):
    """Creates the remote, or switches an existing one to a new client ID."""
    provider = setup.provider
    auth = list(provider.create_args)
    if client_id:
        auth += [f"client_id={client_id}", f"client_secret={client_secret}"]
    existing = remote_type(setup.remote)
    quiet = {"stdout": subprocess.DEVNULL}

    if existing:
        if existing != provider.type:
            die(f"Remote '{setup.remote}' is a {existing} remote, not {provider.type}. Pick another --name.")
        if client_id:
            info(f"Switching '{setup.remote}' to your client ID, sign in again in the browser")
            # config_refresh_token=false: sign in once, in reconnect, not twice.
            system.run(["rclone", "config", "update", setup.remote, *auth, "config_refresh_token=false"], **quiet)
            system.run(["rclone", "config", "reconnect", f"{setup.remote}:"])
    elif token:
        system.run(["rclone", "config", "create", setup.remote, provider.type, *auth,
                    f"token={token}", "config_refresh_token=false"], **quiet)
    elif os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        info(f"Sign in to {provider.name} in the browser (if it doesn't open, use the link below)")
        system.run(["rclone", "config", "create", setup.remote, provider.type, *auth, "config_is_local=true"], **quiet)
    else:
        client = f' "{client_id}" "<client secret>"' if client_id else ""
        die(f"There's no browser here for the {provider.name} sign-in. On a computer with one, run\n"
            f"       rclone authorize {provider.type}{client}\n"
            f"and rerun rclone-drive with --token '<the JSON it prints>'.")
    os.chmod(config_file(), 0o600)
    if not system.ok(["rclone", "lsf", "--max-depth", "1", setup.src]):
        die(f"Can't open '{setup.src}'. Check 'rclone lsf {setup.src}'.")


# ---------------------------------------------------------------- remote control
class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=5)
        self.socket_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.socket_path))


RC_ERRORS = (OSError, ValueError, KeyError, http.client.HTTPException)


def rc(socket_path, command, **params):
    """Calls the remote control of a mount (rclone mount --rc --rc-addr unix://PATH).
    Raises one of RC_ERRORS when the mount doesn't answer."""
    conn = _UnixHTTPConnection(socket_path)
    try:
        conn.request("POST", "/" + command, body=json.dumps(params).encode(),
                     headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        body = response.read()
    finally:
        conn.close()
    if response.status != 200:
        raise OSError(f"{command}: HTTP {response.status}")
    return json.loads(body)
