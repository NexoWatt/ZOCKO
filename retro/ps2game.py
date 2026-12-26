"""Funkfeuer for PlayStation 2. See PS2.md for controls, testing and rebuilds.

The SD pack only needs Python 3.9+. The compressed ELF is a reproducible build
of the source below, linked with the open-source PS2SDK libraries. It contains
no firmware, commercial game assets, network client or proprietary SDK code.
"""
import base64
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import zlib


SOURCE = r"""/* Funkfeuer, original ZOCKO homebrew. Copyright 2026 ZOCKO contributors, MIT. */
#include <tamtypes.h>
#include <kernel.h>
#include <sifrpc.h>
#include <loadfile.h>
#include <graph.h>
#include <libpad.h>

/* Freestanding EE entry: clear BSS, set up kernel thread and stack.
   No heap, C runtime, filesystem or embedded IOP modules. */
unsigned char boot_args[512] __attribute__((aligned(64)));
__asm__ (
    ".set push\n.set noreorder\n.globl __start\n__start:\n"
    "la $2,_fbss\nla $3,_end\n"
    "1: sq $zero,0($2)\naddiu $2,$2,16\nsltu $4,$2,$3\nbnez $4,1b\nnop\n"
    "la $gp,_gp\nmove $4,$gp\nli $5,-1\nli $6,131072\nla $7,boot_args\n"
    "la $8,ExitThread\nli $3,60\nsyscall\nmove $sp,$2\n"
    "j main\nnop\n.set pop\n"
);

/* PS2SDK's diagnostic path and decimal ROM version check. */
int puts(const char *text) { (void)text; return 0; }
long strtol(const char *s, char **end, int base) {
    long v=0;
    while (*s >= '0' && *s <= '9') v = v*base + *s++ - '0';
    if (end) *end=(char*)s;
    return v;
}

static unsigned char padmem[256] __attribute__((aligned(64)));
static int input(void) {
    struct padButtonStatus keys;
    int state=padGetState(0,0);
    if ((state==PAD_STATE_STABLE || state==PAD_STATE_FINDCTP1) && padRead(0,0,&keys))
        return 0xffff ^ keys.btns;
    return 0;
}

/* Uncached GIF command buffer. Four quadwords per rectangle. */
static u128 packets[8192] __attribute__((aligned(64)));
static unsigned qwc;
static void send(void) {
    volatile u32 *const ch=(volatile u32 *)0x1000a000;
    EE_SYNCL();
    ch[4]=(u32)packets;
    ch[8]=qwc;
    ch[0]=0x101;
    while (ch[0]&0x100) {}
    qwc=0;
}
static inline void gif(u64 data, u64 reg) {
    ((vu128 *)((u32)packets|0x20000000))[qwc++]=((u128)reg<<64) | data;
}
static void frame(int page) {
    gif(0x1000000000008007ULL,14);
    gif((5ULL<<16)|page,0x4c);             /* 320px, 32 bits */
    gif((1ULL<<32)|80,0x4e);             /* Z writes off */
    gif(0x30000,0x47);                     /* Z always */
    gif(1,0x1a);
    gif(0,0x18);
    gif((319ULL<<16)|(223ULL<<48),0x40);
    gif(6,0);                              /* sprites */
}
static void box(int x, int y, int w, int h, unsigned rgb) {
    if (qwc+4>sizeof(packets)/sizeof(packets[0])) return;
    gif(0x1000000000008003ULL,14);
    gif(0x3f80000080000000ULL|rgb,1);
    gif((1ULL<<32)|(y<<20)|(x<<4),5);
    gif((1ULL<<32)|((y+h)<<20)|((x+w)<<4),5);
}
static void step(int keys);
static void draw(void);

int main(void) {
    FlushCache(0);
    EIntr();
    SifInitRpc(0);
    SifLoadModule("rom0:SIO2MAN",0,0);
    SifLoadModule("rom0:PADMAN",0,0);
    padInit(0);
    padPortOpen(0,0,padmem);

    graph_set_mode(GRAPH_MODE_NONINTERLACED,GRAPH_MODE_NTSC,GRAPH_MODE_FRAME,0);
    graph_set_screen(0,0,320,224);
    graph_set_framebuffer(1,0,320,0,0,0);
    graph_enable_output();
    /* 320*224*4 bytes occupy 35 GS pages. Flip at vertical blank. */
    for (int page=35;;page=35-page) {
        step(input());
        frame(page);
        draw();
        send();
        graph_wait_vsync();
        graph_set_framebuffer(1,page*2048,320,0,0,0);
    }
}

/* Relay twelve blue signals while steering clear of the red storms. */
enum { READY, PLAY, PAUSE, LOST, WON };
static int mode, lane=2, signal, score, lives=3, storm, elapsed, period;
static int previous, repeat, flash;
static unsigned ticks, seed=39;
static unsigned pick(unsigned bound) {
    seed=1664525u*seed+1013904223u;
    return (seed>>16)%bound;
}
static void spawn(int danger) {
    elapsed=0;
    storm=danger;
    signal=(signal+1+pick(4))%5;
    period=104-5*score;
}
static void step(int keys) {
    int down=keys & ~previous;
    previous=keys;
    if (mode==PLAY || mode==PAUSE) {
        if (down&PAD_START) {
            mode=mode==PLAY ? PAUSE : PLAY;
            return;
        }
        if (mode==PAUSE) return;
    }
    ++ticks;
    if (mode!=PLAY) {
        if (down&(PAD_START|PAD_CROSS)) {
            mode=PLAY;
            score=repeat=flash=0;
            lives=3;
            lane=signal=2;
            seed^=ticks;
            spawn(0);
        }
        return;
    }
    int dir=!!(keys&PAD_RIGHT)-!!(keys&PAD_LEFT);
    if (!dir) repeat=0;
    else if (!repeat || (down&(PAD_LEFT|PAD_RIGHT))) {
        if (lane+dir>=0 && lane+dir<5) lane+=dir;
        repeat=down&(PAD_LEFT|PAD_RIGHT) ? 11 : 6;
    } else --repeat;

    if (flash) flash+=flash>0 ? -1 : 1;
    if (++elapsed<period) return;
    int success=lane==signal;
    flash=success ? 15 : -15;
    if (!success) --lives;
    else if (!storm) ++score;

    if (!lives) mode=LOST;
    else if (score==12) mode=WON;
    else spawn(success && !storm && score%3==0);
}

/* Glyph rows, top to bottom. One octal digit encodes three pixels. */
static const unsigned short glyphs[]={
    075557,022222,071747,071717,055711,074717,074757,071111,075757,075717,
    025755,065656,074447,065556,074747,074744,074557,055755,072227,011157,
    055655,044447,057755,065555,075557,075744,075571,075655,074717,072222,
    055557,055552,055775,055255,055222,071247
};
static void text(int x,int y,int size,unsigned ink,const char *s) {
    for (;*s;s++,x+=4*size) {
        if (*s==' ') continue;
        int bits=glyphs[*s>='A' ? *s-'A'+10 : *s-'0'];
        for (int j=0;j<5;j++)
            for (int i=0;i<3;i++)
                if (bits&(1<<(14-3*j-i))) box(x+i*size,y+j*size,size,size,ink);
    }
}
static void center(int y,int size,unsigned ink,const char *s) {
    int n=0;
    while (s[n]) ++n;
    text(160-(4*n-1)*size/2,y,size,ink,s);
}

/* The GS stores red in the low byte. */
enum {
    NIGHT=0x29130b, SKY=0x482017, BLUE=0xfdeb4a, HOT=0x545afe,
    GOLD=0x60dcff, WHITE=0xfafffb, INDIGO=0x633225, DIM=0xbe8d75
};
static int pos(int i) { return 64+48*i; }
static void pulse(int x,int y,int bad) {
    unsigned ink=bad?HOT:BLUE;
    for (int i=1;i<=3;i++) box(x-1,y-7*i,3,4,i==1?ink:INDIGO);
    if (bad) {
        for (int j=-3;j<=3;j++) {
            box(x-2+2*j,y-1+2*j,5,3,HOT);
            box(x-2-2*j,y-1+2*j,5,3,HOT);
        }
    } else {
        for (int i=-4;i<=4;i++) {
            int w=9-2*(i<0?-i:i);
            box(x-w,y+2*i,2*w,2,ink);
        }
    }
    box(x-2,y-2,4,4,WHITE);
}
static void sky(void) {
    box(0,0,320,224,NIGHT);
    for (int i=0;i<10;i++) box(0,52+i*12,320,12,0x331812+i*0x070203);
    for (int i=1;i<=55;i++) {
        int x=(i*89)%310+5,y=28+(i*31+i*i*13)%105;
        box(x,y,2,1,(ticks/14+i)%11 ? DIM : WHITE);
    }
    /* Sunset over a radio city. */
    for (int i=-9;i<=9;i++) {
        int w=27-i*i/4;
        box(260-w,116+i*3,2*w, i>0 ? 2 : 3, 0x3aa6ff-i*0x040500);
    }
    for (int i=0;i<40;i++) {
        int y=124+(i*i*11)%35;
        box(i*8,y,8,178-y,SKY);
        if (i%2) box(i*8+2,y+5,3,3,DIM);
    }
    for (int i=0;i<32;i++) {
        int y=142+(i*17)%30;
        box(i*10,y,10,180-y,NIGHT);
        box(i*10+4,y-8,1,10,NIGHT);
        if (i%5==1) box(i*10+3,y-10,3,2,HOT);
        for (int j=y+4;j<175;j+=7) box(i*10+2,j,3,2,i%5?INDIGO:GOLD);
    }
    box(0,179,320,2,INDIGO);
    for (int i=0;i<27;i++)
        box((i*73+ticks/4)%308,184+i*7%34,10,1,i%3 ? SKY : INDIGO);
}
static void panel(void) {
    const char *heading=mode==READY?"FUNKFEUER":mode==WON?"EMPFANG":mode==LOST?"FUNKSTILLE":"PAUSE";
    unsigned ink=mode==LOST?HOT:BLUE;
    box(44,56,232,96,INDIGO);
    box(46,58,228,92,NIGHT);
    center(70,4,INDIGO,heading);
    center(68,4,ink,heading);
    if (mode==WON) center(101,2,WHITE,"ALLE 12 SIGNALE DA");
    else if (mode==LOST) center(101,2,WHITE,"SIGNAL VERLOREN");
    else {
        text(63,101,2,BLUE,"BLAU FANGEN");
        text(173,101,2,HOT,"ROT MEIDEN");
    }
    center(127,2,GOLD,mode==PAUSE?"START   WEITER":mode==READY?"X   SPIELEN":"X   NEU STARTEN");
}
static void draw(void) {
    sky();
    for (int i=0;i<5;i++) {
        int x=pos(i);
        for (int y=33;y<166;y+=10) box(x,y,1,4,INDIGO);
        box(x-18,173,36,3,lane==i?BLUE:DIM);
        if (mode==PLAY && (storm ? signal!=i : signal==i))
            pulse(x,42+elapsed*118/period,storm);
    }
    int x=pos(lane);
    unsigned ink=flash<0?HOT:flash>0?BLUE:GOLD;
    box(x-3,157,6,6,WHITE);
    box(x-8,163,16,5,ink);
    box(x-15,168,30,4,ink);
    for (int d=-1;d<=1;d+=2) {
        box(x-1+14*d,157,3,7,ink);
        box(x-1+18*d,154,3,13,ink);
    }
    if (flash) for (int i=0;i<7;i++) {
        int t=15-(flash<0?-flash:flash);
        box(x+(i-3)*(2+t/2),147-2*t+i*i%9,3,3,ink);
    }
    text(16,12,2,WHITE,"FUNKFEUER");
    for (int i=0;i<12;i++)
        box(108+9*i,13,7,8,i<score?BLUE:INDIGO);
    for (int i=0;i<3;i++) {
        int a=252+i*17;
        unsigned c=i<lives?HOT:INDIGO;
        box(a,12,4,2,c); box(a+6,12,4,2,c);
        box(a,14,10,4,c); box(a+2,18,6,2,c); box(a+4,20,2,2,c);
    }
    if (mode!=PLAY) panel();
    if (mode==PLAY) center(197,2,storm?HOT:BLUE,storm?"ROT   LUECKE FINDEN":"BLAU   SIGNAL FANGEN");
    else center(197,2,WHITE,"LINKS   RECHTS");
}
"""


