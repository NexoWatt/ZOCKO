"""One local console search and one explicit registration. No account cache."""
import os
import re
import socket
import subprocess
import time

import psn_lookup
import remote_ps

HELPER = "/usr/lib/zocko/remote/zocko-ps-pair"
# Discovery values from the bundled client's chiaki/discovery.h.
MODELS = {"PS5": (9302, "00030010"), "PS4": (987, "00020020")}
FAILED = "Kopplung fehlgeschlagen. Prüfe Konsole und PSN-Profil und hole eine neue PIN."
ERRORS = {
    2: "Prüfe die Adresse, die Konto-ID und die achtstellige PIN.",
    4: "Das gespeicherte Konsolenprofil ist belegt oder nicht kompatibel.",
    5: "Das Konsolenprofil konnte nicht gespeichert werden. Prüfe den freien Speicher.",
}


def _model(value):
    if type(value) is not str or value not in MODELS:
        raise ValueError("Bitte PS5 oder PS4 auswählen.")
    return MODELS[value]


def _reply(packet, host, model):
    if len(packet) > 2048:
        return
    try:
        remote_ps.validate_host(host)
        lines = packet.rstrip(b"\x00").decode("utf-8").splitlines()
    except ValueError:
        return
    # A standby console cannot display its registration PIN.
    if not lines or not re.fullmatch(r"HTTP/1[.]1 200(?: .*)?", lines[0]):
        return
    fields = {}
    for line in lines[1:]:
        key, sep, value = line.partition(":")
        if sep:
            fields[key.lower()] = value.strip()
    if (fields.get("device-discovery-protocol-version") != MODELS[model][1]
            or fields.get("host-type", model) != model):
        return
    name = fields.get("host-name", "")
    return {"host": host, "name": name if remote_ps._nickname(name) else model}


def discover(model):
    port, version = _model(model)
    packet = f"SRCH * HTTP/1.1\ndevice-discovery-protocol-version:{version}\n\0".encode("ascii")
    found = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for local in (*range(9303, 9320), 0):
            try:
                sock.bind(("", local))
                break
            except OSError:
                if not local:
                    raise
        # A second local broadcast handles dropped packets. Never scan a subnet.
        for _ in range(2):
            sock.sendto(packet, ("255.255.255.255", port))
            until = time.monotonic() + 0.8
            for _ in range(64):
                left = until - time.monotonic()
                if left <= 0:
                    break
                sock.settimeout(left)
                try:
                    body, (host, _) = sock.recvfrom(2049)
                except socket.timeout:
                    break
                device = _reply(body, host, model)
                if device:
                    found[host] = device
                if len(found) >= 16:
                    break
    return sorted(found.values(), key=lambda item: (item["name"].casefold(), item["host"]))[:16]


def register(data):
    keys = {"action", "generation", "host", "online_id", "account_id", "pin"}
    if (set(data) != keys or any(type(v) is not str for v in data.values())
            or data["action"] != "remote-ps-pair" or bool(data["online_id"]) == bool(data["account_id"])):
        raise ValueError("Gib entweder deinen PSN-Namen oder die Konto-ID ein.")
    model = data["generation"]
    _model(model)
    host = remote_ps.validate_host(data["host"])
    pin = data["pin"]
    if not re.fullmatch(r"[0-9]{8}", pin):
        raise ValueError("Bitte gib die achtstellige PIN deiner Konsole ein.")
    account = (psn_lookup.lookup(data["online_id"]) if data["online_id"]
               else psn_lookup.account_id(data["account_id"]))
    # The PSN name never enters the client. Never put secrets in argv, env or logs.
    request = f"{model}\n{host}\n{account}\n{pin}\n".encode("ascii")
    env = {k: os.environ[k] for k in ("HOME", "XDG_CONFIG_HOME") if k in os.environ}
    try:
        result = subprocess.run([HELPER], input=request, env=env, timeout=15,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ValueError("Die Konsole antwortet nicht. Prüfe das Heimnetz und hole eine neue PIN.") from None
    except OSError:
        raise ValueError("Die Kopplung ist nicht verfügbar. Prüfe das GALAXIO-Update.") from None
    if result.returncode:
        raise ValueError(ERRORS.get(result.returncode, FAILED))
    name = result.stdout.removesuffix(b"\n").decode("utf-8", "replace")
    if not remote_ps._nickname(name) or name not in remote_ps.devices():
        raise ValueError("Konsole gekoppelt, aber das Profil ist noch nicht verfügbar. Öffne Remote erneut.")
    return name
