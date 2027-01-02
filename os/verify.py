"""Read back the image, comparing partition contents to the staged build."""
import hashlib,json,os,sys,struct
import subprocess
import slots
from pathlib import Path
from verify_remote import verify_remote
from verify_bluetooth import verify_bluetooth
sys.path.insert(0, str(Path(__file__).resolve().parent / "menu"))
import zocko_games
from pc import kipu_canvas
import aschorbit
from zge.game import runtime as game_runtime


def verify_driver_inventory(src, work, kernel):
    """Check coldplug/hotplug prerequisites and the active slot's manifest."""
    import hardware_manager
    relative = hardware_manager.APK_DB.relative_to("/")
    manifest = src / relative
    expected = hardware_manager.packages(src / "lib/apk/db/installed")
    if (not expected or hardware_manager.packages(manifest) != expected
            or not manifest.stat().st_mode & 0o004 or manifest.is_symlink()):
        raise ValueError(f"{src.name}: inconsistent hardware package list")
    packed = subprocess.check_output(["unsquashfs", "-processors", "1", "-no-wildcards", "-cat",
                                      str(work / "rootfs"), str(relative)])
    if packed != manifest.read_bytes():
        raise ValueError(f"{src.name}: hardware package list missing from the OTA slot")
    for name in ("modules.dep.bin", "modules.alias.bin"):
        if not (kernel / name).stat().st_size:
            raise ValueError(f"{src.name}: missing driver lookup table {name}")
    rules = [line for directory in ("lib", "usr/lib", "etc")
             for rule in (src / directory / "udev/rules.d").glob("*.rules")
             if rule.is_file() and not rule.is_symlink()
             for line in rule.read_text(errors="replace").splitlines()
             if "MODALIAS" in line and not line.lstrip().startswith("#")]
    if not any("kmod load" in line or "modprobe" in line for line in rules):
        raise ValueError(f"{src.name}: no automatic udev driver loading rule")
    print(src.name, "Driver autoload and in-slot hardware package list OK")


def verify_pc_hardware(src, work, kernel):
    """Check the compacted tree and the early modules before releasing a PC image."""
    def module(path):
        return Path(path).name.split(".ko")[0].replace("-", "_")
    builtins = {module(path) for path in (kernel / "modules.builtin").read_text().splitlines()}
    available = builtins.copy()
    for line in (kernel / "modules.dep").read_text().splitlines():
        path, deps = line.split(":")
        if all((kernel / part).is_file() for part in [path, *deps.split()]):
            available.add(module(path))
    required = {"xe", "radeon", "ath12k", "snd_hda_scodec_cs35l41",
                "snd_hda_intel", "snd_hda_codec_hdmi", "snd_hda_codec_intelhdmi",
                "snd_hda_codec_atihdmi", "snd_hda_codec_nvhdmi", "snd_sof_pci", "snd_usb_audio",
                "e1000e", "igc", "r8169", "r8152", "iwlwifi", "ath10k_pci", "xpad", "usbhid"}
    if required - available:
        raise ValueError(f"PC drivers missing after compaction: {sorted(required - available)}")
    early = {module(p).partition("_")[2] for p in (work / "initrd/mods").glob("*.ko") if p.stat().st_size}
    boot = {"vmd", "nvme", "ahci", "mmc_block", "sdhci_acpi", "sdhci_pci", "xhci_pci",
            "rtsx_pci_sdmmc", "rtsx_usb_sdmmc",
            "usb_storage", "uas", "sd_mod", "cec", "mc", "rc_core"}
    if boot - builtins - early:
        raise ValueError(f"PC boot drivers missing: {sorted(boot - builtins - early)}")
    firmware = src / "lib/firmware"
    for pattern in ("intel/sof/*.ri", "intel/sof-tplg/*.tplg", "ath10k/**/firmware*.bin.zst",
                    "intel/iwlwifi/*.ucode.zst", "rtl_nic/*.fw.zst",
                    "iwlwifi-3945-2.ucode.zst", "iwlwifi-4965-2.ucode.zst", "iwlwifi-6000-4.ucode.zst",
                    "ath12k/WCN7850/*/amss.bin.zst", "radeon/*.bin.zst", "cirrus/*.wmfw.zst",
                    "rs9113_wlan_qspi.rps.zst"):
        if not any(p.is_file() and p.stat().st_size for p in firmware.glob(pattern)):
            raise ValueError(f"PC firmware missing after compaction: {pattern}")
    print("x86_64 storage, USB, display audio, SOF and network drivers OK")


