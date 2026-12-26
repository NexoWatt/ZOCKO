"""Blitzlicht for PlayStation 2. See PS2ZIEL.md for controls and rebuilding."""
import base64
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import zlib


if __package__:
    from . import ps2game
else:
    import ps2game


# Reuse the same freestanding EE startup, display, input and 3x5 glyphs.
_PLATFORM = ps2game.SOURCE.split('/* Relay twelve', 1)[0].replace('Funkfeuer', 'Blitzlicht')
_FONT = ps2game.SOURCE[ps2game.SOURCE.index('/* Glyph rows'):
                        ps2game.SOURCE.index('/* The GS stores red')]
SOURCE = _PLATFORM + _FONT + r"""/* Capture eight fireflies in 45 seconds. Positions use eighths of a pixel. */
enum { READY, PLAY, PAUSE, LOST, WON, LIMIT=45*60 };
static int mode, previous, x=160, y=113, fx, fy, vx, vy;
static int left=LIMIT, hits, shutter, change;
static unsigned seed=577, tick;
static unsigned pick(unsigned bound) {
    seed=1664525u*seed+1013904223u;
    return (seed>>16)%bound;
}
static void spawn(void) {
    /* Alternate sides to avoid dropping a new subject inside the finder. */
    fx=(x<160 ? 190+pick(94) : 36+pick(94))*8;
    fy=(54+pick(106))*8;
    vx=(fx>1280?-1:1)*(5+hits);
    vy=(pick(2)?-1:1)*(3+hits/2);
    change=60;
}
static void step(int keys) {
    int down=keys&~previous;
    previous=keys;
    if ((mode==PLAY||mode==PAUSE) && (down&PAD_START)) {
        mode=mode==PLAY?PAUSE:PLAY;
        return;
    }
    if (mode==PAUSE) return;
    tick++;
    if (mode!=PLAY) {
        if (down&(PAD_START|PAD_CROSS)) {
            x=160; y=113;
            left=LIMIT;
            hits=shutter=0;
            seed^=tick;
            spawn();
            mode=PLAY;
        }
        return;
    }
    x+=3*(!!(keys&PAD_RIGHT)-!!(keys&PAD_LEFT));
    y+=3*(!!(keys&PAD_DOWN)-!!(keys&PAD_UP));
    if (x<20) x=20;
    if (x>300) x=300;
    if (y<48) y=48;
    if (y>175) y=175;
    if (shutter) {
        shutter+=shutter>0?-1:1;
        if (shutter==0 && hits>0 && fx==0) spawn();
    }
    if (fx) {
        fx+=vx; fy+=vy;
        if (fx<=28*8 || fx>=292*8) vx=-vx;
        if (fy<=50*8 || fy>=171*8) vy=-vy;
        if (--change==0) {
            change=33+pick(42);
            if (fx>35*8 && fx<285*8 && pick(2)) vx=-vx;
            if (fy>58*8 && fy<164*8 && pick(2)) vy=-vy;
        }
        if ((down&PAD_CROSS) && !shutter) {
            int dx=fx/8-x,dy=fy/8-y;
            if (dx>=-16 && dx<=16 && dy>=-14 && dy<=14) {
                ++hits;
                shutter=22;
                fx=0;
                if (hits==8) { mode=WON; return; }
            } else {
                shutter=-20;
                left-=60;
            }
        }
    }
    if (--left<=0) { left=0; mode=LOST; }
}

enum {
    NIGHT=0x29170d, DARK=0x282318, TEAL=0x504220, MINT=0xb9f399,
    WHITE=0xfafffb, FIRE=0x2cc9ff, RED=0x6061ff, WATER=0x715631
};
static void landscape(void) {
    box(0,0,320,224,NIGHT);
    for (int i=0;i<16;i++)
        box(0,27+i*8,320,8,0x382216+i*0x050502);
    for (int i=1;i<=53;i++)
        box(5+(i*79)%308,34+(i*i*17+i*3)%72,2,1,(tick/17+i)%7?WATER:MINT);
    for (int i=-11;i<=11;i++) {
        int w=23-i*i/6;
        box(70-w,77+2*i,2*w,2,MINT);
    }
    box(57,62,7,5,0xa7dd86); box(66,69,4,4,0xa7dd86);
    for (int i=0;i<32;i++) {
        int y=101+((i*37+i*i*3)%33);
        box(i*10,y,10,160-y,TEAL);
        for (int j=0;j<5;j++) box(i*10+4-j,y-15+3*j,2+2*j,4,TEAL);
    }
    box(0,151,320,42,WATER);
    for (int j=0;j<13;j++) {
        int w=(j*7+tick/16)%12+1;
        box(70-w,152+3*j,w*2,1,j<9?MINT:TEAL);
    }
    for (int i=0;i<32;i++)
        box((i*83+tick/6)%300,153+(i*13)%38,12,1,TEAL);
    for (int i=0;i<14;i++) {
        int px=i<7?11+i*10:179+i*10;
        int py=76+(i*29)%50;
        box(px,py,3,179-py,DARK);
        for (int j=0;j<9;j++)
            box(px-j,py+5*j,3+2*j,7,DARK);
    }
    for (int j=0;j<12;j++) {
        box(0,169+2*j,60+j*3,2,DARK);
        box(236-j*3,169+2*j,84+j*3,2,DARK);
    }
}
static void bug(int a,int b) {
    int flap=(tick/5)%2;
    box(a-3,b-4,6,9,NIGHT);
    box(a-5,b-2,10,6,NIGHT);
    for (int i=-1;i<=1;i+=2) {
        box(a-3+6*i,b-6+3*flap,6,4,MINT);
        box(a-2+5*i,b-3+2*flap,4,3,WHITE);
    }
    box(a-3,b+1,6,6,FIRE);
    box(a-2,b+3,4,3,WHITE);
    box(a-1,b-12,2,3,FIRE);
    box(a-1,b+10,2,3,FIRE);
    box(a-13,b,3,2,FIRE);
    box(a+10,b,3,2,FIRE);
}
static void finder(void) {
    unsigned ink=shutter>0?MINT:shutter<0?RED:WHITE;
    for (int i=-1;i<=1;i+=2)
        for (int j=-1;j<=1;j+=2) {
            box(x+i*16-1,y+j*11-4,2,9,ink);
            box(x+i*13-4,y+j*14-1,9,2,ink);
        }
    if (shutter>0) text(x-7,y-4,2,MINT,"OK");
    else if (!shutter) box(x-1,y-1,2,2,WHITE);
}
static void draw(void) {
    landscape();
    text(12,9,2,MINT,"BLITZLICHT");
    for (int i=0;i<8;i++) {
        box(116+15*i,9,12,10,i<hits?FIRE:TEAL);
        box(119+15*i,11,6,5,i<hits?WHITE:NIGHT);
    }
    int seconds=(left+59)/60;
    char time[]={'0'+seconds/10,'0'+seconds%10,'S',0};
    text(274,9,2,seconds<10?RED:WHITE,time);
    box(10,23,300,2,TEAL);
    if (left>8) box(10,23,left/9,2,seconds<10?RED:MINT);
    if (mode==PLAY) {
        if (fx) bug(fx/8,fy/8);
        finder();
        if (shutter<0) center(201,2,RED,"DANEBEN   MINUS 1S");
        else center(201,2,WHITE,"X   FOTO");
        return;
    }
    box(44,59,232,100,TEAL);
    box(46,61,228,96,NIGHT);
    center(72,4,mode==LOST?RED:MINT,
           mode==READY?"BLITZLICHT":mode==WON?"VOLLTREFFER":mode==LOST?"ZEIT UM":"PAUSE");
    center(104,2,WHITE,mode==WON?"ALLE 8 FOTOS IM KASTEN":"FOTOGRAFIERE 8 KAEFER");
    center(131,2,FIRE,mode==PAUSE?"START   WEITER":mode==READY?"X   SPIELEN":"X   NEUE RUNDE");
    bug(160,171);
    center(201,2,WHITE,"STEUERKREUZ   ZIELEN");
}
"""


