#!/usr/bin/env bash
# SystemRescue 13.04 (amd64), exclusively for the German AK1 offline installer.
# Stream the matching live root through squashfs-tools 4.6.1 without mounting
# anything. No edits to kernel, storage drivers, GPU firmware, license texts,
# the signed OS image, the boot checks or any installer executables.
set -euo pipefail
export LC_ALL=C TZ=UTC
unset SOURCE_DATE_EPOCH
iso=${1:?Usage: slim.sh systemrescue-13.04-amd64.iso target-directory}
out=${2:?Missing target directory}
mkdir -p "$out"
test ! -e "$out/airootfs.sfs"
# The offset below is specific to this official, prevalidated ISO.
printf '%s  %s\n' 0bceef177de6a39b7088a2625ab9100b953470d02948a03fe81f5ee9dba68938 "$iso" | sha256sum --check
skip=(
  opt/firefox-esr
  usr/lib/firmware/{intel/iwlwifi,ath10k,ath11k,ath12k,ath9k_htc,brcm,cypress,mediatek/mt7996,mediatek/mt7925,mediatek/mt7927,mrvl,qca,rtlwifi,rtw88,rtw89}
  usr/lib/{qt6,qt5,gtk-3.0,gtk-4.0,xfce4,glycin-loaders,gstreamer-1.0,grub,gir-1.0,girepository-1.0,tcl8.6,tk8.6,cmake,git-core,ruby,perl5}
  usr/lib/'libQt*' usr/lib/'libgtk*' usr/lib/'libtk8*' usr/lib/'libtcl8*' usr/lib/'libruby*' usr/lib/'libtorrent*'
  usr/share/{icons,fonts,man,nmap,info,gtk-4.0,gtk-3.0,vim,geany,perl5,zsh,groff,backgrounds,grub,hardinfo2,xfce4,drbl,sounds,bash-completion,qt6}
  usr/bin/{rclone,sq,stress-ng,gtk4-rendernode-tool,yay-real,keepassxc,keepassxc-cli,qtpass,rsvg-convert,vim,git,qmake,nmap,age,age-inspect,age-keygen,age-plugin-batchpass,ld.gold,gsmartcontrol,qemu-storage-daemon,qemu-img,qemu-nbd,qemu-io}
)
unsquashfs -offset $((112731*2048)) -processors 2 -data-queue 32 -frag-queue 32 \
  -no-progress -pf - -excludes "$iso" "${skip[@]}" |
mksquashfs - "$out/airootfs.sfs" -noappend -pf - -b 1M -comp zstd \
  -Xcompression-level 9 -mkfs-time 1797664494 -no-progress -mem 160M -processors 2
cd "$out"
sha512sum airootfs.sfs >airootfs.sha512
stat -c '%s bytes' airootfs.sfs
sha256sum airootfs.sfs
