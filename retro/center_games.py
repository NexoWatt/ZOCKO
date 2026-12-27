"""Two ZOCKO Game Center cartridges. Generate NTSC iNES NROM-128."""
from .homebrew import GLYPHS, Program, move, object16, tile

# Name table corner of each 40x8 glass pane. Their state lives at $20–$2b.
PANES = [(x, y) for y in (56, 80, 104) for x in (32, 80, 136, 184)]
CRAFT = """
.......33.......
......3223......
......3223......
.....322223.....
.....323323.....
.3..32133123..3.
.3..32111123..3.
.23321222212332.
.32122233222123.
3211223333221123
3212233113322123
3213111221113123
31..13233231..13
1...132..231...1
.....3....3.....
.....2....2.....
"""
DRONE = """
..3..........3..
..23........32..
...2111111112...
..123333333321..
.12222222222221.
1222111111112221
1221133113311221
.12113311331121.
.12111111111121.
.1.1222222221.1.
31..13333331..13
2.11.122221.11.2
.12...1111...21.
.3............3.
................
................
"""
BURST = """
...3........2...
...23..3...32...
.1..2..3..32..1.
..12..3.3...21..
...2.3...3..2...
..3.3.....3..3..
..3........3.3..
12............21
..3........3.3..
..3.3.....3..3..
...2.3...3..2...
..12..3.3...21..
.1..2..3..32..1.
...23..3...32...
...3........2...
................
"""


