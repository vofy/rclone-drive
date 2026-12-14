#!/usr/bin/env bash
# Installs (or updates) rclone-drive with uv or pipx, then starts its setup:
#   curl -fsSL https://raw.githubusercontent.com/vofy/rclone-drive/main/install.sh | bash
# Options for rclone-drive go after "bash -s --", e.g. ... | bash -s -- --uninstall gdrive
set -euo pipefail

SOURCE=https://github.com/vofy/rclone-drive/archive/refs/heads/main.tar.gz

install_pipx() {
    if   command -v dnf     >/dev/null; then sudo dnf install -y pipx
    elif command -v apt-get >/dev/null; then sudo apt-get update -qq && sudo apt-get install -y pipx
    elif command -v pacman  >/dev/null; then sudo pacman -S --needed --noconfirm python-pipx
    elif command -v zypper  >/dev/null; then sudo zypper install -y python3-pipx
    else echo "Install uv or pipx, then rerun this." >&2; exit 1
    fi
}

# Wrapped in main() so a partially downloaded script never runs.
main() {
    [[ $EUID -eq 0 ]] && { echo "Run this as your normal user, not root." >&2; exit 1; }
    if command -v uv >/dev/null; then
        uv tool install --force --reinstall --quiet "rclone-drive @ $SOURCE"
    else
        command -v pipx >/dev/null || install_pipx
        pipx install --force "$SOURCE"
    fi
    # Both install to ~/.local/bin, which may not be on PATH yet. rclone-drive's questions
    # need the terminal, not this script's pipe.
    if ( : </dev/tty ) 2>/dev/null; then
        exec "$HOME/.local/bin/rclone-drive" "$@" </dev/tty
    fi
    exec "$HOME/.local/bin/rclone-drive" "$@"
}

main "$@"
