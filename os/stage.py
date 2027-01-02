#!/usr/bin/env python3
"""Populate the immutable filesystem. Only touches paths in the target tree."""
import slots
from menu import emulator_pads
from zge.game import runtime as game_runtime
import hashlib, json, os, re, shutil, subprocess as sp, sys
import http.client
import tempfile
import time
from pathlib import Path
src=Path(__file__).resolve().parent
repo=src.parent
sys.path.insert(0, str(src / "menu"))
import zocko_games
from pc import kipu_canvas


def stage_kipu(root):
    """Keep the original offline installer in the Pi system slot, never in user data."""
    directory = root / "usr/share/zocko" / zocko_games.FOLDER
    if directory.resolve() != directory or directory.exists():
        raise ValueError(f"Unerwarteter Spieleordner im Systemabbild: {directory}")
    if root.name == "x86_64":
        return  # The PC slot has less headroom. It uses the Store instead.
    if (root.name != "aarch64" or zocko_games.FREE_HOST != "raw.githubusercontent.com"
            or not zocko_games._published()):
        raise ValueError("Keine freigegebene ARM64-Paketquelle für Kipu & Taro.")
    package = zocko_games.PACKAGES["aarch64"]
    if package.name != f"{zocko_games.PREFIX}-ARM64.zip":
        raise ValueError("Unerwarteter Dateiname für Kipu & Taro.")
    directory.mkdir(mode=0o755)
    target = directory / package.name
    # Consume the same immutable URL as the Store. Do not unpack or run the ZIP.
    for attempt in range(3):
        digest = hashlib.sha256()
        size = 0
        try:
            with tempfile.TemporaryDirectory(dir=directory) as tmp:
                temporary = Path(tmp) / package.name
                with zocko_games._cloud(package) as response, temporary.open("xb") as stream:
                    while block := response.read(512 * 1024):
                        size += len(block)
                        if size > package.size:
                            raise ValueError("Kipu-Paket überschreitet die freigegebene Größe.")
                        digest.update(block)
                        stream.write(block)
                if size != package.size or digest.hexdigest() != package.sha:
                    raise ValueError("Größe oder SHA-256 des Kipu-Pakets stimmt nicht.")
                temporary.chmod(0o444)
                temporary.replace(target)
            return
        except (OSError, http.client.HTTPException, zocko_games.InvalidPackage) as exc:
            if attempt == 2:
                raise RuntimeError(f"Kipu-Download fehlgeschlagen: {package.name}") from exc
            time.sleep(2 ** attempt)


root=Path(sys.argv[1]).resolve()
arch=root.name
assert root!=Path('/') and arch in ('x86_64','aarch64') and (root/'bin/busybox').is_file()
def write(name,text,mode=0o644):
    p=root/name
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.is_symlink():p.unlink()
    p.write_text(text)
    p.chmod(mode)
def symlink(name,target):
    p=root/name
    if p.is_symlink():p.unlink()
    if not p.exists():p.symlink_to(target)
for name in 'home/zocko data media/zocko run dev proc sys var tmp etc/NetworkManager/system-connections etc/X11/xorg.conf.d usr/lib/zocko usr/local/bin usr/share/zocko/web usr/share/zocko/linux/console'.split():
    (root/name).mkdir(exist_ok=True,parents=True)
for path in (root/'etc/busybox-paths.d/busybox').read_text().splitlines():
    p=root/path.lstrip('/')
    if p.is_symlink() or p.exists(): continue
    p.parent.mkdir(exist_ok=True,parents=True)
    p.symlink_to('/bin/busybox')
for group,user,gid in [('messagebus','messagebus',102),('pulse','pulse',103),('zocko','zocko',1000)]:
    groupfile=root/'etc/group'
    if not re.search(f'^{group}:',groupfile.read_text(),re.M):
        assert f':{gid}:' not in groupfile.read_text()
        with groupfile.open('a') as f:f.write(f'{group}:x:{gid}:\n')
        with (root/'etc/passwd').open('a') as f:f.write(f'{user}:x:{gid}:{gid}:{user}:'+('/home/zocko' if user=='zocko' else '/var/empty')+':/sbin/nologin\n')
        with (root/'etc/shadow').open('a') as f:f.write(f'{user}:!:0:0:99999:7:::\n')
