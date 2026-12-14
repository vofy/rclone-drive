"""Terminal output and questions.

Questions read /dev/tty, so they work when rclone-drive's stdin is a pipe (curl | bash).
"""

import getpass
import sys

assume_yes = False  # -y: ask nothing, take the defaults


class Fatal(Exception):
    """An error that ends rclone-drive with its message."""


def info(message):
    print(f"\033[1;34m==>\033[0m {message}", flush=True)


def warn(message):
    print(f"\033[1;33mWarning:\033[0m {message}", file=sys.stderr, flush=True)


def error(message):
    print(f"\033[1;31mError:\033[0m {message}", file=sys.stderr, flush=True)


def die(message):
    raise Fatal(message)


def can_ask():
    if assume_yes:
        return False
    try:
        with open("/dev/tty"):
            return True
    except OSError:
        return False


def prompt(text):
    """One line typed at the terminal."""
    with open("/dev/tty", "r+") as tty:
        tty.write(text)
        tty.flush()
        return tty.readline().strip()


def ask(question, default=""):
    """The answer to question, or default when it's empty or nothing can be asked."""
    if not can_ask():
        return default
    return prompt(f"{question} [{default}]: " if default else f"{question}: ") or default


def ask_secret(question):
    return getpass.getpass(f"{question}: ")  # reads /dev/tty, doesn't echo


def confirm(question, default=True):
    if not can_ask():
        return default
    answer = prompt(f"{question} [{'Y/n' if default else 'y/N'}] ").lower()
    return not answer.startswith("n") if default else answer.startswith("y")
