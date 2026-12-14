"""systemd user units: writing them and running systemctl --user."""

from . import paths, system
from .console import info


def unit_path(unit):
    return paths.UNIT_DIR / unit


def systemctl(*args, quiet=True):
    """Whether systemctl --user ARGS succeeds."""
    if quiet:
        return system.ok(["systemctl", "--user", *args])
    return system.run(["systemctl", "--user", *args]).returncode == 0


def unit_args(args):
    """Flags for an ExecStart line: one flag (with its value) per continuation line, values with
    spaces quoted."""
    text = ""
    for arg in map(str, args):
        if " " in arg:
            arg = f'"{arg}"'
        text += f" \\\n    {arg}" if arg.startswith("-") else f" {arg}"
    return text


def write(unit, text):
    """Writes a unit; returns whether it changed."""
    path = unit_path(unit)
    if path.exists() and path.read_text() == text:
        return False
    info(f"Writing {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return True


def remove(*units):
    """Stops, disables and deletes units; one at a time, since systemctl gives up on all of
    them when one doesn't exist."""
    for unit in units:
        systemctl("disable", "--now", unit) or systemctl("stop", unit)
        unit_path(unit).unlink(missing_ok=True)


def reload():
    systemctl("daemon-reload")
