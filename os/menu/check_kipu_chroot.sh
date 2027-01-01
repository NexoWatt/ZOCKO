#!/bin/bash
# QA only, on a fresh unpacked packages.py tree. No artifacts or persistent mounts.
set -euo pipefail
image="$(realpath -e "$1")"
work="$(realpath -e "$2")"
test "$(id -u)" -ne 0
test -r "$XAUTHORITY"
test -x "$image/bin/busybox"
python3 -B os/menu/check_kipu_pc.py prepare "$work" "$image"
cp "$XAUTHORITY" "$work/runtime/Xauthority"
sudo -n unshare --net --mount --pid --fork -- /bin/bash -euc '
    image=$1
    work=$2
    mount --make-rprivate /
    mount -t proc -o nosuid,noexec,nodev proc "$image/proc"
    mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs "$image/tmp"
    mount -t tmpfs -o nosuid tmpfs "$image/dev"
    mkdir -m 1777 "$image/dev/shm" "$image/tmp/.X11-unix"
    for device in null zero random urandom; do
        touch "$image/dev/$device"
        mount --bind "/dev/$device" "$image/dev/$device"
    done
    mount --bind /tmp/.X11-unix "$image/tmp/.X11-unix"
    mount --bind "$work" "$image/home/zocko"
    mount --bind "$work/runtime" "$image/run/user/1000"
    exec env -i DISPLAY="$5" PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin HOME=/home/zocko \
       /usr/sbin/chroot --userspec="$3:$4" --groups="$4" "$image" \
       /usr/bin/python3 -B -u /home/zocko/qa/check_kipu_pc.py mounted
' qa "$image" "$work" "$(id -u)" "$(id -g)" "$DISPLAY"
