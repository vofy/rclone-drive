"""Running commands and installing packages."""

import shutil
import subprocess


def have(command):
    return shutil.which(command) is not None


def run(args, *, quiet=False, **kwargs):
    """Runs a command and returns its CompletedProcess; quiet hides its output."""
    if quiet:
        kwargs.setdefault("stdout", subprocess.DEVNULL)
        kwargs.setdefault("stderr", subprocess.DEVNULL)
    return subprocess.run(args, check=False, **kwargs)


def ok(args):
    """Whether a command succeeds; its output is hidden."""
    try:
        return run(args, quiet=True).returncode == 0
    except OSError:
        return False


def output(args):
    """What a command prints, or "" when it fails."""
    try:
        result = run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except OSError:
        return ""
    return result.stdout if result.returncode == 0 else ""


def package_manager():
    return next((pm for pm in ("dnf", "apt-get", "pacman", "zypper") if have(pm)), None)


def install_pkgs(*packages):
    commands = {
        "dnf": [["sudo", "dnf", "install", "-y", *packages]],
        "apt-get": [["sudo", "apt-get", "update", "-qq"], ["sudo", "apt-get", "install", "-y", *packages]],
        "pacman": [["sudo", "pacman", "-S", "--needed", "--noconfirm", *packages]],
        "zypper": [["sudo", "zypper", "install", "-y", *packages]],
    }.get(package_manager())
    return bool(commands) and all(run(command).returncode == 0 for command in commands)


def install_pkg(dnf, apt, pacman, zypper):
    """Installs one package that each package manager names differently."""
    name = {"dnf": dnf, "apt-get": apt, "pacman": pacman, "zypper": zypper}.get(package_manager())
    return bool(name) and install_pkgs(name)
