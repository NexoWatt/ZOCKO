"""Verify the target filesystem, including plugins loaded dynamically by Qt/SDL."""
import json
from xml.etree import ElementTree


def verify_remote(root):
    base = root / "usr/share/zocko/linux"
    for filename in ("remote_pc.py", "remote_ps.py", "remote_play.py", "psn_lookup.py", "ps_pair.py", "retroarch-play.cfg"):
        if not (base / filename).is_file():
            raise ValueError(f"Missing OS integration: {filename}")
    for filename in ("zocko-ps-pair", "styles/libzocko.so"):
        binary = root / "usr/lib/zocko/remote" / filename
        if binary.is_symlink() or not binary.is_file() or not binary.stat().st_mode & 0o111:
            raise ValueError(f"Missing Remote Play component: {filename}")
        header = binary.read_bytes()[:20]
        if (header[:6] != b"\x7fELF\x02\x01" or
                int.from_bytes(header[18:20], "little") != (183 if root.name == "aarch64" else 62)):
            raise ValueError(f"Wrong Remote Play component architecture: {filename}")
    wm = ElementTree.parse(base / "console/openbox.xml")
    fullscreen = {rule.get("class") for rule in wm.findall(".//{*}application")
                  if rule.get("type") == "normal" and rule.findtext("{*}fullscreen") == "yes"}
    if not {"ZockoConsole", "Chiaki", "Moonlight", "com.moonlight_stream.Moonlight"} <= fullscreen:
        raise ValueError("Missing kiosk fullscreen rules for Remote Play")
    apps = json.loads((root / "usr/share/zocko/linux/catalog.json").read_text())["apps"]
    commands = {app["id"]: app["linux"]["commands"] for app in apps
                if app["id"] in ("chiaki", "moonlight")}
    for client in ("chiaki", "moonlight"):
        binary = root / "usr/bin" / client
        if client not in commands.get(client, []) or not binary.is_file() or not binary.stat().st_mode & 0o111:
            raise ValueError(f"{client} unavailable in OS launcher")
    groups = {line.split(":")[0] for line in (root / "etc/group").read_text().splitlines()
              if "zocko" in line.split(":")[-1].split(",")}
    if not {"input", "audio", "video", "render"} <= groups:
        raise ValueError("Missing gamepad, audio or graphics permissions")
    required = [
        "libSDL2-2.0.so.0", "libSDL3.so.0", "libSDL2_ttf-2.0.so.0",
        "qt5/plugins/audio/libqtaudio_alsa.so",
        "qt6/qml/QtQuick/Controls/libqtquickcontrols2plugin.so",
        "qt6/qml/QtQuick/Controls/Material/qmldir",
        "qt6/qml/QtQuick/Layouts/qmldir", "qt6/qml/QtQuick/Window/qmldir",
        "qt6/qml/QtQml/WorkerScript/qmldir",
    ]
    for qt in ("qt5", "qt6"):
        required.extend([qt + "/plugins/platforms/libqxcb.so",
                         qt + "/plugins/xcbglintegrations/libqxcb-egl-integration.so",
                         qt + "/plugins/imageformats/libqsvg.so"])
    if root.name == "x86_64":
        required.extend(["dri/radeonsi_drv_video.so", "dri/iHD_drv_video.so", "dri/i965_drv_video.so"])
    for name in required:
        if not (root / "usr/lib" / name).is_file():
            raise ValueError(f"Missing Remote Play library or plugin: {name}")
    print(root.name, "Remote Play clients, permissions and plugins OK")