lines=[]
for line in (root/'etc/group').read_text().splitlines():
    if line.split(':')[0] in ['video','audio','input','render'] and not 'zocko' in line:
        line+=('' if line.endswith(':') else ',')+'zocko'
    lines.append(line)
write('etc/group','\n'.join(lines)+'\n')
write('etc/shadow',re.sub(r'^root:[^:]*:', 'root:!:',(root/'etc/shadow').read_text(),flags=re.M),0o600)
write('etc/zocko-id',slots.marker(arch))
if arch=='aarch64':write('etc/pi5','5\n')
write('etc/motd','GALAXIO OS\n')
# Keep Alpine's technical ID, version and package metadata. Do not follow an
# absolute os-release symlink into the build host when staging either image.
release = root / 'etc/os-release'
if release.is_symlink() or not release.exists():
    release = root / 'usr/lib/os-release'
metadata = release.read_text() if not release.is_symlink() and release.is_file() else 'ID=alpine\n'
write('etc/os-release', f'NAME="GALAXIO OS"\nPRETTY_NAME="GALAXIO OS {slots.VERSION}"\n' +
      ''.join(line for line in metadata.splitlines(keepends=True)
              if not line.startswith(('NAME=', 'PRETTY_NAME='))))
write('etc/hostname','zocko\n')
# Save to the writable ext4 profile on the boot medium, not /tmp or boot FAT.
write('etc/chromium/policies/managed/zocko-downloads.json',
      '{"TranslateEnabled":false,"PromptForDownloadLocation":false,"DownloadDirectory":"/home/zocko/ZOCKO/Downloads"}\n')
