"""Session-local hardware keys. Never boost past 100 percent."""
import os
import re
import subprocess as sp
import sys

SINK = "@DEFAULT_SINK@"


def pactl(*args):
    return sp.check_output(["/usr/bin/pactl", *args], env=dict(os.environ, LC_ALL="C"),
                           stderr=sp.DEVNULL, text=True, timeout=2)


def adjust(action):
    if action == "mute":
        pactl("set-sink-mute", SINK, "toggle")
    elif action in ("up", "down"):
        channels = re.findall(r"(\d+)%", pactl("get-sink-volume", SINK))
        if channels:
            levels = [max(0, min(100, int(v) + (5 if action == "up" else -5))) for v in channels]
            pactl("set-sink-volume", SINK, *(f"{v}%" for v in levels))


if __name__ == "__main__" and len(sys.argv) == 2:
    try:
        adjust(sys.argv[1])
    except (OSError, sp.SubprocessError):
        pass
