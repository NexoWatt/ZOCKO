"""Size Chromium's logical viewport for TV viewing without changing the HDMI mode."""
import os
import re
import subprocess


def scale_arg():
    scale = 1
    try:
        display = subprocess.run(["/usr/bin/xdpyinfo"], env={**os.environ, "LC_ALL": "C"},
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 stdin=subprocess.DEVNULL, check=True, timeout=.8)
        size = re.search(rb"^\s*dimensions:\s*([1-9]\d{2,4})x([1-9]\d{2,4}) pixels\b",
                         display.stdout, re.M)
        if size:
            # At least 1280 × 720 CSS pixels where possible, also on 16:10
            # and ultrawide displays. Keep smaller screens at their native size.
            scale = min(4, max(1, int(min(int(size[1])/1280, int(size[2])/720)*20)/20))
    except (OSError, subprocess.SubprocessError):
        pass
    return f"--force-device-scale-factor={scale:g}"


def flags():
    return ["--kiosk", "--start-fullscreen", scale_arg()]


if __name__ == "__main__":
    print(scale_arg())