def license_text():
    """The unmodified PS2SDK libraries are identical for both PS2 games."""
    return ps2game.license_text().replace('Funkfeuer', 'Blitzlicht').replace(
        '/retro/ps2game.py', '/retro/ps2ziel.py')


def rebuild(ps2dev):
    """Compile the C source using a local PS2DEV installation."""
    root = Path(ps2dev).resolve()
    sdk = root / 'ps2sdk'
    tools = root / 'ee' / 'bin'
    prefix = str(tools / 'mips64r5900el-ps2-elf-')
    env = dict(os.environ, PS2DEV=str(root), PS2SDK=str(sdk),
               PATH=str(tools) + os.pathsep + os.environ.get('PATH', ''))
    with tempfile.TemporaryDirectory() as work:
        (Path(work) / 'blitzlicht.c').write_bytes(SOURCE.encode())
        subprocess.run([
            prefix + 'gcc', '-D_EE', '-G0', '-Os', '-Werror', '-Wall',
            '-ffreestanding', '-fno-builtin', '-nostdlib', '-nostartfiles',
            f'-I{sdk}/ee/include', f'-I{sdk}/common/include',
            '-ffunction-sections', '-fdata-sections', f'-T{sdk}/ee/startup/linkfile',
            '-Wl,--gc-sections', '-Wl,-zmax-page-size=128', '-o', 'blitzlicht.elf',
            'blitzlicht.c', f'-L{sdk}/ee/lib', '-Wl,--start-group',
            '-lpad', '-lkernel', '-lgraph', '-Wl,--end-group'
        ], check=True, env=env, cwd=work)
        subprocess.run([prefix + 'strip', '--strip-all', 'blitzlicht.elf'],
                       check=True, env=env, cwd=work)
        return (Path(work) / 'blitzlicht.elf').read_bytes()


def game():
    data = zlib.decompress(base64.b85decode(PACKED))
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError('Blitzlicht: beschädigte ELF-Datei')
    return dict(id='blitzlicht', name='Blitzlicht',
                description='Fotografiere acht Leuchtkäfer in 45 Sekunden. Steuerkreuz bewegt den Sucher, Kreuz fotografiert, Start pausiert.',
                files={'blitzlicht.elf': data})