def license_text():
    """Include this notice alongside the ZOCKO license in binary distributions."""
    return """Funkfeuer (PS2) — Copyright 2026 ZOCKO contributors, MIT.
Source: https://github.com/NexoWatt/ZOCKO/blob/main/retro/ps2game.py

This ELF is statically linked with unmodified libraries from PS2SDK
(libkernel, libpad and libgraph), part of PS2DEV v2.0.0.
Copyright 2001-2004, ps2dev and the PS2SDK contributors.
Source: https://github.com/ps2dev/ps2sdk
Toolchain: https://github.com/ps2dev/ps2dev/releases/tag/v2.0.0
Kernel headers (C) 2001 Gustavo Scotti, (c) 2003 Marcus R. Brown.
Licensed under the Academic Free License version 2.0.


  The Academic Free License
  v. 2.0

This Academic Free License (the "License") applies to any original work
of authorship (the "Original Work") whose owner (the "Licensor") has
placed the following notice immediately following the copyright notice
for the Original Work:

    *Licensed under the Academic Free License version 2.0*

1) *Grant of Copyright License.* Licensor hereby grants You a
world-wide, royalty-free, non-exclusive, perpetual, sublicenseable
license to do the following:

    a) to reproduce the Original Work in copies;

    b) to prepare derivative works ("Derivative Works") based upon the
    Original Work;

    c) to distribute copies of the Original Work and Derivative Works to
    the public;

    d) to perform the Original Work publicly; and

    e) to display the Original Work publicly.

2) *Grant of Patent License.* Licensor hereby grants You a world-wide,
royalty-free, non-exclusive, perpetual, sublicenseable license, under
patent claims owned or controlled by the Licensor that are embodied in
the Original Work as furnished by the Licensor, to make, use, sell and
offer for sale the Original Work and Derivative Works.

3) *Grant of Source Code License.* The term "Source Code" means the
preferred form of the Original Work for making modifications to it and
all available documentation describing how to modify the Original Work.
Licensor hereby agrees to provide a machine-readable copy of the Source
Code of the Original Work along with each copy of the Original Work that
Licensor distributes. Licensor reserves the right to satisfy this
obligation by placing a machine-readable copy of the Source Code in an
information repository reasonably calculated to permit inexpensive and
convenient access by You for as long as Licensor continues to distribute
the Original Work, and by publishing the address of that information
repository in a notice immediately following the copyright notice that
applies to the Original Work.

4) *Exclusions From License Grant. *Neither the names of Licensor, nor
the names of any contributors to the Original Work, nor any of their
trademarks or service marks, may be used to endorse or promote products
derived from this Original Work without express prior written permission
of the Licensor. Nothing in this License shall be deemed to grant any
rights to trademarks, copyrights, patents, trade secrets or any other
intellectual property of Licensor except as expressly stated herein. No
patent license is granted to make, use, sell or offer to sell
embodiments of any patent claims other than the licensed claims defined
in Section 2. No right is granted to the trademarks of Licensor even if
such marks are included in the Original Work. Nothing in this License
shall be interpreted to prohibit Licensor from licensing under different
terms from this License any Original Work that Licensor otherwise would
have a right to license.

5) This section intentionally omitted.

6) *Attribution Rights.* You must retain, in the Source Code of any
Derivative Works that You create, all copyright, patent or trademark
notices from the Source Code of the Original Work, as well as any
notices of licensing and any descriptive text identified therein as an
"Attribution Notice." You must cause the Source Code for any Derivative
Works that You create to carry a prominent Attribution Notice reasonably
calculated to inform recipients that You have modified the Original Work.

7) *Warranty of Provenance and Disclaimer of Warranty.* Licensor
warrants that the copyright in and to the Original Work and the patent
rights granted herein by Licensor are owned by the Licensor or are
sublicensed to You under the terms of this License with the permission
of the contributor(s) of those copyrights and patent rights. Except as
expressly stated in the immediately proceeding sentence, the Original
Work is provided under this License on an "AS IS" BASIS and WITHOUT
WARRANTY, either express or implied, including, without limitation, the
warranties of NON-INFRINGEMENT, MERCHANTABILITY or FITNESS FOR A
PARTICULAR PURPOSE. THE ENTIRE RISK AS TO THE QUALITY OF THE ORIGINAL
WORK IS WITH YOU. This DISCLAIMER OF WARRANTY constitutes an essential
part of this License. No license to Original Work is granted hereunder
except under this disclaimer.

8) *Limitation of Liability.* Under no circumstances and under no legal
theory, whether in tort (including negligence), contract, or otherwise,
shall the Licensor be liable to any person for any direct, indirect,
special, incidental, or consequential damages of any character arising
as a result of this License or the use of the Original Work including,
without limitation, damages for loss of goodwill, work stoppage,
computer failure or malfunction, or any and all other commercial damages
or losses. This limitation of liability shall not apply to liability for
death or personal injury resulting from Licensor's negligence to the
extent applicable law prohibits such limitation. Some jurisdictions do
not allow the exclusion or limitation of incidental or consequential
damages, so this exclusion and limitation may not apply to You.

9) *Acceptance and Termination.* If You distribute copies of the
Original Work or a Derivative Work, You must make a reasonable effort
under the circumstances to obtain the express assent of recipients to
the terms of this License. Nothing else but this License (or another
written agreement between Licensor and You) grants You permission to
create Derivative Works based upon the Original Work or to exercise any
of the rights granted in Section 1 herein, and any attempt to do so
except under the terms of this License (or another written agreement
between Licensor and You) is expressly prohibited by U.S. copyright law,
the equivalent laws of other countries, and by international treaty.
Therefore, by exercising any of the rights granted to You in Section 1
herein, You indicate Your acceptance of this License and all of its
terms and conditions.

10) *Termination for Patent Action.* This License shall terminate
automatically and You may no longer exercise any of the rights granted
to You by this License as of the date You commence an action, including
a cross-claim or counterclaim, for patent infringement (i) against
Licensor with respect to a patent applicable to software or (ii) against
any entity with respect to a patent applicable to the Original Work (but
excluding combinations of the Original Work with other software or
hardware).

11) *Jurisdiction, Venue and Governing Law.* Any action or suit relating
to this License may be brought only in the courts of a jurisdiction
wherein the Licensor resides or in which Licensor conducts its primary
business, and under the laws of that jurisdiction excluding its
conflict-of-law provisions. The application of the United Nations
Convention on Contracts for the International Sale of Goods is expressly
excluded. Any use of the Original Work outside the scope of this License
or after its termination shall be subject to the requirements and
penalties of the U.S. Copyright Act, 17 U.S.C. § 101 et seq., the
equivalent laws of other countries, and international treaty. This
section shall survive the termination of this License.

12) *Attorneys Fees.* In any action to enforce the terms of this License
or seeking damages relating thereto, the prevailing party shall be
entitled to recover its costs and expenses, including, without
limitation, reasonable attorneys' fees and costs incurred in connection
with such action, including any appeal of such action. This section
shall survive the termination of this License.

13) *Miscellaneous.* This License represents the complete agreement
concerning the subject matter hereof. If any provision of this License
is held to be unenforceable, such provision shall be reformed only to
the extent necessary to make it enforceable.

14) *Definition of "You" in This License.* "You" throughout this
License, whether in upper or lower case, means an individual or a legal
entity exercising rights under, and complying with all of the terms of,
this License. For legal entities, "You" includes any entity that
controls, is controlled by, or is under common control with you. For
purposes of this definition, "control" means (i) the power, direct or
indirect, to cause the direction or management of such entity, whether
by contract or otherwise, or (ii) ownership of fifty percent (50%) or
more of the outstanding shares, or (iii) beneficial ownership of such
entity.

15) *Right to Use.* You may use the Original Work in all ways not
otherwise restricted or conditioned by this License or by law, and
Licensor promises not to interfere with or be responsible for such uses
by You.

This license is Copyright (C) 2003 Lawrence E. Rosen. All rights
reserved. Permission is hereby granted to copy and distribute this
license without modification. This license may not be modified without
the express written permission of its copyright owner.

"""


