"""Lichtspur. Generate a stand-alone monochrome LR35902 cartridge in Python.

A robot lights up the dark floor, visiting each panel exactly once. Maps are
specified by their solution, so even the last board is solvable by construction.
Uses the background tilemap as the collision map and a WRAM stack for undo.
The emulator begins at 0x100. No boot ROM or manufacturer logo is included.
"""
from struct import pack


LEVELS = [
    (1, 1, "RRRRRDDLLLLL"),
    (1, 4, "UUUURRRRRDDDDLLLLUURR"),
    (3, 2, "LDDRURDRUULULUR"),
    (4, 1, "LULLDRDDLLDRRRRULU"),
    (3, 3, "RUULDLLDRDRRRUUURDDD"),
    (4, 2, "LULURRRRRDDLULDDLLLULDD"),
    (7, 3, "DLLUULDLLDLUURRULLURRRDRUR"),
    (0, 2, "RULURRDRRDLLDRDRURURDDRUUUULDLULL"),
]

# Original seven-row lettering. Three shades of light on a dark background.
FONT = {
    'A':'0e11111f111111', 'B':'1e11111e11111e', 'C':'0f10101010100f',
    'D':'1e11111111111e', 'E':'1f10101e10101f', 'F':'1f10101e101010',
    'G':'0f10101711110e', 'H':'1111111f111111', 'I':'0e04040404040e',
    'J':'0702020212120c', 'K':'11121418141211', 'L':'1010101010101f',
    'M':'111b1515111111', 'N':'11191915131311', 'O':'0e11111111110e',
    'P':'1e11111e101010', 'R':'1e11111e141211', 'S':'0f10100e01011e',
    'T':'1f040404040404', 'U':'1111111111110e', 'W':'11111115151b11',
    'Z':'1f01020408101f', '1':'040c040404040e', '2':'0e11010204081f',
    '3':'1e01010e01011e', '4':'02060a121f0202', '5':'1f10101e01011e',
    '6':'0e10101e11110e', '7':'1f010204080808', '8':'0e11110e11110e',
    '/':'01010204081010', '!':'04040404040004', ':':'00040000000400',
    ' ':'00000000000000'
}


