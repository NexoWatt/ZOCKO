"""Build the three original ZOCKO games as independent NTSC NROM-128 cartridges.

No compiler, ROM files or host callbacks are required. Each ROM contains its own
6502 program, graphics, font, nametable, controller reader and interrupt vectors.
The zero-page variables and game logic are near the end of this file.
"""

from struct import pack


# Five-bit rows for a small hand-drawn display alphabet. Tile 0 stays blank.
GLYPHS = {
    "A": "0e11111f111111", "B": "1e11111e11111e", "C": "0f10101010100f",
    "D": "1e11111111111e", "E": "1f10101e10101f", "F": "1f10101e101010",
    "G": "0f10101311110f", "H": "1111111f111111", "I": "0e04040404040e",
    "J": "0702020202120c", "K": "11121418141211", "L": "1010101010101f",
    "M": "111b1515111111", "N": "11191915131311", "O": "0e11111111110e",
    "P": "1e11111e101010", "Q": "0e11111115120d", "R": "1e11111e141211",
    "S": "0f10100e01011e", "T": "1f040404040404", "U": "1111111111110e",
    "V": "11111111110a04", "W": "1111111515150a", "X": "11110a040a1111",
    "Y": "11110a04040404", "Z": "1f01020408101f", "0": "0e11131519110e",
    "1": "040c040404040e", "2": "1e01010e10101f", "3": "1e01010e01011e",
    "4": "02060a121f0202", "5": "1f10101e01011e", "6": "0e10101e11110e",
    "7": "1f010204080808", "8": "0e11110e11110e", "9": "0e11110f01010e",
    "/": "01010204081010", ":": "00040000000400", "-": "0000001f000000",
    "!": "04040404040004", "+": "0004041f040400", ".": "00000000000c0c",
    "*": "000a1f1f1f0e04",
}

# Each object is a 2 by 2 assembly of 8 by 8 tiles. Dots are transparent.
SHIP = """
.......33.......
......3233......
......3233......
.....322233.....
.....322233.....
....32333223....
..133311113331..
.13232133123231.
.13232133123231.
1332321111232331
1322332222332231
1323313333133231
1311.122221.1131
1....113311....1
......1221......
.......11.......
"""
CRYSTAL = """
................
.....33333......
....3333333.....
...332333233....
..32223332223...
.3222233322223..
312222333222211.
311112333211111.
.3111123211111..
..31112321111...
...311232111....
....3112111.....
.....31211......
......311.......
.......1........
................
"""
COMET = """
..........23..1.
.........232.1..
........233211..
....111323211..2
...122233211..2.
..123332221112..
.123333322211...
.1233321122111..
1233321112211...
1233221122221...
1222222221121...
.12222121111....
.11221111111....
..111111111.....
....11111.......
................
"""
BOAT = """
......11........
......1222......
......12322.....
......11........
....11111111....
....13331331....
...1133313311...
.11111111111111.
1333333333333331
.13222222222231.
.11222222222111.
..111111111111..
....33333333....
.......11.......
.......11.......
.......11.......
"""
JELLY = """
......1111......
....11222211....
...1223333221...
..122333222221..
..123322222221..
.12222222222221.
.12211222211221.
.12211222211221.
.11222222222211.
..111111111111..
..12..12..12....
..12..12..12....
...12..12..12...
...12..12..12...
..12..12..12....
..1...1...1.....
"""
CHEST = """
................
................
..111111111111..
.13333333333331.
.13223222232231.
.13223222232231.
.11111333311111.
.13333211233331.
.11111311311111.
.12221333312221.
.12221111112221.
.12221111112221.
.13333333333331.
.11111111111111.
................
................
"""
HOOK = """
.......33.......
.......33.......
......1111......
.....132221.....
.....133221.....
.....111111.....
....11....11....
...13......31...
..13........31..
..13........31..
..132......231..
...132....231...
....13....31....
................
................
................
"""
RUNNER = """
......111111....
.....12222221...
....1223333331..
....1221111311..
.....121111311..
......1222221...
.33333111111....
....3122222111..
..1112223221211.
..121222322111..
..111111111.....
....12211121....
...12211.121....
...111...111....
...1331..13331..
...1111..11111..
"""
BOT = """
................
.333.33..33.333.
..1...1..1...1..
..1..111111..1..
.11112222221111.
.12222222222221.
..121111111121..
...1133113311...
...1133113311...
....11111111....
.....1....1.....
....12....21....
...12......21...
..12........21..
................
................
"""
BATTERY = """
......1111......
.....133331.....
....11111111....
...1333333331...
...1322232231...
...1322332231...
...1323332231...
...1333333331...
...1322333231...
...1322332231...
...1322322231...
...1322222231...
...1333333331...
....11111111....
................
................
"""


