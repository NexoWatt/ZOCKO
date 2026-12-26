"""Schaltwerk, an original grid puzzle for PlayStation 1."""

from struct import unpack

from .homebrew import GLYPHS
from .psxgame import (
    Mips, controller, BASE, ZERO, IO, MODE, HELD, PAGE, GP0, GP1, A0, A1,
    T0, T1, T2, T3, T6, SW, SH, LW, LBU, LHU, OR, SLL, SRL,
    ADDU, ADDIU, ANDI, XORI,
)

POS, KEY, GATE, STAGE, REPEAT = range(16, 21)
TABLE, MAP = 23, 24

# @ player, K key, E exit, S switch. A and B alternate as walls.
LEVELS = (
    (
        '###################',
        '#@....#.....#....E#',
        '#.###.#.###.#.###.#',
        '#...#.#...#.#.#...#',
        '###.#.###.#.#.#.###',
        '#...#.A...#...#...#',
        '#.###.###.#####.#.#',
        '#...#.#...#...#.#.#',
        '#.#.#.#.###.#.#.#.#',
        '#S#...#....K#...#.#',
        '###################',
    ),
    (
        '###################',
        '#@....#....S#....K#',
        '#####.#.###.#.###.#',
        '#.....#.#...#...#.#',
        '#.#####.#.#####.#.#',
        '#.....A.#...B...#.#',
        '#####.#.###.#####.#',
        '#...#.#...#.#.....#',
        '#.#.#.###.#.#.#####',
        '#S#...#E....#.....#',
        '###################',
    ),
    (
        '###################',
        '#@..#...#...#....K#',
        '###.#.#.#.#.#.###.#',
        '#...#.#.A.#.#...#.#',
        '#.###.#.###.###.#.#',
        '#...S.#...#...B.#.#',
        '#.#######.###.###.#',
        '#...#...#...#...#.#',
        '###.#.#.###.###.#.#',
        '#E..#.#....S#.....#',
        '###################',
    ),
)


def game_logic(m):
    m.label('update')
    m.i(ANDI, T0, T6, 1)
    m.branch('title', T0, ne=True)
    m.li(T0, 1)
    m.branch('play', MODE, T0)
    m.li(T0, 2)
    m.branch('pause', MODE, T0)
    m.i(ANDI, T0, T6, 0x4008)
    m.branch('paint', T0)
    m.li(MODE, 1)
    m.branch('first')
    m.label('title')
    m.li(MODE, 0)
    m.label('first')
    m.li(STAGE, 0)
    m.label('reset')
    m.addr(TABLE, 'stages')
    m.r(ADDU, TABLE, TABLE, STAGE)
    m.i(LW, POS, TABLE, 0)
    m.i(LW, MAP, TABLE, 4)
    m.li(KEY, 0)
    m.li(GATE, 0)
    m.li(REPEAT, 0)
    m.branch('paint')

    m.label('pause')
    m.i(ANDI, T0, T6, 0x8000)
    m.branch('resume', T0)
    m.li(MODE, 1)
    m.branch('reset')
    m.label('resume')
    m.i(ANDI, T0, T6, 8)
    m.branch('paint', T0)
    m.li(MODE, 1)
    m.branch('paint')
    m.label('play')
    m.i(ANDI, T0, T6, 0x8000)
    m.branch('reset', T0, ne=True)
    m.i(ANDI, T0, T6, 8)
    m.branch('move', T0)
    m.li(MODE, 2)
    m.branch('paint')

    # A tap always moves one square. Hold a direction to repeat every 9 frames.
    m.label('move')
    m.i(ANDI, T0, T6, 0xF0)
    m.branch('step', T0, ne=True)
    m.branch('step', REPEAT)
    m.i(ADDIU, REPEAT, REPEAT, -1)
    m.branch('paint')
    m.label('step')
    for mask, delta in ((16, -32), (32, 1), (64, 32), (128, -1)):
        m.i(ANDI, T0, HELD, mask)
        m.i(ADDIU, T1, POS, delta)
        m.branch('check', T0, ne=True)
    m.branch('paint')

    m.label('check')
    m.li(REPEAT, 8)
    m.r(ADDU, T2, MAP, T1)
    m.i(LBU, T2, T2, 0)
    m.li(T0, ord('#'))
    m.branch('paint', T2, T0)
    m.i(ADDIU, T0, GATE, ord('A'))
    m.branch('paint', T2, T0)
    m.li(T0, ord('E'))
    m.branch('exit', T2, T0)
    m.r(OR, POS, T1)
    m.li(T0, ord('S'))
    m.branch('pickup', T2, T0, ne=True)
    m.i(XORI, GATE, GATE, 1)
    m.branch('paint')
    m.label('pickup')
    m.li(T0, ord('K'))
    m.branch('paint', T2, T0, ne=True)
    m.li(KEY, 1)
    m.branch('paint')
    m.label('exit')
    m.branch('paint', KEY)
    m.li(T0, (len(LEVELS)-1)*32)
    m.branch('win', STAGE, T0)
    m.i(ADDIU, STAGE, STAGE, 32)
    m.branch('reset')
    m.label('win')
    m.li(MODE, 3)