def art():
    """Encode the tiles in native, interleaved two-bitplane format."""
    raw = bytearray()

    def tile(rows):
        index = len(raw) // 16
        for row in rows:
            assert len(row) == 8
            for plane in [0, 1]:
                raw.append(sum(((int(c) >> plane) & 1) << (7-i) for i, c in enumerate(row)))
        return index

    def metatile(rows):
        start = len(raw) // 16
        for y in (0, 8):
            for x in (0, 8):
                tile([line[x:x+8] for line in rows[y:y+8]])
        return start

    tile(['3'*8]*8)
    panel = [
        '3333333333333333',
        '3322222222222233',
        '3233333333333323',
        '3232222222222323',
        '3232222222222323',
        '3232222222222323',
        '3232222112222323',
        '3232221001222323',
        '3232221001222323',
        '3232222112222323',
        '3232222222222323',
        '3232222222222323',
        '3232222222222323',
        '3233333333333323',
        '3322222222222233',
        '3333333333333333',
    ]
    lit = [
        '3333333333333333',
        '3300000000000033',
        '3000000000000003',
        '3000111111110003',
        '3001111100111003',
        '3001111001111103',
        '3001110011111103',
        '3001100000011103',
        '3001110000111103',
        '3001111001111103',
        '3001110011111103',
        '3001100111111103',
        '3000111111110003',
        '3000000000000003',
        '3311111111111133',
        '3333333333333333',
    ]
    bot = [
        '3333333003333333',
        '3333333003333333',
        '3333333113333333',
        '3330000000000333',
        '3300000000000033',
        '3303333333333033',
        '0103300330033010',
        '0103300330033010',
        '0103300330033010',
        '3303333333333033',
        '3300000000000033',
        '3331100000011333',
        '3333311111133333',
        '3333033333303333',
        '3330033333300333',
        '3333333333333333',
    ]
    opened = metatile(panel)
    glowing = metatile(lit)
    robot = metatile(bot)
    blink = metatile(bot[:6] + ['0103333333333010']*2 + bot[8:])
    star = tile(['33333333','33333333','33331333','33310133','33331333']+['33333333']*3)
    dot = tile(['33333333']*5+['33233333']+['33333333']*2)
    edge = tile(['33333333']*3+['22222222','11111111']+['33333333']*3)
    abc = {}
    for key, glyph in FONT.items():
        abc[key] = tile(['3' + ''.join('0' if row & (16 >> x) else '3' for x in range(5))
                         + '33' for row in bytes.fromhex(glyph)] + ['33333333'])
    # Two-tile-high custom marquee with a drop shadow.
    marquee = [[3]*112 for _ in range(16)]
    for i, c in enumerate('LICHTSPUR'):
        for y, row in enumerate(bytes.fromhex(FONT[c])):
            for x in range(5):
                if not row & (16 >> x):
                    continue
                for yy in (0, 1):
                    for xx in (0, 1):
                        tx, ty = i*12 + x*2 + xx + 2, y*2 + yy
                        marquee[ty+2][tx+1] = 2
                        marquee[ty][tx] = 0 if y < 5 else 1
    banner = [tile([r[x:x+8] for r in marquee[y:y+8]])
              for y in (0, 8) for x in range(0, 112, 8)]

    def text(line):
        assert len(line) <= 20
        return bytes(abc[c] for c in line.center(20))

    maps = []
    for level, (x, y, path) in enumerate(LEVELS):
        board = bytearray(32*18)
        for k in range(18*32):
            if (k*73 + k//32*19) % 33 == 0:
                board[k] = star
            elif (k*23 + k//32*17) % 29 == 0:
                board[k] = dot
        board[33:47] = bytes(banner[:14])
        board[65:79] = bytes(banner[14:])
        board[48:51] = bytes(abc[c] for c in f'{level+1}/8')
        for row in (3, 14):
            board[32*row:32*row+20] = bytes([edge])*20
        board[480:500] = text('JEDES FELD EINMAL')
        board[512:532] = text('A:NEU  B:ZURUECK')
        visited = set()
        for step in ' '+path:
            x += (step == 'R') - (step == 'L')
            y += (step == 'D') - (step == 'U')
            assert 0 <= x < 8 and 0 <= y < 5 and (x, y) not in visited
            visited.add((x, y))
            offset = 32*(y*2+4) + x*2 + 2
            if step == ' ':
                start = 0x9800 + offset
            for j, sub in enumerate((0, 1, 32, 33)):
                board[offset+sub] = (robot if step == ' ' else opened)+j
        maps.append((start, len(path), board))
    return raw, maps, (opened, glowing, robot, blink), text


def game():
    """Build 32 KiB ROM-only cartridge with its own code, maps, tiles and input."""
    tiles, maps, icons, text = art()
    opened, lit, bot, blink = icons
    rom = bytearray(32768)
    rom[0x100:0x104] = b'\x00\xc3\x50\x01'
    rom[0x134:0x13d] = b'LICHTSPUR'
    rom[0x14a] = 1
    rom[0x14d] = (-25-sum(rom[0x134:0x14d])) & 255
    rom[0x1000:0x1000+len(tiles)] = tiles
    for i, (_, _, board) in enumerate(maps):
        offset = 0x2000 + i*0x400
        rom[offset:offset+len(board)] = board
    rom[0x1800:0x1814] = text('GESCHAFFT!')
    rom[0x1814:0x1828] = text('START: WEITER')
    rom[0x1828:0x183c] = text('ALLE 8 GESCHAFFT!')
    rom[0x183c:0x1850] = text('START: NEU')
    code = bytearray()
    labels, refs = {}, []

    def emit(*values):
        code.extend(values)

    def label(name):
        labels[name] = len(code)+0x150

    def op(command, addr):
        emit(command)
        if isinstance(addr, str):
            refs.append((len(code), addr))
            addr = 0
        code.extend(pack('<H', addr))

    def store(addr, value):
        emit(0x3e, value)
        op(0xea, addr)

    def load_pos():
        op(0xfa, POS)
        emit(0x6f)
        op(0xfa, POS+1)
        emit(0x67)

    def save_pos():
        emit(0x7d)
        op(0xea, POS)
        emit(0x7c)
        op(0xea, POS+1)

    LEVEL, LEFT, POS, STACK, PREV, FRAME, DELAY = (0xc000, 0xc001, 0xc002, 0xc004,
                                                   0xc005, 0xc006, 0xc007)
    # DI, stack at FFFE. Copy the tile bank while the display is disabled.
    emit(0xf3, 0x31, 0xfe, 0xff)
    op(0xcd, 'vblank')
    emit(0xaf, 0xe0, 0x40, 0xe0, 0x42, 0xe0, 0x43)
    op(0xea, LEVEL)
    op(0xea, PREV)
    op(0xea, FRAME)
    op(0xea, DELAY)
    op(0x11, 0x1000)
    op(0x21, 0x8000)
    op(0x01, len(tiles))
    op(0xcd, 'copy')
    emit(0x3e, 0xe4, 0xe0, 0x47)
    label('load')
    emit(0xaf, 0xe0, 0x40)
    op(0xea, STACK)
    op(0xfa, LEVEL)
    for i in range(len(maps)):
        emit(0xfe, i)
        op(0xca, f'map{i}')
    for i, (start, remaining, board) in enumerate(maps):
        label(f'map{i}')
        store(LEFT, remaining)
        op(0x21, start)
        save_pos()
        op(0x11, 0x2000 + 0x400*i)
        op(0xc3, 'show')
    label('show')
    op(0x21, 0x9800)
    op(0x01, len(board))
    op(0xcd, 'copy')
    emit(0x3e, 0x91, 0xe0, 0x40)

    # Synchronise all interactive tile edits to the LCD blanking interval.
    label('loop')
    op(0xcd, 'vblank')
    op(0x21, FRAME)
    emit(0x34, 0x7e, 0xe6, 63, 0xfe, 60, 0x3e, bot)
    op(0xda, 'face')
    emit(0x3e, blink)
    label('face')
    op(0xcd, 'draw')
    # JOYP: low nibble = R,L,U,D, high nibble = A,B,Select,Start.
    for mask in (0x20, 0x10):
        emit(0x3e, mask, 0xe0, 0x00, 0xf0, 0, 0xf0, 0, 0xf0, 0, 0x2f, 0xe6, 15)
        if mask == 0x20:
            emit(0x47)
    emit(0xcb, 0x37, 0xb0, 0x47, 0x3e, 0x30, 0xe0, 0)
    op(0x21, PREV)
    emit(0x7e, 0x70, 0x2f, 0xa0, 0x4f)  # C = fresh presses, B = held
    op(0xfa, LEFT)
    emit(0xb7)
    op(0xc2, 'active')
    emit(0x79, 0xe6, 0x81)
    op(0xca, 'loop')
    op(0xfa, LEVEL)
    emit(0x3c, 0xe6, 7)
    op(0xea, LEVEL)
    op(0xc3, 'load')
    label('active')
    emit(0x79, 0xe6, 0x10)
    op(0xc2, 'load')
    emit(0x79, 0xe6, 0x20)
    op(0xc2, 'undo')
    emit(0x79, 0xe6, 15)
    op(0xc2, 'tap')
    emit(0x78, 0xe6, 15)
    op(0xca, 'loop')
    op(0x21, DELAY)
    emit(0x35)
    op(0xc2, 'loop')
    emit(0x36, 10, 0x48)
    op(0xc3, 'walk')
    label('tap')
    store(DELAY, 18)
    label('walk')
    for mask, delta in [(1, 2), (2, -2), (4, -64), (8, 64)]:
        emit(0x79, 0xe6, mask)
        op(0x11, delta & 65535)
        op(0xc2, 'check')
    label('check')
    load_pos()
    emit(0x19, 0x7e, 0xfe, opened)  # ADD HL,DE / LD A,(HL) / CP panel
    op(0xc2, 'loop')
    emit(0xe5)  # preserve next position while painting the previous cell
    op(0xfa, STACK)
    emit(0x6f, 0x26, 0xc1)
    for addr in [POS, POS+1]:
        op(0xfa, addr)
        emit(0x22)
    emit(0x7d)
    op(0xea, STACK)
    emit(0x3e, lit)
    op(0xcd, 'draw')
    emit(0xe1)
    save_pos()
    emit(0x3e, bot)
    op(0xcd, 'draw')
    op(0x21, LEFT)
    emit(0x35)
    op(0xc2, 'loop')
    op(0xfa, LEVEL)
    emit(0xfe, 7)
    op(0x11, 0x1800)
    op(0xc2, 'win')
    op(0x11, 0x1828)
    label('win')
    for line in [15, 16]:
        op(0x21, 0x9800+line*32)
        op(0x01, 20)
        op(0xcd, 'copy')
    op(0xc3, 'loop')
    label('undo')
    op(0xfa, STACK)
    emit(0xb7)
    op(0xca, 'loop')
    emit(0x3e, opened)
    op(0xcd, 'draw')
    op(0xfa, STACK)
    emit(0x6f, 0x26, 0xc1)
    for addr in [POS+1, POS]:
        emit(0x2b, 0x7e)
        op(0xea, addr)
    emit(0x7d)
    op(0xea, STACK)
    op(0x21, LEFT)
    emit(0x34, 0x3e, bot)
    op(0xcd, 'draw')
    op(0xc3, 'loop')

    # A metatile consists of four consecutive tiles, arranged in two rows of two.
    label('draw')
    emit(0x47)
    load_pos()
    emit(0x78, 0x22, 0x3c, 0x77, 0x3c)
    op(0x11, 31)
    emit(0x19, 0x22, 0x3c, 0x77, 0xc9)
    label('copy')
    emit(0x1a, 0x13, 0x22, 0x0b, 0x78, 0xb1)
    op(0xc2, 'copy')
    emit(0xc9)
    label('vblank')
    emit(0xf0, 0x44, 0xfe, 144)
    op(0xd2, 'vblank')
    label('wait')
    emit(0xf0, 0x44, 0xfe, 144)
    op(0xda, 'wait')
    emit(0xc9)
    for pos, ref in refs:
        code[pos:pos+2] = pack('<H', labels[ref])
    assert len(code)+0x150 < 0x1000 and len(tiles) < 0x800
    rom[0x150:0x150+len(code)] = code
    rom[0x14e:0x150] = pack('>H', sum(rom) & 65535)
    assert len(rom) == 32768
    return dict(id='lichtspur', name='Lichtspur',
                description='Leuchte jedes Feld genau einmal aus. Steuerkreuz bewegt, B nimmt den Zug zurück, A startet neu. Nach dem Ziel mit Start weiter.',
                data=bytes(rom))
