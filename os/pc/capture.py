#!/usr/bin/env python3
"""QEMU screenshots for OS boot smoke tests without physical hardware."""
import sys, subprocess, time
from pathlib import Path

def capture(mode, image, target, times):
    target = Path(target)
    target.mkdir(exist_ok=True, parents=True)
    cmd = [str(Path(__file__).parent.resolve() / 'run-qemu.sh'), mode, image,
           '-serial', 'file:' + str(target / 'serial.log'), '-monitor', 'stdio']
    with (target / 'monitor.log').open('wb') as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log)
        start = time.monotonic()
        try:
            for t in times:
                while proc.poll() is None and (remaining := start + t - time.monotonic()) > 0:
                    time.sleep(min(remaining, 0.3))
                if proc.poll() is not None:
                    break
                out = target / ('boot-%03d.ppm' % t)
                proc.stdin.write(('screendump "' + str(out) + '"\n').encode())
                proc.stdin.flush()
        finally:
            if proc.poll() is None:
                proc.stdin.write(b'quit\n')
                proc.stdin.flush()
            proc.wait(timeout=45)
    return proc.returncode

if __name__ == '__main__':
    if len(sys.argv) < 5:
        sys.exit('Usage: capture.py uefi|bios image outputdir seconds ...')
    sys.exit(capture(*sys.argv[1:4], [int(i) for i in sys.argv[4:]]))
