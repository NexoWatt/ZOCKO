#!/bin/bash
# Optional pi-gen substage. The normal desktop installer never runs this.
set -euo pipefail
: "${ROOTFS_DIR:?Only run this inside pi-gen}"
[[ "${ROOTFS_DIR}" = /* && "${ROOTFS_DIR}" != / && -f "${ROOTFS_DIR}/etc/os-release" ]]
src="$(dirname "$0")/files"
dst="${ROOTFS_DIR}/opt/zocko"
[[ -f "${src}/web/index.html" && -f "${src}/linux/launcher.py" ]]
install -d -m 755 "${dst}/linux" "${dst}/web" "${ROOTFS_DIR}/usr/share/applications"
install -m 644 "${src}/linux/"{launcher,pcsetup,winegames,heroicgames}.py "${src}/linux/catalog.json" "${dst}/linux/"
cp -R "${src}/web/." "${dst}/web/"
cat > "${ROOTFS_DIR}/usr/share/applications/zocko.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=GALAXIO OS
Exec=/usr/bin/python3 /opt/zocko/linux/launcher.py
Icon=applications-games
Terminal=false
Categories=Game;
DESKTOP

# Optional for handheld images. Does not select a login user or enable automatic login.
if [[ "${ZOCKO_HANDHELD:-0}" == 1 ]]; then
    install -d -m 755 "${ROOTFS_DIR}/etc/xdg/autostart"
    install -m 644 "${ROOTFS_DIR}/usr/share/applications/zocko.desktop" \
        "${ROOTFS_DIR}/etc/xdg/autostart/zocko.desktop"
fi