def render(m):
    m.label('paint')
    m.r(SLL, T0, ZERO, PAGE, 19)
    m.li(T1, 0xE5000000)
    m.r(OR, T0, T0, T1)
    m.i(SW, T0, IO, GP0)
    m.li(A1, 0)
    m.i(LW, A0, TABLE, 8)
    m.call('draw')
    for flag, offset in ((GATE, 12), (KEY, 20)):
        m.r(SLL, T0, ZERO, flag, 2)
        m.r(ADDU, T0, TABLE, T0)
        m.i(LW, A0, T0, offset)
        m.call('draw')
    m.i(ANDI, A1, POS, 31)
    m.r(SLL, A1, ZERO, A1, 4)
    m.r(SRL, T0, ZERO, POS, 5)
    m.r(SLL, T0, ZERO, T0, 20)
    m.r(OR, A1, T0, A1)
    m.addr(A0, 'robot')
    m.call('draw')
    m.li(A1, 0)
    for mode, name in ((0, 'intro'), (2, 'pausebox'), (3, 'won')):
        m.li(T0, mode)
        m.branch('skip_' + name, T0, MODE, ne=True)
        m.addr(A0, name)
        m.call('draw')
        m.branch('swap')
        m.label('skip_' + name)

    # Flip VRAM pages once per VBlank.
    m.label('swap')
    m.i(SH, ZERO, IO, 0x1070)
    m.label('vblank')
    m.i(LHU, T0, IO, 0x1070)
    m.words.append(0)
    m.i(ANDI, T0, T0, 1)
    m.branch('vblank', T0)
    m.r(SLL, T0, ZERO, PAGE, 18)
    m.li(T1, 0x05000000)
    m.r(OR, T0, T0, T1)
    m.i(SW, T0, IO, GP1)
    m.i(XORI, PAGE, PAGE, 1)
    m.branch('pad')

    m.label('draw')
    m.i(LW, T0, A0, 0)
    m.i(LW, T1, A0, 4)
    m.branch('end', T0)
    m.i(LW, T2, A0, 8)
    m.r(ADDU, T1, T1, A1)
    m.i(ADDIU, A0, A0, 12)
    m.label('gpu')
    m.i(LW, T3, IO, GP1)
    m.words.append(0)
    m.r(SRL, T3, ZERO, T3, 26)
    m.i(ANDI, T3, T3, 1)
    m.branch('gpu', T3)
    for reg in (T0, T1, T2):
        m.i(SW, reg, IO, GP0)
    m.branch('draw')
    m.label('end')
    m.ret()