def rebuild(ps2dev):
    """Compile the C source using a local PS2DEV installation."""
    root = Path(ps2dev).resolve()
    sdk = root / 'ps2sdk'
    tools = root / 'ee' / 'bin'
    prefix = str(tools / 'mips64r5900el-ps2-elf-')
    env = dict(os.environ, PS2DEV=str(root), PS2SDK=str(sdk),
               PATH=str(tools) + os.pathsep + os.environ.get('PATH', ''))
    with tempfile.TemporaryDirectory() as work:
        (Path(work) / 'funkfeuer.c').write_bytes(SOURCE.encode())
        subprocess.run([
            prefix + 'gcc', '-D_EE', '-G0', '-Os', '-Werror', '-Wall',
            '-ffreestanding', '-fno-builtin', '-nostdlib', '-nostartfiles',
            f'-I{sdk}/ee/include', f'-I{sdk}/common/include',
            '-ffunction-sections', '-fdata-sections', f'-T{sdk}/ee/startup/linkfile',
            '-Wl,--gc-sections', '-Wl,-zmax-page-size=128', '-o', 'funkfeuer.elf',
            'funkfeuer.c', f'-L{sdk}/ee/lib', '-Wl,--start-group',
            '-lpad', '-lkernel', '-lgraph', '-Wl,--end-group'
        ], check=True, env=env, cwd=work)
        subprocess.run([prefix + 'strip', '--strip-all', 'funkfeuer.elf'],
                       check=True, env=env, cwd=work)
        return (Path(work) / 'funkfeuer.elf').read_bytes()


