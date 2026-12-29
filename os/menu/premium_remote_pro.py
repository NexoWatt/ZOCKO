"""One controller-confirmed Wake-on-LAN packet on a directly attached home LAN.

The unprivileged kiosk checks the Premium receipt before calling this module.
Streaming continues to use the normal Remote Play client and session guard.
"""
import fcntl
import ipaddress
import os
import re
import socket
import struct
import threading
import time

import link_speed
import remote_pc

USER = 1000
INVALID = "Bitte die Verknüpfung erneut prüfen."
BAD_MAC = "Gib die zwölf Zeichen der MAC-Adresse der PC-Netzwerkkarte ein."
NO_LAN = "Der PC muss im gleichen lokalen IPv4-Netz sein. Prüfe Adresse und Verbindung."
NOT_READY = "Moonlight ist auf dieser Konsole nicht verfügbar."
LOCK = threading.Lock()
_last = float("-inf")
# Linux interface ioctls and in_pktinfo, shared by the ARM and x86 kiosk.
GET_ADDR, GET_NETMASK = 0x8915, 0x891b
PKTINFO = getattr(socket, "IP_PKTINFO", 8)


def _magic(mac):
    if not re.fullmatch(r"[0-9A-F]{12}", mac):
        raise ValueError(BAD_MAC)
    address = bytes.fromhex(mac)
    if address == bytes(6) or address[0] & 1:
        raise ValueError(BAD_MAC)
    return b"\xff" * 6 + address * 16


def _interface(channel, name):
    request = struct.pack("256s", name.encode("ascii"))

    def get(operation):
        response = fcntl.ioctl(channel.fileno(), operation, request)
        if struct.unpack_from("=H", response, 16)[0] != socket.AF_INET:
            raise OSError()
        return socket.inet_ntoa(response[20:24])

    return ipaddress.IPv4Interface((get(GET_ADDR), get(GET_NETMASK)))


def _link(channel, host):
    """Match only physical network adapters and use their real subnet mask."""
    peer = ipaddress.IPv4Address(host)
    links = []
    for path, wireless in link_speed._adapters(time.monotonic() + 0.4):
        try:
            local = _interface(channel, path.name)
        except (ValueError, OSError):
            continue
        net = local.network
        if peer == local.ip:
            raise ValueError(NO_LAN)
        if (net.prefixlen <= 30 and peer in net
                and peer not in (net.network_address, net.broadcast_address)
                and any(net.subnet_of(private) for private in remote_pc.LAN)):
            links.append((wireless, -net.prefixlen, path.name, local))
    if not links:
        raise ValueError(NO_LAN)
    # Prefer wired LAN. Pin the outgoing datagram to this specific adapter.
    _, _, name, local = min(links)
    return socket.if_nametoindex(name), local


def _wake(host, packet):
    global _last
    with LOCK:
        if time.monotonic() < _last + 10:
            raise ValueError("Bitte warte zehn Sekunden vor dem nächsten Wecksignal.")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as channel:
            channel.settimeout(1)
            index, local = _link(channel, host)
            channel.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            channel.setsockopt(socket.SOL_SOCKET, socket.SO_DONTROUTE, 1)
            info = struct.pack("=I4s4s", index, local.ip.packed, bytes(4))
            target = str(local.network.broadcast_address), 9
            _last = time.monotonic()
            sent = channel.sendmsg([packet], [(socket.IPPROTO_IP, PKTINFO, info)], 0, target)
            if sent != len(packet):
                raise OSError()


def handle(data):
    if (type(data) is not dict or not all(type(v) is str for v in data.values())
            or os.getuid() != USER or os.geteuid() != USER):
        return {"ok": False, "error": INVALID}
    fields = {"action", "host", "mac", "app", "profile"}
    wake = data.get("action") == "wake" and data.get("confirm") == "yes" and set(data) == fields | {"confirm"}
    if not wake and not (data.get("action") == "check" and set(data) == fields):
        return {"ok": False, "error": INVALID}
    try:
        # Delegate all stream target validation to the same allowlist as Moonlight.
        remote_pc.command(dict(action="remote-stream", host=data["host"],
                               app=data["app"], profile=data["profile"]))
        packet = _magic(data["mac"]) if wake or data["mac"] else None
        if not os.access(remote_pc.CLIENT, os.X_OK):
            raise ValueError(NOT_READY)
        if wake:
            _wake(data["host"], packet)
        return {"ok": True, "sent": wake}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    except OSError:
        return {"ok": False, "error": "Wecksignal fehlgeschlagen. Prüfe das Heimnetz."}