def verify_adapters(src, kernel):
    """Check actual USB/PCI game console peripherals on both Alpine targets."""
    drivers = {"xpad", "usbhid", "hid_steam", "snd_usb_audio", "asix", "ax88179_178a",
               "r8152", "r8169", "iwlwifi", "mt7921u", "mt7925u", "rtl8xxxu", "rtl8192cu",
               "rtw88_usb", "rt2800usb", "ath9k_htc", "ath6kl_usb"}
    if src.name == "aarch64":
        drivers.update({"vc4", "v3d", "snd_soc_hdmi_codec", "brcmfmac", "macb", "pwm_fan"})
    def module(path):
        return Path(path).name.split(".ko")[0].replace("-", "_")
    available = {module(p) for p in (kernel / "modules.builtin").read_text().splitlines()}
    for line in (kernel / "modules.dep").read_text().splitlines():
        path, deps = line.split(":")
        if module(path) in drivers and all((kernel / part).is_file() for part in [path, *deps.split()]):
            available.add(module(path))
    if drivers - available:
        raise ValueError(f"{src.name} missing peripheral drivers: {sorted(drivers - available)}")
    for pattern in ("rt2870.bin.zst", "ath9k_htc/htc_9271-*.fw.zst", "ath6k/AR6004/**/*fw*.zst",
                    "rtlwifi/rtl8192cufw*.bin.zst", "rtl_nic/rtl8153*.fw.zst",
                    "rtw88/rtw8822c_fw.bin.zst", "rtw89/rtw8852b_fw*.bin.zst",
                    "mediatek/WIFI_RAM_CODE_MT7961_1.bin.zst", "intel/iwlwifi/*.ucode.zst"):
        if not any(f.is_file() and f.stat().st_size for f in (src / "lib/firmware").glob(pattern)):
            raise ValueError(f"{src.name} missing network firmware: {pattern}")
    print(src.name, "Gamepads, USB audio, Ethernet and wireless adapters OK")


def verify_kipu(src, work):
    """Verify both the staged installer and the exact SquashFS used by the OTA."""
    directory = src / "usr/share/zocko" / zocko_games.FOLDER
    if src.name == "x86_64":
        if os.path.lexists(directory):
            raise ValueError("Das PC-Abbild darf kein vorinstalliertes Spielepaket enthalten.")
        return
    package = zocko_games.PACKAGES["aarch64"]
    path = directory / package.name
    if (src.name != "aarch64" or path.resolve(strict=True) != path.absolute()
            or list(directory.iterdir()) != [path] or not path.is_file()
            or path.stat().st_mode & 0o7777 != 0o444 or path.stat().st_size != package.size):
        raise ValueError("Ungültiges ARM64-Spielepaket im Systemabbild.")

    def check_bytes(stream):
        size = 0
        sha = hashlib.sha256()
        while block := stream.read(512 * 1024):
            size += len(block)
            if size > package.size:
                raise ValueError("Kipu-Paket zu groß.")
            sha.update(block)
        if size != package.size or sha.hexdigest() != package.sha:
            raise ValueError("Kipu-Paket entspricht nicht der freigegebenen Fassung.")

    with path.open("rb") as stream:
        check_bytes(stream)
    command = ["unsquashfs", "-processors", "1", "-no-wildcards", "-cat",
               str(work / "rootfs"), path.relative_to(src).as_posix()]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as reader:
        check_bytes(reader.stdout)
        if reader.wait() != 0:
            raise ValueError("Kipu-Paket im Systembereich konnte nicht gelesen werden.")
    print(package.name, "SHA-256 OK", package.sha)


