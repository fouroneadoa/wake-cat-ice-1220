import os, sys, math, zlib, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

W = H = 1024
S = 2
PW, PH = W * S, H * S
buf = bytearray(PW * PH * 3)

def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)

def mix(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))

def set_px(x, y, c, a=255):
    if 0 <= x < PW and 0 <= y < PH:
        i = (y * PW + x) * 3
        if a >= 255:
            buf[i], buf[i+1], buf[i+2] = c[0], c[1], c[2]
        elif a > 0:
            t = a / 255.0
            buf[i] = clamp(buf[i] * (1-t) + c[0] * t)
            buf[i+1] = clamp(buf[i+1] * (1-t) + c[1] * t)
            buf[i+2] = clamp(buf[i+2] * (1-t) + c[2] * t)

def span(y, x0, x1, c, a=255):
    if y < 0 or y >= PH:
        return
    x0 = max(0, int(x0)); x1 = min(PW - 1, int(x1))
    if x1 < x0:
        return
    i = (y * PW + x0) * 3
    n = x1 - x0 + 1
    if a >= 255:
        buf[i:i+n*3] = bytes(c) * n
    elif a > 0:
        t = a / 255.0; u = 1 - t
        for k in range(i, i + n*3, 3):
            buf[k] = clamp(buf[k]*u + c[0]*t)
            buf[k+1] = clamp(buf[k+1]*u + c[1]*t)
            buf[k+2] = clamp(buf[k+2]*u + c[2]*t)

def vgrad(top, bot):
    for y in range(PH):
        c = mix(top, bot, y / (PH - 1))
        i = y * PW * 3
        buf[i:i+PW*3] = bytes(c) * PW

def poly(pts, c, a=255):
    p = [(x*S, y*S) for x, y in pts]
    ys = [q[1] for q in p]
    y0 = max(0, int(math.floor(min(ys)))); y1 = min(PH-1, int(math.ceil(max(ys))))
    n = len(p)
    for y in range(y0, y1+1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, yy1 = p[i]; x2, yy2 = p[(i+1) % n]
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs)-1, 2):
            span(y, math.ceil(xs[i]-0.5), math.floor(xs[i+1]-0.5), c, a)

def ellipse(cx, cy, rx, ry, c, a=255, rot=0.0):
    if rot == 0.0:
        y0 = int((cy-ry)*S); y1 = int((cy+ry)*S)
        for y in range(max(0, y0), min(PH-1, y1)+1):
            dy = (y/S - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1-dy*dy)
            span(y, (cx-dx)*S, (cx+dx)*S, c, a)
    else:
        pts = []
        ca, sa = math.cos(rot), math.sin(rot)
        for i in range(72):
            t = 2*math.pi*i/72
            ex, ey = rx*math.cos(t), ry*math.sin(t)
            pts.append((cx + ex*ca - ey*sa, cy + ex*sa + ey*ca))
        poly(pts, c, a)

def circle(cx, cy, r, c, a=255):
    ellipse(cx, cy, r, r, c, a)

def rrect(x, y, w, h, r, c, a=255):
    pts = []
    for cx, cy, a0 in ((x+w-r, y+r, -90), (x+w-r, y+h-r, 0), (x+r, y+h-r, 90), (x+r, y+r, 180)):
        for i in range(13):
            t = math.radians(a0 + 90*i/12)
            pts.append((cx + r*math.cos(t), cy + r*math.sin(t)))
    poly(pts, c, a)

def line(x1, y1, x2, y2, w, c, a=255):
    dx, dy = x2-x1, y2-y1
    L = math.hypot(dx, dy) or 1
    nx, ny = -dy/L*w/2, dx/L*w/2
    poly([(x1+nx, y1+ny), (x2+nx, y2+ny), (x2-nx, y2-ny), (x1-nx, y1-ny)], c, a)
    circle(x1, y1, w/2, c, a); circle(x2, y2, w/2, c, a)

def path(pts, w, c, a=255):
    for i in range(len(pts)-1):
        line(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], w, c, a)

def bez(p0, p1, p2, p3, n=36):
    out = []
    for i in range(n+1):
        t = i/n; u = 1-t
        out.append((u**3*p0[0]+3*u*u*t*p1[0]+3*u*t*t*p2[0]+t**3*p3[0],
                    u**3*p0[1]+3*u*u*t*p1[1]+3*u*t*t*p2[1]+t**3*p3[1]))
    return out

