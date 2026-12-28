"""Build local PC commands for the Moonlight Qt client verified by os/verify_remote.py."""
from ipaddress import IPv4Address, IPv4Network


CLIENT = "/usr/bin/moonlight"
LAN = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
INVALID = "Unbekannter Moonlight-Auftrag."
BAD_HOST = "Bitte die lokale IPv4-Adresse deines Spiele-PCs eingeben."
BAD_APP = "Bitte den in Sunshine angezeigten Programmnamen eingeben (bis 96 Zeichen)."


def _host(value):
    # Explicit RFC 1918 addresses only. Never resolve a name supplied by the UI.
    if not isinstance(value, str) or not 7 <= len(value) <= 15:
        raise ValueError(BAD_HOST)
    try:
        address = IPv4Address(value)
    except ValueError:
        raise ValueError(BAD_HOST) from None
    if (str(address) != value or not any(address in net for net in LAN)
            or address.packed[-1] in (0, 255)):
        raise ValueError(BAD_HOST)
    return value


def _app(value):
    # Match the displayed name, never a command, URL, path or Qt option.
    if (not isinstance(value, str) or not 1 <= len(value) <= 96 or value != value.strip()
            or not any(c.isalnum() for c in value) or value.startswith("-")
            or not all(c.isalnum() or c in " .,:_-'’–—!+&()[]®™" for c in value)):
        raise ValueError(BAD_APP)
    return value


def command(data):
    """Return argv only. The kiosk owns process lifetime and update locking."""
    if type(data) is not dict:
        raise ValueError(INVALID)
    if data.get("action") == "remote-pair" and set(data) == {"action", "host"}:
        # Moonlight generates and displays the PIN. Never put it in argv or the API.
        return [CLIENT, "pair", _host(data["host"])]
    if (data.get("action") != "remote-stream" or set(data) != {"action", "host", "app", "profile"}
            or data["profile"] not in ("auto", "eco")):
        raise ValueError(INVALID)
    # Moonlight Qt v6.2.0 app/cli/commandlineparser.cpp. Preserve local shortcuts
    # and keep the game running on the PC if the user disconnects the stream.
    args = [CLIENT, "stream", _host(data["host"]), _app(data["app"]),
            "--display-mode", "fullscreen", "--video-codec", "auto", "--video-decoder", "auto",
            "--capture-system-keys", "never", "--no-background-gamepad", "--mute-on-focus-loss",
            "--no-quit-after", "--no-game-optimization"]
    if data["profile"] == "eco":
        # Keep hardware decoding available. In SDR Moonlight prefers H.264
        # for software decoding when HEVC and AV1 have no hardware support.
        args += ["--720", "--fps", "30", "--bitrate", "5000", "--no-hdr", "--no-yuv444"]
    return args