write('etc/hosts','127.0.0.1 localhost zocko\n::1 localhost zocko\n')
write('etc/resolv.conf','')
write('etc/timezone','Europe/Berlin\n')
symlink('etc/localtime','../usr/share/zoneinfo/Europe/Berlin')
write('etc/inittab','''::sysinit:/usr/lib/zocko/setup
::respawn:/usr/lib/zocko/bluetooth
::respawn:/usr/bin/python3 -I -B /usr/share/zocko/linux/zocko_os.py
::respawn:/usr/lib/zocko/display
::ctrlaltdel:/sbin/reboot
::shutdown:/usr/lib/zocko/shutdown
''')
pages_project = "GALAXIO" if os.environ.get("GITHUB_REPOSITORY") == "NexoWatt/GALAXIO" else "ZOCKO"
write('etc/NetworkManager/NetworkManager.conf',f'''[main]
plugins=keyfile
dhcp=internal
rc-manager=file
auth-polkit=root-only

[connection-zocko-lan]
match-device=type:ethernet
ipv4.route-metric=100
ipv6.route-metric=100

[connection-zocko-wifi]
match-device=type:wifi
ipv4.route-metric=600
ipv6.route-metric=600

[device-zocko-lan]
match-device=type:ethernet
carrier-wait-timeout=2000

[connectivity]
enabled=false
uri=https://nexowatt.github.io/{pages_project}/net.txt
interval=20
timeout=5
response=NetworkManager is online

[device]
wifi.backend=wpa_supplicant
''')
# No systemd/OpenRC or BlueZ simple-agent. The menu registers Agent1 on the
# system bus. Bound the bondable window even if the menu exits mid-pairing.
# Shorter BR/EDR page scans for pads that initiate the connection. BlueZ
# checks adapter support. setup enables it on x86 after checking for a battery.
write('etc/bluetooth/main.conf',f'''[General]
Name=GALAXIO OS
FastConnectable={'true' if arch == 'aarch64' else 'false'}
AlwaysPairable=false
PairableTimeout=60
DiscoverableTimeout=60
JustWorksRepairing=never

[Policy]
AutoEnable=true
''')
write('etc/bluetooth/input.conf','''[General]
UserspaceHID=true
ClassicBondedOnly=true
LEAutoSecurity=true
''')
write('etc/X11/xorg.conf.d/10-console.conf','''Section "ServerFlags"
 Option "DontVTSwitch" "true"
 Option "DontZap" "true"
 Option "BlankTime" "0"
 Option "StandbyTime" "0"
 Option "SuspendTime" "0"
 Option "OffTime" "0"
EndSection
Section "InputClass"
 Identifier "ZOCKO keyboard"
 MatchIsKeyboard "yes"
 Option "XkbLayout" "de"
EndSection
''')
# Each controller has its own event nodes. Never alias different Wii
# Remotes/extensions to a shared /dev/input path. Keep IR, accelerometer
# and Motion Plus sensors separate from the actual buttons and sticks.
# Keep the Remote available to RetroArch as a joystick. Xorg ignores
# its keys, and nintendo.py controls menu input only for player one.
write('etc/udev/rules.d/73-zocko-wiiled.rules',(src/'73-zocko-wiiled.rules').read_text())
write('usr/lib/zocko/player_slots.py',(src/'menu/player_slots.py').read_text())
write('usr/lib/zocko/virtual_pad.py',(src/'menu/virtual_pad.py').read_text())
write('etc/udev/rules.d/72-zocko.rules','''KERNEL=="uinput", SUBSYSTEM=="misc", GROUP="input", MODE="0660"
SUBSYSTEM=="input", KERNEL=="event[0-9]*", ATTRS{id/bustype}=="0005", ATTRS{id/vendor}=="057e", ATTRS{id/product}=="200[67]", ATTRS{name}!="* (IMU)", ENV{ID_INPUT_JOYSTICK}="", GROUP="input", MODE="0660"
# hid-nintendo's main Pro interface feeds a separate standard pad per device.
# Leave IMU and hidraw alone. Do not list the grabbed source as a second pad.
SUBSYSTEM=="input", KERNELS=="000[35]:057E:2009.*", DRIVERS=="nintendo", ENV{.ZOCKO_PRO}="1"
ENV{.ZOCKO_PRO}=="1", KERNEL=="event[0-9]*|js[0-9]*", ATTRS{name}!="* (IMU)", ENV{ID_INPUT_JOYSTICK}="", GROUP="input", MODE="0660"
SUBSYSTEM=="input", KERNEL=="event[0-9]*", ATTRS{id/bustype}=="0005", ATTRS{id/vendor}=="057e", ATTRS{id/product}=="0306|0330", ATTRS{name}=="Nintendo Wii Remote|Nintendo Wii Remote TR", GROUP="input", MODE="0660", ENV{ID_INPUT_JOYSTICK}="1", ENV{ID_INPUT_KEYBOARD}="", ENV{ID_INPUT_KEY}="", ENV{LIBINPUT_IGNORE_DEVICE}="1"
SUBSYSTEM=="input", KERNEL=="event[0-9]*", ATTRS{id/bustype}=="0005", ATTRS{id/vendor}=="057e", ATTRS{id/product}=="0306|0330", ATTRS{name}=="Nintendo Wii Remote Nunchuk|Nintendo Wii Remote Classic Controller|Nintendo Wii Remote Pro Controller", ENV{ID_INPUT_JOYSTICK}="1"
SUBSYSTEM=="input", ENV{ID_INPUT_JOYSTICK}=="1", GROUP="input", MODE="0660"
# Dolphin HIDAPI for generic Wii Remote / DolphinBar interfaces only.
# Do not let it compete with the Linux wiimote driver for an attached pad.
SUBSYSTEM=="hidraw", KERNEL=="hidraw[0-9]*", KERNELS=="000[35]:057E:0306.*", DRIVERS=="hid-generic", GROUP="input", MODE="0660"
SUBSYSTEM=="hidraw", KERNEL=="hidraw[0-9]*", KERNELS=="000[35]:057E:0330.*", DRIVERS=="hid-generic", GROUP="input", MODE="0660"
''')
# hid-playstation exposes a separate pointer alongside the gamepad. Keep
# those events and mixed joystick nodes out of Xorg's libinput path only.
# Chromium and emulators still see the evdev devices and joystick tags.
write('etc/udev/rules.d/74-zocko-usb-pad.rules','''# Bluetooth DS4: only the separate hid-playstation touchpad pointer.
SUBSYSTEM=="input", KERNEL=="event[0-9]*", ATTRS{id/bustype}=="0005", ATTRS{id/vendor}=="054c", ATTRS{id/product}=="05c4|09cc", ATTRS{name}=="* Touchpad", ENV{LIBINPUT_IGNORE_DEVICE}="1"
# Wired DualShock 4, DualSense and DualSense Edge
SUBSYSTEM=="input", KERNEL=="event[0-9]*", ATTRS{id/bustype}=="0003", ATTRS{id/vendor}=="054c", ATTRS{id/product}=="05c4|09cc|0ce6|0df2", GOTO="zocko_usb_pad"
# Wired Xbox 360, One, Elite and Series controllers
SUBSYSTEM=="input", KERNEL=="event[0-9]*", ATTRS{id/bustype}=="0003", ATTRS{id/vendor}=="045e", ATTRS{id/product}=="028e|028f|02d1|02dd|02e3|02ea|0b00|0b12", GOTO="zocko_usb_pad"
GOTO="zocko_usb_pad_end"
LABEL="zocko_usb_pad"
ENV{ID_INPUT_ACCELEROMETER}=="1", GOTO="zocko_usb_pad_end"
ATTRS{name}=="* Touchpad", ENV{LIBINPUT_IGNORE_DEVICE}="1"
ENV{ID_INPUT_TOUCHPAD}=="1", ENV{LIBINPUT_IGNORE_DEVICE}="1"
ENV{ID_INPUT_MOUSE}=="1", ENV{LIBINPUT_IGNORE_DEVICE}="1"
ENV{ID_INPUT_JOYSTICK}=="1", ENV{LIBINPUT_IGNORE_DEVICE}="1"
LABEL="zocko_usb_pad_end"
''')
emulator_pads.build_index(root/'usr/share/libretro/autoconfig')
write('usr/share/zocko/retroarch.cfg','''video_fullscreen = "true"
pause_nonactive = "true"
video_windowed_fullscreen = "true"
video_driver = "gl"
audio_driver = "pulse"
input_driver = "x"
input_joypad_driver = "udev"
input_autodetect_enable = "true"
joypad_autoconfig_dir = "/usr/share/libretro/autoconfig"
menu_driver = "rgui"
menu_show_start_screen = "false"
config_save_on_exit = "false"
quit_press_twice = "false"
system_directory = "/media/zocko/BIOS"
''')
for item in ['setup','bluetooth','display','kiosk','start_cover.py','shutdown','pad.py','zge_overlay.py','nintendo.py','wiiled.py','browser_bar.py','web_keyboard.py','browser_input.py','browser_pad.py','zocko','xdg-open']:
    write(('usr/local/bin/' if item in ('zocko','xdg-open') else 'usr/lib/zocko/')+item,(src/'bin'/item).read_text(),0o755)