def arc(cx, cy, r, a0, a1, w, c, alpha=255, ry=None):
    ry = r if ry is None else ry
    pts = []
    steps = max(12, int(abs(a1-a0)/4))
    for i in range(steps+1):
        t = math.radians(a0 + (a1-a0)*i/steps)
        pts.append((cx + r*math.cos(t), cy + ry*math.sin(t)))
    path(pts, w, c, alpha)

def outline_ellipse(cx, cy, rx, ry, w, c, a=255, rot=0.0):
    pts = []
    ca, sa = math.cos(rot), math.sin(rot)
    for i in range(73):
        t = 2*math.pi*i/72
        ex, ey = rx*math.cos(t), ry*math.sin(t)
        pts.append((cx + ex*ca - ey*sa, cy + ex*sa + ey*ca))
    path(pts, w, c, a)

def grain(seed=12345, amount=7, count=26000):
    # deterministic hand-drawn texture
    s = seed
    for _ in range(count):
        s = (s * 1103515245 + 12345) & 0x7fffffff
        x = s % PW
        s = (s * 1103515245 + 12345) & 0x7fffffff
        y = s % PH
        i = (y*PW+x)*3
        d = ((s >> 8) % (2*amount+1)) - amount
        buf[i] = clamp(buf[i]+d); buf[i+1] = clamp(buf[i+1]+d); buf[i+2] = clamp(buf[i+2]+d)

def downsample():
    out = bytearray(W*H*3)
    for y in range(H):
        for x in range(W):
            o = (y*W+x)*3
            i0 = ((2*y)*PW + 2*x)*3
            i1 = i0 + PW*3
            for k in range(3):
                out[o+k] = (buf[i0+k] + buf[i0+3+k] + buf[i1+k] + buf[i1+3+k] + 2) >> 2
    return bytes(out)