src,work,image=map(Path,sys.argv[1:])
parts=slots.image_parts(src.name)
assert image.stat().st_size==slots.image_bytes(src.name)
if os.environ.get("ZOCKO_CI_TRIM") == "1":
    # Private merchant and party configurations never belong in the public OS.
    for config in ("zocko-store.json", "zocko-party.json"):
        if os.path.lexists(src/"etc"/config):
            raise ValueError(f"Lokale Konfiguration im öffentlichen Abbild gefunden ({config})")
verify_remote(src)
verify_bluetooth(src)
verify_kipu(src, work)
kipu_canvas.verify(src, work / "rootfs")
game_runtime.verify(src, work / "rootfs")
runtime = src / "opt/zocko-retro"
loader = "ld-linux-aarch64.so.1" if src.name == "aarch64" else "ld-linux-x86-64.so.2"
assert os.readlink(runtime / "ld-app") == "lib/" + loader
assert (runtime / "ld-app").resolve(strict=True) == runtime.resolve() / "lib" / loader
for name in aschorbit.REQUIRED:
    assert (runtime / "lib" / name).is_file(), name
subprocess.run([sys.executable, "-B", Path(__file__).parent / "retro-runtime/check_graphics.py",
                runtime, src.name, "--squashfs", work / "rootfs",
                "--runner", src / game_runtime.INSTALL / "ASCHORBIT"], check=True)
if src.name == "aarch64":
    from zge import driver as zge_driver
    zge_driver.verify(src/"usr/share/zocko/linux")
    from zge.egl import build as egl
    egl.verify(src/"usr/share/zocko/linux")
    from slots import config as clock_config
    assert (work/"boot/config.txt").read_bytes()==clock_config("A")
    assert "ZGE_DRIVER" in (src/"usr/local/bin/zocko-retro").read_text()
else:
    assert not (src/"usr/share/zocko/linux/zge-mesa").exists()
    assert (src/"usr/bin/vainfo").is_file(), "Intel VA-API test utility missing"
    # The AK1 stereo path needs the PCM capabilities and a PulseAudio ALSA sink.
    for dependency in ("usr/bin/amixer", "usr/share/alsa/pcm/hdmi.conf",
                       "usr/share/alsa/cards/HDA-Intel.conf", "usr/lib/pulseaudio/modules/module-alsa-sink.so"):
        assert (src / dependency).is_file(), dependency
assert "LIBINPUT_IGNORE_DEVICE" in (src/"etc/udev/rules.d/74-zocko-usb-pad.rules").read_text()
for module in ("slots.py", "ota.py", "oc_testboot.py", "usb_update.py", "previous-system.json"):
    assert (src/"usr/share/zocko/linux"/module).read_bytes() == (Path(__file__).parent/module).read_bytes(), module
for module in ("start_cover.py", "browser_bar.py", "web_keyboard.py", "browser_input.py", "browser_pad.py", "pad.py", "zge_overlay.py", "wiiled.py", "nintendo.py"):
    assert (src/"usr/lib/zocko"/module).read_bytes() == (Path(__file__).parent/"bin"/module).read_bytes(), module