for item in ['manifest.json','buffer.js']:
    write('usr/share/zocko/stream-buffer/'+item,(src/'stream-buffer'/item).read_text())
# Separate extension directories keep the default free of any WebRTC hook.
direct=json.loads((src/'stream-buffer/manifest.json').read_text())
direct.update(name='GALAXIO OS Stream · Direkt',description='Kleines Pufferziel für stabiles WebRTC-Spielvideo.')
direct['content_scripts'][0]['js']=['direct.js','buffer.js']
write('usr/share/zocko/stream-direct/manifest.json',json.dumps(direct))
for item in ['direct.js','buffer.js']:
    write('usr/share/zocko/stream-direct/'+item,(src/'stream-buffer'/item).read_text())
for item in ['manifest.json','worker.js','quality.js','discovery.js']:
    write('usr/share/zocko/stream-tab/'+item,(src/'stream-tab'/item).read_text())
# The PC image also serves Steam Deck. The router selects eligible devices.
for folder, files in (('luna-video', ('manifest.json','video.js','worker.js')),
                      ('cloud-video', ('manifest.json','video.js'))):
    for item in files:
        write('usr/share/zocko/'+folder+'/'+item,(src/folder/item).read_text())
write('etc/chromium/native-messaging-hosts/org.zocko.stream.json',
      (src/'stream-tab/org.zocko.stream.json').read_text())