def tile(pixels):
    """Planar 2 bpp pattern data, low plane followed by high plane."""
    return bytes(sum(((pixel >> plane) & 1) << (7 - x) for x, pixel in enumerate(row))
                 for plane in range(2) for row in pixels)


def graphics(which, name):
    pixels = [bytearray(256) for _ in range(240)]
    patterns = [bytes(16)]
    letters = {" ": 0}
    for letter, rows in GLYPHS.items():
        ink = 2 if letter == "*" else 3
        letters[letter] = len(patterns)
        patterns.append(tile([[ink if row & (64 >> i) else 0 for i in range(8)]
                              for row in bytes.fromhex(rows) + b"\x00"]))

    def rect(x, y, w, h, color):
        for row in pixels[y:y+h]:
            row[x:x+w] = bytes([color]) * w

    def disk(x, y, r, color):
        for dx in range(-r, r+1):
            for dy in range(-r, r+1):
                if dx*dx + dy*dy <= r*r:
                    pixels[y+dy][x+dx] = color

    def peak(x, period, height):
        return abs(x % period - period//2) * height // (period//2)

    # Reserved header and footer bands. Two-pixel ticks mark the safe area.
    for y in (28, 208):
        rect(0, y, 256, 1, 1)
        rect(16, y, 22, 1, 2)
        rect(218, y, 22, 1, 2)
    if which == 0:
        colors = [0x01, 0x11, 0x15, 0x30,   0x01, 0x02, 0x21, 0x3c,
                  0x01, 0x02, 0x12, 0x23,   0x01, 0x0f, 0x02, 0x12]
        for x in range(8, 252, 16):
            for y in range(40, 155, 24):
                dx, dy = (y // 8) % 4, (x // 8) % 6
                pixels[y+dy][x+dx] = 2 if (x+y) % 5 == 0 else 1
        for x, y in [(56, 64), (20, 143), (148, 88), (115, 119), (233, 128)]:
            rect(x-2, y, 5, 1, 2)
            rect(x, y-2, 1, 5, 2)
            pixels[y][x] = 3
        disk(196, 74, 30, 2)
        disk(207, 72, 26, 1)
        disk(204, 61, 7, 0)
        disk(218, 73, 4, 0)
        disk(200, 80, 3, 0)
        for x in range(141, 249):
            y = 81 - (x-175)//4
            if (x-196)**2+(y-74)**2 > 32**2:
                rect(x, y, 1, 2, 2)
            rect(x, y-3, 1, 1, 3)
        for x in range(256):
            for y, shade in [(146+peak(x, 96, 27), 3),
                             (157+peak(x+25, 72, 20), 2),
                             (178+peak(x, 64, 13), 1)]:
                rect(x, y, 1, 208-y, shade)
    elif which == 1:
        colors = [0x0c, 0x1c, 0x16, 0x30,   0x0c, 0x21, 0x2c, 0x31,
                  0x0c, 0x01, 0x1c, 0x2c,   0x0c, 0x0f, 0x0b, 0x1a]
        rect(0, 32, 256, 32, 1)
        disk(195, 54, 15, 3)
        for x in range(256):
            y = 62 + peak(x, 32, 3)
            rect(x, y, 1, 9, 2)
            rect(x, y, 1, 2, 3)
            rect(x, y+5, 1, 4, 0)
            y = 192 + peak(x, 48, 7)
            rect(x, y, 1, 208-y, 1)
            rect(x, y-1, 1, 1, 3)
        for x, y in [(21, 48), (100, 54), (61, 39)]:
            rect(x, y, 22, 3, 3)
            rect(x+8, y-3, 9, 3, 3)
        for x in range(12, 253, 26):
            for y in range(80, 170, 35):
                cy = y + x % 19
                disk(x, cy, 2, 1)
                pixels[cy-1][x] = 2
                pixels[cy-5][x+2] = 1
        for x in range(0, 256, 16):
            for i in range(11 + (x // 16 * 3) % 13):
                rect(x + peak(i, 12, 4), 194-i, 3, 1, 2)
    else:
        colors = [0x04, 0x14, 0x16, 0x30,   0x04, 0x15, 0x25, 0x37,
                  0x04, 0x0f, 0x14, 0x23,   0x04, 0x0f, 0x11, 0x2c]
        rect(0, 80, 256, 48, 1)
        rect(0, 104, 256, 24, 2)
        disk(181, 84, 36, 3)
        for y in range(88, 121, 6):
            rect(145, y, 74, (y-80)//12+1, 2 if y > 100 else 1)
        for x, y in [(0, 71), (56, 58), (93, 82), (224, 50)]:
            rect(x, y, 32, 2, 2)
            rect(x+4, y-4, 18, 2, 1)
        for i in range(16):
            y = 114 + (i*27) % 42
            x = i * 16
            rect(x, y, 16, 188-y, 0)
            rect(x+3, y-4, 10, 4, 0)
            if i % 3 == 0:
                rect(x+9, y-14, 1, 10, 0)
                rect(x+9, y-14, 1, 1, 3)
            for wy in range(y+4, 183, 7):
                rect(x+4, wy, 3, 3, 2)
                if (wy+i) % 3 == 0:
                    rect(x+10, wy, 3, 3, 2)
        rect(0, 188, 256, 20, 1)
        rect(0, 188, 256, 2, 3)
        rect(0, 190, 256, 2, 2)
        for x in range(0, 256, 16):
            rect(x, 196, 10, 3, 2)

    nt = bytearray(1024)
    for y in range(30):
        for x in range(32):
            t = tile([line[8*x:8*x+8] for line in pixels[y*8:y*8+8]])
            if t not in patterns:
                patterns.append(t)
            nt[y*32+x] = patterns.index(t)
    for y in range(0, 30, 2):
        pal = 0 if y < 4 or y >= 26 else 1 if y < [16, 8, 16][which] else 2 if y < 22 else 3
        for x in range(0, 32, 2):
            shift = 2*(x//2 % 2 + 2*(y//2 % 2))
            nt[960+(y//4)*8+x//4] |= pal << shift

    def encode(text):
        return bytes(letters[c] for c in text)

    title = name.upper().ljust(13) + "  00/12   ***"
    nt[66:66+len(title)] = encode(title)
    colors += [colors[0], 0x0f, 0x2c, 0x30,    colors[0], 0x17, 0x28, 0x30,
               colors[0], 0x06, 0x26, 0x30,    colors[0], 0x02, 0x21, 0x30]
    sprites = bytearray()
    for art in ([SHIP, CRYSTAL, COMET], [BOAT, CHEST, JELLY, HOOK], [RUNNER, BATTERY, BOT])[which]:
        rows = [[0 if n == "." else int(n) for n in row] for row in art.strip().split()]
        assert len(rows) == 16 and all(len(row) == 16 for row in rows)
        for y in (0, 8):
            for x in (0, 8):
                sprites += tile([row[x:x+8] for row in rows[y:y+8]])
    sprites += tile([[0, 0, 0, 1, 3, 0, 0, 0] for _ in range(8)])
    assert len(patterns) <= 256, len(patterns)
    chr_rom = b"".join(patterns).ljust(4096, b"\0") + bytes(sprites).ljust(4096, b"\0")
    return bytes(nt), bytes(colors), chr_rom, encode


# Only addressing modes needed by these games. Branches use an inverse short
# skip over JMP, keeping all labels in range as the generated code changes.
SINGLE = {"SEI": 0x78, "CLD": 0xd8, "TXS": 0x9a, "RTI": 0x40, "RTS": 0x60,
          "INX": 0xe8, "DEX": 0xca, "TAX": 0xaa, "LSR": 0x4a, "CLC": 0x18, "SEC": 0x38}
IMMEDIATE = {"LDA": 0xa9, "LDX": 0xa2, "CMP": 0xc9, "CPX": 0xe0, "ADC": 0x69,
             "SBC": 0xe9, "AND": 0x29, "EOR": 0x49}
ABS = {"STA": 0x8d, "LDA": 0xad, "LDX": 0xae, "JMP": 0x4c, "JSR": 0x20, "INC": 0xee,
       "DEC": 0xce, "CMP": 0xcd, "BIT": 0x2c, "ADC": 0x6d, "SBC": 0xed, "ROL": 0x2e,
       "AND": 0x2d, "EOR": 0x4d}
INVERSE = {"BNE": 0xf0, "BEQ": 0xd0, "BMI": 0x10, "BPL": 0x30, "BCC": 0xb0, "BCS": 0x90}
RAM = "vblank keys edge state tick score hp shield px py tx ty ox oy dx dy speed phase hook jump".split()


class Program:
    def __init__(self):
        self.code = bytearray()
        self.symbols = {label: n for n, label in enumerate(RAM)}
        self.fixups = []

    def data(self, label, data=b""):
        if label in self.symbols:
            raise ValueError(f"duplicate label {label}")
        self.symbols[label] = 0xc000 + len(self.code)
        self.code += data

    def emit(self, source):
        for command in source.replace("\n", "|").split("|"):
            parts = command.strip().split()
            if not parts:
                continue
            op = parts[0]
            if op.endswith(":"):
                self.data(op[:-1])
            elif op in SINGLE:
                self.code.append(SINGLE[op])
            elif parts[1].startswith("#"):
                self.code.extend((IMMEDIATE[op], int(parts[1][1:], 0)))
            else:
                arg = parts[1]
                if op in INVERSE:
                    self.code.extend((INVERSE[op], 3, 0x4c))
                elif arg.endswith(",X"):
                    self.code.append({"LDA": 0xbd, "STA": 0x9d}[op])
                    arg = arg[:-2]
                else:
                    self.code.append(ABS[op])
                self.fixups.append((len(self.code), arg))
                self.code += b"\0\0"

    def link(self):
        for pos, ref in self.fixups:
            name, _, offset = ref.partition("+")
            value = self.symbols[name] if name in self.symbols else int(name, 0)
            self.code[pos:pos+2] = pack("<H", value + int(offset or 0))
        assert len(self.code) <= 16378
        vectors = pack("<HHH", *(self.symbols[key] for key in ("nmi", "reset", "irq")))
        return bytes(self.code).ljust(16378, b"\xff") + vectors


def engine(p, which):
    p.emit("""
    reset:
        SEI | CLD | LDX #255 | TXS
        LDA #64 | STA 0x4017
        LDA #0 | STA 0x4010 | STA 0x2000 | STA 0x2001
        BIT 0x2002
    sync1:
        BIT 0x2002 | BPL sync1
        LDX #0
    clear:
        LDA #0 | STA 0,X
        LDA #255 | STA 0x200,X | INX | BNE clear
    sync2:
        BIT 0x2002 | BPL sync2
        LDA #63 | STA 0x2006 | LDA #0 | STA 0x2006 | LDX #0
    setpal:
        LDA palette,X | STA 0x2007 | INX | CPX #32 | BNE setpal
        LDA #32 | STA 0x2006 | LDA #0 | STA 0x2006 | LDX #0
    """)
    for n in range(4):
        p.emit(f"page{n}: | LDA scene+{256*n},X | STA 0x2007 | INX | BNE page{n}")
    p.emit("""
        LDA #1 | STA 0x4015
        LDA #0 | STA 0x4001
        LDA #136 | STA 0x2000
        JSR init | JSR draw
    wait:
        LDA vblank | BEQ wait
        LDA #0 | STA vblank | STA 0x2003
        LDA #2 | STA 0x4014
        BIT 0x2002
        LDA #32 | STA 0x2006 | LDA #81 | STA 0x2006
        LDX score | LDA tens,X | STA 0x2007 | LDA units,X | STA 0x2007
        LDA #32 | STA 0x2006 | LDA #89 | STA 0x2006
        LDX hp
        LDA life,X | STA 0x2007
        LDA life+4,X | STA 0x2007
        LDA life+8,X | STA 0x2007
        LDA #35 | STA 0x2006 | LDA #98 | STA 0x2006
        LDX state | LDA offsets,X | TAX
    """)
    # Write a 28-character prompt in the same vblank as OAM and HUD.
    for i in range(28):
        p.emit(f"LDA prompts+{i},X | STA 0x2007")
    p.emit("""
        LDA #0 | STA 0x2005 | STA 0x2005
        LDA #30 | STA 0x2001
        LDA keys | EOR #255 | STA edge
        LDA #1 | STA 0x4016 | LDA #0 | STA 0x4016 | LDX #8
    pad:
        LDA 0x4016 | LSR | ROL keys | DEX | BNE pad
        LDA keys | AND edge | STA edge
        LDA state | BEQ ready | CMP #1 | BEQ active
        LDA edge | AND #16 | BEQ redraw
        LDA state | CMP #2 | BEQ resume
        JSR init | JMP resume
    ready:
        LDA keys | AND #159 | BEQ redraw
    resume:
        LDA #1 | STA state | JMP step
    active:
        LDA edge | AND #16 | BEQ step
        LDA #2 | STA state | JMP redraw
    step:
        INC tick
        LDA shield | BEQ run | DEC shield
    run:
        JSR update
    redraw:
        JSR draw | JMP wait
    nmi:
        INC vblank
    irq:
        RTI
    init:
        LDA #0 | STA state | STA tick | STA shield | STA score | STA jump | STA phase
        LDA #3 | STA hp
        LDA #1 | STA dx | STA dy
    """)
    for label, value in zip(("px", "py", "ox", "oy", "hook"),
                            [(116, 117, 18, 54, 0), (116, 48, 212, 111, 63), (60, 171, 238, 171, 0)][which]):
        p.emit(f"LDA #{value} | STA {label}")
    if which == 0:
        p.emit("LDA #222 | STA dx2 | LDA #166 | STA dy2")
    p.emit("target: | LDX score | LDA targetsY,X | STA ty")
    if which == 2:
        # Alternate a low pickup halfway between drones with a high pickup
        # just above one. Each missed pickup returns at the same safe phase.
        p.emit("""
            LDA score | AND #1 | BNE overbot
            LDA ox | CMP #120 | BCS ahead
            CLC | ADC #120 | STA tx | RTS
        ahead:
            SEC | SBC #120 | STA tx | RTS
        overbot:
            LDA ox | STA tx | RTS
        """)
    else:
        p.emit("LDA targetsX,X | STA tx | RTS")
    p.emit("""
    collect:
        INC score
        LDA #65 | STA 0x4000 | LDA #104 | STA 0x4002 | LDA #8 | STA 0x4003
        LDA score | CMP #12 | BCC target
        LDA #3 | STA state | RTS
    hit:
        LDA shield | BNE safe
        LDA #132 | STA 0x4000 | LDA #244 | STA 0x4002 | LDA #10 | STA 0x4003
        LDA #90 | STA shield | DEC hp | BNE safe
        LDA #4 | STA state
    safe:
        RTS
    action:
        LDA #67 | STA 0x4000 | LDA #222 | STA 0x4002 | LDA #8 | STA 0x4003
        RTS
    """)


def move(p, axis, low, high, less, more):
    # Stay a full tile inside the TV-safe rectangle, even with turbo engaged.
    reg = "p" + axis
    p.emit(f"""
        LDA keys | AND #{less} | BEQ plus{axis}
        LDA {reg} | SEC | SBC speed | CMP #{low} | BCS store{axis}
        LDA #{low} | JMP store{axis}
    plus{axis}:
        LDA keys | AND #{more} | BEQ done{axis}
        LDA {reg} | CLC | ADC speed | CMP #{high} | BCC store{axis}
        LDA #{high}
    store{axis}:
        STA {reg}
    done{axis}:
    """)


def collide(p, label, x, y, other_x, other_y, action, radius=12):
    for a, b in ((x, other_x), (y, other_y)):
        p.emit(f"LDA {a} | SEC | SBC {b} | CLC | ADC #{radius} | CMP #{2*radius+1} | BCS {label}")
    p.emit(action)
    p.emit(label + ":")


def bounce(p, axis, low, high):
    p.emit(f"""
        LDA o{axis} | CLC | ADC d{axis} | STA o{axis}
        CMP #{low} | BCC turn{axis}
        CMP #{high} | BCC fine{axis}
    turn{axis}:
        LDA d{axis} | EOR #255 | CLC | ADC #1 | STA d{axis}
    fine{axis}:
    """)


def moon(p):
    p.emit("""
    update:
        LDA keys | AND #128 | BEQ cruise
        LDA #4 | JMP throttle
    cruise:
        LDA #2
    throttle:
        STA speed
    """)
    move(p, "x", 12, 228, 2, 1)
    move(p, "y", 33, 187, 8, 4)
    for axis, low, high in (("x", 14, 226), ("y", 34, 186)):
        bounce(p, axis, low, high)
    p.emit("""
        LDA #240 | SEC | SBC ox | STA dx2
        LDA #220 | SEC | SBC oy | STA dy2
    """)
    collide(p, "next", "px", "py", "ox", "oy", "JSR hit")
    collide(p, "away", "px", "py", "dx2", "dy2", "JSR hit")
    p.emit("LDA hp | BEQ done")
    collide(p, "done", "px", "py", "tx", "ty", "JSR collect")
    p.emit("RTS")


def dive(p):
    p.emit("""
    update:
        LDA ox | CLC | ADC dx | STA ox
        CMP #12 | BCC east | CMP #228 | BCC crane
        LDA #254 | STA dx | JMP crane
    east:
        LDA #2 | STA dx
    crane:
        LDA phase | CMP #1 | BEQ descend | CMP #2 | BEQ retract
        LDA #3 | STA speed
    """)
    move(p, "x", 12, 228, 2, 1)
    p.emit("""
        LDA edge | AND #128 | BEQ idle
        JSR action | LDA #1 | STA phase
    descend:
        LDA hook | CLC | ADC #3 | STA hook
    """)
    collide(p, "clearwater", "px", "hook", "ox", "oy", "JSR hit | JMP lift", 11)
    collide(p, "miss", "px", "hook", "tx", "ty", "JSR collect | JMP lift", 12)
    p.emit("""
        LDA hook | CMP #182 | BCC idle
    lift:
        LDA #2 | STA phase | RTS
    retract:
        LDA hook | SEC | SBC #5 | STA hook | CMP #64 | BCS idle
        LDA #63 | STA hook | LDA #0 | STA phase
    idle:
        RTS
    """)


def runner(p):
    p.emit("""
    update:
        LDA #2 | STA speed
    """)
    move(p, "x", 12, 201, 2, 1)
    p.emit("""
        LDA jump | BNE airborne
        LDA edge | AND #128 | BEQ track
        JSR action | INC jump
    airborne:
        LDX jump | LDA arc,X | STA py | INC jump
        LDA jump | CMP #49 | BCC track
        LDA #0 | STA jump
    track:
        LDA score | CMP #6 | BCC roll | INC speed
    roll:
        LDA tx | SEC | SBC speed | STA tx | BCS robot
        CLC | ADC #240 | STA tx
    robot:
        LDA ox | SEC | SBC speed | STA ox | BCS test
        CLC | ADC #240 | STA ox
    test:
    """)
    collide(p, "cell", "px", "py", "ox", "oy", "JSR hit", 10)
    p.emit("LDA hp | BEQ done")
    collide(p, "done", "px", "py", "tx", "ty", "JSR collect", 13)
    p.emit("RTS")


def object16(p, slot, graphic, palette, x, y):
    """Emit the four OAM records for one metasprite."""
    for q in range(4):
        base = 512 + slot*16 + q*4
        p.emit(f"""
            LDA {y} | CLC | ADC #{(q//2)*8} | STA {base}
            LDA #{4*graphic+q} | STA {base+1}
            LDA #{palette} | STA {base+2}
            LDA {x} | CLC | ADC #{(q%2)*8} | STA {base+3}
        """)


def draw(p, which):
    p.emit("draw: | LDA shield | BEQ show | AND #4 | BEQ show")
    for i in range(4):
        p.emit(f"LDA #255 | STA {512+i*4}")
    p.emit("JMP rest | show:")
    object16(p, 0, 0, 0, "px", "py")
    p.emit("rest:")
    object16(p, 1, 1, 1, "tx", "ty")
    object16(p, 2, 2, 2, "ox", "oy")
    if which == 0:
        object16(p, 3, 2, 2, "dx2", "dy2")
    elif which == 1:
        object16(p, 3, 3, 3, "px", "hook")
        for i in range(15):
            base = 576+i*4
            top = 63+i*8
            p.emit(f"""
                LDA hook | CMP #{top+5} | BCC hide{i}
                LDA #{top} | STA {base} | LDA #16 | STA {base+1}
                LDA #3 | STA {base+2} | LDA px | CLC | ADC #4 | STA {base+3}
                JMP rope{i}
            hide{i}:
                LDA #255 | STA {base}
            rope{i}:
            """)
    p.emit("RTS")


TITLES = [
    ("mondkurier", "Mondkurier", "Steuerkreuz zum Fliegen, A für Schub. Sammle 12 Kristalle und meide die roten Kometen."),
    ("tiefenlot", "Tiefenlot", "Links und rechts lenken das Boot. Drücke A, um 12 Truhen zu bergen. Achte auf die Qualle."),
    ("dachfunk", "Dachfunk", "Laufe mit links und rechts. Springe mit A über die Drohnen und sammle 12 Akkus."),
]


def cartridge(which, title):
    scene, palette, patterns, encode = graphics(which, title)
    p = Program()
    p.symbols.update(dx2=len(RAM), dy2=len(RAM)+1)
    engine(p, which)
    (moon, dive, runner)[which](p)
    draw(p, which)
    p.data("palette", palette)
    p.data("scene", scene)
    p.data("arc", bytes(171 - i*(48-i)*56//576 for i in range(49)))
    if which != 2:
        p.data("targetsX", bytes([
            [58, 181, 203, 32, 90, 169, 30, 138, 220, 67, 175, 101],
            [72, 176, 21, 130, 205, 56, 167, 112, 31, 212, 72, 136],
        ][which]))
    p.data("targetsY", bytes([
        [85, 100, 171, 44, 153, 63, 168, 111, 68, 91, 150, 40],
        [166, 157, 170, 144, 164, 174, 143, 166, 144, 161, 170, 150],
        [170, 120, 169, 126, 171, 116, 171, 122, 171, 119, 170, 127],
    ][which]))
    p.data("tens", encode("0000000000111"))
    p.data("units", encode("0123456789012"))
    p.data("life", encode(" ***  **   *"))
    instruction = ["PAD: FLIEGEN   A: SCHUB", "L/R: BOOT   A: GREIFER", "L/R: LAUFEN   A: SPRUNG"][which]
    prompts = [instruction, instruction, "PAUSE   START: WEITER", "GESCHAFFT!  START: NEU", "SPIELENDE   START: NEU"]
    p.data("offsets", bytes(i*28 for i in range(len(prompts))))
    p.data("prompts", encode("".join(line.center(28) for line in prompts)))
    return b"NES\x1a\x01\x01" + bytes(10) + p.link() + patterns


def games():
    return [dict(id=key, name=name, description=guide, data=cartridge(i, name))
            for i, (key, name, guide) in enumerate(TITLES)]