def artwork(space):
    # First pattern table for scenery and letters, second for OAM sprites.
    patterns = [bytes(16)]
    letters = {" ": 0}
    for char, glyph in GLYPHS.items():
        letters[char] = len(patterns)
        ink = 2 if char == "*" else 3
        patterns.append(tile([[ink if row & (64 >> x) else 0 for x in range(8)]
                              for row in bytes.fromhex(glyph) + bytes(1)]))

    def text(line):
        return bytes(letters[c] for c in line)

    scene = bytearray(1024)
    pixels = [bytearray(256) for _ in range(240)]

    def rect(x, y, w, h, color):
        for row in pixels[y:y+h]:
            row[x:x+w] = bytes([color]) * w

    for y in (28, 208):
        rect(0, y, 256, 1, 1)
        for x in (16, 216):
            rect(x, y, 24, 1, 2)
    for x in (7, 247):
        rect(x, 32, 2, 172, 1)
        for y in range(32, 201, 16):
            rect(x, y, 2, 4, 3)
    if space:
        # Pale orbital rings above the skyline of the station.
        colors = [0x01, 0x11, 0x26, 0x30, 0x01, 0x02, 0x12, 0x22,
                  0x01, 0x02, 0x11, 0x21, 0x01, 0x0f, 0x1c, 0x2c]
        for x in range(18, 245, 16):
            for y in range(36, 172, 16):
                pixels[y+x % 7][x+y % 5] = 2 if (x+y) % 3 else 3
        for y in range(47, 123):
            for x in range(128, 207):
                if (x-167)**2+(y-84)**2 <= 37**2:
                    pixels[y][x] = 1 if (x-180)**2+(y-88)**2 < 40**2 else 2
        for x in range(99, 233):
            y = 106 - (x-164)//3
            rect(x, y, 1, 2, 2)
            rect(x, y-3, 1, 1, 3)
        for x in range(16, 244, 16):
            h = 2 + (x // 16 * 5 % 11)
            rect(x, 206-h, 12, h, 1)
            rect(x+2, 207-h, 3, 1, 2)
        for x in range(16, 243, 8):
            rect(x, 179, 5, 1, 3)
    else:
        colors = [0x03, 0x13, 0x26, 0x30, 0x03, 0x12, 0x2c, 0x30,
                  0x03, 0x14, 0x24, 0x34, 0x03, 0x16, 0x26, 0x37]
        for x in range(16, 241, 16):
            for y in range(35, 136, 16):
                pixels[y][x] = 1
        for y in range(114, 167):
            r = int((26**2 - (y-140)**2)**.5)
            if y < 141 or y % 5 > 1:
                rect(128-r, y, 2*r, 1, 3 if y < 140 else 2)
        for x in range(10, 246):
            h = abs((x-17) % 64 - 32) // 2
            rect(x, 162-h, 1, h+6, 1)
            rect(x, 162-h, 1, 1, 2)
        for y in (168, 170, 174, 181, 193):
            rect(10, y, 236, 1, 1)
        for y in range(168, 208):
            for j in range(-9, 10):
                x = 128 + (y-156)*j//2
                if 10 <= x < 246:
                    pixels[y][x] = 1
    for y in range(30):
        for x in range(32):
            pattern = tile([line[8*x:8*x+8] for line in pixels[y*8:y*8+8]])
            if pattern not in patterns:
                patterns.append(pattern)
            scene[y*32+x] = patterns.index(pattern)
    for y in range(0, 30, 2):
        pal = 0 if y < 4 or y >= 26 else (1 if y < 8 else 2 if y < 12 else 3)
        if space and 4 <= y < 26:
            pal = 1 if y < 16 else 2 if y < 22 else 3
        for x in range(0, 32, 2):
            scene[960 + y//4*8 + x//4] |= pal << (x % 4 + 2*(y % 4))
    title = ("NEBELWACHT" if space else "PRISMAPULS").ljust(15) + ("00/18" if space else "00/12") + "   ***"
    scene[66:66+len(title)] = text(title)
    pane = len(patterns)
    for i in range(5):
        patterns.append(tile([[0 if (x in (0, 39) or y == 7) else
                               3 if y == 0 or (x+y) % 31 < 3 else 1 if y >= 5 else 2
                               for x in range(8*i, 8*i+8)] for y in range(8)]))
    sprites = bytearray()
    for art in (CRAFT, DRONE, BURST):
        rows = [[0 if c == '.' else int(c) for c in line] for line in art.split()]
        assert len(rows) == 16 and all(len(row) == 16 for row in rows)
        for y in (0, 8):
            for x in (0, 8):
                sprites += tile([row[x:x+8] for row in rows[y:y+8]])
    for art in ('.333333. 33222333 32232223 32222223 32222223 32222223 33111133 .333333.',
                '...33... ..2332.. ..2332.. ..2332.. ..2332.. ..1221.. ...11... ...11...'):
        sprites += tile([[0 if n == '.' else int(n) for n in row] for row in art.split()])
    for i in range(4):
        sprites += tile([[0 if x in (0, 31) and y in (0, 7) else
                          3 if y < 2 else 1 if y > 5 or x in (4, 27) else 2
                          for x in range(8*i, 8*i+8)] for y in range(8)])
    for pal in ([0x0f, 0x2c, 0x30], [0x06, 0x26, 0x37], [0x07, 0x28, 0x30], [0x0f, 0x2a, 0x30]):
        colors.extend([colors[0], *pal])
    assert len(patterns) <= 256, len(patterns)
    chr_rom = b''.join(patterns).ljust(4096, b'\0') + sprites.ljust(4096, b'\0')
    return scene, bytes(colors), chr_rom, text, pane


def set_address(p, addr):
    p.emit(f'LDA #{addr >> 8} | STA 0x2006 | LDA #{addr & 255} | STA 0x2006')


def engine(p, space, pane):
    p.emit("""
    reset:
        SEI | CLD | LDX #255 | TXS
        LDA #64 | STA 0x4017
        LDA #0 | STA 0x4015 | STA 0x4010 | STA 0x2000 | STA 0x2001
        BIT 0x2002
    sync1:
        BIT 0x2002 | BPL sync1
        LDX #0
    clear:
        LDA #0 | STA 0,X | LDA #255 | STA 0x200,X | INX | BNE clear
    sync2:
        BIT 0x2002 | BPL sync2
    """)
    set_address(p, 0x3f00)
    p.emit("LDX #0 | setpal: | LDA palette,X | STA 0x2007 | INX | CPX #32 | BNE setpal")
    set_address(p, 0x2000)
    p.emit("LDX #0")
    for n in range(4):
        p.emit(f"page{n}: | LDA scene+{256*n},X | STA 0x2007 | INX | BNE page{n}")
    p.emit("""
        JSR init | JSR draw
        LDA #136 | STA 0x2000
    wait:
        LDA vblank | BEQ wait
        LDA #0 | STA vblank | STA 0x2003
        LDA #2 | STA 0x4014 | BIT 0x2002
    """)
    set_address(p, 0x2051)
    p.emit("LDX score | LDA tens,X | STA 0x2007 | LDA units,X | STA 0x2007")
    set_address(p, 0x2059)
    p.emit("LDX hp")
    for off in (0, 4, 8):
        p.emit(f"LDA life+{off},X | STA 0x2007")
    set_address(p, 0x2362)
    p.emit("LDX state | LDA offsets,X | TAX")
    for i in range(28):
        p.emit(f"LDA prompts+{i},X | STA 0x2007")
    if not space:
        for i, (x, y) in enumerate(PANES):
            set_address(p, 0x2000 + y//8*32 + x//8)
            p.emit(f"LDX {32+i}")
            for j in range(5):
                p.emit(f"LDA glass+{j},X | STA 0x2007")
        p.data('endtiles')
    p.emit("""
        LDA #0 | STA 0x2005 | STA 0x2005 | LDA #30 | STA 0x2001
        LDA keys | EOR #255 | STA edge
        LDA #1 | STA 0x4016 | LDA #0 | STA 0x4016 | LDX #8
    pad:
        LDA 0x4016 | LSR | ROL keys | DEX | BNE pad
        LDA keys | AND edge | STA edge
        LDA state | BEQ ready | CMP #1 | BEQ active
        LDA edge | AND #16 | BEQ redraw
        LDA state | CMP #2 | BEQ resume
        JSR init | JMP redraw
    ready:
        LDA keys | AND #147 | BEQ redraw
    resume:
        LDA #1 | STA state | JMP step
    active:
        LDA edge | AND #16 | BEQ step
        LDA #2 | STA state | JMP redraw
    step:
        INC tick | LDA shield | BEQ update_now | DEC shield
    update_now:
        JSR update
    redraw:
        JSR draw | JMP wait
    nmi:
        INC vblank
    irq:
        RTI
    init:
        LDA #0 | STA state | STA tick | STA shield | STA score | STA phase | STA hook
        STA 0x4015 | LDA #9 | STA 0x4015
        LDA #3 | STA hp
    """)


def effects(p, space):
    # Pulse 1 and noise only. The NES envelope and length counters finish
    # each burst without a per-frame audio loop, even when play is paused.
    if space:
        p.emit("""
        launch:
            LDA #0x82 | STA 0x4001
            LDA #0x40 | STA 0x4000 | LDA #96 | STA 0x4002 | LDA #0 | STA 0x4003
            RTS
        impact:
            LDA #8 | JMP scatter
        """)
    else:
        p.emit("""
        launch:
            LDA #212 | JMP ping
        impact:
            LDA #84 | JSR ping
            LDA #3 | JMP scatter
        ping:
            STA 0x4002 | LDA #8 | STA 0x4001
            LDA #0x40 | STA 0x4000 | LDA #0 | STA 0x4003
            RTS
        """)
    p.emit("""
    damage:
        LDA #13
    scatter:
        STA 0x400e | LDA #1 | STA 0x400c | LDA #16 | STA 0x400f
        RTS
    """)


def sprite(p, n, x, y, tile_id, palette, offset=0):
    addr = 512 + 4*n
    p.emit(f"""LDA {y} | STA {addr} | LDA #{tile_id} | STA {addr+1}
        LDA #{palette} | STA {addr+2} | LDA {x} | CLC | ADC #{offset} | STA {addr+3}""")


def reverse(p, var):
    p.emit(f"LDA {var} | EOR #255 | CLC | ADC #1 | STA {var}")


def prism(p):
    p.emit("LDA #0")
    for i in range(12):
        p.emit(f'STA {32+i}')
    p.emit("""
        LDA #112 | STA px | LDA #188 | STA py | JMP serve
    update:
        LDA #4 | STA speed | LDA keys | AND #64 | BEQ slide
        LDA #2 | STA speed
    slide:
    """)
    move(p, 'x', 10, 214, 2, 1)
    p.emit("""
        LDA phase | BNE fly
    serve:
        LDA px | CLC | ADC #12 | STA ox
        LDA #180 | STA oy | LDA #254 | STA dy
        LDA keys | AND #128 | BEQ rest
        JSR launch | INC phase | LDA keys | AND #2 | BNE leftward
        LDA #1 | STA dx | RTS
    leftward:
        LDA #255 | STA dx
    rest:
        RTS
    fly:
        LDA ox | CLC | ADC dx | STA ox
        CMP #12 | BCC turnx | CMP #237 | BCC move_y
    turnx:
    """)
    reverse(p, 'dx')
    p.emit("""
    move_y:
        LDA oy | CLC | ADC dy | STA oy
        CMP #32 | BCC top | CMP #180 | BCC blocks
        LDA dy | BMI rest
        LDA oy | CMP #182 | BCS missed
        LDA ox | SEC | SBC px | CLC | ADC #6
        CMP #38 | BCS rest
        TAX | LDA angles,X | STA dx | JSR launch
    top:
        LDA oy | CMP #32 | BCS up
        LDA #2 | STA dy | RTS
    up:
        LDA #254 | STA dy | RTS
    missed:
        CMP #201 | BCC rest
        JSR damage | LDA #0 | STA phase | DEC hp | BNE serve
        LDA #4 | STA state | RTS
    blocks:
    """)
    for i, (x, y) in enumerate(PANES):
        p.emit(f"""
            LDA {32+i} | BNE skip{i}
            LDA ox | CMP #{x-6} | BCC skip{i} | CMP #{x+39} | BCS skip{i}
            LDA oy | CMP #{y-8} | BCC skip{i} | CMP #{y+7} | BCS skip{i}
            LDA #5 | STA {32+i} | JMP break_pane
        skip{i}:
        """)
    p.emit("RTS | break_pane: | JSR impact | INC score | LDA score | CMP #12 | BCC rebound | LDA #3 | STA state")
    p.emit("rebound:")
    reverse(p, 'dy')
    p.emit("RTS | draw:")
    sprite(p, 0, 'ox', 'oy', 12, 2)
    for n in range(4):
        sprite(p, n+1, 'px', 'py', 14+n, 0, n*8)
    p.emit("RTS")
    p.data("angles", bytes([254]*9+[255]*10+[1]*10+[2]*9))


def guard(p):
    # Three independent drone lanes. One bolt must leave the field or hit a
    # drone before the next fires. Left/right and fire are sampled every frame.
    for i, x in enumerate((28, 194, 109)):
        p.emit(f"""LDA #{x} | STA {32+i}
            LDA #{35+i*41} | STA {35+i} | LDA #{255 if i == 1 else 1} | STA {38+i}""")
    p.emit("""
        LDA #120 | STA px | LDA #184 | STA py | LDA #255 | STA ty | RTS
    update:
        LDA #4 | STA speed | LDA keys | AND #64 | BEQ slide
        LDA #2 | STA speed
    slide:
    """)
    move(p, 'x', 11, 229, 2, 1)
    p.emit("""
        LDA ty | CMP #255 | BEQ fire
        SEC | SBC #6 | CMP #32 | BCS airborne
        LDA #255
    airborne:
        STA ty | JMP advance
    fire:
        LDA keys | AND #128 | BEQ advance
        LDA px | CLC | ADC #4 | STA tx
        LDA #173 | STA ty | JSR launch
    advance:
        LDA tick | AND #1 | BNE test
    """)
    for i in range(3):
        x, y, d = 32+i, 35+i, 38+i
        p.emit(f"""LDA {x} | CLC | ADC {d} | STA {x}
            CMP #14 | BCC turn{i} | CMP #226 | BCC forward{i}
        turn{i}:
        """)
        reverse(p, str(d))
        p.emit(f"""forward{i}:
            INC {y} | LDA score | CMP #6 | BCC moved{i}
            CMP #12 | BCS accelerate{i} | LDA tick | AND #2 | BNE moved{i}
        accelerate{i}:
            INC {y}
        moved{i}:
        """)
    p.emit("test:")
    for i in range(3):
        x, y = 32+i, 35+i
        p.emit(f"""
            LDA ty | CMP #255 | BEQ check{i}
            LDA tx | SEC | SBC {x} | CLC | ADC #5 | CMP #19 | BCS check{i}
            LDA ty | SEC | SBC {y} | CLC | ADC #6 | CMP #20 | BCS check{i}
            LDA #255 | STA ty | LDA {x} | STA ox | LDA {y} | STA oy
            JSR impact | LDA #8 | STA shield | INC score | LDA score | CMP #18 | BCC spawn{i}
            LDA #3 | STA state | JMP spawn{i}
        check{i}:
            LDA {y} | CMP #165 | BCC continue{i}
            JSR damage | DEC hp | BNE spawn{i} | LDA #4 | STA state
        spawn{i}:
            LDA #32 | STA {y}
            LDA tick | AND #127 | CLC | ADC #{16+i*38} | STA {x}
            LDA state | CMP #1 | BNE finish
        continue{i}:
        """)
    p.emit("finish: | RTS | draw:")
    object16(p, 0, 0, 0, "px", "py")
    sprite(p, 4, 'tx', 'ty', 13, 2)
    for i in range(3):
        object16(p, i+2, 1, 1, str(32+i), str(35+i))
    p.emit("LDA shield | BNE burst")
    for j in range(4):
        p.emit(f"LDA #255 | STA {592+4*j}")
    p.emit("RTS | burst:")
    object16(p, 5, 2, 2, "ox", "oy")
    p.emit("RTS")


def cartridge(space):
    scene, palette, patterns, encode, pane = artwork(space)
    p = Program()
    engine(p, space, pane)
    (guard if space else prism)(p)
    effects(p, space)
    p.data("palette", palette)
    p.data("scene", scene)
    p.data("glass", bytes(range(pane, pane+5)) + bytes(5))
    p.data("tens", encode("0000000000111111111"))
    p.data("units", encode("0123456789012345678"))
    p.data("life", encode(" ***  **   *"))
    instruction = "L/R: LENKEN   A: FEUER" if space else "L/R: LENKEN   A: AUFSCHLAG"
    prompts = [instruction, instruction, "PAUSE   START: WEITER", "GESCHAFFT!  START: NEU", "SPIELENDE   START: NEU"]
    p.data("offsets", bytes(i*28 for i in range(len(prompts))))
    p.data("prompts", encode("".join(line.center(28) for line in prompts)))
    return b"NES\x1a\x01\x01" + bytes(10) + p.link() + patterns


def games():
    return [
        ("prismapuls", "Prismapuls",
         "Links und rechts bewegen den Schläger. Starte mit A und triff alle 12 Glasfelder. B bremst den Schläger.",
         cartridge(False)),
        ("nebelwacht", "Nebelwacht",
         "Verteidige die Station gegen 18 Drohnen. Steuere nach links und rechts, halte A zum Feuern und B zum Zielen.",
         cartridge(True)),
    ]