for module in ("game_sessions.py", "zocko_bluetooth.py", "web_display.py", "web_actions.py", "web_navigation.py", "downloads.py", "transfers.py", "download_progress.py", "emulator_pads.py", "live_pads.py", "pro_recovery.py", "pad_translation.py", "virtual_pad.py", "dolphin_pads.py", "native_pads.py", "player_slots.py", "pad_measure.py", "audio_output.py", "hardware.py", "hardware_manager.py", "device_profile.py", "pc_3d.py", "pc_scene.py", "video_driver.py", "zocko_os.py", "gaming.py", "native_games.py", "zocko_games.py", "ports.py", "game_graphics.py", "retro_graphics.py", "standalone_graphics.py", "steam_requirements.py", "steam_minimum.json", "rom_import.py", "rom_share.py", "rom_delete.py", "rom_inbox.py", "rom_sources.py", "rom_usb.py", "usb_games.py", "measurement_usb.py", "measurement_watch.py", "measurement_copy.py", "n64_session.py", "n64_file.py", "n64_unpack.py", "n64_zip.py", "n64_archive.py", "boost.py", "pc_fan.py", "cloud_boost.py", "cloud_gpu.py", "cloud_memory.py", "link_speed.py", "net_probe.py", "xbox.py", "xbox_disc.py", "stream_router.py", "stream_session.py", "stream_performance.py", "stream_bridge.py", "stream_library.py", "cloud_news.py", "cloud_titles.py", "console_report.py", "luna.json", "xbox_picks.json"):
    assert (src/"usr/share/zocko/linux"/module).read_bytes() == (Path(__file__).parent/"menu"/module).read_bytes()
assert (src/"usr/share/zocko/linux/probe_n64.py").read_bytes() == (Path(__file__).resolve().parents[1]/"nativecores/probe_n64.py").read_bytes()
for file in ("aschorbit.py", "studio_games.py", "game_package.py", "game-publisher.pub", "kardyron.py", "zge_live.py"):
    original = Path(__file__).parent / "menu" / file
    staged = src / "usr/share/zocko/linux" / file
    if file == "game-publisher.pub" and not original.exists():
        assert os.environ.get("ZOCKO_CI_TRIM") != "1", "Öffentlicher Spieleschlüssel fehlt"
        assert not staged.exists()
    else:
        assert staged.read_bytes() == original.read_bytes()
assert (src/"usr/lib/libarchive.so.13").exists()
assert (src/"usr/lib/libseccomp.so.2").exists()
assert (src/"usr/share/zocko/linux/android_boot.py").read_bytes() == (Path(__file__).parent/"android/android_boot.py").read_bytes()
assert (src / "usr/bin/qrencode").is_file()
for helper in ("premium_service.py", "premium_graphics.py", "premium_backup.py", "premium_usb.py",
               "premium_monitor.py", "premium_remote_pro.py", "premium_lan.py", "premium_link.py",
               "premium_online.py", "premium_core.py", "premium_retro_worker.py"):
    assert (src / "usr/share/zocko/linux" / helper).read_bytes() == (Path(__file__).parent / "menu" / helper).read_bytes()
assert 'joypad_autoconfig_dir = "/usr/share/libretro/autoconfig"' in (src/"usr/share/zocko/retroarch.cfg").read_text()
assert (src/'usr/share/zocko/linux/player_slots.py').read_bytes() == (src/'usr/lib/zocko/player_slots.py').read_bytes()
assert (src/'usr/share/zocko/linux/virtual_pad.py').read_bytes() == (src/'usr/lib/zocko/virtual_pad.py').read_bytes()
assert (src/'etc/udev/rules.d/73-zocko-wiiled.rules').read_bytes() == (Path(__file__).parent/'73-zocko-wiiled.rules').read_bytes()
# Check the actual ICDs and kernel drivers, not just the Vulkan loader.
drivers = ("broadcom",) if src.name == "aarch64" else ("intel", "intel_hasvk", "radeon", "nouveau")
icds = {Path(json.loads(manifest.read_text())["ICD"]["library_path"]).name
        for manifest in (src / "usr/share/vulkan/icd.d").glob("*.json")}
for driver in drivers:
    lib = f"libvulkan_{driver}.so"
    assert lib in icds and (src / "usr/lib" / lib).is_file(), lib
