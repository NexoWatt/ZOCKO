"""Sternwache, an original single-player PS-X EXE for ZOCKO.

Generates R3000 code and GP0 display lists. No external assembler, game data
or firmware is required to build the file. The EXE is for a PS1 emulator.
"""

from struct import pack, pack_into

from .homebrew import GLYPHS


BASE = 0x80010000
ZERO, V0, A0, A1 = 0, 2, 4, 5
T0, T1, T2, T3, T4, T5, T6, T7 = range(8, 16)
SHIP, STAR, HEIGHT, SCORE, LIVES, MODE, HELD, INDEX = range(16, 24)
FIRST, IO, PAGE, RA = 24, 26, 27, 31
# R3000 I- and R-format opcodes used below.
ADDIU, SLTIU, ANDI, ORI, XORI, LUI = 9, 11, 12, 13, 14, 15
LW, LBU, LHU, SB, SH, SW = 35, 36, 37, 40, 41, 43
SLL, SRL, ADDU, SUBU, AND, OR, XOR = 0, 2, 33, 35, 36, 37, 38
GP0, GP1 = 0x1810, 0x1814
DATA, STAT, CTRL = 0x1040, 0x1044, 0x104A


class Mips:
    """Small two-pass assembler with explicit load delays and automatic jump delays."""

    def __init__(self):
        self.words, self.labels, self.refs = [], {}, []

    def label(self, name):
        if name in self.labels:
            raise ValueError(name)
        self.labels[name] = len(self.words)

    def i(self, op, dest, src, value):
        self.words.append(op << 26 | src << 21 | dest << 16 | (value & 65535))

    def r(self, op, dest, left, right=0, shift=0):
        self.words.append(left << 21 | right << 16 | dest << 11 | shift << 6 | op)

    def li(self, dest, value):
        if -32768 <= value < 32768:
            self.i(ADDIU, dest, ZERO, value)
        else:
            self.i(LUI, dest, ZERO, value >> 16)
            if value & 65535:
                self.i(ORI, dest, dest, value)

    def addr(self, dest, label):
        self.refs.append((len(self.words), label, 'addr'))
        self.i(LUI, dest, ZERO, 0)
        self.i(ORI, dest, dest, 0)

    def branch(self, label, left=ZERO, right=ZERO, ne=False):
        self.refs.append((len(self.words), label, 'rel'))
        self.i(5 if ne else 4, right, left, 0)
        self.words.append(0)

    def call(self, label):
        self.refs.append((len(self.words), label, 'jal'))
        self.words.extend((3 << 26, 0))

    def ret(self):
        self.words.extend((RA << 21 | 8, 0))

    def out(self, op, port, value):
        self.li(T0, value)
        self.i(op, T0, IO, port)

    def exe(self):
        for pc, label, kind in self.refs:
            offset = self.labels[label]
            address = BASE + 4 * offset
            if kind == 'addr':
                self.words[pc] |= address >> 16
                self.words[pc + 1] |= address & 65535
            elif kind == 'jal':
                self.words[pc] |= address >> 2 & 0x03FFFFFF
            else:
                displacement = offset - pc - 1
                if not -32768 <= displacement < 32768:
                    raise ValueError(label)
                self.words[pc] |= displacement & 65535
        size = (len(self.words) * 4 + 2047) & ~2047
        out = bytearray(2048 + size)
        out[:8] = b'PS-X EXE'
        pack_into('<4I', out, 16, BASE, 0, BASE, size)
        pack_into('<I', out, 48, 0x801FFF00)
        pack_into(f'<{len(self.words)}I', out, 2048, *self.words)
        return bytes(out)