def write_png(path, raw):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag+data) & 0xffffffff)
    scan = b"".join(b"\x00" + raw[y*W*3:(y+1)*W*3] for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(scan, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)

# ---------- palette ----------
INK = (74, 42, 28)
PEACH_T = (255, 226, 183); PEACH_B = (250, 199, 160)
CREAM = (255, 246, 226); SUN = (255, 196, 64); SUN2 = (255, 222, 120)
FLOOR = (196, 128, 84); FLOOR_D = (168, 102, 64); RUG = (214, 92, 78); RUG2 = (240, 170, 110)
RED = (232, 38, 34); RED_D = (160, 28, 30); RED_L = (244, 96, 80)
GOLD = (250, 190, 52); GOLD_D = (196, 130, 24)
ICE = (168, 224, 248); ICE_L = (216, 246, 255); ICE_D = (96, 178, 226); ICE_X = (70, 150, 210)
CAT = (248, 150, 48); CAT_D = (214, 104, 28); CAT_L = (255, 196, 110); BELLY = (255, 232, 196)
PINK = (255, 150, 160); NOSE = (232, 96, 110); WHITE = (255, 255, 255)

def scene():
    vgrad(PEACH_T, PEACH_B)
    # window, back-left, sunrise
    rrect(52, 58, 330, 400, 26, (146, 92, 58))
    rrect(72, 78, 290, 360, 18, (255, 214, 140))
    # sky bands + sun + hills inside window
    rrect(72, 78, 290, 150, 18, (255, 186, 110))
    circle(190, 300, 86, SUN)
    circle(190, 300, 66, SUN2)
    poly([(72, 438), (72, 372), (180, 330), (290, 384), (362, 350), (362, 438)], (232, 138, 92))
    line(217, 78, 217, 438, 14, (146, 92, 58))
    line(72, 258, 362, 258, 14, (146, 92, 58))
    # sun rays diagonal to the right
    for pts, a in [([(360, 130), (1024, 330), (1024, 470), (360, 300)], 52),
                   ([(360, 330), (1024, 560), (1024, 650), (360, 430)], 40)]:
        poly(pts, (255, 230, 160), a)
    # floor + rug foreground
    poly([(0, 800), (1024, 760), (1024, 1024), (0, 1024)], FLOOR)
    for i in range(5):
        y = 830 + i*44
        line(0, y, 1024, y-36, 5, FLOOR_D, 120)
    ellipse(512, 920, 470, 96, RUG)
    ellipse(512, 920, 400, 76, RUG2)
    ellipse(512, 920, 322, 56, RUG)
    # long shadow to the right
    ellipse(600, 880, 400, 58, (120, 66, 40), 110)
    ellipse(560, 868, 330, 46, (110, 58, 36), 90)
    # melt puddle
    ellipse(430, 888, 250, 40, (150, 216, 248), 200)
    ellipse(430, 884, 190, 28, (196, 240, 255), 210)
    ellipse(700, 900, 90, 18, (170, 226, 250), 170)

    # ===== alarm clock (drawn first, ice goes over it) =====
    cx, cy = 425, 662
    # legs
    line(cx-105, cy+148, cx-148, cy+202, 26, INK); line(cx-105, cy+148, cx-148, cy+202, 16, GOLD_D)
    line(cx+105, cy+148, cx+148, cy+202, 26, INK); line(cx+105, cy+148, cx+148, cy+202, 16, GOLD_D)
    # bell arms + hammer
    line(cx-104, cy-142, cx-162, cy-196, 22, INK)
    line(cx+104, cy-142, cx+162, cy-196, 22, INK)
    line(cx, cy-182, cx+36, cy-238, 16, INK)
    circle(cx+42, cy-244, 25, INK); circle(cx+42, cy-244, 17, GOLD)
    # bells (gold, shaking: offset ghost bells)
    for bx, by, rot in [(cx-188, cy-208, -0.55), (cx+188, cy-208, 0.55)]:
        ellipse(bx-16, by+10, 104, 64, GOLD, 90, rot)
        ellipse(bx, by, 108, 68, INK, 255, rot)
        ellipse(bx, by, 98, 59, GOLD, 255, rot)
        ellipse(bx-22, by-16, 44, 22, (255, 226, 140), 255, rot)
    # body + face
    circle(cx, cy, 188, INK)
    circle(cx, cy, 177, RED)
    ellipse(cx-70, cy-96, 96, 52, RED_L, 160, -0.6)
    circle(cx, cy, 146, INK)
    circle(cx, cy, 137, CREAM)
    # tick marks only (no numbers)
    for i in range(12):
        t = math.radians(i*30)
        big = (i % 3 == 0)
        r1 = 104 if big else 115
        line(cx+r1*math.cos(t), cy+r1*math.sin(t),
             cx+130*math.cos(t), cy+130*math.sin(t), 13 if big else 8, INK)
    # hands frozen mid-ring
    line(cx, cy, cx-96, cy-34, 17, INK)
    line(cx, cy, cx+104, cy+30, 13, RED_D)
    circle(cx, cy, 17, INK); circle(cx, cy, 9, GOLD)
    # dizzy spiral eyes
    for ex in (cx-72, cx+72):
        pts = []
        for i in range(61):
            t = i/60 * math.pi * 5
            r = 4 + 26*i/60
            pts.append((ex + r*math.cos(t), cy-52 + r*math.sin(t)))
        path(pts, 9, INK)
    # muffled screaming mouth
    ellipse(cx, cy+78, 52, 62, INK)
    ellipse(cx, cy+78, 42, 52, (120, 24, 34))
    ellipse(cx, cy+108, 28, 20, (240, 110, 120))
    ellipse(cx-52, cy+52, 26, 15, PINK, 200, -0.4)
    ellipse(cx+52, cy+52, 26, 15, PINK, 200, 0.4)
    # ringing motion arcs
    for r, a0, a1 in [(258, 195, 245), (292, 200, 240), (258, 295, 345), (292, 300, 340)]:
        arc(cx, cy-40, r, a0, a1, 13, RED_D, 220)

    # ===== ice block over the clock =====
    ice_pts = [(196, 392), (300, 348), (560, 340), (668, 400), (688, 640),
               (660, 826), (520, 864), (300, 858), (196, 800), (172, 560)]
    poly(ice_pts, ICE, 68)
    # inner facets
    poly([(196, 392), (430, 360), (430, 858), (300, 858), (196, 800), (172, 560)], ICE_L, 34)
    poly([(560, 340), (668, 400), (688, 640), (660, 826), (560, 850)], ICE_D, 70)
    poly([(300, 348), (560, 340), (520, 470), (340, 480)], WHITE, 38)
    # bold ice outline
    path(ice_pts + [ice_pts[0]], 11, ICE_X, 235)
    for bx, by, rot in [(cx-188, cy-208, -0.55), (cx+188, cy-208, 0.55)]:
        ellipse(bx, by, 108, 68, INK, 255, rot)
        ellipse(bx, by, 98, 59, GOLD, 255, rot)
        ellipse(bx-26, by-18, 46, 22, (255, 230, 150), 255, rot)
        ellipse(bx, by, 98, 59, ICE, 34, rot)
    line(cx, cy-182, cx+36, cy-238, 15, INK)
    circle(cx+42, cy-244, 25, INK); circle(cx+42, cy-244, 17, GOLD)
    circle(cx+42, cy-244, 17, ICE, 62)
    # trapped bubbles
    for bx, by, br in [(250, 470, 17), (300, 700, 13), (620, 520, 15), (580, 740, 11),
                       (240, 620, 10), (640, 700, 9), (330, 430, 9), (540, 430, 12),
                       (270, 790, 12), (610, 620, 8)]:
        circle(bx, by, br, WHITE, 150)
        arc(bx, by, br, 180, 300, 4, WHITE, 220)
    # vibration cracks
    cracks = [[(430, 360), (408, 440), (448, 510), (420, 600), (462, 690)],
              [(448, 510), (540, 560), (610, 545)],
              [(420, 600), (330, 650), (262, 640)],
              [(408, 440), (320, 480), (250, 462)],
              [(462, 690), (540, 760), (620, 770)],
              [(250, 800), (330, 760), (420, 790)]]
    for cr in cracks:
        path(cr, 6, WHITE, 215)
        path([(x+5, y+5) for x, y in cr], 3, ICE_X, 160)
    # frozen sweat drops on the ice surface
    for dx, dy in [(292, 540), (566, 486), (600, 660)]:
        poly([(dx, dy-26), (dx+17, dy+14), (dx, dy+30), (dx-17, dy+14)], ICE_L, 235)
        path([(dx, dy-26), (dx+17, dy+14), (dx, dy+30), (dx-17, dy+14), (dx, dy-26)], 4, ICE_X, 200)
    # big diagonal shine
    poly([(262, 380), (360, 366), (300, 700), (222, 680)], WHITE, 82)
    poly([(392, 366), (432, 362), (382, 640), (350, 646)], WHITE, 64)
    for bx, a0, a1 in [(237, 150, 235), (613, 305, 390)]:
        arc(bx, 454, 122, a0, a1, 12, RED_D, 255)
        arc(bx, 454, 148, a0+12, a1-12, 10, RED_D, 255)
    # drips at base
    for dx in (300, 470, 620):
        poly([(dx-13, 852), (dx+13, 852), (dx, 892)], ICE_L, 220)

    # ===== cat draped asleep on top of the ice =====
    # tail wrapping around the front-bottom of the ice
    # tail curls around the right side of the ice only (front face stays clear)
    tail = bez((700, 358), (820, 520), (824, 700), (742, 820))
    path(tail, 58, INK); path(tail, 44, CAT)
    for tx, ty in [(798, 540), (812, 652)]:
        ellipse(tx, ty, 24, 15, CAT_D, 255, 0.9)
    ellipse(738, 828, 36, 30, BELLY, 255, 0.6)
    outline_ellipse(738, 828, 36, 30, 7, INK, 255, 0.6)
    # body: long loaf draped over the top edge
    ellipse(492, 246, 340, 106, INK, 255, -0.04)
    ellipse(492, 246, 329, 96, CAT, 255, -0.04)
    ellipse(462, 294, 248, 48, BELLY, 255, -0.04)
    ellipse(424, 194, 222, 42, CAT_L, 170, -0.06)
    # back stripes
    for sx in (300, 390, 480, 570):
        path(bez((sx, 164), (sx-14, 204), (sx+16, 234), (sx-6, 262)), 16, CAT_D, 220)
    # hind leg stretched out to the right, toes up
    path(bez((740, 348), (850, 400), (922, 392), (954, 344)), 76, INK)
    path(bez((740, 348), (850, 400), (922, 392), (954, 344)), 62, CAT)
    ellipse(956, 336, 46, 40, INK, 255, 0.5); ellipse(956, 336, 38, 32, BELLY, 255, 0.5)
    for tx, ty in [(934, 312), (958, 302), (980, 314)]:
        ellipse(tx, ty, 12, 15, PINK, 255, 0.3)
    ellipse(956, 344, 17, 13, PINK)
    path(bez((268, 318), (240, 440), (244, 510), (272, 566)), 78, INK)
    path(bez((268, 318), (240, 440), (244, 510), (272, 566)), 64, CAT)
    ellipse(276, 580, 44, 38, INK); ellipse(276, 580, 36, 30, BELLY)
    for tx in (254, 276, 298):
        line(tx, 598, tx, 614, 6, INK)
    # front paw dangling down the front face of the ice, hugging it
    path(bez((668, 326), (700, 470), (692, 560), (664, 640)), 84, INK)
    path(bez((668, 326), (700, 470), (692, 560), (664, 640)), 70, CAT)
    ellipse(660, 656, 48, 42, INK); ellipse(660, 656, 40, 34, BELLY)
    for tx in (636, 660, 684):
        line(tx, 676, tx, 694, 6, INK)
    # second paw tucked under chin on the ice top
    ellipse(716, 388, 66, 34, INK, 255, -0.25); ellipse(716, 388, 57, 26, BELLY, 255, -0.25)
    # head: big, resting sideways, bliss
    hx, hy = 782, 236
    # flopped relaxed ears
    poly([(hx-104, hy-72), (hx-158, hy-138), (hx-40, hy-118)], INK)
    poly([(hx-98, hy-78), (hx-140, hy-124), (hx-50, hy-110)], CAT)
    poly([(hx-96, hy-86), (hx-122, hy-112), (hx-64, hy-104)], PINK)
    poly([(hx+66, hy-104), (hx+150, hy-142), (hx+118, hy-44)], INK)
    poly([(hx+72, hy-98), (hx+136, hy-128), (hx+110, hy-54)], CAT)
    poly([(hx+82, hy-94), (hx+120, hy-114), (hx+104, hy-66)], PINK)
    circle(hx, hy, 140, INK); circle(hx, hy, 130, CAT)
    ellipse(hx-44, hy-66, 76, 42, CAT_L, 170, -0.5)
    # forehead stripes
    for sx in (-46, 0, 46):
        path(bez((hx+sx, hy-126), (hx+sx-8, hy-96), (hx+sx+8, hy-78), (hx+sx, hy-58)), 14, CAT_D, 230)
    # muzzle
    ellipse(hx, hy+62, 82, 56, BELLY)
    # bliss closed eyes: deep happy curves
    arc(hx-58, hy-6, 34, 15, 165, 13, INK, 255, ry=26)
    arc(hx+58, hy-6, 34, 15, 165, 13, INK, 255, ry=26)
    # brows relaxed
    arc(hx-58, hy-40, 30, 200, 330, 7, CAT_D, 200, ry=18)
    arc(hx+58, hy-40, 30, 210, 340, 7, CAT_D, 200, ry=18)
    # cheeks
    ellipse(hx-92, hy+44, 34, 20, PINK, 215, -0.3)
    ellipse(hx+92, hy+44, 34, 20, PINK, 215, 0.3)
    # nose + tiny open smile + tongue
    poly([(hx-17, hy+34), (hx+17, hy+34), (hx, hy+54)], NOSE)
    arc(hx-20, hy+52, 21, 10, 150, 8, INK, 255, ry=16)
    arc(hx+20, hy+52, 21, 30, 170, 8, INK, 255, ry=16)
    ellipse(hx+6, hy+88, 21, 27, INK, 255, 0.25)
    ellipse(hx+6, hy+88, 15, 21, (255, 138, 150), 255, 0.25)
    line(hx+6, hy+74, hx+6, hy+102, 4, (220, 90, 110))
    # drool bubble
    circle(hx+52, hy+104, 19, WHITE, 130)
    arc(hx+52, hy+104, 19, 160, 300, 5, WHITE, 230)
    circle(hx+44, hy+96, 5, WHITE, 230)
    # whiskers
    for sgn in (-1, 1):
        for dy, tilt in [(-6, -14), (12, 2), (30, 18)]:
            line(hx+sgn*66, hy+52+dy, hx+sgn*168, hy+52+dy+tilt, 6, (255, 250, 240), 235)
    grain()

def main():
    scene()
    raw = downsample()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or os.environ.get("OUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), raw)

if __name__ == "__main__":
    main()
