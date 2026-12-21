"""Original NeuroBridge artwork. Run with Python 3 and Pillow 13 from any directory."""
from math import cos, pi
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[2] / "docs" / "assets"
INK, ICE, SUN = "#080B16", "#E0FBFF", "#FFBC59"
CYAN, PURPLE = "#36E6FF", "#A970FF"
# Five-bit rows for small type. The title uses its own wider arcade alphabet.
SMALL = {
    "-": [0,0,0,31,0,0,0],
    "A": [14,17,17,31,17,17,17], "B": [30,17,17,30,17,17,30],
    "C": [15,16,16,16,16,16,15], "D": [30,17,17,17,17,17,30],
    "E": [31,16,16,30,16,16,31], "H": [17,17,17,31,17,17,17],
    "I": [31,4,4,4,4,4,31], "L": [16,16,16,16,16,16,31],
    "M": [17,27,21,21,17,17,17], "R": [30,17,17,30,20,18,17],
    "S": [15,16,16,14,1,1,30], "X": [17,17,10,4,10,17,17],
    "V": [17,17,17,17,17,10,4], "+": [0,4,4,31,4,4,0],
    "G": [15,16,16,23,17,17,15], "P": [30,17,17,30,16,16,16],
    "U": [17,17,17,17,17,17,14], "N": [17,25,25,21,19,19,17],
    "T": [31,4,4,4,4,4,4], "w": [0,0,17,17,21,21,10],
    "o": [0,0,14,17,17,17,14], "r": [0,0,22,25,16,16,16],
    "c": [0,0,15,16,16,16,15], "e": [0,0,14,17,31,16,15],
    "s": [0,0,15,16,14,1,30], ".": [0,0,0,0,0,6,6],
    "O": [14,17,17,17,17,17,14], "n": [0,0,30,17,17,17,17],
    "F": [31,16,16,30,16,16,16], "a": [0,0,14,1,15,17,15],
    "m": [0,0,26,21,21,21,21], " ": [0]*7,
}
TITLE = {
    "N": [99,115,115,123,107,111,103,103,99],
    "E": [127,127,96,96,126,96,96,127,127],
    "U": [99,99,99,99,99,99,99,127,62],
    "R": [126,127,99,99,126,124,110,103,99],
    "O": [62,127,99,99,99,99,99,127,62],
    "B": [126,127,99,99,126,99,99,127,126],
    "I": [31,31,14,14,14,14,14,31,31],
    "D": [124,126,103,99,99,99,103,126,124],
    "G": [62,127,99,96,111,99,99,127,63],
}


def label(d, center, y, text, color, size=1):
    x = center - (len(text)*6-1)*size//2
    for c in text:
        for j, row in enumerate(SMALL[c]):
            for i in range(5):
                if row & (16 >> i):
                    a, b = x+i*size, y+j*size
                    d.rectangle((a,b,a+size-1,b+size-1), color)
        x += 6*size


