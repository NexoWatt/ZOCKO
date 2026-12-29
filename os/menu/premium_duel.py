"""Orbit-Duell. Original split-screen NES game for the local Party Stream."""
from pathlib import Path
import runpy


def cartridge():
    # Build with the project's own NROM assembler and original ship tiles.
    lib = runpy.run_path(str(Path(__file__).resolve().parents[2] / "retro/homebrew.py"))
    p = lib["Program"]()
    scene, palette, tiles, encode = lib["graphics"](0, "Orbit Duell")
    board = bytearray(1024)
    for row in (0, 15):
        for i in range(13):
            board[(row+2+i)*32:(row+3+i)*32] = scene[(4+i)*32:(5+i)*32]
        title = encode("  P1   ORBIT DUELL     0/8  " if not row else "  P2   ORBIT DUELL     0/8  ")
        pos = (row+1)*32 + 2
        board[pos:pos+28] = title
    # Match the scene's sky palette. Independent texture origins per half.
    board[960:] = bytes([0x55]*64)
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
        LDA #136 | STA 0x2000
    init:
        LDA #0 | STA state | STA score | STA hp
        LDA #28 | STA px | STA ox
        LDA #54 | STA py | LDA #174 | STA oy
        JSR draw
    wait:
        LDA vblank | BEQ wait
        LDA #0 | STA vblank | STA 0x2003
        LDA #2 | STA 0x4014 | BIT 0x2002
    """)
    for row, name in ((1,"score"), (16,"hp")):
        pos = 0x2000 + row*32 + 25
        p.emit(f"""
        LDA #{pos>>8} | STA 0x2006 | LDA #{pos&255} | STA 0x2006
        LDX {name} | LDA digits,X | STA 0x2007
        LDA #{pos>>8} | STA 0x2006 | LDA #{(pos&255)-16} | STA 0x2006
        LDX state | LDA offsets,X | TAX
        """)
        for i in range(13):
            p.emit(f"LDA messages+{i},X | STA 0x2007")
    p.emit("""
        LDA #0 | STA 0x2005 | STA 0x2005
        LDA #30 | STA 0x2001
        LDA #1 | STA 0x4016 | LDA #0 | STA 0x4016 | LDX #8
    pad:
        LDA 0x4016 | LSR | ROL keys | LDA 0x4017 | LSR | ROL edge
        DEX | BNE pad
        LDA state | BEQ step
        LDA keys | AND #16 | BEQ wait | JMP init
    step:
    """)
    # Independent pads and identical courses. A simultaneous finish is a tie.
    for n, (keys, x, y, target_x, target_y, points, base) in enumerate((
            ("keys", "px", "py", "tx", "ty", "score", 0),
            ("edge", "ox", "oy", "dx", "dy", "hp", 120))):
        p.emit(f"""
            LDA #1 | STA speed | LDA {keys} | AND #128 | BEQ slow{n}
            INC speed
        slow{n}:
        """)
        for axis, low, high, minus, plus in ((x, 8, 232, 2, 1), (y, 20+base, 100+base, 8, 4)):
            p.emit(f"""
                LDA {keys} | AND #{minus} | BEQ pos{axis}
                LDA {axis} | SEC | SBC speed | CMP #{low} | BCS set{axis}
                LDA #{low} | JMP set{axis}
            pos{axis}:
                LDA {keys} | AND #{plus} | BEQ end{axis}
                LDA {axis} | CLC | ADC speed | CMP #{high} | BCC set{axis}
                LDA #{high}
            set{axis}:
                STA {axis}
            end{axis}:
            """)
        lib["collide"](p, f"miss{n}", x, y, target_x, target_y,
                       f"INC {points} | LDA #69 | STA 0x4000 | LDA #{94+58*n} | STA 0x4002 | LDA #8 | STA 0x4003", 11)
        p.emit(f"LDA {points} | CMP #8 | BNE next{n} | LDA state | CLC | ADC #{n+1} | STA state | next{n}:")
    p.emit("""
        JSR draw | JMP wait
    nmi:
        INC vblank
    irq:
        RTI
    draw:
        LDX score | LDA xs,X | STA tx | LDA ys,X | STA ty
        LDX hp | LDA xs,X | STA dx | LDA ys,X | CLC | ADC #120 | STA dy
    """)
    for i, (sprite, color, x, y) in enumerate(((0,0,"px","py"),(1,1,"tx","ty"),(0,3,"ox","oy"),(1,1,"dx","dy"))):
        lib["object16"](p, i, sprite, color, x, y)
    p.emit("RTS")
    p.data("palette", palette)
    p.data("scene", board)
    p.data("xs", bytes([160,216,63,172,40,104,224,32,160]))
    p.data("ys", bytes([54,92,32,72,97,46,26,54,54]))
    p.data("digits", encode("012345678"))
    p.data("messages", encode("".join(s.center(13) for s in ("ORBIT DUELL","P1 GEWINNT","P2 GEWINNT","GLEICHSTAND"))))
    p.data("offsets", bytes([0,13,26,39]))
    return b"NES\x1a\x01\x01" + bytes(10) + p.link() + tiles