assert (src / "sbin/apk").stat().st_mode & 0o111
assert any((src / "etc/apk/keys").glob("*.pub"))
assert (src / "usr/share/zocko/linux/arm_steam.py").read_bytes() == (Path(__file__).parent / "steam/arm_steam.py").read_bytes()
ipc = src / "opt/zocko-steam-ipc"
if src.name == "aarch64":
    assert (src / "usr/bin/bwrap").stat().st_mode & 0o111
    assert "libc6" in json.loads((src / "usr/share/zocko/arm-runtime.json").read_bytes())
    for path in ("bin/lsof", "lib/lsof", "lib/ld-linux-aarch64.so.1"):
        assert (ipc / path).is_file() and (ipc / path).stat().st_mode & 0o7777 == 0o755, path
    assert {"libc.so.6", "liblsof.so.0", "libselinux.so.1", "libtirpc.so.3"} <= {p.name for p in (ipc / "lib").iterdir()}
    for file in (ipc / "lib").iterdir():
        assert not file.is_symlink() and file.is_file()
        with file.open("rb") as stream:
            header = stream.read(20)
        assert header[:6] == b"\x7fELF\x02\x01" and header[18:20] == b"\xb7\x00", file
    assert (src / "opt/zocko-retro/licenses/copyright/lsof").is_file()
else:
    assert not ipc.exists()
for tool in ("glxinfo", "vulkaninfo"):
    assert (src / "usr/bin" / tool).stat().st_mode & 0o111, tool
kernel, = (src / "lib/modules").glob("*-*-*")
modules = {Path(line.partition(":")[0]).name.split(".ko")[0] for index in ("modules.builtin", "modules.dep")
           for line in (kernel / index).read_text().splitlines()}
if src.name == "aarch64":
    for helper in ("pi_start.py", "pi_throttled.py"):
        assert (src / "usr/share/zocko/linux" / helper).read_bytes() == (Path(__file__).parent / helper).read_bytes()
graphics = {"vc4", "v3d", "vcio", "pwm-fan"} if src.name == "aarch64" else {"amdgpu", "i915", "nouveau"}
assert not graphics - modules, graphics - modules
verify_adapters(src, kernel)
verify_driver_inventory(src, work, kernel)
if src.name == "x86_64":
    verify_pc_hardware(src, work, kernel)
    free = slots.PARTS[1][1] * slots.MIB - (work / "rootfs").stat().st_size
    if free <= 0:
        raise ValueError("PC system too large for legacy 1 GiB updates")
    print(f"Legacy PC slot headroom: {free / slots.MIB:.2f} MiB")
    assert any((src / "lib/firmware/nvidia").glob("*/gsp/gsp-*.bin.zst"))
print(src.name, "Graphics tools, DRM and Vulkan ICDs OK", *drivers)
names, ids = json.loads((src/'usr/share/libretro/autoconfig/zocko-index.json').read_text())
assert 'Microsoft X-Box 360 pad' in names and all(pair in ids for pair in ([1118,654],[1356,1476],[1356,2508]))
policy = json.loads((src/"etc/chromium/policies/managed/zocko-downloads.json").read_text())
assert policy["TranslateEnabled"] is False
system_names = (src / "etc/os-release").read_text().splitlines()
assert system_names.count('NAME="GALAXIO OS"') == 1
assert system_names.count(f'PRETTY_NAME="GALAXIO OS {slots.VERSION}"') == 1
assert policy["DownloadDirectory"] == "/home/zocko/ZOCKO/Downloads" and policy["PromptForDownloadLocation"] is False
for asset in ("manifest.json", "worker.js", "transfer.html", "transfer.js"):
    assert (src/"usr/share/zocko/download-keeper"/asset).read_bytes() == (Path(__file__).parent/"menu/download-keeper"/asset).read_bytes()
assert (src/"usr/lib/zocko/web_actions.py").read_bytes() == (src/"usr/share/zocko/linux/web_actions.py").read_bytes()
assert (src/"usr/share/zocko/linux/web_navigation.py").stat().st_mode & 0o111
assert (src/"usr/lib/zocko/web_actions.py").stat().st_mode & 0o111
assert (src/"usr/share/zocko/linux/steam_game.py").read_bytes() == (Path(__file__).parent/"steam/steam_game.py").read_bytes()
host = "org.zocko.steam.json"
assert (src/"etc/chromium/native-messaging-hosts"/host).read_bytes() == (Path(__file__).parent/"web-keyboard"/host).read_bytes()
host = "org.zocko.web.json"
assert (src/"etc/chromium/native-messaging-hosts"/host).read_bytes() == (Path(__file__).parent/"web-keyboard"/host).read_bytes()
for asset in ("manifest.json", "focus.js", "page.js", "worker.js", "navigate.js", "steam.js"):
    assert (src/"usr/share/zocko/web-keyboard"/asset).read_bytes() == (Path(__file__).parent/"web-keyboard"/asset).read_bytes()