write('usr/lib/zocko/web_actions.py',(src/'menu/web_actions.py').read_text(),0o755)
write('etc/chromium/native-messaging-hosts/org.zocko.steam.json',
      (src/'web-keyboard/org.zocko.steam.json').read_text())
write('etc/chromium/native-messaging-hosts/org.zocko.web.json',
      (src/'web-keyboard/org.zocko.web.json').read_text())
for item in ['manifest.json','focus.js','page.js','worker.js','navigate.js','steam.js']:
    write('usr/share/zocko/web-keyboard/'+item,(src/'web-keyboard'/item).read_text())
write('etc/chromium/native-messaging-hosts/org.zocko.keyboard.json',
      (src/'web-keyboard/org.zocko.keyboard.json').read_text())
if arch=='x86_64':
    sp.run([sys.executable,'-B',str(src/'steam/stage.py'),str(root)],check=True)
base=root/'usr/share/zocko'
stage_kipu(root)
kipu_canvas.stage(root)
game_runtime.stage(root)
if arch=='aarch64':
    from zge import driver
    driver.stage(base/'linux')
    from zge.egl import build as egl
    egl.stage(base/'linux')
    shutil.copyfile(src/'pi_start.py',base/'linux/pi_start.py')
    shutil.copyfile(src/'pi_throttled.py',base/'linux/pi_throttled.py')
for name in ['slots.py','ota.py', 'oc_testboot.py','usb_update.py','previous-system.json']:
    shutil.copyfile(src/name,base/'linux'/name)
shutil.copyfile(repo/'linux/update-public.pem',base/'linux/update-public.pem')
for name in ['web/index.html','web/starter.zip','linux/launcher.py','linux/winegames.py','linux/heroicgames.py','linux/pcsetup.py','linux/catalog.json','linux/console/session.py','linux/console/openbox.xml','LICENSE']:
    shutil.copyfile(repo/name,base/name)
# Kiosk-only rules. The desktop packages keep their window manager defaults.
wm=base/'linux/console/openbox.xml'
assert wm.read_text().count('</openbox_config>')==1
wm.write_text(wm.read_text().replace('</openbox_config>',
              (src/'menu/remote-windows.xml').read_text()+'</openbox_config>'))
shutil.copyfile(src/'pc/splash.png',base/'splash.png')
(base/'intro').mkdir(exist_ok=True)
for asset in ('boot.py', 'start.wav', 'badge.svg'):
    shutil.copyfile(src/'intro'/asset, base/'intro'/asset)
for asset in ('mark.svg', 'type.svg'):
    shutil.copyfile(repo/'design'/asset, base/'intro'/asset)
# The OS uses /usr/local/bin for launchers. Avoid the Debian-only path.
p=base/'linux/console/session.py'
p.write_text(p.read_text().replace('monotonic() + 12','monotonic() + 40').replace('"/usr/bin/zocko"','"/usr/local/bin/zocko"').replace('"/usr/bin/touch"','"/bin/touch"').replace('"/usr/bin/touch ','"/bin/touch '))
sp.run([sys.executable,'-B',str(src/'menu/install.py'),str(base)],check=True)
sp.run([sys.executable,'-B',str(src/'menu/ports.py'),'--bundle',str(base/'linux')],check=True)
if arch=='x86_64':sp.run([sys.executable,'-B',str(src/'steam/controls.py'),str(base)],check=True)
p=base/'linux/launcher.py'
p.write_text(p.read_text().replace('"--disable-session-crashed-bubble",','"--disable-session-crashed-bubble", "--hide-crash-restore-bubble", "--disable-background-networking", "--disk-cache-size=67108864",'))
# No shared browser profiles, desktop shell, login, package installation or remote administration.
for f in root.rglob('*'):
    if not f.is_symlink() and f.is_file() and (f.stat().st_mode&0o6000):
        f.chmod(f.stat().st_mode&0o0777)