def game():
    data = zlib.decompress(base64.b85decode(PACKED))
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError('Funkfeuer: beschädigte ELF-Datei')
    return dict(id='funkfeuer', name='Funkfeuer',
                description='Fange zwölf blaue Signale und weiche Rot aus. Links/rechts lenkt, Kreuz startet, Start pausiert.',
                files={'funkfeuer.elf': data})


def _packed_source(data):
    encoded = base64.b85encode(zlib.compress(data, 9)).decode('ascii')
    lines = [f"    b'{encoded[i:i+88]}'" for i in range(0, len(encoded), 88)]
    return ("DIGEST = '" + hashlib.sha256(data).hexdigest() +
            "'\nPACKED = (\n" + '\n'.join(lines) + '\n)')


# Generated from SOURCE using PS2DEV v2.0.0. Update with --emit.
DIGEST = 'a59cc7b83fe78975a08fb6bf3af12219f70b609316867c9da57046d2d64f0825'
PACKED = (
    b'c-pmmeRLevmFKPMZmA{9R#|S_Z6izxS4nLwOxuw`WICwa-Lhq4jADz7gE<)?$zPKMcaU-Hg-trLNX$%I?Za>;>`e'
    b'BYK9c+a(~`_rLS_T>2<(BJSz>mWtasNZQm~215Q0gV;9%Lczx&=Rxe+D_e@vfKs(K%F-@W(UuXo=oeY1J(N=?&9B'
    b'l*)QsGbdK;J-;Cn;teB$V6L&%BhTeM5%2FqPOCPxWeeimmgOU7r&oYFvNwvCwJ*oI$3}DXOJGFMBJ((U+m<rPK(H'
    b'Sz@WIb*i6ubn+|cGnN%G+H~PIg+f4ghH(=>h604%pSo&*cErWuwb_&`t@>vz=Yro~tZ-V}y2Y;ce57M}g%Ux5-N8'
    b'RV@9D2gF_oac0Kh{DoxYX2ZHKN6$gCoE4`72C1G;%vRObpp+2b?&R4O2X$(ebFCt{rw=-9q22LFTZ9izqrAM7>FY'
    b';Sd?a)l>*o)68Lwbjvn#K0o!3WORQ;ka8n+<oLNSrTsCxg}~ij%XTnMBRD}N)`#e4M@X;5_(8Jz9z~h)I3V7)`fO'
    b'kYoX0@J7;qkAx?1VEIuBkkEQZ7Ic#QX4C#3k_cggixmXY8&97dVxiT%4v#=DE+;I9wupfB7(T+e+j$@<}+yJCVr2'
    b'7__);G9%&`1#-Pd=Ae7|0#TLr)LD;H`3E?D?R1fN5(<dldk<JY1=R-_JIQNoY=W`ErNNm=rJ`nkB@v^%}tn+8J-_'
    b'MSs2@Ifj`4K#h0aMFl*vjBR}S8VISVl;(gRTp5?i!rUo%r7R?%tP}y)jl@CYBujX#%a3wjR2GAR%_W42vBJDcnQM'
    b'WMmpw2iv27Dd|yvMSBa^}fCj>c`aX+pc!FSE(1;`-T?7I!&6?RtnJeRg9`FP@)r%+FF!-tZUnkAXj9;LR9#GX}nV'
    b'WWG~szN6s%AA<QSHRtoCVv66DWODvTWU^i7cZ*?qGFklzGWoyU%kV!*zJB~C$k#t9I9&g{lAS*!YtJZ{{LVSZ7i+'
    b'hjPD9sUa7{nYMNaTNL?wL{wAZSpKwnVMwldFjRa0{w^9Czd)@M<$&!keczc2<kV<si?y3ZdpnAi9<P*298M5cl^X'
    b'BJRS>A~hqjQaB-%4DkPuQMk7RmP%+G7;LBsi*H`qV(;IK@VnNg>di4o3u7xO}FMPT9dD!)%ggu<m+iwJ_>yNK(qn'
    b')_^Bh~SF+&QEdJf4OB;6vG*<u?rS;f2Xf^@AoK}LCy};p+5eDsLu%|PrU%}|gFl>H)M9ka32rlSBN9Gc2s{tLtJ7'
    b'bplAo%O#QO*;!=Xq=sv|FGdf-&kre;DIhv?b5BB1D_>46~Z{WPahAv-sJ>SY_u;ACDnz#Xy#EG}OEh^f+8JH`S1Z'
    b'5czQ>!IuPR^2N|6TSlE0bT-3tU@Bgln8P3qWJ;)A$n;z#(~Z=b2~oR}zpl&$_oa|WH`_xCFxVzWm@Xj;of)=|VPQ'
    b'i{K>yJ(mVtWoW7*(2XSzce|FoMEu<WqZUw(&Sigz4_?c^C&1b2qTFc?-b9QJpRZ82BQrp^o{1ixJawy>P`hJxS?_'
    b'wgqZnKDHOkArsTy3}`uGYZ>BiA0|JYVc_W&5X@K9p1}Fl|E9_!dfx|F_xhaZOPb1Gk6R>M30e;`3*u|(FS?l0)BU'
    b'4F5C0dC>Itqnnage=0^g4t{3{bMae?~w8gF8yMrNV#|+RDh*48*ZA;*wb;8Fsz+datol|vXMRm{mWnFnu-9}Ycfj'
    b'URwpTk{8`GrYe6^MEC7W*~>yiRX8h`7LiBip9ThD81sK9(t>i>}liZ@!q18U-xor4G8jr^|U^d%<=>@KwkQ_vLwT'
    b'gzS5I?~PmU_Xl}wYS$g$6JvW+uJn|DHxtDx{j#0Q-2S1WgKh4lE~6b_;(ACI`mIqs>eXwAa|*)Ntt89bOIBn6v6q'
    b'B#Lg_!t5zCLC21n$)9~@zwL3;)2vO=yEjb493Uw)_8lN0p2ijs0ZwM3*^$sNn-zjSm$KD}~@kln(Uj$1ExupK#;a'
    b'kYa{JDdYe2Q4S;gYP|-uYs(<SLPlOu|`LZeHi26$*w2U`-<@T0QQ07sMp+&#%KRBrR+?J-&Ra1KR2a+a!UK2Ddqn'
    b'%rR=)%!1J4Ls)ZiZv_43d^WRXn#<p6%s4Z-bXgyyn2d!VWOKJPkAel2qTc=T_U|jgQO7Z?8n@b<M=GD-AJ4DV*e!'
    b'sYnqwZ;SFQ_|ds$JdF>RwRycU<Rc(t~!fA8_5$*!3(i=gxAtu5dZ=BXJ+s9m`lnHISdh;eJ|-V7^4jk6+nM+5dIX'
    b'zf#ENr+Zf`de@=j78#?FpD8&n#uGB2*{!B#JLAwH2YOo|JDQ_M0??z#A8u!THQ;X;UJ(9O$|C!>{!AJ&7oy%w4fI'
    b'Qnm&|+X3L&e?&c41WnQ4T~M-f{_5LcS8x4UUC{3F}jS+UnQ!LBuR^nH_7_~rXmv6Gve;i!l&X2vetS%1v=5@L)m^'
    b';$7Qrx?bMnSQzj&l+`h+2GUeYkb7(67HMc6s>K)tJJoE-}t6p3vs5E-gNDy3Mw78jd9HJX}}Cz;#j5{F(<f)SRih'
    b'lcb)u%n-F|V%Qy~vKQhu4V4XcYB5V^K$wn$T-Z`9Yze^wDx<-`!bPh1y$U6e}bFl5w7Loy;jK?7-3HZ{^s88v&3A'
    b'%{=E!wHT?ePq0@n}NXGq$@nWbDA)gVxjV)d9rOeC@(BcqZ00Y+u=4pWGB5z8P{7L`<fGhdE(~5O*8vv7VFgV5cpv'
    b'M<^T<F(!QE_eAWd4|80}&l)9#Zzya!$o%TV+`(QaYcYSq=VA_p&&52BN&kIx3~?QFIR_urpNAg^I>O)bJjM~vIVw'
    b'JQVT@t$`}}TL`BX>Qp+}17dsfi5x$glLhrZ;O_VRyBu6qJ8#*K0G;Qk@p7%!&R!)+Vju<Uv9D*GRAe4fk8I5cNGf'
    b'5d)>@r7&(Id{LQ$6PnwU>QA-|Fqw;+XcwuBar(VqXRX~!iV`e&JF9tb=)U|_Ov0(#eF>eNkgu`w<!)7Nu^uyOtJr'
    b'n7Wt1L;=&3lgr$Ahn_+pCa5^&V)21u_3qOH)?)UC7A={p>7qL{Bc_!(zjdqfL;h6HNJ&2j5UBUX_5;9jGK<V5003'
    b'B@LSQPO$VwujoQxw+<xPayP9^hixQ3w2%b7%qAFksK84tig6U`sGgnDN|frRVw3{-EFs+ZT~9xCncqKZEtDsWs|P'
    b'V?9b*RL6St(KJPLtXB`@$kcgV3#+albzAfo+}aZ8UwRyC2FEXxEK;9Ymkk=MyCC$tU4I#K9Y)zlW|fSkojH<+kJY'
    b'g)K}0lSZ)Ce#Zov;&b|dU%G^g8<wEhj~_{lB3*41hZOqPHVqJG5oI@VqNS>S?L;F&StJqDb|fbSS^9Rr>+Z=gR{c'
    b'aaj;O^7w21GuJMZYE%d(-hJM>ly{VherNi(faP+rQeQW4Hr8rp5qP0amkeUNX*}llpfh(NBE7YbHr^@wgyLJ-$Bs'
    b'OKT=sFFISq|KQ?aRQ;b{ql;e88swwfrtSRL=Q_6Fvly^@l+fEw3a1abHw@T@aXpqXRHqcXv=kk`gR*&b!#w&EYqE'
    b'XXIW14ohp)poU#dqMn`=MLUrhZxNOQqALv2<Ft72jK`wx=H2a5nW&D1mED>anYmDLb5?o8a$Z$25j<&OHv>bP(5Q'
    b'J<;h0q8Qhpv+y7NyMI}&r&_93fAoFue?B>_{BA8o**3>{ofJ~MJf&%6z<1H|#<gWsd{3v#f#aIxjcw&re80iiPId'
    b'6PJg=6qhS(-3+)gpX^T00%{DKm{iJ<UB0>4vruzfcet0&)m-xYYBVw|d|VAw_h5c&_efWdYOHYZ1Obii~%yawWSz'
    b'%#fVUOC5QuJ`7i<9k<(&-P2EQF;DM;8M+ah7sc!M<9Fg=sa@TxUa|8am81YUJ`uucxnhd-gw}5Zrb2FrmIZA8W;S'
    b'VN-uCQm|kvY_#9KC4SaW|(AJTYIKKqiIwx^vI12>)H1O<+UM2XOCYK(In)Ks(+kxGi9|T?7>6Z(FsTt(V=64=Sbf'
    b'$>jdO*@~)-nY?Z#}^Ha2ZC);C>R{vkKoyzO^#$5@+^jjCZ`D9C&;AA8A)M=Ophh|2}j_i|}VW-;REbIu_li{0--K'
    b'd40lpT?eHgy#)XE&$-3q%=1$r@6wx5y0)BRz|M{gQmnm9#B#AltWK#bdP`#|V$-#NbS!@zr9*yt1@HH}IvE)Auq*'
    b't~OkLzKYm9#1zD?hO?`zj=lVxdT9#J!RF)-q%Rq!LX<~b)=fqK+sIo1L0(HV%tI0v`8MA{gc&n?R33cqPsZ^FLvT'
    b'B<m%-uVgdaQ+c7pVkO_ZDIT<aE<_9nXmkZ5!7c<pG7@lp~GXGk3)U79sGKfd8O<fuldrOMl*;H57er7aRG@ueeRs'
    b'r3D5A{NKN>^B1S!&<-9%5^*J{Qxokd#x{-74nThl6>Ck!i&4~wqYZ~})%o4=dJf~^K1Mx?C({U?A?S2^xyqH-WX1'
    b'guN<5(tyIvJ;Y5$jHwU-DD4$S*PPDn)EZ@kfPimORRd_)o(6z?HB#{;8ms1S}c*^az;0a?QCU)>xA{ZLxkhA=VGc'
    b'3~lYmL^xN4^+Ooz2hP__$C^2))(<DPbo9lP%taIq=!^LB$&ci2q5>z*naqlv+@jZ>+(MUVYZqk0nSd>u2;(wwo!H'
    b'VoOzD|1j@wIUY3+|R_U}e5$KmXkO&Qbcv*7PJ#zjETH_!6{6tAT#{J?L-U9!(qIPbc0-NU%EzA^5<UKF>kgg?vta'
    b'qtN=5C2reutv-q<LguW*F#g*<NKzR^(p<oHl@t-z&<_Qw9-m9B~ICq9M*uNr-YBE0r%ljUN`i+Q}YW)FJay^xxdh'
    b';Ar8}CaF3R99G07m!wjm3wKVna=lr#$<*}x!j3t}Sh_b1TjJP5$GxZQ+GLFp*I*LBiF?Ta?O^bOk*|}@JZ2LJT+x'
    b'CiWXhG<};W}sQq5UETPW4*#+VDt38yevlZI+fB0PHO6svl!!QJ-agI$H<!FQ5(~Kj@#OZ7=R;-14Q2%fJY(ENBpM'
    b'2k06DO;Xo2Nv~)_T*GbLXKFjs#WYHI{Q@4xYm9@JN9OpO*UM4JG_RE<ztZflKh7`83tl9f1|`2}Xhg=TALomoyjY'
    b'cGGhi`Km>0}Xyazj!&(54219W<H!)~#iY*g`9v}mm+>Oe2od9fJRGd_%)e7}E$VZSYG+kl`mC-$8<PKR8OjMJkcA'
    b'DyF(pt+Tv7Ie2j&u^T>NeA7@4AW^p>WFgEE9YdHOkXU$HEvm9pKj2TBO%ZhrYA;jfDNk#9?Uzb_a1-xM^0Yt$<0G'
    b'B7oOad^yx)BGC_;Se`l+&k7cD+$qCvZCwn0$U46y;+Nk&iTE;*J{KAuCpmogSUpx4;QSp!aaNker$MVniLHdpUk^'
    b'd=p*`G}|_4au@<}rV!?B*#YM_2?2y|u$VBz1KQ*06=iJ%|9Tui7)Q8UvTtYku@AQT-~=&!_rv9}|6<*R1Qz|3`}Q'
    b'hbP3k^oJR<Xit&tHRpF8br8E@e%V)4&_UoauaD`P!TOE3NbXVe!$;5Slh1=$X~RuDEcSk$n6!QIE7&LY6Gv5^DUw'
    b'QNWUTQNbm&Pp3VeLD*N6ZQ3i>M|DbCqf#gbd&ePu;^eA0hE1^zz?{yzbqeA$-^`>K2arHool`2+SLQ|<UWu9Ow_2'
    b'Nje4pyQAF1JCbqoWcGS_8$B=D)t0J&}F6(Yj}UMsU!bM?E$p6G<AqQiR9MS;a33D+3MukpZqhP<-VRC<9Xxx^Kun'
    b'Q_*O5keVMNTsVAv^3$m7>R4$*~+Mf3l=i@m?#(NPC*85JL_azWtBc^ilrSvVoCEBFUzU|7K$N`lv_wp<UCgU5~FM'
    b'#*Fynk`NpUeENS7v<MQk>IRDdN7i)RsKgrBjHB%#xTL-a;~0kerbD%H|0kqb(Ij+!D7mGhV-NG8Zz<vRl&>tD7e9'
    b'vRiWGOZPU+5c?A^xb=`1yB%>P;-#3w=Q845x8Qz$t}g7TZR#5LiEW%lG_xFnP(}e!-$OMmb%_7|nrd3tiazvt+0O'
    b'LX=3f!hgZd!%DLxBfr&xD5rZHj;ec!cr^S=8tu6=YIu>tSP=U{hWKev$v`-XU^%3^s>?<;{FecFA?F={8=S%?n@z'
    b'BNtdiKT3RAF}-nWcz8z_EXTQClMPxF=iCW`2xDvkU9OXh>lqMgxg`gg3Cdi2EVV@7_Bso!hqfOh>zygA;#89jRvu'
    b'2GO0^WLAM*n;cLb<KOG#oIVjijc+Rq3yY9_(zi}Jq)|gqk=!Wawac9k~iHv}sLpJYQ*Q8$4SRZS`Zva|ndWNEbV@'
    b'1wQv(9jCI&3tH{InfO)95uahn7H}g}6Gw*Bm9SUjv>-Qs&QzeNSJ^NlDpErjq%!O&uAwJM&PUzJ>F+gIV5(zbD4I'
    b'-GkY`_-(u)9DPvOGM=v*W0detp7)B@ruIT-;!$4vu)GCem#(4&y|1-%K!)}nsROA*<^tA$Vf5kgw*epKcP!PBS8G'
    b'0De~7-5KH;9WT&zdRsk7eOSJl;iD{#wuauN=&6zkp^V=KMKaUgiY>jt(@ymr_Pc`;~qECqR3NFi$*<VK@eRy*Y8d'
    b'Dy;<kemDVufOpCJ@0aEeINb6O+(f=Pu&XH^VS}0;}|B>FYO#+BlbhE=TqyVsC&6W_OIeKOX|4DvGq-tb)1LQMBXr'
    b'9{dk6~8>dps(PS<zT&emMpP5l@J(Zk~_FI2fDe)SE59Zu|lNRr4#9TBY{^WjNQgAP*^9dZ=<{%Z`o-yOxnzH*EQ$'
    b'3l+)Lz)dL8}gMbn30|hlE*T4<i}<p7MD*Jr!bqj~-TQ>RNGrg>6Hu&QFUd7%PRXVBP)<;;;bo!|c_$yq4n!!;iY&'
    b'u61~Btnm}qmm<Dhg|ZKQxjb!F(4LPn!{svbBP{F(iT+jLA+Q4P)8H7F8)$~$M~Uk1)8Do8&_|C?tZRaYPENBU1+B'
    b'v4uPNIq=vDi?dvbQowh>LE>DGscqrV8+Zq$5`&wi~wHPUy%eR;Wt_vR~Ep3ZwNynh%O(gM&aXXbS1*liS!4!{=pt'
    b'eVIuZ3m3`)GzY4GX%d%EI3@cir&z;u9^;7Rjku^kM+D*PZ+OhPF!!qd#Bv~+01w7OYF12jV{C+K5(a7er=w`agKZ'
    b'F)#c@&H*5@PPGmaOM1}zG@S>f>d(WJ&Nkn|Wk#nXTBZb5L+FsL73vpcqec`d4D3>iCk6Yv1L%(vLoh@x-I0l;vnh'
    b'a|p&9mm3;ks~YNGm)$ot^|gFcI)2%*$~-oI0V+r~d=mOrMb=dVr4E3~yoMo4}`k>385u8Q*t>{TZ@hr+hp=bCi7E'
    b'HMtKn@ZCE_&bG6W_hh!ZgL3_m8th~JzM7sg@H`xJ;?Z{3^I1CN$0y{G?MqbIvj%l<QTNuSM4siAZO+<MhwzbYP4d'
    b'omuhvM4GX`wWei)Q`wMxYx@ufZ*o#!JyU&r~8h31QBcoEZ8ig8Y7c;6}q+ZUbOpJLcsGBxJ6VF$lmudDd6t*I-|v'
    b'dVHY&6Il{4XHEvDExN`c|35!G8PKJo;6cc;Od8+?%{n4%Mo_eAB&}WGuHv<1((mwVa(<X-`A#AW-94eh@UG(9A65'
    b')Y!kF5Q=J*k@3f@OWLlfzc$V)^1Fb&r=l=@+cUi57LEdvqt!Qd1?808_ebh4#HQH;jjcrMt7JRJ$EiH&8d?fb<e}'
    b'4&@4miW^u@Li<=f=|=Z+t`8_yipk@{p{z9Y^;;rhJg6Z$Wl+I#bK?!?F?qth<#SbYi?khy(0pu<tCNkTv@p=YQr|'
    b'(`L=BwOA)kg>Rzm3+QRUtJ(HE@89b4>4!o#%Z0oaGy`(oM+YZm6n5vva`b0={B2e5r<d%2(Bn}b>#T8<W3PV|`yX'
    b'wvbvpWAx-)1q&b{g#AKtO(NcLgiUGB{B=_rp-|Dtb9#=SqQLr84>Z+CQVIc!fS>?FgnmmRU$E<L4eUC-`HV%k<iw'
    b';65=&5MQ2lUf7pQXw*f7Dk4N->EUO<k^mES+-3+ODF9P&n4R&;4f^>vz#M0gnS7(n`=hu*sd}Ba^Z(wg&oqZH{H='
    b'mUf%+n$h@|9a~`H&?D1OaUa#&^+;#eaT_bF9L5qNXzv3m^1_}RFdkC;UP_O|bd(IuS+nT-zxw&C3&;Ld6bj{nr<t'
    b'zsl-sSg(z>n5cv~Ls55`3@cbzbTV8H|}-Y|cSU5r^L1&T(k{dP+{_$sDYCb`i%IN%C}MJ|)4IG}%<Bsw(gt&WK&Q'
    b'^HqBxEdU<|ZQ$;+TS>QDaCZutU&&*V9v^Y&F%h>lAZ|k$^s$dxW6!4Mneq(CW7$ruqkr!%vh8Kt0L#?a)}enEaiX'
    b'RxSoL&dBmx*W3*R?nqn!OZ`k^j+5%}<0b<NwaE`JR;iX%5P*J3=w&wikl(D&`7R9440KR_SUGQJDV-|37i^DLlv)'
    b'&N`uEoMQqdG$JE4{h1^+*@W}a(`O;A^6QSUT}lU{pb^+K%MlLIrzeNh3r4%zA-xrJmoxB!WOK{j8Y*G-hG4bMJfo'
    b'|FG7abygjs>;eC$I*bJ`(a7)y<|6Ta&GdBC+0O}1@KY;qBs-E#!pz4pHKFV`fxYp;ob1m0hfPVApuBS@GbEc2`mn'
    b'wcTY<{PjZblnoY_v^RZGWfQEYR}zbV=~@@2N0b%E+A9hp>r9nqIEG;GS*J#Xfz&LY#~>tlwh4$2ql5#3vVFXA0(Y'
    b'YDtamuQB)2b%+bT!sq9pNA|L}Y{=|QL5x`n7}M35Y_}>v!+XkZO|WhVm|?)27i*)r@JD*qUUowr!}E0V(w*<t3VQ'
    b'$>1-qsB6<!|964(>3UdAthqQ0e8xvJ-wOjmvNqPeI-y??U4#0n|cGohc-_Dg(^(X1+&`;>dOY|rl{T|9Tw^f?|6n'
    b'T`WZKdrrV=LfZH%i5JKdke4|73_NOlVd}U?e0SR8MJ*?wJl*@FFUjx>ldAM>LBV?avjQ8FHP1ZQO7v^Iq7Qb(wO6'
    b'%MZ8uL<J{B*_jm*M+bqs0l*axNUB;WvTGv9RC$QEiqcZEon|Qrc&}z+5VxBC7Z+2k29K=EmSeGFN(l{0pKEXVrqb'
    b'-a2Ec;wu%jmG5zjhNLh80zDK^tgZ!Fhx`hipWKv0K=8o*G(yhsa6&Ap7Fn8T2>sO|_|YR7P{Gg~mE6g-%xj=IGaT'
    b'k^8Snjlw$Xb%_-0`pXO9GhVfA*r)Vvlz0C`tJ(dA7LJ5{o_u?LQloHP&F)_#?)pCLT0u8dyjv6bA^p~!EA|eW6`n'
    b'^hM;9?ye=F?E2RHKEUBL6RsORVNc+TOOWx!v=<HM-m=*VvxE~3262}0hbzHC<d(j<5uge;WCcBB2$ooB7$_93)$+'
    b';zQ@pYOUf3I7D<s9nvWdrHpXH`N^S-0s8JJh!@%gJWnDXTc1a<1%vb29f8WgpB7>T^UUiXNL3V+@y8RZO-#K4L&<'
    b'`QN>9=Ld@BgYR?z03w>;D<*ln00^gAdG8X3A1fIO7P-r@9$#rr(<DEOZD9#_2!u}m^;66d%+otL+-Fe)4jn9ZTof'
    b'Z3oIlz=>0eUEeF{)(V&~@&MTbelUG?=Qw9M(kod0#X$SFO`@amGu=Ruwb|S{}4ksxtw+KHmuX(um1U(u0}Bh!;5*'
    b'$+6|vsOP}c^Nrp<6xUq|7Kt<Ddo5=QtUwVg12j~5XNIv}zMY;IdB&di7SQXvl9{(S_k!n>SVNz{8v13dy$e`(KZ`'
    b'Z@QLML*V6DA^_99+B>b|}!k*|XMF+57ojiq<BS_hz$ypHC5V$$BMg?;m#*flzAAK|!xh9mS^-CA*Oe->hq!U*RX*'
    b'W!K+d3nasY??0bDOCc7%te|IY}sdRQ6J7rF8LIBNrp+2FblrZYM<&Yxld(*Cu5*}4787d_A$^t2HM9!`xs~+%c=a'
    b'*IbuG}iGjAh7u?HvSBCRxVEo+8RY{ukzPXByDseurDt2VoQnf#q(>)%nQat#iJ-Mm$GTdJ){CJ*NUOAV<xq3c_AE'
    b'Hj^S$qC{To>G~kd$@KgT^tJPW};G7hHLk_r$K3`dFTiyL&|*;Q$R}8D@G{7q82#!p>G)EEBreuPJmR_T0$l4a@m_'
    b'wVoFHHi*&GzKz_o(TAT<IcE6Wz7b{f*yeB?q-p<A8xgT6>727?S?Zb0E$d=G?Hcs?ovLI0U;LEwD97umZ=3usqQC'
    b'z0Mf?3sPovo5;cq$Qw+1J6@%LJOi}UezxFF60*!yzydBm}ttLOD^vpNIaM59sOzrTg&SNm72{Yxwt^vm;F10x&3<'
    b'22?Zp!5260I_w?;JBO4|He({&f@y5`!|#4ysM}J`sR-nc7Dh9&TmQnj+5Z8;%$0YuQ<0Er1xN3Pv;9edxk<7OY;2'
    b'i$O0utY}YuB2$QZ?iM-(9taBfK!!nRPv8$yI(syr&e!+VXV-@s9hW8ZM&hfrNO=OU~y#;uwd<6|)tV8+Ya|T{ckm'
    b'L9<_<)z4Ue50dTlPu&6Y?zZXta7Vhu`%vo-v;Sda1=S?5C}RE$9=$GxsZ@_T1FI{5=czchCp^#M*{?67Q`<-^V}l'
    b'eUZfT2=M&3qI#Y7*7Lb_X@dvqXREUWImmrT<hl0pSuN;Sr|=Uj8*-oOu<{E7e7+`g4RuYPSuIh|#e2<OP87U^ecu'
    b'eZZ%6!gXk=y48N`j$0iUrMK4UBF{3_ye`P0JvSZ{3Mvm#Wy{}mSBdUYJQ>^D9cE`PJ*0Io9yZba<0eRN-q;YNz!G'
    b'Jm2){JFk}KXzk|m_H$Yj;4v_Onk3$U$4lY5}i&lud2eFC-1^r+rX#5Opi}<$v@lMzhj@r=a$*$RX~ncigUh)g#Rl'
    b'AtjqrNA<(dz&p2n<2c~H6fhDwA;8X&cuTguRyjOW;{>!m=oS+)Vuf{16ID5W!AI51R9>b3@-gY;uGwpna^<egID<'
    b'sdDjx)lJ4rEV5u6TVWWqUANfqs7Uk$suABiY}%Ee7hcC&d|^cDf7Wy<U_voBSrO${(XDUyO{NQ$haL!+7u%f0u*u'
    b'gcRrwQSW`X;?c+Z@>B&ot@|wR47>ekfxP`r-shyR`}rKQ*vlp(F<~DVr(QlEWH=L*^5m&lThy!AkokIzdJc)W2Qi'
    b'ZA)1xcm7N3hTsJZuQbrzMZndspcK8YG;(Iefh!fzbt{=B$nx;Nx~4JD#IjWPFiug^CsyYYw4TYp~VpEa6ky;Y>Y_'
    b'5pP!!Ib5FC1R~C@|e8t`ng;?`#9fqisF$CfHN)9A>y}b=?;2L!D4(K>2Aqv=Ff<W>1^?7f==gJP13O@1L?(@vj;r'
    b'#?GNI)g39)Pj-1)@o5__N_XA#ejQ1C6!keke;rcr5eGPo>ZW&^`ktCXz?mm`x-JqQ=EsLFR4pM@0VaqAgT=$?w;g'
    b'Z<-B>}P`hY$+~Fm@TAZNs|zP0Ou}N8QpAYhU+u`@f0$#;bf3TO6R+XG)0o8|d7k<!)tf)CzAG@0SBN8?wyba#2+v'
    b'W}AD7_x_mYX&Ri6XP^d!TwQX{THGG{vr^H=YWxMUJlT;45s#li|K^Dtt(x%ce-+jkneO2Je{$&~^gAtOh*vtrw?2'
    b'Q27tgzNHS<El8jj=s7u;NRZ};jUwjum&C%5r<9LKq(!KH5LqNSB2_c|#ZZ<tt9M&}t{@Xl&{gI>HYKzo;#pj@i)c'
    b'SpOIl?WcvH;zYbrvz*Abckt^-^8{|c=~ey&pgNby5pHr?;9=jt4oRR9wv&<({cUEw6Eb~_5VpfJ|yaFFvu*bb8eM'
    b'oC-KqxE60wPe|7TQH+0}n|81Oa(1EKAN>$4Pt1ItVck70>)oa%_%l6h4cWh`@^(&k2XkM@0Yrd^@<%)HyXhYkI^='
    b'+nU{(1B2Hg4RA=MAl^o7Xn4lkibq*L;U5`k`+9?c96q9nFbbo6VK0*CkcI_}UeB@T;p=ty{6yWYDtV-W^|!es;s^'
    b'+n3$8;&QolMN$=M1u!+2E>kZyo5>XtKLzLu&Fk0Rz8;_i{L5ek9=A2G_J*gmt3fvqSl^szY1^R2S%3R&Ur-dU=<2'
    b'$6b9cA7z1zHJ$4+zUjn{YV*}2)g`zzbG-m|%D$<+268>Y1Hxc_16Z1+#PU)l7NJ@4*Weeb*X|K$F677u^9ZqGemK'
    b'D+14o*jGM+4S9=JF12@)vbQ#FTVQa9rvHPf6x6x_y1(i!#j6u`pZohHx1qS@STV6z0w?Jbn#6$8%7#e^M6F=|Jxw'
    b'zcw&7b*5?0*03RPfKh(8~Z_PNaBQgVg#vOd)onDRe&-exSJ45hFoJr%e=}^m3qH3M(HsT;nC9D)Y#$nBrx~n)km{'
    b'M2GerQVF)p#7moj;y;N+35F<2pRQHl=Ry73%mP@uews*W>y9DRoQuREEy`7wR8XfGK~*EYeh+U)IGGe#Ld4!|mEB'
    b'b+_R5r6OK&{hBM(-AeL{3>}N4k|Mnqxk}gl?bP`^H)_zTMB=k%WYxMm7MV+zFIl!EN-H=Ov-O_)NaO#b;n!(N_qO'
    b'hx_wKyAgO=>vyn81txp(u{?e}ciK})*s-g!5QJLLVg)vX(r+}*K#%UAB++D%J3y78xT$5+3)`5wFjfJ^S)x%1xb9'
    b'rx|r-2JE9jcJO85*3B>*W5>MDgM76@;6iVNr|=DE$Ek!|0~4%dH*kDzPby8+k}2in6qM=sP3lf$1<L75{nYr=KCl'
    b'-d5%@cPm25T|0vmZg>kuj(`8X0P607~CqJWqY}}X{H>%2yCY1aZ%_m=MEC0iFcX;)WCyM^rLeacW(yD&{h<<lmq2'
    b'K=pqS0gp'
)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true', help='Rebuild and compare bytes')
    action.add_argument('--emit', action='store_true', help='Print replacement DIGEST and PACKED')
    action.add_argument('--output', type=Path, help='Extract the bundled ELF without a compiler')
    args = parser.parse_args()
    if args.output:
        args.output.write_bytes(game()['files']['funkfeuer.elf'])
    else:
        if not os.environ.get('PS2DEV'):
            parser.error('Set PS2DEV to the toolchain directory, see PS2.md')
        data = rebuild(os.environ['PS2DEV'])
        if args.emit:
            print(_packed_source(data))
        elif data != game()['files']['funkfeuer.elf']:
            raise SystemExit('Rebuilt ELF differs from bundled file')
        else:
            print('Funkfeuer ELF verified', DIGEST)