host = "org.zocko.keyboard.json"
assert (src/"etc/chromium/native-messaging-hosts"/host).read_bytes() == (Path(__file__).parent/"web-keyboard"/host).read_bytes()
assert (src/"usr/lib/zocko/web_keyboard.py").stat().st_mode & 0o111
for launcher in ("usr/share/zocko/linux/launcher.py", "usr/local/bin/xdg-open"):
    assert "--start-maximized" not in (src/launcher).read_text()
    assert "--load-extension=/usr/share/zocko/download-keeper,/usr/share/zocko/web-keyboard" in (src/launcher).read_text()
menu = (src/"usr/share/zocko/web/index.html").read_text()
assert all(mark in menu for mark in ("os:audio", "audio-test", "audio-select", "osPlayers", "Spielerplätze", "zocko.cartridge.audio.v1"))
assert all(mark in menu for mark in ("os:hardware", "os:benchmark", "os-system", "game-gpu", "data-readiness"))
assert "os:downloads" in menu and "os:ota-usb" in menu and "os:power" in menu
assert 'id="file-preview"' not in menu and "data-menu-ready" in menu
assert "os:boost-cloud" in menu and "os:pad-check" in menu
assert "start_cover.py" in (src / "usr/lib/zocko/kiosk").read_text()
assert (src / "usr/lib/libxcb.so.1").is_file()
assert (src / "usr/lib/libX11-xcb.so.1").is_file()
assert (src / "usr/lib/libxcb-res.so.0").is_file()
for dependency in ('usr/lib/libXtst.so.6', 'usr/lib/libX11.so.6', 'usr/bin/xprop', 'usr/lib/girepository-1.0/Rsvg-2.0.typelib', 'usr/bin/paplay', 'usr/bin/pactl', 'usr/bin/pulseaudio',
                   'usr/bin/feh', 'usr/bin/xsetroot', 'usr/bin/timeout'):
    item = src / dependency
    assert item.is_symlink() or item.is_file(), dependency
assert (src/'usr/share/zocko/splash.png').read_bytes() == (Path(__file__).parent/'pc/splash.png').read_bytes()
for asset in ('boot.py', 'start.wav', 'badge.svg', 'mark.svg', 'type.svg'):
    base = Path(__file__).parent
    source = base.parent/'design' if asset in ('mark.svg', 'type.svg') else base/'intro'
    assert (src/'usr/share/zocko/intro'/asset).read_bytes() == (source/asset).read_bytes(), asset
sys.path.insert(0, str(Path(__file__).parent / "extra-cores"))
from verify_profiles import verify_profiles
verify_profiles(src)
def digest(file,n):
    h=hashlib.sha256()
    while n:
        b=file.read(min(n,1024*1024))
        assert b
        h.update(b)
        n-=len(b)
    return h.hexdigest()