# Generated from SOURCE using PS2DEV v2.0.0. Update with --emit.
DIGEST = 'ca37e92208adf7487ad4b030feb354971bf9e4b5388cc083b92d1428cd11b45d'
PACKED = (
    b'c-obGeRLefmGAAI8EGWTR!f%cu@R<abxUI-%$Nuen+a)+MnVP|E4Iiw;N8gju;opHB~W7f!Q0HrA~D&qMkniYLiX'
    b'j4d6N7AJJJ{eS#mbSS_4klvkA^VlIQI6Mp`g22_Yyz5@KZc``xN)c`Qs4bk4ZDt8U-AUv=-TTh;zzV@s2!X{3?-('
    b'<!L#4XWi!BauyCHEYR4UziH1fP6%~TjE5g8w~La0gQis{DS!L`w4}Ee=`k$-K|spT>GUzgY+oHV^%5oqNjIvT13u'
    b'+2F0vv%?6rv6J-ojLgmq!XTMQxn+c!m1}vTOqNS7{P26|RGAI~rr=T4rpH&1{`!$EYP~Z=G_$yU=kfwe7+%@m{nE'
    b'On%Lyx=m{sd_8N1N%mOU|HGhaQU#Wq;-K7nyW8yOA7bhU|m`NgPgvD3;XdWW-OaCR|sy0Gl$%oUrgCicAF2Zc<>P'
    b'jEsqLnk*})k_nA;%Qn+KKaFIQy1yt$>1;JQeukxlKWaA<q&sNY4#ug2Bq+~14>&tadKJbGk~Q=Qo|%qe@xC==gDT'
    b'KG1s<kA^Az*dO3ze#_;PVE9>&LG{Kj?4l>CP-x<1P?8d!%DcxHa0zjVoXb9D^z^`Rg9g*u4a8RnvFpZITADENIim'
    b'^Kg3X@!UHe~kMX+za~W$-SMP5^~={Pr9x2P1im;4Zfam?MF!Kflln<Nn)MY>2@s)y;$_9(#>Pp-AXqhiYHk=ezGv'
    b'O--3K5bc)^3OJgY$_Zs=3r^+F`pThfSdo0DeDyLeZD~lFSgsEVnh6*Pl<X5^YnJ6ZwtQPzRseOg8fpEJHJ?a+59@'
    b'CkIM?ueH!1rj%PtI})<7nJxn<i%0rW<T>O1XUrCB#+gr(G|j@Q_`X)^qh!2>q<{><#~d|0&343bL7kY^ETW%k<r='
    b'^c{ih{}|3+DV?v76I1+M$tG7^W|QqYznhEGv&r%gu*v^$FX8_n`}(&(!@mAi;o<i0D%<&Ew)T|5$?wd-zIb-qi3H'
    b'~Qao6;-F498oWt2BmMEk6A3Je7WZ%rBItDG7$&>Os5!H`A4A(Qgae|!pfrc7$c=sthYU|Hj@mIjgzH6)9uJGqk5Y'
    b'94eaqcoB!qhzw2{yu5aSCSSzoD9?cWDR{e8KEyF4SFaEFNAAH#-x@^Io*-5==Mwzt<Qw1Ia5QoWg?)*4?=4}kDoe'
    b'{eq{@u&*HzWy7X~p!E+ICQ9_SSgJ%=?3#kdb>;nyljSzS*fIlsv5rv~G$+-FcpwQcB7C+2`j^su7Rs(Yg?@U?dLy'
    b')hN!E=VFJ;P(0;N1cbVT@4&{zDkoqU{;>6=l?&VVvc(H~DkdT+H_-#wvK%^zj(dSB$2ZMnma^Fponyx+#Y(l#w65'
    b'IONg*o_tZjqzb6h!kkUA4ooF$6FLmiXflu5g-tJ0HeE-Z$ueqJ_Scns&wZ}U<D31V1sv=X!_1ekh0Y}V$B^)$dEo'
    b'!p6x%=z;Mg`;=gfB*#(%|43tV<c&R>3qaf){w#_ePnR~T2u#W)yOE*_3|ux+6$XKQDY;zHi80bf{1`^til4a4~34'
    b'aow<2akh(%yl{68P5s$K8iPF7*<0}GpHoG6m57f6H)V#oXRRP15vi2GTNTBjYh~Aa)>-nHuM{Wy`m5Hx*hWFf-c)'
    b'L3n(2DJeouoU6w}!;@lwS=XPZe4d5+i{lOh8lYYzqKY=JYRaMP_L)IxD`v8BH*EXZt3Ub<>_RF@yoVG2htq5(7qC'
    b'btRj_2cZu__St_|1)N24tORJA}Nze-rzrWLrb#=RUS6q6@B^JD$E+jv56lmZc89zM)IKu)knGA>=CTg<)9_j<9`i'
    b'-h1QL`29g1o7!~;^hDVo6{>m4f430Div6;mpSl0M;)8we++0RK(8TmIUCeKdViB)hL!L7!d|eY+=038*qsYA^j#F'
    b'y>vmLSh_-QOF^?oSJa|ZoIXiEvZRy=y}1XzA&(6bZ3T}5%JPpu(buI!HO^xr!>VV~Y}p0M4?PoK2D-^qUD`J}5Ii'
    b'rAqvcsgV`As=Gz^O*|R3SwpYpvW~k(j3E>4$pQyo8F&8*YDvUIFI^~dwG8L@AICWdHGxYyys`;!N=$I@16JjKjuB'
    b'V?sCZdmYb_E4=P$8BFp(Y+HSY4=1*yrtzm88Q-$F5Gj=}hTo)v><V5QNDi(qZJyR^+Uv2Z#dDpxeGv6*Fr-a|ng>'
    b'lq1p{|qaN}B3d*Mz!Gs_PrBb2aHfJ2wuvZhrJSwwRf7B3+l`ocfNqPV0_k+(s3!pKC)SbgdDmJY_$A<u@h#O9H-F'
    b'*ye|OSIc?Vp_3LFC&E8dcAiToY(TSHP0e<uF^3$?+exw`X*w9dJPQBuex9!e;tk^qBECvn<oGs{Ou**KXfRoU`6b'
    b'7TXS{WVuvO(}U)mZ^*1_f@$SuRjD^2*@J+u$;k^SxB=u2DS*PM=_FH*f<zF!(Wz15kBi2R}?ddbiFqt2(1V|;qhi'
    b'W)jaF@Dta)2+DIsI$w4oc3JfBVLy<Y+`Gqs{OC>Z5#AWZymIdXIhD^t1cE%{)BBzL&vWGXW$~|GUdoQAw}c@G3#B'
    b'|$;`S9LXHWU$3gB#vt0q6vq!SRH__2lxQO$eBdPYk(#N^24$pp?0gjh5j-Y)8zFqo4G9Z)b80@40v9vSdQ}fycU&'
    b'Qei{WQt_u_S4+NQ3fc?00S0*zmGL){}_U0p!vA`vUGEGqJ8=|H}UQ^w!wKEwGayaxxt<Obb7RyxZ7>^_;{9KW%Y4'
    b'QsJn`F%cubA#z83g7Zqg*C;Mx!{pXOEUzKx4*oh`1^tPb3muA>3q4NB_<d{&c^&3*8Zl}lgE$a$M7(7^#*oiBDnB'
    b'?r#W?tVemA6Is-yhS!5sdc7W{P&J*e`~=ls%N{>$9DClF=Ym_`rpAES-wVtzf^dVq&*&&yXi{&?fFE-%s0nDpWi$'
    b'04Q{wkhn~{h}Uq-B_(<48Z;qe$Q`D!X6L8?kkKAUc`$S=I1;&q!YI>OcMPGLq6xic=IO#yZ*-37;wbZ+=?Z0<3}V'
    b'Xegu&h7SUu#`iFf<wpWR#Bgrvsp_0Fd6UgWO;65*G+l%!gmkP1WB!9NiPBJb$uVU%|a%SmQu>QA%&D8|(^rcLI4%'
    b'Koliu@b7OlQW)$!i5(;PPS*XtC^w19?jwTA(!q+$*Sq-q9TR5{wgKI=ijJav%C15^`bxBI*Sf;7|0Yus$`lI{itk'
    b'M@ft5Sg$^kps<eh>TsG&o!7PS>iRLaSwHSp<zfCMrm<#l{IbX*=QGb`gT|`g6Z5-W|2}jb!n2ReQkhFTOQj4St!7'
    b'_>j3{ewVZT~vAr4q}9sFe^t=r**{<oOpr*{lmSF16gEP<npMv&X<Sa*%2Knrq#r=~#n6lk6Ty;God3Utc4f&NVO1'
    b'!`C`E7pV#@S1v|*#JMBpfYW&x=zr0IQ#!{)_1>@aXX4NT=bl{kJaYpCG+wlp}+5_d1Qwi5jW=Ri2I~%jb$b57<d@'
    b'T7U$T@m2~^3#-02S<4%6aalOCNdHKZRdCyDdJujR0yl39C?IaKj#~|=RE1zDD1gXGk13$&MFKmu!HMqalc!4%59y'
    b'KjLs%htH>!SITdj;Kl9=_vT?=Q-Iy@^DAG?9>fx!2~>oxKllKG*wjSp$Bz_da@6yw?sj(9MYV@M9X|m~l_SHyy(7'
    b'L=Dj^4@NMqLFW)ZM)v%oT<>izU4QxekpBvDTKU~7n6hn7^E#<a$?}Y*6@cE=H`cWjQ0_I6C<KkS-&ogHNV(VRjh$'
    b'4Dn9F*#jN6HQf}-sVV|*9%1wmg>(l;9vu}IK&rW(HQdSm_EyYIMyt}{$iDNP!-F$oMK!!B^JpMuXx(^4Hcoibhna'
    b'X;`G+>fZ7=4WpAbkF&{E5>L4CCjL+KNGZ+Go2yiIL1-fUM#YloHmB_<T|b7YSME;uAWQ{LC4Dv{?1Jp+{Szr2wc-'
    b'be)IVS4F>be{fwV;YV<+w&OF{a(vs%qz+2}W&5UQIz@Gq}1CgtQd=uo-qY;z-t;TlX_f`bK*G~Gy%3$vza+dHr4>'
    b'xr76211I<l~%W3VL39km=!PI3<JOB)#Vpy>oJFW!fdp9M72USZyKb_Ub><uXLxS>@WSDcTeQd&vd>X>7$O-H>r5T'
    b'^<7?{a9!8IQ;?oReEVMdT5^{AX)@!|s}WjNNKsH{hsP+|ULbP0XdPCk)D^k4E+4sR3ot#OSwo33KfQqWM_io@jCs'
    b'Trai~NWHOvZQ#J7Lzml6BgHQQucYRVvMhAc+2e!2~D<c<v21dGs)wiM?&pgpn(c^KE=_T)()BkQ?2wOkQ54eM3-S'
    b'6)ly=GFZl@DA4>k@IPF@Yfc`kAUVd=#}-#f6Aggh4vKMkqaG};(8p~Q|*w~BP=WB?|99Z*m@#~{BXER<%=sx)alb'
    b'RS|=jIGuevJ|3r>@B*k@m*7b}Vhg~+FL0fjlJv;lZ`%2ln?yIv8g4P7+;hZIiv00}HrUUs$V(Uq(jN1J&7kD;#ZH'
    b'WE09FKFEGPKD&<x^O9%KDO@8by7HWmhb6JBmFbe6y5MTI7Ec*Y914i}Rl%dQRYyxzB*W`7764Mq-UMSJM{jhf`wx'
    b'5KmH1M>5Q{Dy$zuSU+&RW+B$hLA8E3wWDJws%$Q-XaFqo%O@_Y-9!XUTr*i5J-tJ(I=zD~Qco9b!<mIIn+@S-;&*'
    b'CC`vfIQqMWzq(YmVdXdK^-D$c_>E}Jr^*B2w+bB>FIU}(7)11MHSSNMaxk#|X$`FP%R<+_Jy=lRC8|9W-Ix)S|t^'
    b'CuxE@I3Jok;58MZ;ajZ;@89T*5mu<J?rz}`{q5f9yq2aoF*&bG@P-+X{-THoDngeM%}OG^SWWgonK!#b`g5h<o-g'
    b'PhCEC=?jFnMJS;tzhZ$59ZFU9^aQ)iSGFVd;N8`>}@oZ|@tSj;|Q!hhK#<`h6#{jbsx?6<bf~c31&0O;t+s`@K&K'
    b'GP$3t|o&sdjn}9}qck-=I~aO=QE`c$Rat#aen4xKr?}evFwydy3`h^o$-@Ngcv|0H30r&mLgfGWkr)XcoT|co2C9'
    b'_?iMwa;|HVU(tuWhWi+1en0cYJW6~c0w3pVOoLZP=KP!2%MsW#ua%{|5*)AJFE7dnS;U<&DK8q&$~^V`a`BUwtFm'
    b'ndES3q&g5`<#;D<7)lDRR!r^h$^7W>IMm2X9I)@q^+{BoO@i*Y;C!?elwN3x9jb>Z7a1)piL@5FgJ?1E&T9uf8EG'
    b';IOTt@NbeyBYKRra78)@EuPwpY|h;c#eC|Y57d1FPi9ySysrW8}vlB47`Qt@$B{RVdbEMWhdvoC!dk*>8m}vc^K}'
    b'(vzxpjJx4|+c=6=#^!SF@R;rYppbvJk4|dWulq;_-N?zb)3Va|gJTV1cr#$(!Lrz<i{1}E|KM0QPpZ$Z38zb2t2w'
    b'9G#;?CfZCu1J-XUcD$QFeqykeIi2Xn^Eg-HtWv<lG)a0Nz*anOJp!OY1d1;PMn)5#W3Zj$ur|vaETov-}U{)DKUI'
    b'b?LX0X3m}>`)jW6?5{`e2K{oZD5684WBCyCwTS08@*=rMF@hMqd`RAprKArx^^n;6d3?_I#jfC=I8Gc>b*6A%JSl'
    b'UHZ(<HT;YL7@kM<d1&_O|eQMiw5_NCEyPi&|lXOB<D?{7l>PeA^UBPL&p<-)(JSU`P7m8RkW$B_Ac{0&#y3de(@x'
    b'p>g=C*y$^_c+hscnW_Hc^ngaf@PS?%p=zD{<zbT`Jny)`kS2&u_qDlX`OfhIGr9R!|~*MxR?8SdX)9X`txcPal}@'
    b'yu6;?a0Xa|lMl9G`lKRq_cu#xAPh5}Z8X50JI9TsH8QzybevO>U$>h`D`7O~W=j`jQtceV(dbw9;8J^2;BwPURd3'
    b'FEXdOtt&yWTU?+t$Z5jV6)zwe@Y!a9g4eIgyzcwL{xU)(YaYvR>IZ%e?ToEzU^t-l$K^{pA>U;r5vI>9;#;{lfMR'
    b'^I9{-<Amy(fa4Vce1`W0uA(@-qa}oF5Nrj_jBkq*Oa3+2(kK=Vi@n(6?kz#d*LSJenskB!_HO{g?ah77g4Uamr)h'
    b'!Ub(~kZZh;l=>zLa|;@VtcD6G}>HA5!49Re@>4!`dJj$v3Ph0PswVp$M$HjDlSgLB|#s(rv6!Wt{8a7G0@<__%Mq'
    b'wS|0cR(NaxAn!4&w(B@R#Q1wBU)hDtqF=&FA(~&o73b=4Aw3Z`!>hj8sM?pkzXT^j5>T?CDwH-uJ10>MSQVMU1ON'
    b'&mIXv5g_s}(6cFtLRMA|Gy!h{_qP0c9&?jU+^JJS}5j>zh$S}EQMC@MnDV*yWQHQ?e+I#ps!c(q&Y#KQepI1o3A0'
    b'w{xkOsexJh9YbKakj;hxqcOd%E7JnspZ=Zyx=-1*(27=lr)Y=byrye-d;4oA5PHAZL7h%E+1jE9pK%?sas9b*w>7'
    b'xgFLE_&Ja{@*%y#Xr%=d0`9hhK3ZOlwTG5()QY{NIUnOp>UP~UV(_%)r$gB<24$TC_bK*wu6s-MTW;O53Nu9)+)('
    b'u!?&4(?;Vk4iZu5SAMemO^_EQz1mw~M_u}Ja2IW*Vo*_Uw5K4dhCy1gAv(1~kgZINxG62C_w*EGegUjv^;F;(OAS'
    b'v9bM)f9?eMGdg?cHzre-t52a9+vBq?!slk>Ja2yK>2v@2{#YEI|w<?y1bS><}yDQ+(8R)H|GJS5d9b3LpHa+=RRk'
    b'jcSr3D?zinfxTo!6`Vad&l|)PTu&uqhuF@zbXHPM~b|V$vzus5zNC$lzwEf<F(f<0|ZMC)uxj6~l54?G*R>ydY=u'
    b'P0!*)RLvbDL{@==aN<(Z~IT6sn$a-&!JaI^>p2m;1tNH|B}@rKIfwXyf<ZbHg|ByFS%^5$z1iwa#}GA8t-tAzj|)'
    b'6XT|}xADyFI&g9fgY2fbAF`YBi5m11Qw#^$O%>8}HlJ+(d@wRsca`yo=*x*y?kkpy^=Tn>)_D8uy4rt-&1Ag!5eh'
    b'YlI!J}FgMP#70@y+?>k#p3KXkYSdgEBt3cXc|dGWaWZOA`C-*vzK_PU$)&_BDqm{UENPwmh(?^p0z-CKiltYcgp4'
    b'`jT9JUJghT%X?-L0j2E317-<*S?dY*7~2SjqCB6kbl5hS}fb9AuC5yHCfem+1V-8_rqe|m+)IZFP3z1E*6E)$xp;'
    b';kq5a`{0uw)xEAZGE9290BQC%9*dmGZJ#}t{*E~xwE4<imP?^XfTKfivTKYbhY=Q4|-F;Sd&qBa<)+|L1Y4waiXQ'
    b'S&3wI=4VbsA7Q(V=THTKfhjF!y{sW``Q{+}xha$k$$#_1QWezZ^M<u*<$q<dlUL*HFf^uNZiq2s-2I5YtP%_?QOI'
    b'Tb#J?=Y6<uQ}@Y2ztyVlSr4^+GVa#l+Tsi(tHA39*dp#Tt$kmaVE=8>*cAKS0Oo^jZq)g{h4Wp*4_`3YbtmrYD*V'
    b'Llt0@@04bMK{=I1)BH&)=8b->S<>qs@(uakfmdc<>Bjj?pqxXrT2Q}9>OB1;dvX?yzQ_js=SFZfQ|No#g^5;9h{p'
    b'!$OJL;GF#^pc96tftXIs}FQ<guH7tAL87IR?~Oy(7I2)W@~tl=j96J!}58r5E2f+--V2EjaI`KhDYFy7s4lQ5ckc'
    b'%vw}v%zC#J_kt8D4pV0Vu6&<ol+1~<|eX!>n8K>|q&MN&TymQ7K5&q@3?n3LlTWmGaa^$BWF{Tq<2pcwa_5~Y&kM'
    b'XRajleUlm6}|89<-c@U*M}WE#F)2(*oBK$T@&_zVu&5Z_Eczw?d}3K!yz0%6dCS#C?9{?;6n`L%)r&D=>B;!h4#Q'
    b'2zWF0CUS_M=!g+oq1c~WiM1|d0ecP^Kh-OGHqZ)s8a$KF=z%XWPwCz8ZIyM0^iP6b#$i95AU~b0(rKB6_@%S|Vth'
    b'P)1TjqdyWdwuL>wEme&=3X>chJl{iF&hu{GtMSSo7^!RQ*iv+k2YVFO=NwxhqWh!D52-Y8Z)hN6?aV+HwDMt(pAG'
    b'`hMX@>A$+9Qt`t$gc_fnz3N@BarI?r&4GAvwRJ)#yx3OnqLxfbs~9$S!}(o^puBtmZ7I-9=8f|tI<Lh%POrIR%tJ'
    b'v(fc;~O&{~gxQigWg^XX=$Y~+3uVd`ZuumQbi!yr4J+?&Fa27=uu&kh`tD%n@z}Gi1MyT?K_7dnO)N@+TrxR<A(r'
    b'>F49DNzOnbbu5Fw^=9%4*D?4|-yKv|!B2y6Z$d6LODC`otBm{9Zn2lk)#rwd+1r^?Uc!vVfBPBJg?^vM+>g!r(cI'
    b'`SU2|V5ss<JFG3Y+IikZ<h)}(b%l#{5~9O4w^y3i2^sj5E$HCavs2E+>^f5)c7jzr_mJgTkBYeLw|0YHmMzz6Sl%'
    b'_zX<grs4_t7q>NQ87!dU52Gxi!{XYl4iC11wRIEu8i*gHE9dwI_d-e{YqFQ8&S!z>U!Xxt8hzh6SH#dJ%xm+Q7Vc'
    b'O^ecBUM-H-&*7Of<nNRhFGU^kCEqa1o=;?*k>FWjllPA<~lNsj?U0zDSY)2c#x>O?Hv0hUoLN@8hkG3g6-KXuNv6'
    b'#GW5xO!w<NTH4D^QssK3K0Sh0a^SJJ|pk3(Pq%(Y>n$M-M*Vev+qOR}}ZD8r#ng}^r(cJz&)@Xg5d~PwEk2QE<xC'
    b'{O*&SwU~&xQlUdxS1<J!|^KyLOMM*Y<6}`hl*IYY`Il+IILAciXt_x&~}{rRBQI_?#zVM*-}$&<Y(}sZ)u;XK<{i'
    b'Fzh1ukQn^tiRI#KMFcrhq%u4zbn1ixq8?Qd>ZUEu^9T4k09d_*VGl((_ub+=J6<V#ZUBC?k=mSx4)C>%y2E>s$Fw'
    b';E<7Lnp!$rW$UKLv-kOlV{R4D2-wSBPz#pK0NCnVR-enC6$jn_do`P3c)+<0?e=K<dH^47B()S9QcujjyL`6xTdJ'
    b'jQ@Mih5(;!%3&lmx}hie4xVdX%)@u8Fn1)nQL6X{qf*njgRCx_{tEl_W82AE>_y#^L3(K=46~(<9*P(JR0d+#dUR'
    b'y_ib>W<u%tD=(+;-#?R+2>h_EIv6`Ub=N2)i{FZmd)albxj1SlB^%qy!8+{)P%QSmq6LN-Hl{2us*3Iql`Bvv+9a'
    b'(7jG|2hDvtlj4YswhYR8ui`X08%&s{mK2wK@Cd;1&VyYQQbavBl=T_VGHg29H^|W_VAvwy$A4i0fjKXJ-E80x}Bd'
    b'@j9(Dyx)~_dI<SX4dV7Ote5wzx(Byq0rx9c7y4u!wmKcj=ODvYQOiJHhG&+kPwD;#z|DQFPJ8Bm<KBn&Iam4ZMKU'
    b'-iIghzp0=)0J=W5Tx<{QNQ_>K1W6Z#hC-X!N5bu^j{h1U4moa+x%n0Hcv${#p>)zYKcitsMj;fRQByv7L`H~K2fp'
    b'J@Cp&-((v&H}a~ypiNO;1FWrNQ&nX-cOx%Z(fWsQa)NH=5(0ra*2e#ki&<NV^H``r=I-?<9gL*|MCZ{9}LjnUVqL'
    b'ykNmlqnD&#k1>%UU^ob15e$mA{-WuesxqTD7i}#xGzPs(D#kI`W0rLXvMw}}%WWCHt$7)5*gc>rkrqY$vG;#hoGv'
    b'mgs8MiURXFm8G(gp848S?J7zV^)In$q{>=U#4J30<s$PAZ2t5&KDaDvs0kYoPg~%1_n+j`hX5f}gd{qVHp>Z!P**'
    b'pVc%VV!#@8UY~7g4Gk={Bc{$grXAkXl)N>IIiVx}@%(3gbkdRXWByrw4A%oV&ec~c+}BWI4xS*d8U^pZAmR4`{-5'
    b'|6_i1q^C_nm-kaI6!+r?Q-ju9uV|3cf-7>{ZDPuveX`BmKae{p}zIVaxZy6kCn&+C90b^kK&-vD14bjh<51MrW2t'
    b'5numUFQoiOB3hA#(GPUdvM-LG?HAV)-Sp^6DQ|f5sg7#4_Qs>3<cK}wm^po+Gm}nhmzOA_j2uaf!TpvY+!i)c~Ec'
    b'Pj@zz;i^Q4xeaP`I#}&xIWq^lL?~FCpmmBH3qAok|o0as^?s)PwuF2s3G}fG_u;%<e)|``Ab3TnV>M^WOk78|FkF'
    b'`-6>(7^VH)Kj_X_WC%Vp%k?yVV-ToaFT;@2ivcYL#tH`cCaWF<~F&nk!9&=||Nq;yZ`MQHv(CT$gRZ^&0Z(vL{jr'
    b'y0iyZ3>>m{YwAlCOiK<7*KyZ=h&nFgq&b|EzE{+~-fMDS&w@;*!21+<p91ew;C%|bPl5L-@IIARb*C9(IWCQYx1r'
    b'<ir8+g^`7k*C+m*Rg3;0;3_$U?UDNCbAcdt|XnQ7gV!EH(gAGC)#pI^rNYegUHiS3nZOuV<j-z}6Ox0-R=Gw<N{p'
    b'4%nfNsGF147zkO2l0E)m1mz%?S5{E?fIm;uZ;7dVfatRnb_UMvB8@Bd@Fuz6S~;nn(U8Rd>$(Sp9_DaC&WG%f}Ps'
    b'ul6zeG#N(<aUj$mS%1^Q%Kz{4fwBI5(7VAx&_c+*=2Igw<y4Zib1~9)<Z7lx_A5xEUyn&jwx$j6uYCe&3K7#qF6M'
    b'JI(?Th?2<J4~czRhp({)HWy6z3=G{b~9H#SPxu;5?vFof-c)orv&xhg(^{+W)~CA8`!)%kyoc*)5Q90y+uk9AigQ'
    b'Gw#6Hw42Dh<tEbS@O#_+hq-g{rO4?@ksnQd{>!#^-c8DPnuL6nY!kZ&#W~j?{RZ*lmCWSlIhPyFN|_(Yu2go!eyt'
    b'4fA=33yk#`+QIbYy!enwNLb~g{f`tB>EpYxv0R1v+L<UJVnbG#2z5gsFNFNWx7riex{*5OR<xeTvn#yMSQfxqbK`'
    b'a!Py3Sag?`#JLL^odCM+@43*`((y)3h4P3+pwQ@j5Px$jC+R5qxSTCSpNQp;T^yrW?DVC#_?VgU?02edn`%kBcSu'
    b'gIqf>_tKoD0(g%;$EK#{|8g^fX7#X5{e6|hqt5d`Ywhg(jcSOa7Q9h59yoS2w&iLl3``o>GuVx5Y!oPRJ?%NSt4`'
    b'-Wl&TMX>4#bRZ#Ec#A^S2Ry$FLwYg7w38K3hY%`-LI#ZCuCjrMU6Ic=;PA2Y8)%c*A0E^74I1#v9JT%kqij$mhBo'
    b'`Pg-7V)^h|g3n5_or&*zU}s{#n_lT<S@C+WBGiSqdLXAji6^IJ<X__LcXG_*bKV^DieSf0;#~A$5&!am>ry;@7(A'
    b'@!GvO(YfxWbEcrA4sUX7tb?Gf|d?v>>)$Kr8<Y8<~BCr{Aq#oGNCr<r&RKgM|7?N;9a@R{F3sh5kS%$Sd}!jF!oU'
    b'V&W&#Cn!xHI^y@oF6a}mU%mx`kmX1{CqTZTAXQWr>z+8CD)nrdvo6qminVq>Wh*wa3;v##uyKs;qRF6JSz>lL$rI'
    b'}`FQ;CIR+|)pVobrcjn)IWRkr7Vcr*}-F`l|E%yG&XqdH!r)iMSQyI=|u{^0O^1d3<OFg+>qwdQ@-h&*;^yy{{YZ'
    b'+qz1UC*|t<LU}RRRdVh)Gntm=5;0inuY{{|RwT_HWMkYV$;Y0%Pv)-;}9Se&dgwPyd9fe`-`>y_Pe7?O}C>!<5ha'
    b'^TaoGq87|`x9$S@>;qM2u>RQ$JPX1dB7a+u=%61dTujfw{^n%2TC2|S+3eE<pUx^x@^O0-){C{v0A%Dl5X5~E6&&'
    b'~&IZNa>rcLyYHVJ%%QLe-D`n=TP_G+##(O`e`IQxw_(egz9^BLC-+KK#v=(~+UYM^w;atbtF(@-cc`tI5QS>eOT_'
    b'X8NafX@PAo%E{Z7RMrPex9|zf6aj}qP^}aA4RVXQ1l~t#C3R@S$(5hJQ%S;JH`8jpv{IY^S5tQ8i?BFKH@z=mU)8'
    b'4X62c&F=1C1UF6f~kA5^?z*u!ZC$=X${1Db0X93?ho2J`lJ^x>d^+d8ic;H`Mx{QCPxd8b}r}#GNPs!rDE?v#C(5'
    b'OIs1Ag31mk;)@A7>xJ-@<YqkH>kOn;%@~=C58?OmYvD60zFZ+Y9JjrWdla>RzU2*92(ax;#ARYy6$oo*VLn4C!xA'
    b'Mr<cf^K)IHl+WVvH^j}e-uxNHJ?nUXe=M2rt<M2h-7CHmnaw?a$n8xDU+w$a|I9x=B<r*pWahLvE%MokU*3M@T=3'
    b'FgJyf17<T@|=<v;Il%L;>ruQI5&TprkswXAQuyJdYtbDQk{<i?hkwoQ#qO^utxb8G!wo8f)v?#A_P=3N`8zNMwnt'
    b'TUT7wr$*OuHRtZQNOvZ@lGOcxNTE?)B46u+<!-Xqr|Yet$tIRX_|kD_qkyU?l-rtZ*1Y0NIu`$cvqvj>8?BD80fx'
    b'TpNss(=JgwI*ibJ3#B*zXTs_jpJ0zX)`a2tAjd$Yh4eRf`YqPm-GtJ>+T0DM1-Cd2F?%33L*WKv3dv0KXchklVpH'
    b'zI-cXi#@egFOD&il=KclDd=Zn~~xZ-2MB?Xx>~+}qu?c7Fd&we$LSJ@8fQ-2E@!|H3^l?tOFb`upB|;Kc{txOU<*'
    b')qC&#%(=a1_wL&J#ywx_-&Hz(PxbmYKK;4R?0Vqr1A8ABf8fQvU+v#@&)?j0;hyokzk2tP`>v$3q%OW;XU9g<B8D'
    b'QO==}dw$Tn7_Pvpw{|3APM0)RtXtN6B#^D-hcz-Rg)58lbtxMohgSwpALwn?19<FojfR{2EbI{RJZF`D|QLg8Z?Z'
    b'lBl2#g(3UZRH$C=Cxgo+Y`9*e-_~6K~Fl@8i;;0ukG3^wDG~|i}Tv9!~Hw++SamN=zLyR{l^>-%12p5nridQwy2^'
    b'nx9wxNteV$$D=vSXBP(vd{R(Z;Bz?%ZNzcof=lnP8x^K_d=ghMP-PX|X7iRdjJMUU;uDfyV4QnG*&*h>W_kNx<{('
    b'nRKI<39G=l=ft`nPq^+Wzi6{j~PJ?j1Yt-M)*~c5Un5hR0p<x?z3m=C#{8c5eUdwjKA=+K&72Pv@@BeXjdnyaR-5'
    b'xAphmx3lB({oVKf`F?7F;vr9E(fsxL^v84m9~1dkB4K*Pw<sTnUx~~A8^!zc{(qDe>MB2K1wI(%)?6Q`uBL)x8&9'
    b'w+u7_@Ym*bOrKEi%_8IJ!?mMvEpm!EIGWC}12N#E&@=<gdhs>Y3|=lyYIzd8EU<bMxCzjfVRUi&}BbN+LQ9KFx+s'
    b'{S4W++A0I`~O@n!7c'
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
        args.output.write_bytes(game()['files']['blitzlicht.elf'])
    else:
        if not os.environ.get('PS2DEV'):
            parser.error('Set PS2DEV to the toolchain directory, see PS2ZIEL.md')
        data = rebuild(os.environ['PS2DEV'])
        if args.emit:
            print(ps2game._packed_source(data))
        elif data != game()['files']['blitzlicht.elf']:
            raise SystemExit('Rebuilt ELF differs from bundled file')
        else:
            print('Blitzlicht ELF verified', DIGEST)
