"""Generate the original Jetstrom poster with deterministic vector geometry."""
import random
def poster():
    rnd=random.Random(67)
    out = ['''<svg viewBox="0 0 1600 478" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<defs>
<linearGradient id="sky" x2="0.08" y2="1"><stop stop-color="#1067a6"/><stop offset=".31" stop-color="#43d2dc"/><stop offset=".52" stop-color="#ffc589"/><stop offset=".67" stop-color="#ff7450"/><stop offset="1" stop-color="#34184e"/></linearGradient>
<linearGradient id="shade"><stop stop-color="#0a1125" stop-opacity=".99"/><stop offset=".25" stop-color="#101732" stop-opacity=".93"/><stop offset=".44" stop-color="#131837" stop-opacity=".39"/><stop offset=".64" stop-color="#141638" stop-opacity="0"/></linearGradient>
<linearGradient id="ice" x1="0" y1="0" x2=".15" y2="1"><stop stop-color="#feffff"/><stop offset="1" stop-color="#94b7da"/></linearGradient>
<linearGradient id="orange" x2="0.15" y2="1"><stop stop-color="#ffbb34"/><stop offset=".53" stop-color="#ff6424"/><stop offset="1" stop-color="#ce2030"/></linearGradient>
<linearGradient id="glass" x2=".3" y2="1"><stop stop-color="#c5fbff"/><stop offset=".26" stop-color="#18bfd9"/><stop offset="1" stop-color="#0b225a"/></linearGradient>
<radialGradient id="glow"><stop stop-color="#ffffde"/><stop offset="1" stop-color="#fff5a8" stop-opacity="0"/></radialGradient>
<linearGradient id="jet" x2="1" y2="0"><stop stop-color="white"/><stop offset=".1" stop-color="#88ffff"/><stop offset=".55" stop-color="#00cbff"/><stop offset="1" stop-color="#04aaff" stop-opacity=".1"/></linearGradient>
<linearGradient id="sea" x2="0" y2="1"><stop stop-color="#ffdaa3"/><stop offset=".51" stop-color="#f27363"/><stop offset="1" stop-color="#47398b"/></linearGradient></defs>
<path fill="url(#sky)" d="M0 0h1600v478H0z"/>
<circle fill="url(#glow)" cx="949" cy="219" r="248"/>
<circle fill="#fff6c2" cx="949" cy="219" r="124"/>''']
    def p(color,path,opacity=1):
        out.append(f'<path fill="{color}" opacity="{opacity}" d="{path}"/>')
    for n in range(54):
        y=rnd.randint(23,232); x=rnd.choice([rnd.randrange(360,820),rnd.randrange(1060,1620)])
        w=rnd.randrange(40,350)
        p('#fffae5',f'M{x} {y}l{w} -{int(w*.13)} -{w//4} {int(w*.05)} -{w//2} {int(w*.056)}Z',rnd.choice([.2,.35,.55]))
    for x,y,s in [(760,172,.6),(1280,90,1),(745,218,.5),(1395,197,.45),(666,132,.3)]:
        out.append(f'<g transform="translate({x} {y}) scale({s}) skewY(-6)">')
        p('#ffe4b6','M-240 1L-122 -10 -98 -27 -50 -25 -21 -52 23 -56 99 -8 149 -4 237 0Z',.8)
        p('#fffede','M-70 -25L-21 -52 23 -56 99 -8 149 -4 34 -4 5 -33 -7 -28 -15 -19Z',.82)
        out.append('</g>')
    p('url(#sea)','M0 289H1600V478H0Z')
    for n in range(36):
        y=rnd.randrange(292,480);w=rnd.randrange(26,270)
        p('#fff4cd',f'M{rnd.randrange(741,1067)} {y}l{w} -3 -20 3Z',.5)
    for k,(base,side,light,hi) in enumerate([('#c66b82','#ff9576','#ffce8e',95),('#813f75','#e66964','#ffa675',155),('#463464','#b74653','#ff7659',230),('#192144','#62315b','#bb4453',340)]):
        for d in [-1,1]:
            x=945+d*(65+k*82);y=[292,312,356,435][k];pts=[(x,y)]
            for j in range(19):
                a=x+d*(j*58+rnd.randrange(57));b=int(y-min(1,abs(a-x)/420)*rnd.uniform(.17,1)*hi)
                pts.append((a,b))
            p(base,'M'+' '.join(f'{a} {b}' for a,b in pts)+f'L{pts[-1][0]} {y+35*k}Z')
            for (a,b),(c,e) in zip(pts,pts[1:]):
                if e>b:continue
                p(side,f'M{a} {b}L{c} {e} {c+d*17} {e+16} {c} {e+14} {c+d*25} {e+51} {a} {b-4}Z')
                p(light,f'M{a} {b}L{c} {e} {c-d*12} {e+14}Z')
    for x,y,w,h in [(722,353,52,134),(744,355,25,100),(595,404,58,287),(1445,415,130,300),(1514,424,106,362),(851,307,12,39),(1300,377,86,152)]:
        out.append(f'<g transform="translate({x},{y}) scale({w/100:.3f},{h/100:.3f})">')
        p('#3f2450','M-23 0L1 -28 6 -85 23 -98 70 -100 82 -64 102 -55 110 -16 142 6Z')
        p('#d44848','M32 -65L56 -94 70 -100 82 -64 102 -55 110 -16 142 6 72 -5 54 -63 42 -35Z')
        p('#ffa565','M1 -84L23 -98 70 -100 46 -92 32 -92Z')
        out.append('</g>')
    p('#131633','M0 300L410 264 465 325 706 396 777 451 972 473 1036 449 1212 442 1538 320 1600 322V478H0Z')
    for n in range(38):
        x=rnd.choice([rnd.randrange(362,810),rnd.randrange(1111,1600)]);y=rnd.randrange(351,490)
        w=int((x-932)*.47)
        p(rnd.choice(['#31184d','#ff6456','#ffb76a','#ec4964']),f'M{x} {y} l{w} {(y-305)//2} -13 -1Z',.8)
    # a pair of rivals above the valley
    for x,y,s in [(753,243,.46),(858,280,.19)]:
        out.append(f'<g transform="translate({x},{y}) scale({s}) rotate(-14)">')
        p('#141b43','M0 0L88 -14 77 -38 100 -36 130 -12 183 -5 149 0 98 0 58 26 41 26 70 3Z')
        p('#fff','M-2 0L90 -14 175 -6 106 -6Z')
        p('#cff','M93 -9L435 -38 128 -3Z',.92)
        out.append('</g>')
    out.append('''<g transform="translate(882 280) rotate(-12)">
<!-- Contrails -->
<path fill="#009bff" opacity=".22" d="M377 4L1017 -139 1089 135 398 57Z"/>
<path fill="url(#jet)" d="M400 -20L934 -62 910 -28 390 4Z M431 40L997 58 920 111 425 70Z"/>
<path fill="white" d="M395 -18L820 -44 394 0Z M425 48L830 81 410 62Z"/>
<!-- Far wing -->
<path fill="#161939" d="M128 -20L258 -132 310 -139 302 -71 379 -94 425 -66 449 -25 397 3Z"/>
<path fill="url(#ice)" d="M132 -21L259 -132 307 -138 282 -50 202 -27Z"/>
<path fill="url(#orange)" d="M142 -26L261 -132 281 -134 190 -35Z"/>
<path fill="#243966" d="M218 -55L284 -110 273 -57Z"/>
<!-- engine pod -->
<path fill="#161932" d="M260 -17L327 -57 405 -40 424 -6 407 7 296 -13Z"/>
<path fill="#0beaff" d="M346 -38L405 -35 416 -8 382 -3Z"/>
<path fill="white" d="M368 -31L402 -31 409 -12 388 -10Z"/>
<!-- body -->
<path fill="#0a1130" d="M-21 7L114 -19 212 -51 359 -37 424 1 437 38 339 76 121 32 19 24Z"/>
<path fill="#425789" d="M21 19L218 -22 398 -15 339 42 309 54 102 26Z"/>
<path fill="url(#ice)" d="M-19 7L104 -19 204 -51 325 -39 365 -18 262 7 81 18 2 14Z"/>
<path fill="#f3ffff" d="M-19 7 L110 -20 225 -51 199 -32 96 -3Z"/>
<path fill="url(#orange)" d="M-19 7L101 -8 160 -5 117 3 98 14 17 17Z"/>
<path fill="#161930" d="M94 -11Q158 -53 204 -51L248 -29 222 -19 169 -6Z"/>
<path fill="url(#glass)" d="M105 -14Q151 -47 201 -48L220 -27 173 -12Z"/>
<path fill="#e1fffe" d="M115 -19Q150 -50 199 -48L193 -43 160 -38Z"/>
<path fill="#28477c" d="M192 -45L165 -14 175 -16 197 -43Z"/>
<path fill="#e33a21" d="M214 -50L293 -42 323 -17 260 -10Z"/>
<path fill="#f34f28" d="M253 -22L290 -98 391 -147 402 -146 378 -26 332 3Z"/>
<path fill="#161638" d="M338 -35L389 -136 402 -146 384 -31Z"/>
<path fill="#f6fffa" d="M268 -37L290 -98 391 -147 338 -109 299 -90Z"/>
<path fill="#1e2245" d="M280 -35L303 -84 362 -116 328 -52Z"/>
<path fill="#a2fbfd" d="M297 -57L310 -77 341 -94Z"/>
<path fill="#161a3d" d="M206 7L393 -29 460 3 484 46 462 79 375 68Z"/>
<path fill="url(#ice)" d="M200 6L392 -28 461 6 338 4 269 17Z"/>
<path fill="#35477d" d="M342 6L435 9 455 56 391 54Z"/>
<path fill="#0e1233" d="M386 15L455 16 475 45 457 70 407 62Z"/>
<path fill="#12dfff" d="M411 22L454 23 469 45 455 63 425 54Z"/>
<path fill="#e2ffff" d="M421 28L451 27 463 45 451 56 434 53Z"/>
<!-- near wing -->
<path fill="#12172d" d="M120 18L290 -3 395 30 635 215 519 204 225 66Z"/>
<path fill="url(#ice)" d="M127 16L289 -3 393 30 634 214 520 195 236 60Z"/>
<path fill="#fffef2" d="M127 16L289 -3 393 30 481 102 392 58 253 33Z"/>
<path fill="url(#orange)" d="M206 21L270 14 566 193 517 184Z"/>
<path fill="#0e1f3a" d="M305 28L380 42 491 132 452 119Z"/>
<path fill="url(#orange)" d="M473 113L578 174 638 217 529 198Z"/>
<path fill="#182446" d="M355 39L411 46 564 136 609 173 551 152 472 140Z"/>
<path fill="#ef5627" d="M351 39L409 45 559 136 467 109Z"/>
<path fill="#a7bee1" d="M203 20L293 11 381 46 278 31Z"/>
<path fill="#242b52" d="M167 22L187 19 209 23 188 26Z"/>
<path fill="#c8ffff" d="M-21 8L88 8 16 11Z"/>
</g>
<path fill="url(#shade)" d="M0 0h1600v478H0z"/></svg>''')
    return ''.join(out)