with image.open('rb') as f:
    mbr=f.read(512)
    assert mbr[510:]==b'\x55\xaa'
    f.seek(2047*512)
    assert f.read(32)==(src/'etc/zocko-id').read_bytes()
    if src.name=='x86_64':
        assert any(mbr[:440])
        assert (work/'boot/EFI/BOOT/BOOTX64.EFI').read_bytes()[:2]==b'MZ'
        assert not (work/'boot/ROMs').exists()
        assert (work/'boot/ZOCKO.txt').read_text(encoding="utf-8-sig").startswith(f"GALAXIO OS {slots.VERSION} / PC x86-64\n")
    else:
        assert (work/'boot/ROMs').is_dir()
        assert (work/'boot/A/kernel_2712.img').read_bytes()[56:60]==b'ARM\x64'
        assert b'dtparam=krnbt=on' in (work/'boot/config.txt').read_bytes().splitlines()
        assert (work/'boot/tryboot.txt').read_bytes()==(work/'boot/config.txt').read_bytes()
        assert b'os_prefix=A/' in (work/'boot/config.txt').read_bytes().splitlines()
        for dtb in ('bcm2712-rpi-5-b.dtb','bcm2712-d-rpi-5-b.dtb','bcm2712d0-rpi-5-b.dtb'):
            assert (work/'boot/A'/dtb).read_bytes()==(work/'boot/B'/dtb).read_bytes()
    cursor=parts[0][0]*2048
    for i,name in enumerate(('boot.fat','rootfs',None,'data.ext4')):
        offset,mib,kind=parts[i]
        active,ptype,start,count=struct.unpack_from('<B3xB3xII',mbr,446+16*i)
        assert (active,ptype,start,count)==(0 if i else 128,kind,offset*2048,mib*2048)
        assert start==cursor
        if name is None:
            f.seek(start*512)
            assert f.read(4096)==bytes(4096)
            cursor=start+count
            continue
        p=work/name
        assert 0<p.stat().st_size<=count*512
        if name!='rootfs':assert p.stat().st_size==count*512
        f.seek(start*512)
        with p.open('rb') as original:
            assert digest(f,p.stat().st_size)==digest(original,p.stat().st_size)
        cursor=start+count
        print(name,'OK',start,count)
    assert cursor*512==image.stat().st_size

network=(src/"etc/NetworkManager/NetworkManager.conf").read_text()
for kind,metric in (("ethernet",100),("wifi",600)):
    assert f"match-device=type:{kind}\nipv4.route-metric={metric}\nipv6.route-metric={metric}" in network
pages_project = "GALAXIO" if os.environ.get("GITHUB_REPOSITORY") == "NexoWatt/GALAXIO" else "ZOCKO"
assert f"[connectivity]\nenabled=false\nuri=https://nexowatt.github.io/{pages_project}/net.txt" in network
for item in ("manifest.json","buffer.js"):
    assert (src/"usr/share/zocko/stream-buffer"/item).read_bytes() == (Path(__file__).parent/"stream-buffer"/item).read_bytes()
direct=src/"usr/share/zocko/stream-direct"
for item in ("direct.js","buffer.js"):
    assert (direct/item).read_bytes() == (Path(__file__).parent/"stream-buffer"/item).read_bytes()
scripts=json.loads((src/"usr/share/zocko/stream-buffer/manifest.json").read_text())["content_scripts"]
assert scripts[0]["js"]==["buffer.js"]
scripts[0]["js"]=["direct.js","buffer.js"]
assert json.loads((direct/"manifest.json").read_text())["content_scripts"]==scripts
assert (src/"usr/share/zocko/linux/hdmi_test.py").is_file()
for item in ("worker.js","manifest.json","quality.js","discovery.js"):
    assert (src/"usr/share/zocko/stream-tab"/item).read_bytes() == (Path(__file__).parent/"stream-tab"/item).read_bytes()
for folder, files in (("luna-video", {"manifest.json","video.js","worker.js"}),
                      ("cloud-video", {"manifest.json","video.js"})):
    video=src/"usr/share/zocko"/folder
    assert not video.is_symlink()
    assert {item.name for item in video.iterdir()} == files
    for item in files:
        assert not (video/item).is_symlink()
        assert (video/item).read_bytes() == (Path(__file__).parent/folder/item).read_bytes()
assert (src/"usr/share/zocko/linux/stream_bridge.py").stat().st_mode & 0o111
assert (src/"etc/chromium/native-messaging-hosts/org.zocko.stream.json").read_bytes() == (Path(__file__).parent/"stream-tab/org.zocko.stream.json").read_bytes()