def artwork(m):
    """Build 320x240 scenes out of GPU flat rectangles. Each list ends in zero."""
    white, ice, pink, gold = 'fff6ed', '52f9ed', 'ff5193', 'ffd04c'
    night, blue = '0b102b', '393687'

    def rect(x, y, w, h, color):
        cmd = 0x60000000 | int.from_bytes(bytes.fromhex(color), 'little')
        m.words.extend((cmd, x | y << 16, w | h << 16))

    def label(x, y, text, color, size=1):
        for char in text:
            if char != ' ':
                for row, bits in enumerate(bytes.fromhex(GLYPHS[char])):
                    for start in range(5):
                        if bits & (16 >> start) and not bits & (32 >> start):
                            end = start + 1
                            while end < 5 and bits & (16 >> end):
                                end += 1
                            rect(x + start * size, y + row * size,
                                 (end - start) * size, size, color)
            x += 6 * size

    def center(y, text, color, size=1):
        label(160 - (len(text)*6 - 1)*size // 2, y, text, color, size)

    m.label('sky')
    for i, tone in enumerate(('101336', '171644', '221b51', '2b1f60',
                              '392369', '4b2b70', '613077', '873b85')):
        rect(0, i*30, 320, 30, tone)
    for i in range(83):
        x, y = (73*i + 9) % 310 + 4, (i*i*11 + i*7 + 4) % 170 + 24
        rect(x, y, 1, 1, '98b5ff')
        if i % 8 == 3:
            rect(x-1, y, 3, 1, '7774ce')
            rect(x, y-1, 1, 3, 'a09bff')
    for i, width in enumerate((20, 32, 40, 46, 50, 54, 56, 58, 60, 60, 60,
                               60, 58, 56, 54, 50, 46, 40, 32, 20)):
        rect(256-width//2, 136 + 3*i, width, 3 if i < 9 else 2,
             ('ffb464', 'ff846e', 'f85f8d', 'd64d92')[i//5])
    for i in range(40):
        y = 172 + (i*19 + i*i*3) % 34
        rect(8*i, y, 8, 218-y, '302261')
        rect(8*i, y, 7, 1, 'b25199')
    for i in range(32):
        y = 187 + (i*37 + i*i*5) % 30
        rect(10*i, y, 10, 219-y, '16153e')
        if i % 3:
            rect(10*i+2, y+3, 2, 1, 'fa5994')
            rect(10*i+6, y+3, 2, 1, '5998c9')
    rect(0, 218, 320, 22, night)
    rect(0, 218, 320, 1, pink)
    rect(0, 0, 320, 18, night)
    label(10, 6, 'STERNE', ice)
    for i in range(12):
        rect(56+i*14, 6, 11, 6, blue)
    center(226, 'LINKS / RECHTS     START  PAUSE', ice)
    m.words.append(0)

    m.label('craft')
    for y, x, w, color in ((0, 10, 4, white), (3, 8, 8, ice), (6, 6, 12, ice),
                            (8, 3, 18, white), (10, 0, 24, '54b8ff'),
                            (13, 0, 6, pink), (13, 18, 6, pink), (13, 8, 8, blue),
                            (16, 9, 6, 'ff7635'), (19, 11, 2, gold)):
        rect(x, y, w, 3, color)
    rect(10, 6, 4, 4, blue)
    m.words.append(0)

    m.label('star')
    for x, y, w, h, tone in ((6, 0, 4, 16, gold), (4, 4, 8, 8, gold),
                             (0, 6, 16, 4, gold), (5, 5, 6, 6, white)):
        rect(x, y, w, h, tone)
    m.words.append(0)

    m.label('point')
    rect(56, 6, 11, 6, gold)
    m.words.append(0)
    m.label('heart')
    for x in (0, 6):
        rect(x, 4, 4, 2, pink)
    for y in range(4):
        rect(y, 6 + 2*y, 10 - 2*y, 2, pink)
    m.words.append(0)

    for name, top, big, bottom, action in (
        ('intro', 'Z O C K O', 'STERNWACHE', 'FANGE 12 STERNE', 'X ODER START'),
        ('won', '12 VON 12', 'GESCHAFFT!', 'ALLE STERNE GEFANGEN', 'X ODER START'),
        ('lost', 'KEIN LEBEN MEHR', 'NOCH MAL!', 'FANGE 12 STERNE', 'X ODER START'),
        ('paused', 'STERNWACHE', 'PAUSE', 'SELECT  TITEL', 'START  WEITER'),
    ):
        m.label(name)
        rect(42, 48, 236, 111, night)
        rect(42, 47, 236, 2, ice)
        rect(42, 158, 236, 2, pink)
        center(60, top, ice)
        center(80, big, 'ac376d', 3)
        center(77, big, white, 3)
        center(110, bottom, gold)
        center(132, action, ice, 2)
        m.words.append(0)


def controller(m):
    """Read the first five bytes of a port 1 digital or analog pad via SIO0."""
    m.label('pad')
    m.out(SH, CTRL, 0x40)  # Reset SIO
    m.out(SH, 0x1048, 0xD)  # 8 bits
    m.out(SH, 0x104E, 0x88)  # 250 kHz
    m.out(SH, CTRL, 3)  # Select port 1 + TX
    m.li(T1, 300)
    m.label('settle')
    m.i(ADDIU, T1, T1, -1)
    m.branch('settle', T1, ne=True)
    for value, dest in ((1, None), (0x42, None), (0, T4), (0, T5), (0, T6)):
        m.li(A0, value)
        m.call('transfer')
        if dest:
            m.r(OR, dest, V0)
    m.i(SH, ZERO, IO, CTRL)  # End select
    m.li(T0, 0x5A)
    m.li(T7, 0)
    m.branch('buttons', T4, T0, ne=True)
    m.r(SLL, T7, ZERO, T6, 8)
    m.r(OR, T7, T7, T5)
    m.i(XORI, T7, T7, 0xFFFF)
    m.label('buttons')
    m.r(XOR, T6, T7, HELD)
    m.r(AND, T6, T6, T7)  # Rising edges only
    m.r(OR, HELD, T7)
    m.branch('update')

    m.label('transfer')
    m.i(SB, A0, IO, DATA)
    m.li(T1, 1200)
    m.label('rx')
    m.i(LHU, T2, IO, STAT)
    m.i(ADDIU, T1, T1, -1)
    m.i(ANDI, T2, T2, 2)
    m.branch('ready', T2, ne=True)
    m.branch('rx', T1, ne=True)
    m.li(V0, 0xFF)  # No controller, keep running
    m.ret()
    m.label('ready')
    m.i(LBU, V0, IO, DATA)
    m.li(T1, 300)
    m.label('ack')
    m.i(ADDIU, T1, T1, -1)
    m.branch('ack', T1, ne=True)
    m.ret()


def logic(m):
    """Frame-based catch game. Speed rises after four and eight catches."""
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
    m.branch('reset')
    m.label('title')
    m.li(MODE, 0)
    m.label('reset')
    for reg, value in ((SHIP, 148), (SCORE, 0), (LIVES, 3)):
        m.li(reg, value)
    m.r(OR, INDEX, FIRST)
    m.branch('drop', MODE)
    # Rotate through all 16 starting positions across successive rounds.
    m.i(ADDIU, FIRST, FIRST, 20)
    m.i(ANDI, FIRST, FIRST, 63)
    m.branch('drop')
    m.label('pause')
    m.i(ANDI, T0, T6, 8)
    m.branch('paint', T0)
    m.li(MODE, 1)
    m.branch('paint')
    m.label('play')
    m.i(ANDI, T0, T6, 8)
    m.branch('move', T0)
    m.li(MODE, 2)
    m.branch('paint')
    m.label('move')
    m.i(ANDI, T0, HELD, 0x80)
    m.branch('right', T0)
    m.branch('right', SHIP)
    m.i(ADDIU, SHIP, SHIP, -4)
    m.label('right')
    m.i(ANDI, T0, HELD, 0x20)
    m.branch('fall', T0)
    m.li(T0, 296)
    m.branch('fall', SHIP, T0)
    m.i(ADDIU, SHIP, SHIP, 4)
    m.label('fall')
    m.r(SRL, T0, ZERO, SCORE, 2)
    m.i(ADDIU, T0, T0, 2)
    m.r(ADDU, HEIGHT, HEIGHT, T0)
    m.i(SLTIU, T0, HEIGHT, 182)
    m.branch('paint', T0, ne=True)
    # |star centre - craft centre| <= 18 at the catch line.
    m.r(SUBU, T0, STAR, SHIP)
    m.i(ADDIU, T0, T0, 14)
    m.i(SLTIU, T0, T0, 37)
    m.branch('miss', T0)
    m.i(ADDIU, SCORE, SCORE, 1)
    m.li(T0, 12)
    m.branch('next', SCORE, T0, ne=True)
    m.li(MODE, 3)
    m.branch('paint')
    m.label('miss')
    m.i(ADDIU, LIVES, LIVES, -1)
    m.branch('next', LIVES, ne=True)
    m.li(MODE, 4)
    m.branch('paint')
    m.label('next')
    m.i(ADDIU, INDEX, INDEX, 4)
    m.i(ANDI, INDEX, INDEX, 63)
    m.label('drop')
    m.addr(T0, 'targets')
    m.r(ADDU, T0, T0, INDEX)
    m.i(LW, STAR, T0, 0)
    m.li(HEIGHT, 25)


def draw_page(m):
    # PCSX-ReARMed selects its enhanced framebuffer by the drawing area's
    # top-left corner. Match both clipping and offset to the 320x240 back
    # page, or every other frame can keep displaying the old title screen.
    m.r(SLL, T0, ZERO, PAGE, 18)
    for command in (0xE3000000, 0xE4000000 | 319 | 239 << 10):
        m.li(T1, command)
        m.r(OR, T1, T0, T1)
        m.i(SW, T1, IO, GP0)
    m.r(SLL, T0, ZERO, PAGE, 19)  # GP0 drawing offset y = 0 or 256
    m.li(T1, 0xE5000000)
    m.r(OR, T0, T0, T1)
    m.i(SW, T0, IO, GP0)


def render(m):
    def draw(name):
        m.addr(A0, name)
        m.call('draw')

    m.label('paint')
    draw_page(m)
    m.li(A1, 0)
    draw('sky')
    for name, count, start, step in (('point', SCORE, 0, 14), ('heart', LIVES, 266, 16)):
        m.r(OR, T5, count)
        m.li(A1, start)
        m.label(name + '_loop')
        m.branch(name + '_done', T5)
        draw(name)
        m.i(ADDIU, A1, A1, step)
        m.i(ADDIU, T5, T5, -1)
        m.branch(name + '_loop')
        m.label(name + '_done')
    m.li(A1, 185 << 16)
    m.r(OR, A1, A1, SHIP)
    draw('craft')
    m.li(A1, 0)
    for mode, name in ((0, 'intro'), (2, 'paused'), (3, 'won'), (4, 'lost')):
        m.li(T0, mode)
        m.branch('skip_' + name, T0, MODE, ne=True)
        draw(name)
        m.branch('swap')
        m.label('skip_' + name)
    m.r(SLL, A1, ZERO, HEIGHT, 16)
    m.r(OR, A1, A1, STAR)
    draw('star')

    m.label('swap')
    m.i(SH, ZERO, IO, 0x1070)
    m.label('vblank')
    m.i(LHU, T0, IO, 0x1070)
    m.words.append(0)
    m.i(ANDI, T0, T0, 1)
    m.branch('vblank', T0)
    m.r(SLL, T0, ZERO, PAGE, 18)  # GP1 display start y = 0 or 256
    m.li(T1, 0x05000000)
    m.r(OR, T0, T0, T1)
    m.i(SW, T0, IO, GP1)
    m.i(XORI, PAGE, PAGE, 1)
    m.branch('pad')

    # A0 is a GP0 rectangle list, A1 is a packed x/y offset.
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


def game():
    m = Mips()
    m.li(IO, 0xBF800000)
    m.i(SH, ZERO, IO, 0x1074)  # Poll VBlank without interrupt callbacks.
    for cmd in (0, 0x08000001, 0x06000000 | 0x260 | 0xC60 << 12,
                0x07000000 | 16 | 256 << 10, 0x05000000, 0x03000000):
        m.out(SW, GP1, cmd)
    m.out(SW, GP0, 0xE1000400)
    m.li(PAGE, 1)
    m.li(FIRST, 0)
    m.li(HELD, 0)
    m.branch('title')
    controller(m)
    logic(m)
    render(m)
    m.label('targets')
    # Adjacent targets, including the wraparound, are reachable at top speed.
    m.words.extend((84, 204, 266, 136, 36, 156, 268, 180,
                    64, 164, 48, 168, 284, 160, 40, 148))
    artwork(m)
    return {
        'id': 'sternwache',
        'name': 'Sternwache',
        'description': 'Fange 12 Sterne. Links/rechts lenken, X startet, Start pausiert, Select zum Titel.',
        'files': {'sternwache.exe': m.exe()},
    }