def art(m):
    night, floor, white = '09142a', '102138', 'f6fff4'
    mint, yellow, red, blue = '52f4bd', 'ffcb3d', 'ff5674', '40bcff'

    def rect(x, y, w, h, tone):
        cmd = 0x60000000 | int.from_bytes(bytes.fromhex(tone), 'little')
        m.words.extend((cmd, x | y << 16, w | h << 16))

    def text(x, y, string, color, size=1):
        for char in string:
            if char != ' ':
                for row, bits in enumerate(bytes.fromhex(GLYPHS[char])):
                    for k in range(5):
                        if bits & (16 >> k) and not bits & (32 >> k):
                            j = k + 1
                            while j < 5 and bits & (16 >> j):
                                j += 1
                            rect(x+k*size, y+row*size, (j-k)*size, size, color)
            x += size*6

    def center(y, string, color, size=1):
        text(160 - (len(string)*6-1)*size//2, y, string, color, size)

    def start(name):
        m.words.append(0)
        m.label(name)
        return BASE + len(m.words)*4

    m.label('robot')
    rect(10, 36, 12, 9, white)
    rect(11, 38, 10, 4, night)
    rect(13, 39, 2, 2, mint)
    rect(17, 39, 2, 2, mint)
    rect(15, 33, 2, 3, white)
    for x in (11, 18):
        rect(x, 45, 3, 2, mint)
    for name, title, first, second, action in (
        ('intro', 'SCHALTWERK', 'SCHALTER WECHSELN DIE TORE', 'HOL DEN SCHLUESSEL UND FINDE DAS ZIEL', 'X ODER START'),
        ('won', 'GESCHAFFT!', 'ALLE 3 LABYRINTHE GELOEST', 'NOCH EINE RUNDE', 'X ODER START'),
        ('pausebox', 'PAUSE', 'VIERECK  RAUM NEU STARTEN', 'SELECT  TITEL', 'START  WEITER'),
    ):
        start(name)
        rect(34, 53, 252, 134, mint)
        rect(36, 55, 248, 130, night)
        center(66, 'Z O C K O', mint)
        center(87, title, '32536d', 3)
        center(84, title, white, 3)
        center(118, first, yellow)
        center(134, second, white)
        center(157, action, mint, 2)

    table = []
    for num, level in enumerate(LEVELS, 1):
        name = f'room{num}'
        assert len(level) == 11 and all(len(row) == 19 and row[0] == row[-1] == '#' for row in level)
        assert level[0] == level[-1] == '#' * 19
        data = ''.join(row.ljust(32, '#') for row in level)
        board = start(name)
        m.words.extend(unpack('<88I', data.encode('ascii')))
        cells = [(cell, 8+16*x, 32+16*y) for y, row in enumerate(level)
                 for x, cell in enumerate(row)]
        bg = start(name + 'scene')
        rect(0, 0, 320, 240, night)
        rect(8, 32, 304, 176, floor)
        text(10, 10, f'RAUM {num}/3', white, 2)
        center(221, 'STEUERKREUZ  BEWEGEN   VIERECK  NEU   START  PAUSE', white)
        for cell, x, y in cells:
            if cell == '#':
                rect(x, y, 16, 16, '233451')
                rect(x, y, 15, 13, '36577f')
                rect(x, y, 15, 2, '5d85a8')
            elif cell == 'S':
                rect(x+1, y+1, 14, 14, mint)
                rect(x+2, y+2, 12, 12, night)
                text(x+6, y+5, 'S', mint)
            elif cell == '.':
                rect(x+7, y+7, 2, 2, '233451')
        table.extend((data.index('@'), board, bg))
        for blocked in 'AB':
            table.append(start(name + blocked))
            for cell, x, y in cells:
                if cell not in 'AB':
                    continue
                tone = red if cell == 'A' else blue
                if cell == blocked:
                    rect(x, y, 16, 16, tone)
                    rect(x+1, y+1, 14, 14, night)
                    for i in range(3):
                        rect(x+3+4*i, y+2, 2, 12, tone)
                else:
                    for side in (0, 14):
                        rect(x+side, y, 2, 3, tone)
                        rect(x+side, y+13, 2, 3, tone)
        for has_key in (False, True):
            table.append(start(name + str(has_key)))
            text(145, 14, 'ZUM ZIEL' if has_key else 'FINDE DEN SCHLUESSEL',
                 mint if has_key else yellow)
            for cell, x, y in cells:
                if cell == 'K' and not has_key:
                    rect(x+1, y+4, 8, 8, yellow)
                    rect(x+3, y+6, 4, 4, floor)
                    rect(x+9, y+7, 6, 2, yellow)
                    rect(x+13, y+8, 2, 4, yellow)
                if cell == 'E':
                    tone = mint if has_key else yellow
                    rect(x+1, y+1, 14, 14, tone)
                    rect(x+3, y+3, 10, 10, night)
                    text(x+6, y+5, 'Z' if has_key else 'X', tone)
        table.append(0)
    start('stages')
    m.words.extend(table)


def game():
    m = Mips()
    m.li(IO, 0xBF800000)
    m.i(SH, ZERO, IO, 0x1074)
    for cmd in (0, 0x08000001, 0x06000000 | 0x260 | 0xC60 << 12,
                0x07000000 | 16 | 256 << 10, 0x05000000, 0x03000000):
        m.out(SW, GP1, cmd)
    for cmd in (0xE1000400, 0xE3000000, 0xE4000000 | 319 | 495 << 10):
        m.out(SW, GP0, cmd)
    m.li(PAGE, 1)
    m.li(HELD, 0)
    m.branch('title')
    controller(m)
    game_logic(m)
    render(m)
    art(m)
    return {
        'id': 'schaltwerk',
        'name': 'Schaltwerk',
        'description': 'Drei Labyrinthe. Mit dem Steuerkreuz zu Schaltern, Schlüssel und Ziel. Viereck setzt den Raum zurück.',
        'files': {'schaltwerk.exe': m.exe()},
    }
