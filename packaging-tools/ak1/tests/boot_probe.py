"""Start the verified read-only USB stick without any destination disk or network."""
import os
from pathlib import Path
import subprocess as sp
import tempfile
import time

iso, = Path('dist').glob('*.iso')
for mode in ('BIOS', 'UEFI'):
    # The temporary runner can recreate the KVM device after guest shutdown.
    if Path('/dev/kvm').exists() and not os.access('/dev/kvm', os.R_OK | os.W_OK):
        sp.run(['sudo', 'setfacl', '-m', f'u:{os.getuid()}:rw', '/dev/kvm'], check=True)
    kvm = os.access('/dev/kvm', os.R_OK | os.W_OK)
    print(mode, 'Using KVM' if kvm else 'Using TCG', flush=True)
    args = ['qemu-system-x86_64', '-machine', 'q35', '-accel', 'kvm' if kvm else 'tcg',
            '-cpu', 'host' if kvm else 'max', '-m', '4096', '-smp', '2',
            '-display', 'none', '-vga', 'std', '-nic', 'none', '-no-reboot',
            '-monitor', 'stdio', '-serial', 'none',
            '-drive', f'file={iso},format=raw,if=none,id=stick,readonly=on',
            '-device', 'qemu-xhci', '-device', 'usb-storage,drive=stick,bootindex=1,removable=on']
    if mode == 'UEFI':
        args += ['-drive', 'if=pflash,format=raw,unit=0,file=/usr/share/OVMF/OVMF_CODE_4M.fd,readonly=on',
                 '-drive', 'if=pflash,format=raw,unit=1,file=/usr/share/OVMF/OVMF_VARS_4M.fd,snapshot=on']
    with tempfile.TemporaryDirectory() as work:
        proc = sp.Popen(args, stdin=sp.PIPE, stdout=sp.DEVNULL, text=True)
        try:
            start = time.monotonic()
            last = ''
            for i in range(160):
                time.sleep(2)
                img = Path(work) / f'{i}.ppm'
                print(f'screendump {img}', file=proc.stdin, flush=True)
                time.sleep(.5)
                if not img.exists():
                    continue
                text = sp.check_output(['tesseract', img, 'stdout', '--psm', '6'],
                                       stderr=sp.DEVNULL, text=True).strip()
                if text and text != last:
                    print(mode, int(time.monotonic()-start), text[-850:], flush=True)
                    last = text
                if any(marker in text.lower() for marker in ('offline-installation', 'neuinstallation auf einem',
                                                              'startstick ist als ziel', 'lese installationsmedium',
                                                              'pruefe pc-abbild')):
                    print(mode, 'ZOCKO installer reached', flush=True)
                    break
            else:
                raise RuntimeError(f'{mode} installer not detected')
        finally:
            proc.terminate()
            proc.wait(timeout=20)
