"""Local Chiaki 2.2.0 registration list and direct Remote Play launch arguments."""
from collections import Counter
import ipaddress
import subprocess


CHIAKI = "/usr/bin/chiaki"
PRIVATE = tuple(ipaddress.IPv4Network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
UNAVAILABLE = "Die Liste der gekoppelten Konsolen ist nicht verfügbar. Bitte erneut versuchen."
UNKNOWN = "Bitte die Konsole zuerst in GALAXIO koppeln und einen eindeutigen Konsolennamen wählen."
INVALID_IP = "Bitte die private IPv4-Adresse deiner PlayStation im Heimnetz eingeben."


def _nickname(name):
    # Chiaki's registered host has a 32-byte nickname including the NUL.
    # Qt also parses options in QApplication before its command-line parser.
    return (type(name) is str and 0 < len(name) <= 31 and name[0].isalnum()
            and name[-1] not in " ." and all(ch.isalnum() or ch in " ._-" for ch in name)
            and len(name.encode("utf-8")) <= 31)


def devices():
    """Ask Chiaki for nicknames only. No discovery, profile parsing or key handling."""
    try:
        result = subprocess.run([CHIAKI, "list"], shell=False, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=8, check=True)
    except (OSError, subprocess.SubprocessError):
        raise ValueError(UNAVAILABLE) from None
    if len(result.stdout) > 16384:
        raise ValueError(UNAVAILABLE)
    names = []
    for line in result.stdout.split(b"\n"):
        # gui/src/main.cpp emits exactly "Host: %s \n" for registered hosts.
        if line.startswith(b"Host: ") and line.endswith(b" "):
            name = line[6:-1].decode("utf-8", "replace")
            if _nickname(name):
                names.append(name)
    # Chiaki would silently use the first matching registration.
    counts = Counter(name.casefold() for name in names)
    return [name for name in names if counts[name.casefold()] == 1]


def validate_host(host):
    if type(host) is not str or not 7 <= len(host) <= 15:
        raise ValueError(INVALID_IP)
    try:
        address = ipaddress.IPv4Address(host)
    except ValueError:
        raise ValueError(INVALID_IP) from None
    if (str(address) != host or not any(address in network for network in PRIVATE)
            or address.packed[-1] in (0, 255)):
        raise ValueError(INVALID_IP)
    return host


def _arguments(name, host):
    if not _nickname(name):
        raise ValueError(UNKNOWN)
    validate_host(host)
    # Chiaki treats everything after "stream" as positional arguments.
    return [CHIAKI, "--fullscreen", "stream", name, host]


def matches(argv, name, host):
    """Compare with the already launched process without starting another Qt client."""
    return argv == _arguments(name, host)


def command(name, host):
    """Re-check registration at every launch, even after saving a profile."""
    argv = _arguments(name, host)
    if name not in devices():
        raise ValueError(UNKNOWN)
    return argv
