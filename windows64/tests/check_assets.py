#!/usr/bin/env python3
"""Check an unpacked Windows 64 staging tree or the final APK without running guests."""
import argparse
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile


def require(condition, label):
    if not condition:
        raise ValueError(label)


def elf(data, machine, title):
    require(data[:6] == b'\x7fELF\x02\x01' and int.from_bytes(data[18:20],'little') == machine, title)


def pe(data, machine, title):
    header = int.from_bytes(data[60:64],'little')
    require(data[:2] == b'MZ' and data[header:header+4] == b'PE\0\0'
            and int.from_bytes(data[header+4:header+6], 'little') == machine, title)


def check(read):
    path = 'assets/win64/'
    lib = 'lib/arm64-v8a/'
    elf(read(lib+'libbox64.so'),183,'ARM64 Box64')
    elf(read(lib+'libwinlator.so'),183,'ARM64 X11')
    aliases = dict(line.split('=',1) for line in read(path+'libs.txt').decode().splitlines())
    for name in ('libX11.so','libXext.so','libxcb.so','libasound.so','libfreetype.so'):
        require(name in aliases,name)
    for name in set(aliases.values()):
        elf(read(lib+name),183,name)
    with ZipFile(BytesIO(read(path+'wine.zip'))) as wine, ZipFile(BytesIO(read(path+'prefix.zip'))) as prefix:
        for name in ('wine','wine64','ntdll.so','winex11.so','winealsa.so'):
            elf(wine.read('lib/wine/x86_64-unix/'+name),62,name)
        elf(wine.read('bin/wineserver'),62,'wineserver')
        for arch,machine in [('x86_64',0x8664),('i386',0x14c)]:
            for dll in ('kernel32.dll','ntdll.dll','user32.dll'):
                pe(wine.read(f'lib/wine/{arch}-windows/{dll}'),machine,arch+' '+dll)
        require('system.reg' in prefix.namelist(),'Wine system registry')
        for item in wine.infolist()+prefix.infolist():
            name=item.filename.lower()
            p=PurePosixPath(name)
            require(not p.is_absolute() and '..' not in p.parts and '\\' not in name, name)
            require('dosdevices' not in p.parts and (item.external_attr>>28)!=10, name)
            require('winemine' not in name and 'lsteamclient' not in name and p.name!='steam.exe', name)
            require(not re.search(r'\.(?:mp3|wav|ogg|mid|midi|flac|aiff|wma|m4a|avi|wmv|mp4|mkv)$', name), name)
    print('OK: ARM64 + AMD64 ELF, x64 + x86 PE, private prefix and media exclusions')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage_or_apk',type=Path)
    value=parser.parse_args().stage_or_apk
    if value.is_dir():
        check(lambda name:(value/name).read_bytes())
    else:
        with ZipFile(value) as apk:
            check(apk.read)