def wordmark(d):
    blocks = []
    x = 130
    for c in "NEUROBRIDGE":
        width = 5 if c == "I" else 7
        for j, row in enumerate(TITLE[c]):
            for i in range(width):
                if row & (1 << (width-i-1)):
                    blocks.append((x+i*4, 29+j*4))
        x += 4*(width+1)
    for dx, dy, border, color in [(1,4,2,"#130E36"), (0,4,1,"#563DA8"),
                                  (0,2,1,"#155088"), (0,0,1,"#132641")]:
        for x,y in blocks:
            d.rectangle((x+dx-border,y+dy-border,x+dx+3+border,y+dy+3+border), color)
    bands = ["#FBFFFF","#E5FFFF","#C6F7FF","#A8EDFF","#7FDFFF",
             "#38B9F1","#5BDFFF","#95F9FF","#D8FFFF"]
    for x,y in blocks:
        d.rectangle((x,y,x+3,y+3), bands[(y-29)//4])
    label(d,300,81,"Two Processors. One Frame.", "#271D53",2)
    label(d,300,80,"Two Processors. One Frame.", ICE,2)


def board():
    im = Image.new("RGB", (600,160), INK)
    d = ImageDraw.Draw(im)
    rng = Random(32)
    for y in range(160):
        v = int(11*(1-abs(y-66)/100))
        d.line((0,y,599,y), (8+v//3,11+v//2,22+v+(y%2)*2))
    for _ in range(290):
        x,y = rng.randrange(600),rng.randrange(160)
        if y < 23 or y > 97 or abs(x-300)>180:
            d.point((x,y),rng.choice(["#1B2441","#29355A","#374467"]))
    for x,y in [(150,13),(466,19),(27,122),(571,27),(200,142),(418,112)]:
        d.line((x-2,y,x+2,y),"#515386")
        d.line((x,y-2,x,y+2),"#515386")
        d.point((x,y),ICE)
    for side in range(2):
        def line(points, color):
            d.line([(599-x if side else x,y) for x,y in points], color)
        for i in range(6):
            line([(10*i-21,0),(10*i-21,12),(25+i*10,58)],"#212347")
            line([(37,68+i*4),(22-i*4,68+i*4),(0,46+i*8)],"#25284D")
            line([(81,64+i*6),(126+i*6,19),(126+i*6,0)],"#1C2343")
            line([(71-i*8,96),(71-i*8,124),(35-i*8,160)],"#222344")
        for i in range(4):
            line([(91,75+i*6),(126,110+i*6),(190-i*9,110+i*6),
                  (215-i*9,135+i*6),(245,135+i*6)],"#232445")
        for i in range(3):
            line([(181+i*6,13),(184+i*6,16)],SUN if i==2 else "#664469")
        line([(202,15),(245,15),(249,11),(299,11)],"#343058")
        line([(126,87),(138,87),(142,83),(143,83)],"#364064")
        line([(134,90),(141,90)],PURPLE if side else CYAN)
    # Receding wire grid below the bus.
    for x in range(-540,541,30):
        d.line((300+x//2,139,300+x,160),"#191F40")
    for y in [139,142,147,155]:
        d.line((0,y,599,y),"#242044")
    wordmark(d)
    return im


def chip(d, x, side, t):
    bright, mid, dark, die = ((CYAN,"#157B9B","#113D59","#0A2238"),
                             (PURPLE,"#7049C0","#372461","#20183E"))[side]
    y = 74
    for i in range(-24,25,4):
        for sign in (-1,1):
            for j,c in enumerate(("#384161","#8C9BB5","#2A3250")):
                a,b = 32*sign,39*sign
                d.line((x+i+j,y+a,x+i+j,y+b),c)
                d.line((x+a,y+i+j,x+b,y+i+j),c)
    for r,cut,color in [(34,5,INK),(33,5,mid),(32,5,"#232D47"),(30,4,"#101628"),
                        (26,3,dark),(24,3,bright),(23,3,mid),(22,3,die)]:
        s = r-cut
        d.polygon([(x+i,y+j) for i,j in [(-s,-r),(s,-r),(r,-s),(r,s),
                  (s,r),(-s,r),(-r,s),(-r,-s)]],color)
    for i in (-28,28):
        for j in (-28,28):
            d.rectangle((x+i-1,y+j-1,x+i+1,y+j+1),"#566182")
    d.point((x-28,y-28),SUN)
    pulse = round((1+cos(2*pi*t))*4)/8
    peak = (132,244,255) if not side else (207,170,255)
    lit = tuple(round(a+(b-a)*pulse) for a,b in zip(bytes.fromhex(bright[1:]),peak))
    for i in range(-16,17,4):
        d.line((x+i,y-20,x+i,y-18),mid)
        d.line((x+i,y+18,x+i,y+20),mid)
    if side:
        nodes = [(-10,-12),(-10,-4),(0,-8),(10,-12),(10,-4)]
        for a,b in nodes:
            d.line((x+a,y+b,x,y-8),bright)
            d.rectangle((x+a-2,y+b-2,x+a+2,y+b+2),mid)
            d.rectangle((x+a-1,y+b-1,x+a+1,y+b+1),lit)
    else:
        for i in (-10,-3,4):
            for j in range(11):
                a = x+i+2-j//2
                d.line((a,y-13+j,a+4,y-13+j),lit if j<8 else mid)
    label(d,x,y+1,("GPU","NPU")[side],lit,2)
    for i in range(9):
        a = x-16+4*i
        d.line((a,104,a+2,104),bright if i<3+6*pulse else dark)


def landscape():
    im = Image.new("RGB",(64,36))
    d = ImageDraw.Draw(im)
    for y,col in enumerate(["#2B235E","#493384","#8D50AE","#D563A1",
                            "#FF9367","#FFBC59","#543889","#312854","#12182F"]):
        d.rectangle((0,4*y,63,4*y+3),col)
    d.ellipse((34,5,48,19),"#FFE99F")
    for y in (13,16,19):
        d.line((34,y,48,y),"#FF9367")
    for x,y in [(4,3),(24,7),(30,2),(56,5),(17,4)]:
        d.point((x,y),ICE)
    for x,y in [(2,15),(52,13),(29,19),(13,10),(61,16)]:
        d.polygon([(x-17,25),(x,y),(x+16,25)],"#332563")
        d.polygon([(x,y),(x+16,25),(x+7,25),(x+3,y+6),(x+2,y+7)],"#7651AD")
        d.line((x-3,y+3,x,y,x+4,y+4),"#A8E1F6")
    for y in range(24,36):
        d.line((0,y,63,y),"#2B4276" if y%2 else "#266091")
        d.line((38-y%4,y,42+y%5,y),SUN if y<30 else "#8D77C8")
    for x,h in [(0,19),(5,13),(11,8),(16,5),(61,16),(55,10),(49,4)]:
        for j in range(h):
            w = (j+1)//4
            d.line((x-w,35-h+j,x+w,35-h+j),INK)
        d.line((x,35-h,x,35),INK)
    return im


def frame(base, scene, t):
    im = base.copy()
    d = ImageDraw.Draw(im)
    for side in range(2):
        c, dim, shadow = ((CYAN,"#186C94","#0D3048"),(PURPLE,"#6641AF","#2E2053"))[side]
        def xy(x, lane):
            return (599-x if side else x, 83+8*lane+min(39,max(0,x-99)))
        for lane in (-1,0,1):
            track = [xy(x,lane) for x in (83,99,138,265)]
            d.line(track,shadow,width=4)
            d.line(track,c if not lane else dim)
            for x in (146,251):
                a,b = xy(x,lane)
                d.rectangle((a-2,b-2,a+2,b+2),dim)
                d.rectangle((a-1,b-1,a+1,b+1),c)
            u = (t*3+lane*.34+side*.16)%1
            if lane == 1:
                u = 1-u
            for j in range(15):
                x = round(92+u*180)+(j if lane==1 else -j)
                if 92<x<265:
                    a,b = xy(x,lane)
                    d.line((a,b-1,a,b+1),ICE if j<4 else c if j<9 else dim)
        chip(d,65 if not side else 534,side,3*t+side*.16)
    d.rectangle((264,101,335,144),INK)
    d.rectangle((265,102,334,143),outline="#766BBC")
    for x,l in [(264,1),(335,-1)]:
        for y,k in [(101,1),(144,-1)]:
            d.line((x+l*6,y,x,y,x,y+k*6),ICE)
    im.paste(scene,(268,105))
    for i in range(8):
        for j in range(6):
            order = (j*8+(i*3)%8)/48
            start = .08+order*.27
            end = .39+order*.39
            if start <= t < end:
                x,y = 268+i*8,105+j*6
                d.rectangle((x,y,x+7,y+5), "#121D34" if end-t>.025 else
                            (CYAN if i<4 else PURPLE),outline="#24335C")
    return im.resize((1200,320),Image.Resampling.NEAREST)


def preview(hero):
    card = Image.new("RGB",(640,320),INK)
    d = ImageDraw.Draw(card)
    for x,dx,c in [(12,1,CYAN),(627,-1,PURPLE)]:
        for y,dy in [(12,1),(307,-1)]:
            d.line((x+24*dx,y,x,y,x,y+14*dy),c,width=2)
    label(d,320,36,"INDEPENDENT GRAPHICS RESEARCH",SUN,2)
    card.paste(hero.resize((600,160),Image.Resampling.NEAREST),(20,68))
    label(d,320,249,"GPU + NPU COOPERATION",ICE,2)
    label(d,320,271,"FOR REAL-TIME GRAPHICS",CYAN,2)
    card.resize((1280,640),Image.Resampling.NEAREST).save(
        OUT/"neurobridge-social-preview.png",optimize=True)


def render():
    OUT.mkdir(exist_ok=True,parents=True)
    base, scene = board(), landscape()
    frames = [frame(base,scene,i/100) for i in range(100)]
    preview(frames[0])
    frames[0].save(OUT/"neurobridge-banner.png",optimize=True)
    # All artwork uses a shared set of solid colors. No temporal dithering.
    colors = sorted({c for f in frames for _,c in f.getcolors()})
    assert len(colors)<=256
    lookup = {rgb:i for i,rgb in enumerate(colors)}
    palette = bytes(v for rgb in colors for v in rgb)
    indexed = []
    for f in frames:
        small = f.resize((600,160),Image.Resampling.NEAREST)
        data = bytes(map(lookup.__getitem__,small.get_flattened_data()))
        item = Image.frombytes("P",small.size,data)
        item.putpalette(palette)
        indexed.append(item.resize(f.size,Image.Resampling.NEAREST))
    indexed[0].save(OUT/"neurobridge-banner.gif",save_all=True,append_images=indexed[1:],
                    loop=0,duration=60,disposal=1,optimize=True)


if __name__ == "__main__":
    render()
