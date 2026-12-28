"""Prints everything that carries print: boxes, cans, books, papers, dials, keys, screens. All brands are invented.
Packs the pictures into sheets (assets/tex/print<k>_c/_n.webp) and writes where each one is to assets/labels.json as [sheet, u0, v0, u1, v1]. Run: python labels.py"""
import json, math, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
A = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets'); S = 2; ALL = {}
FN = dict(sans='arial', bold='arialbd', black='ariblk', serif='georgia', serifb='georgiab', ital='georgiai', imp='impact', hand='segoepr', handb='segoeprb', ink='Inkfree', script='segoesc', mono='consola', monob='consolab', typew='cour', typewb='courbd', comic='comicbd', din='bahnschrift', treb='trebucbd', times='times', timesb='timesbd', pal='palab', con='constanb')
_f = {}
def font(n, z): k = (n, round(z)); _f[k] = _f.get(k) or ImageFont.truetype(f'C:/Windows/Fonts/{FN[n]}.ttf', max(4, round(z))); return _f[k]
class D:
    """A sheet of paper w by h, drawn at twice the size"""
    def __init__(s, w, h, bg='#f2ecd8'): s.w, s.h = w, h; s.im = Image.new('RGB', (w*S, h*S), bg); s.d = ImageDraw.Draw(s.im)
    def q(s, p): return [v*S for v in p]
    def r(s, x0, y0, x1, y1, f=None, o=None, w=1, rad=0): s.d.rounded_rectangle(s.q((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))), rad*S, f, o, round(w*S))
    def e(s, x, y, rx, ry=None, f=None, o=None, w=1): ry = ry or rx; s.d.ellipse(s.q((x-rx, y-ry, x+rx, y+ry)), f, o, round(w*S))
    def l(s, p, f, w=1): s.d.line(s.q(sum(map(list, p), [])), f, max(1, round(w*S)), joint='curve')
    def p(s, p, f, o=None): s.d.polygon(s.q(sum(map(list, p), [])), f, o)
    def arc(s, x, y, r, a, b, f, w=1): s.d.arc(s.q((x-r, y-r, x+r, y+r)), a, b, f, round(w*S))
    def t(s, x, y, t, z, f='#222', n='bold', a='mm', rot=0, sx=1., o=None, ow=0, gap=0):
        F = font(n, z*S); tw = s.d.textlength(t, F)+gap*S*max(0, len(t)-1)
        if rot or sx != 1. or gap:
            h = int(z*S*2); L = Image.new('L', (int(tw)+int(z*S), h)); q = ImageDraw.Draw(L); x0 = z*S/2
            if gap:
                for c in t: q.text((x0, h/2), c, 255, F, 'lm'); x0 += q.textlength(c, F)+gap*S
            else: q.text((x0, h/2), t, 255, F, 'lm')
            if sx != 1.: L = L.resize((max(1, int(L.width*sx)), L.height), Image.LANCZOS)
            if rot: L = L.rotate(rot, Image.BICUBIC, True)
            ox = {'l': -z*S/2*sx, 'm': -L.width/2, 'r': -L.width+z*S/2*sx}[a[0]] if not rot else -L.width/2; s.im.paste(Image.new('RGB', L.size, f), (round(x*S+ox), round(y*S-L.height/2)), L)
        else: s.d.text((x*S, y*S), t, f, F, a, stroke_width=round(ow*S), stroke_fill=o)
    def fit(s, x, y, t, w, z, **k): F = font(k.get('n', 'bold'), z*S); s.t(x, y, t, min(z, z*w*S/max(1, s.d.textlength(t, F))), **k)
    def lines(s, x0, y0, x1, y1, dy, f='#55503f', w=.9, seed=1, last=.6, words=True):
        """Small print nobody reads"""
        r = random.Random(seed); y = y0
        while y < y1:
            x = x0; end = x0+(x1-x0)*(r.uniform(.3, .8) if r.random() < .16 else 1)
            while x < end: q = min(end, x+r.uniform(2, 11)*dy/7); s.r(x, y, q, y+w*dy/7*2.6, f); x = q+dy/7*2.4
            y += dy
    def par(s, x0, y0, x1, text, z, f='#333', n='serif', lead=1.32, just=False):
        F = font(n, z*S); L = []; q = ''
        for w in text.split():
            if s.d.textlength((q+' '+w).strip(), F) > (x1-x0)*S: L.append(q); q = w
            else: q = (q+' '+w).strip()
        for l in L+[q]: s.d.text((x0*S, y0*S), l, f, F, 'ls'); y0 += z*lead
        return y0
    def grad(s, a, b, x0=0, y0=0, x1=None, y1=None, hor=False):
        x1 = x1 or s.w; y1 = y1 or s.h; A_, B_ = (np.array(Image.new('RGB', (1, 1), c).getpixel((0, 0)), float) for c in (a, b)); n = round((x1-x0 if hor else y1-y0)*S); m = round((y1-y0 if hor else x1-x0)*S); t = np.linspace(0, 1, n)[:, None]; g = (A_*(1-t)+B_*t).astype(np.uint8); g = g[:, None].repeat(m, 1); s.im.paste(Image.fromarray(g.transpose(1, 0, 2) if hor else g), (round(x0*S), round(y0*S)))
def label(name, w, h, bg='#f2ecd8', rough=.6, age=.5):
    def deco(f):
        d = D(w, h, bg); f(d); im = d.im.resize((w, h), Image.LANCZOS); a = np.asarray(im, np.float32)/255; r = np.random.default_rng(len(ALL)+5)
        if age:
            def cloud(k): m = r.random((max(2, h//k+2), max(2, w//k+2))).astype(np.float32); return np.asarray(Image.fromarray(m).resize((w, h), Image.BICUBIC), np.float32)[..., None]
            fade = .10*age+.12*age*(cloud(70)-.3); a = a*(1-fade)+np.array([.80, .73, .56], np.float32)*fade; a = a*(1-.10*age*cloud(24))*(1+(r.standard_normal((h, w, 1)).astype(np.float32))*.012)
            yy, xx = np.mgrid[0:h, 0:w]; e = np.minimum(np.minimum(xx, w-1-xx), np.minimum(yy, h-1-yy)).astype(np.float32); wear = np.clip(1-e/(2.5+5*cloud(12)[..., 0]*age), 0, 1)[..., None]; a = a*(1-wear*.35*age)+np.array([.74, .69, .58], np.float32)*wear*.35*age
        ALL[name] = (np.clip(a*255, 0, 255).astype(np.uint8), rough); return f
    return deco
R0 = random.Random(9)
def swirl(d, x, y, r, c, n=26, seed=1):
    q = random.Random(seed); [d.e(x+math.cos(a)*q.uniform(0, r), y+math.sin(a)*q.uniform(0, r)*.6, q.uniform(2, 6), None, c) for a in [q.uniform(0, 6.28) for _ in range(n)]]

# ---- kitchen ----
@label('cereal', 400, 610, '#e8a01c', .32)
def _(d):
    d.grad('#f3b92e', '#d97a12'); [d.p([(200, 330), (200+700*math.cos(a), 330+700*math.sin(a)), (200+700*math.cos(a+.13), 330+700*math.sin(a+.13))], '#f7cf5c') for a in [i*.2618 for i in range(24)]]
    d.t(202, 96, 'HONEY', 92, '#7c1d10', 'black', sx=.86, rot=5); d.t(200, 92, 'HONEY', 92, '#fff6dd', 'black', sx=.86, rot=5); d.t(204, 178, 'RINGS', 98, '#7c1d10', 'black', sx=.9, rot=3); d.t(200, 173, 'RINGS', 98, '#c9261a', 'black', sx=.9, rot=3)
    d.e(200, 430, 170, 74, '#e9e4da'); d.e(200, 420, 158, 62, '#fbf8ef'); q = random.Random(3)
    for _ in range(120): a, k = q.uniform(0, 6.28), q.uniform(0, 1)**.5; x, y = 200+math.cos(a)*140*k, 412+math.sin(a)*46*k-14*(1-k); d.e(x, y, 13, 10, '#9a5a16'); d.e(x, y-1.5, 12, 9, q.choice(['#dba043', '#c98a2e', '#e4b25a'])); d.e(x, y, 4.5, 3, '#8a4f14')
    d.p([(44, 420), (356, 420), (322, 560), (78, 560)], '#2c5fa8'); d.r(78, 548, 322, 566, '#234d8a', rad=8); d.t(200, 492, 'crisp toasted oats', 27, '#fff', 'ital'); d.t(200, 526, 'with a touch of honey', 21, '#cfe0ff', 'ital')
    d.e(330, 262, 52, 52, '#c9261a'); d.t(330, 248, 'FREE', 25, '#fff'); d.t(330, 272, 'RING INSIDE', 13, '#ffe9a8'); d.t(74, 262, 'Morrow', 34, '#7c1d10', 'script'); d.t(200, 594, 'NET WT 15 OZ (425 g)', 15, '#5a1a08')
@label('cerealside', 140, 610, '#e8a01c', .32)
def _(d):
    d.grad('#f3b92e', '#d97a12'); d.t(70, 40, 'HONEY RINGS', 19, '#7c1d10', 'black', sx=.8); d.r(10, 66, 130, 400, '#fdf8ea', '#222', 1.5); d.t(70, 84, 'Nutrition Facts', 15, '#111', 'black', sx=.8); d.l([(14, 96), (126, 96)], '#111', 4)
    for i, (a, b) in enumerate((('Serving', '1 cup'), ('Calories', '120'), ('Fat', '1 g'), ('Sodium', '210 mg'), ('Total Carb.', '25 g'), ('Fiber', '1 g'), ('Sugars', '12 g'), ('Protein', '1 g'), ('Vitamin A', '10%'), ('Vitamin C', '10%'), ('Calcium', '2%'), ('Iron', '25%'))): y = 112+i*21; d.t(16, y, a, 12, '#111', a='lm'); d.t(124, y, b, 12, '#111', a='rm'); d.l([(14, y+10), (126, y+10)], '#555', .6)
    d.lines(16, 372, 124, 396, 7, '#333', seed=4); d.lines(12, 420, 128, 500, 8, '#5a1a08', seed=6)
    d.r(26, 520, 114, 590, '#fff'); q = random.Random(2); x = 32
    while x < 106: w = q.choice((1, 1.6, 2.6)); d.r(x, 526, x+w, 576, '#111'); x += w+q.choice((1.2, 2))
    d.t(70, 583, '0 41200 77310 4', 9, '#111', 'mono')
@label('cerealback', 400, 610, '#f7d774', .32)
def _(d):
    d.t(200, 48, 'HELP BEE FIND THE DOOR!', 27, '#7c1d10', 'comic'); d.r(40, 90, 360, 410, '#fffbe9', '#7c1d10', 4); q = random.Random(12); n = 12; c = 320/n; seen = {(0, 0)}; st = [(0, 0)]; W = {(x, y, k) for x in range(n) for y in range(n) for k in 'ES'}
    while st:
        x, y = st[-1]; N = [(x+a, y+b, k) for a, b, k in ((1, 0, 'E'), (-1, 0, 'W'), (0, 1, 'S'), (0, -1, 'N')) if 0 <= x+a < n and 0 <= y+b < n and (x+a, y+b) not in seen]
        if not N: st.pop(); continue
        X, Y, k = q.choice(N); W.discard((x, y, k) if k in 'ES' else (X, Y, 'E' if k == 'W' else 'S')); seen.add((X, Y)); st.append((X, Y))
    for x, y, k in W: px, py = 40+x*c, 90+y*c; d.l([(px+c, py), (px+c, py+c)] if k == 'E' else [(px, py+c), (px+c, py+c)], '#7c1d10', 3)
    d.e(53, 104, 9, 7, '#e8a01c', '#222', 1.5); d.t(200, 450, 'There is always a way out.', 23, '#7c1d10', 'comic'); d.lines(50, 485, 350, 580, 10, '#7c1d10', seed=7)
def can(name, a, b, big, small, art, tx='#fff'):
    @label(name, 620, 240, a, .28, .4)
    def _(d):
        d.r(0, 0, 620, 34, b); d.r(0, 206, 620, 240, b); d.l([(0, 38), (620, 38)], '#e7c85a', 3); d.l([(0, 202), (620, 202)], '#e7c85a', 3); d.fit(310, 88, big, 210, 46, f=tx, n='pal'); d.t(310, 122, small, 18, tx, 'ital'); art(d); d.t(310, 20, 'Fenwick', 20, '#f5e7b8', 'script'); d.t(310, 222, 'NET WT 14½ OZ', 12, '#f5e7b8')
        d.r(20, 52, 130, 190, '#fbf7ea'); d.t(75, 64, 'Nutrition Facts', 12, '#111', 'black', sx=.8); d.lines(26, 76, 124, 186, 9, '#222', seed=len(name)); d.r(500, 60, 600, 120, '#fff'); q = random.Random(7); x = 506
        while x < 592: w = q.choice((1, 1.7, 2.8)); d.r(x, 65, x+w, 115, '#111'); x += w+q.choice((1.2, 2.1))
        d.lines(480, 135, 605, 190, 8, tx, seed=5)
can('can1', '#b3201a', '#7d120e', 'TOMATO', 'soup', lambda d: ([d.e(310+s*34, 165, 27, 24, '#e2402c', '#7d120e', 1) for s in (-1, 1)], [d.p([(310+s*34-10, 146), (310+s*34, 139), (310+s*34+10, 146), (310+s*34, 151)], '#3f7a2c') for s in (-1, 1)]))
can('can2', '#2f6b34', '#1c4420', 'GARDEN PEAS', 'sweet & tender', lambda d: [d.e(270+i*13, 165+5*math.sin(i*1.9), 9, None, '#8fc25a', '#3f7a2c', 1) for i in range(7)])
can('can3', '#1f4e86', '#12325a', 'BAKED BEANS', 'in tomato sauce', lambda d: (d.e(310, 168, 66, 24, '#e9dcc0'), [d.e(270+(i*37 % 80), 160+(i*13 % 18), 8, 5, '#b0531e', '#7a3510', .8) for i in range(22)]))
can('can4', '#e9b43a', '#b8791a', 'PEACHES', 'halves in light syrup', lambda d: [(d.e(275+i*36, 165, 24, 22, '#ef8a3c', '#b8581a', 1), d.e(272+i*36, 164, 8, 9, '#8a3a14')) for i in range(3)], '#6a2410')
@label('wine', 480, 210, '#efe6cd', .7, .7)
def _(d):
    d.r(110, 8, 370, 202, None, '#8a6f35', 2); d.r(116, 14, 364, 196, None, '#8a6f35', .8); d.t(240, 44, 'Château du Couloir', 27, '#3a1a14', 'ital'); d.l([(170, 62), (310, 62)], '#8a6f35', 1); d.p([(190, 130), (214, 96), (224, 108), (240, 82), (256, 108), (266, 96), (290, 130)], '#5a4a38'); [d.r(x, 104, x+5, 130, '#efe6cd') for x in (205, 237, 270)]; d.r(180, 130, 300, 134, '#5a4a38'); d.t(240, 154, '1974', 26, '#7a1a1c', 'serifb'); d.t(240, 180, 'GRAND VIN ROUGE  ·  75 cl', 11, '#3a1a14', 'serif'); d.lines(12, 40, 98, 160, 8, '#6a5a44', seed=2); d.lines(384, 40, 468, 160, 8, '#6a5a44', seed=3)
@label('milk', 460, 200, '#e6e4dc', .12, .1)
def _(d): d.t(230, 60, 'Meadowbrook', 40, '#a8231c', 'script'); d.t(230, 104, 'DAIRY', 34, '#a8231c', 'black', gap=6); d.t(230, 142, 'ONE QUART · RETURN BOTTLE', 14, '#a8231c'); d.l([(60, 165), (400, 165)], '#a8231c', 4); d.t(20, 100, 'WHOLE MILK', 14, '#a8231c', a='lm'); d.t(440, 100, 'WHOLE MILK', 14, '#a8231c', a='rm')
@label('spray', 300, 330, '#f2d21c', .25, .3)
def _(d): d.p([(0, 0), (300, 0), (300, 120), (0, 190)], '#1c4fa0'); d.t(150, 74, 'BRITE', 78, '#fff', 'black', sx=.88, rot=9); d.t(150, 172, 'ALL PURPOSE', 24, '#c0201a', 'black', sx=.9, rot=9); d.t(150, 208, 'CLEANER', 24, '#1c4fa0', 'black', sx=.9); d.e(150, 256, 24, None, '#fff'); d.p([(150, 236), (155, 251), (170, 256), (155, 261), (150, 276), (145, 261), (130, 256), (145, 251)], '#1c4fa0'); d.t(150, 304, 'CAUTION: KEEP OUT OF REACH', 13, '#222'); d.lines(30, 314, 270, 324, 6, '#222')
@label('mwpanel', 140, 340, '#d9d3c2', .3, .3)
def _(d):
    d.r(12, 14, 128, 56, '#0b1410', '#333', 1); d.t(70, 35, '12:00', 30, '#53e08a', 'monob')
    for i, t in enumerate(('1', '2', '3', '4', '5', '6', '7', '8', '9', 'TIME', '0', 'CLR')): x, y = 31+(i % 3)*39, 88+(i//3)*36; d.r(x-16, y-13, x+16, y+13, '#f3efe2', '#8f8a78', 1, 3); d.t(x, y, t, 17 if len(t) < 2 else 10, '#2a2a28')
    d.r(15, 232, 66, 262, '#3f7a4a', rad=4); d.t(40, 247, 'START', 12, '#fff'); d.r(74, 232, 125, 262, '#a83226', rad=4); d.t(99, 247, 'STOP', 12, '#fff'); d.t(70, 284, 'POPCORN  PIZZA', 10, '#444'); d.t(70, 300, 'DEFROST  POWER', 10, '#444'); d.t(70, 325, 'Homestead', 17, '#333', 'ital')
@label('ovenpanel', 640, 160, '#e9e6dc', .2, .3)
def _(d):
    d.r(238, 20, 402, 92, '#0d0f0e', '#777', 2, 5); d.t(320, 52, '2:47', 44, '#ff9c3a', 'monob'); d.t(320, 82, 'CLOCK      BAKE      TIMER', 9, '#c9c4b2')
    for x, t in ((60, 'FRONT'), (150, 'REAR'), (490, 'REAR'), (580, 'FRONT')):
        d.e(x, 70, 33, None, None, '#888', 1); [d.t(x+math.cos(a)*44, 70+math.sin(a)*44, q, 11, '#333') for a, q in zip([-1.57, -.7, .1, .9, 2.2, 3.0, 3.9], ('OFF', 'LO', '2', '3', '6', '8', 'HI'))]; d.t(x, 134, t, 12, '#333')
    d.t(320, 126, 'Homestead', 30, '#8a1f18', 'ital')
@label('washpanel', 660, 130, '#dcd8cc', .25, .3)
def _(d):
    d.r(16, 18, 180, 112, '#eee9da', '#999', 1, 4); d.t(98, 44, 'Tidewater', 26, '#1c4f86', 'ital'); d.t(98, 74, 'HEAVY DUTY · 8 CYCLE', 11, '#333'); d.lines(34, 88, 162, 104, 7, '#666'); [(d.r(214+i*66, 50, 260+i*66, 74, '#f7f4ea', '#777', 1, 3), d.t(237+i*66, 90, t, 10, '#333')) for i, t in enumerate(('HOT', 'WARM', 'COLD', 'RINSE'))]; d.t(346, 28, 'WATER TEMP', 13, '#333'); x = 575; d.e(x, 65, 34, None, None, '#777', 1)
    [d.t(x+math.cos(a)*46*1.1, 65+math.sin(a)*48, t, 10, '#333') for a, t in zip([-1.57, -.6, .5, 1.57, 2.6, 3.7], ('OFF', 'WASH', 'SOAK', 'SPIN', 'RINSE', 'DRY'))]
@label('kidart', 220, 280, '#f4efe0', .85, .6)
def _(d):
    r = random.Random(4); d.r(0, 216, 220, 280, '#7fae58'); [d.l([(r.uniform(0, 220), 216+r.uniform(-4, 60)), (r.uniform(0, 220), 216+r.uniform(0, 60))], '#5f9440', 2.5) for _ in range(26)]; d.e(186, 34, 22, None, '#f4c21e'); [d.l([(186+math.cos(a)*27, 34+math.sin(a)*27), (186+math.cos(a)*42, 34+math.sin(a)*42)], '#f4c21e', 3) for a in [i*.6 for i in range(11)]]; d.r(24, 120, 116, 220, '#d8514a'); d.p([(14, 122), (70, 70), (126, 122)], '#6a3a22'); d.r(58, 172, 84, 220, '#3a2412'); [d.r(x, 136, x+20, 156, '#9cc8e8', '#333', 2) for x in (32, 88)]
    for x, h, c in ((140, 60, '#2a5fae'), (166, 52, '#c0408a'), (192, 36, '#3a8a44')): y = 222-h; d.e(x, y, 9, None, '#f0c49a', '#333', 1.5); d.l([(x, y+9), (x, y+h*.62)], c, 7); d.l([(x-12, y+20), (x+12, y+20)], '#333', 2.5); d.l([(x, y+h*.6), (x-6, 222)], '#333', 2.5); d.l([(x, y+h*.6), (x+6, 222)], '#333', 2.5); d.l([(x-3, y+3), (x, y+5), (x+3, y+3)], '#c0201a', 1.2)
    d.t(110, 262, 'MY HOUS', 25, '#2a3a8a', 'comic', rot=-3)
@label('shoplist', 130, 200, '#fbf3b4', .85, .4)
def _(d): [d.l([(0, 34+i*20), (130, 34+i*20)], '#9fb8d8', .8) for i in range(9)]; d.t(65, 20, 'Groceries', 19, '#22356a', 'handb', rot=2); [d.t(12, 43+i*20, t, 15, '#22356a', 'hand', 'lm') for i, t in enumerate(('milk', 'eggs', 'bread', 'light bulbs!!', 'soap', 'cereal', 'batteries'))]; d.l([(8, 44), (52, 42)], '#22356a', 1.4); d.l([(8, 84), (62, 82)], '#22356a', 1.4)
@label('calendar', 260, 330, '#f6f2e6', .8, .4)
def _(d):
    d.grad('#6a9cc4', '#e8c79a', 0, 0, 260, 130); d.p([(0, 130), (0, 96), (60, 60), (110, 104), (170, 52), (260, 110), (260, 130)], '#4a6a4a'); d.p([(0, 130), (0, 116), (90, 96), (260, 124), (260, 130)], '#33502f'); d.t(130, 150, 'OCTOBER', 25, '#8a1f18', 'black', gap=3)
    for i in range(7): d.t(24+i*35, 176, 'SMTWTFS'[i], 13, '#444')
    for k in range(31): x, y = 24+((k+2) % 7)*35, 200+((k+2)//7)*27; d.r(x-17, y-13, x+17, y+13, None, '#bbb', .8); d.t(x-9, y-5, str(k+1), 11, '#8a1f18' if (k+2) % 7 == 0 else '#222')
    [d.l([(24+((k+2) % 7)*35-10, 200+((k+2)//7)*27-7), (24+((k+2) % 7)*35+10, 200+((k+2)//7)*27+9)], '#1c3f9a', 1.8) for k in range(13)]; d.e(24+((13+2) % 7)*35, 200+((13+2)//7)*27, 15, 12, None, '#c0201a', 2)
@label('mug1', 360, 120, '#e9e2d0', .1, .1)
def _(d): d.t(180, 44, 'I  HATE', 30, '#2a2a2a', 'black'); d.t(180, 82, 'MONDAYS', 36, '#b3201a', 'black'); d.r(0, 106, 360, 112, '#b3201a')

# ---- books and paper ----
SP = [('#5a1512', '#d9b45a', 'THE LONG HALL', 'serifb'), ('#17305a', '#e0d6b8', 'Atlas of Rooms', 'ital'), ('#1c4a2a', '#d9b45a', 'GARDENS', 'pal'), ('#c8a03a', '#3a1a10', 'Home Repair', 'bold'), ('#3a2450', '#e8d8b0', 'NIGHT SHIFT', 'imp'), ('#8a2a1a', '#f0e0c0', 'Cooking for Two', 'script'), ('#22282c', '#c9ccd0', 'PHYSICS II', 'din'), ('#d9d0b8', '#2a3a5a', 'Letters 1962', 'typewb'), ('#40566a', '#f0ead8', 'The Sea, The Sea Again', 'serifb'), ('#6a4a24', '#e8cf90', 'BIRDS', 'black'), ('#1a1a1c', '#c0392b', 'NO EXIT RAMP', 'imp'), ('#7a8a5a', '#1f2a14', 'Field Notes', 'ital'), ('#a8522a', '#ffe7c0', 'Tax Guide 1988', 'bold'), ('#2a5a62', '#e8dcc0', 'A Second Door', 'pal'), ('#bfb4a0', '#5a1512', 'MEMOIRS', 'serifb'), ('#4a1a34', '#dfc080', 'Waltzes', 'script')]
def spine(i, c, k, t, n):
    @label('spine%d' % i, 60, 330, c, .5, .55)
    def _(d):
        r = random.Random(i); a = r.uniform(18, 60)
        for y in (a, a+7, 330-a, 323-a): d.l([(0, y), (60, y)], k, 2.4 if y in (a, 330-a) else 1)
        F = font(n, 30*S); z = min(30, 30*(200*S)/max(1, d.d.textlength(t, F))); d.t(30, 158, t, z, k, n, rot=-90); r.random() < .6 and d.t(30, 330-a/2, r.choice(('VI', 'II', '✦', 'IV', 'M&K', 'III')), 12, k, 'serifb') if i != 2 else None
[spine(i, *q) for i, q in enumerate(SP)]
def cover(i, c, k, t, sub, n, art):
    @label('cover%d' % i, 260, 370, c, .45, .6)
    def _(d): d.r(12, 12, 248, 358, None, k, 2); art(d, k); d.fit(130, 70, t, 210, 40, f=k, n=n); d.t(130, 326, sub, 16, k, 'ital')
cover(0, '#5a1512', '#d9b45a', 'THE LONG HALL', 'a novel', 'serifb', lambda d, k: [d.p([(130-90*q, 200-80*q), (130+90*q, 200-80*q), (130+90*q, 200+80*q), (130-90*q, 200+80*q)], None, k) for q in (1, .72, .5, .33, .2, .1)])
cover(1, '#17305a', '#e0d6b8', 'Atlas of Rooms', 'revised edition', 'ital', lambda d, k: ([d.e(130, 200, 84*abs(math.cos(a)) or 1, 84, None, k, 1.2) for a in (0, .5, .9, 1.25)], [d.l([(130-84*math.cos(b), 200+84*math.sin(b)), (130+84*math.cos(b), 200+84*math.sin(b))], k, 1.2) for b in (-.9, -.45, 0, .45, .9)]))
cover(2, '#7a8a5a', '#1f2a14', 'Field Notes', 'autumn & winter', 'pal', lambda d, k: [(d.l([(130, 290), (130+s*q*5, 280-q*26)], k, 2), d.e(130+s*q*5, 276-q*26, 15, 7, k)) for q in range(1, 7) for s in (-1, 1)])
def bookpage(i):
    @label('page%d' % i, 330, 460, '#efe7d0', .85, .5)
    def _(d):
        d.t(165, 34, ('THE LONG HALL', 'Chapter Nine')[i], 13, '#4a4234', 'ital')
        T = 'He had walked the same corridor for what felt like an hour, and still the wallpaper repeated its small yellow arrows. The carpet was damp under his shoes. Somewhere behind the wall a lamp was humming, always one room ahead of him, and when he stopped to listen the hum stopped with him. He remembered the kitchen of the old house then, and how the table had stood by the window, although now that he tried to picture the window there was only another wall. '
        y = d.par(34, 66, 298, T*(1 if i else 2)+(' ' if i else 'She would have laughed at him. Turn around, she would have said, and he did.'), 13.2, '#2c261c', 'serif', 1.42)
        if i: d.r(70, y+4, 260, y+124, '#e3d8bb', '#4a4234', 1.4); [d.p([(165-95*q, y+64-60*q), (165+95*q, y+64-60*q), (165+95*q, y+64+60*q), (165-95*q, y+64+60*q)], None, '#4a4234') for q in (.75, .5, .3, .16)]; d.t(165, y+140, 'Fig. 12', 11, '#4a4234', 'ital')
        d.t(165, 440, str(212+i), 12, '#4a4234')
bookpage(0); bookpage(1)
@label('newspaper', 560, 780, '#d6cfb8', .9, .5)
def _(d):
    k = '#24221e'; d.t(280, 50, 'The Evening Ledger', 54, k, 'timesb'); d.l([(24, 84), (536, 84)], k, 1.4); d.t(280, 96, 'VOL. LXI   ·   WEDNESDAY, NOVEMBER 8, 1989   ·   35 CENTS', 11, k, 'times'); d.l([(24, 108), (536, 108)], k, 1.4); d.fit(280, 142, 'OFFICE BLOCK FOUND TO HAVE', 500, 40, f=k, n='timesb'); d.fit(280, 180, 'MORE ROOMS INSIDE THAN OUT', 500, 40, f=k, n='timesb'); d.r(200, 212, 536, 420, '#8f8a78'); d.grad('#a8a28e', '#5c584c', 200, 212, 536, 420); d.p([(230, 420), (230, 270), (330, 240), (430, 262), (430, 420)], '#3c3a34'); [d.r(242+i*26, 284+j*28, 256+i*26, 302+j*28, '#c4bda4' if (i*7+j*3) % 5 else '#1c1b18') for i in range(7) for j in range(4)]; d.t(368, 430, 'The Harrow Street building as seen on Tuesday.', 10, k, 'ital')
    for x0, x1, y0 in ((24, 186, 212), (200, 362, 446), (374, 536, 446)): d.lines(x0, y0, x1, 600, 9, '#45423a', seed=x0)
    d.l([(24, 612), (536, 612)], k, 1); d.t(130, 632, 'WEATHER: INDOORS', 17, k, 'timesb'); d.lines(24, 650, 236, 756, 9, '#45423a', seed=9); d.r(250, 624, 536, 760, None, k, 2); d.t(393, 654, 'CARPETS!', 40, k, 'black'); d.t(393, 692, 'WALL TO WALL', 22, k, 'black'); d.t(393, 730, 'Captain Bob’s · Route 9', 17, k, 'treb')
@label('typed', 420, 560, '#efe9d8', .85, .5)
def _(d): d.t(210, 50, 'M E M O R A N D U M', 19, '#222', 'typewb'); [d.t(46, 90+i*20, t, 14, '#222', 'typew', 'lm') for i, t in enumerate(('TO:    All floors', 'FROM:  Facilities', 'DATE:  03/14/90', 'RE:    Hallway B'))]; d.l([(46, 166), (374, 166)], '#222', 1); d.par(46, 196, 380, 'Staff have again reported that hallway B is longer than it was last week. Please do not measure it. Please do not leave marks on the wallpaper. If a door is not on your floor plan, treat it as a wall. The lights are to stay on. Anyone who hears the lights stop should remain where they are and wait to be collected.', 14, '#262626', 'typew', 1.5); d.t(120, 490, 'R. Hale', 30, '#1c3f9a', 'script', rot=4); d.t(46, 524, 'Facilities', 13, '#222', 'typew', 'lm')
@label('form', 420, 560, '#eef0ea', .85, .4)
def _(d):
    d.t(210, 40, 'REQUEST FOR LEAVE', 24, '#1c3a5a', 'black'); d.t(210, 64, 'Form 27-B   (complete in triplicate)', 12, '#1c3a5a')
    for i, (t, v) in enumerate((('Name', 'M. Doyle'), ('Department', 'Archives'), ('Floor', '-3'), ('Reason', 'going home'), ('From', '4/2'), ('Until', '?'))): y = 100+i*38; d.r(34, y, 386, y+30, None, '#1c3a5a', 1); d.t(42, y+8, t, 10, '#1c3a5a', a='lm'); d.t(150, y+17, v, 19, '#22306a', 'hand', 'lm')
    d.lines(34, 344, 386, 440, 9, '#4a5a6a', seed=3); d.t(280, 480, 'DENIED', 46, '#b3201a', 'black', rot=12); d.r(34, 500, 200, 502, '#1c3a5a')
@label('music', 420, 560, '#efe8d4', .85, .5)
def _(d):
    d.t(210, 40, 'Waltz for an Empty Hall', 26, '#1f1c16', 'ital'); r = random.Random(5)
    for j in range(8):
        y = 84+j*58; [d.l([(30, y+i*6), (390, y+i*6)], '#3a352a', .8) for i in range(5)]; d.t(42, y+12, '&', 32, '#1f1c16', 'ital'); [d.l([(x, y), (x, y+24)], '#1f1c16', 1.2) for x in (30, 150, 270, 390)]; pv = None
        for i in range(12): x = 70+i*27; q = r.randrange(-1, 8); n = y+24-q*3; d.e(x, n, 4.2, 3, '#1f1c16' if r.random() < .8 else None, '#1f1c16', 1); u = q < 4; X = x+4 if u else x-4; e = n-20 if u else n+20; d.l([(X, n), (X, e)], '#1f1c16', 1.1); (d.l([pv, (X, e)], '#1f1c16', 3) if pv and i % 2 and pv[2] == u else None) if 0 else None

# ---- living room ----
@label('vhs', 380, 210, '#17171a', .35, .1)
def _(d): d.r(14, 14, 366, 196, None, '#2c2c30', 2, 4); [(d.e(x, 100, 42, None, '#0c0c0e', '#3a3a3e', 2), d.e(x, 100, 26, None, '#e8e6dc'), d.e(x, 100, 15, None, '#17171a'), [d.r(x+math.cos(a)*13-3, 100+math.sin(a)*13-3, x+math.cos(a)*13+3, 100+math.sin(a)*13+3, '#e8e6dc') for a in (0, 2.09, 4.19)]) for x in (110, 270)]; d.r(152, 64, 228, 136, '#efe6cc'); d.t(190, 84, 'KORVAX', 14, '#b3201a', 'black'); d.t(190, 106, 'T-120', 16, '#222'); d.t(190, 124, 'HG', 10, '#222'); [d.l([(20, 170+i*5), (360, 170+i*5)], '#26262a', 1.4) for i in range(5)]
def tape(i, t, c):
    @label('tape%d' % i, 300, 46, '#f0ead6', .7, .4)
    def _(d): d.r(0, 0, 300, 11, c); d.t(286, 6, 'KORVAX T-120', 7, '#fff', a='rm'); d.t(12, 29, t, 21, '#1f2f6a', 'handb', 'lm')
[tape(i, *q) for i, q in enumerate((("Xmas '87", '#b3201a'), ('Birthday (keep)', '#1c4f86'), ('DO NOT TAPE OVER', '#b3201a'), ('hallway 3/14', '#3f7a2c'), ('Ch. 5 late movie', '#c98a1e')))]
@label('vcrfront', 640, 140, '#1b1b1d', .3, .1)
def _(d): d.r(24, 22, 300, 72, '#0e0e10', '#3a3a3c', 2, 3); d.t(162, 88, 'VHS', 15, '#9a9a94', 'black'); d.r(336, 18, 500, 72, '#050807', '#333', 1); d.t(418, 46, '12:00', 40, '#46e0b0', 'monob'); d.t(66, 116, 'KORVAX', 20, '#c8c6bc', 'black', gap=2); [(d.r(336+i*42, 92, 372+i*42, 112, '#4a4a4c', '#777', 1, 2), d.t(354+i*42, 124, t, 8, '#b8b6ac')) for i, t in enumerate(('REW', 'PLAY', 'FF', 'STOP', 'REC'))]; d.e(582, 46, 24, None, '#2e2e30', '#666', 2); d.t(582, 86, 'TRACKING', 9, '#b8b6ac')
@label('radiodial', 260, 260, '#ece2c4', .3, .4)
def _(d): [(d.l([(130+math.cos(a)*r0, 130+math.sin(a)*r0), (130+math.cos(a)*112, 130+math.sin(a)*112)], '#5a2410', 2.5 if i % 4 == 0 else 1), i % 4 == 0 and d.t(130+math.cos(a)*78, 130+math.sin(a)*78, str((54, 60, 70, 80, 100, 120, 140, 160)[i//4]), 19, '#5a2410', 'serifb')) for i in range(29) for a in [math.radians(150+i*240/28)] for r0 in [92 if i % 4 == 0 else 100]]; d.t(130, 176, 'Aurelia', 25, '#5a2410', 'script'); d.t(130, 204, 'KILOCYCLES', 11, '#5a2410'); d.l([(130, 130), (194, 72)], '#b3201a', 3); d.e(130, 130, 9, None, '#8a6a2a')
@label('deck', 340, 190, '#232326', .25, .1)
def _(d): d.r(28, 26, 312, 150, '#101012', '#555', 2, 6); d.r(66, 48, 274, 128, '#d8cfb4'); d.r(66, 48, 274, 66, '#b3201a'); d.t(170, 57, 'KORVAX  C-90', 11, '#fff'); d.t(170, 78, 'summer mix', 16, '#1f2f6a', 'handb'); [(d.e(x, 104, 15, None, '#101012'), d.e(x, 104, 9, None, '#e8e6dc')) for x in (128, 212)]; d.r(146, 94, 194, 114, '#3a2a1c'); d.t(170, 172, 'STEREO CASSETTE', 13, '#c8c6bc', gap=2)
@label('tuner', 340, 80, '#101113', .2, .1)
def _(d): [(d.t(24+i*41, 22, t, 13, '#d8e8d0'), d.t(24+i*41, 58, u, 13, '#e8b06a')) for i, (t, u) in enumerate(zip(('88', '92', '96', '100', '104', '106', '108', 'FM'), ('53', '60', '70', '90', '120', '140', '160', 'AM')))]; d.l([(16, 40), (324, 40)], '#8a8a84', 1); [d.l([(16+i*7.7, 36), (16+i*7.7, 44)], '#8a8a84', 1) for i in range(41)]; d.r(196, 8, 199, 72, '#ff4a2a')
@label('record', 220, 220, '#a8231c', .5, .3)
def _(d): d.e(110, 110, 108, None, '#a8231c', '#e8d8a8', 2); d.t(110, 44, 'AURELIA', 23, '#f0e2b8', 'black', gap=3); d.t(110, 74, 'STEREO', 11, '#f0e2b8'); d.t(110, 150, 'Dancing in the Lobby', 16, '#f0e2b8', 'ital'); d.t(110, 170, 'The Vantones', 13, '#f0e2b8'); d.t(48, 110, 'SIDE 1', 11, '#f0e2b8'); d.t(172, 110, '33⅓', 14, '#f0e2b8'); d.e(110, 110, 7, None, '#111')
@label('sleeve', 420, 420, '#d9803a', .5, .5)
def _(d): d.grad('#e89a4a', '#7a2a4a'); [d.e(210, 260, r, None, c) for r, c in ((150, '#f0b860'), (112, '#f4cf88'), (76, '#f8e4b8'))]; d.r(0, 292, 420, 420, '#3a1430'); [d.l([(210, 292), (210+x*60, 420)], '#8a3a6a', 2) for x in range(-9, 10)]; [d.l([(0, 292+q*q*8), (420, 292+q*q*8)], '#8a3a6a', 2) for q in range(1, 5)]; d.t(210, 56, 'THE VANTONES', 38, '#fff3d8', 'imp', gap=3); d.t(210, 98, 'Dancing in the Lobby', 28, '#fff3d8', 'script')
def photo(i, f):
    @label('photo%d' % i, 330, 420, '#e8dfc8', .22, .5)
    def _(d): q = D(290, 380); f(q); im = q.im.filter(ImageFilter.GaussianBlur(1.6*S)); a = np.asarray(im, np.float32)/255; g = a.mean(2, keepdims=True); a = (g+(a-g)*.62)*np.array([1.05, .95, .74])+.05; d.im.paste(Image.fromarray(np.clip(a*255, 0, 255).astype(np.uint8)), (20*S, 20*S))
def _house(d): d.grad('#9ab8d0', '#e4e0cc', 0, 0, 290, 220); d.r(0, 220, 290, 380, '#6a8a44'); d.p([(120, 380), (150, 262), (174, 262), (230, 380)], '#b8ae98'); d.r(60, 140, 240, 264, '#ece6d4'); d.p([(44, 144), (150, 80), (256, 144)], '#6a4238'); d.r(140, 196, 178, 264, '#7a2a22'); [d.r(x, 168, x+38, 208, '#3a4a5a') for x in (80, 192)]; d.e(34, 170, 42, 60, '#3f5a30'); d.e(270, 190, 36, 50, '#48663a'); d.r(28, 210, 40, 262, '#4a3a2a')
def _party(d): d.grad('#7a5a3a', '#4a3424'); d.r(0, 0, 290, 200, '#b89a6a'); [d.l([(i*24, 30+14*math.sin(i*1.3)), (i*24+24, 30+14*math.sin(i*1.3+1.3))], '#c0504a', 5) for i in range(13)]; [(d.e(x, y, 24, 30, '#c8987a'), d.p([(x-44, 330), (x-30, y+34), (x+30, y+34), (x+44, 330)], c), d.p([(x-26, y-14), (x, y-38), (x+26, y-14), (x+22, y-26), (x-22, y-26)], h)) for x, y, c, h in ((70, 150, '#8a3a4a', '#3a2418'), (150, 170, '#d8c890', '#6a4a24'), (228, 140, '#3a5a7a', '#241810'))]; d.r(0, 300, 290, 380, '#e8e0d0'); d.r(110, 270, 190, 316, '#e8b0b8'); [d.r(122+i*18, 252, 125+i*18, 272, '#f8f0c0') for i in range(4)]
def _shore(d): d.grad('#c8d4d4', '#e8dcc0', 0, 0, 290, 190); d.r(0, 170, 290, 250, '#5a8a94'); [d.l([(0, 180+i*9), (290, 178+i*9)], '#8ab4b8', 1.6) for i in range(8)]; d.r(0, 244, 290, 380, '#d8c498'); d.p([(196, 290), (232, 214), (268, 290)], '#c0504a'); d.l([(232, 214), (232, 330)], '#5a4a3a', 3); d.e(96, 262, 10, 12, '#a8785a'); d.p([(80, 334), (86, 274), (108, 274), (114, 334)], '#3a5a8a')
photo(0, _house); photo(1, _party); photo(2, _shore)
def face(name, n, bg, k, style, brand):
    @label(name, n, n, bg, .35, .4)
    def _(d):
        c = n/2; [d.l([(c+math.cos(a)*c*(.88 if i % 5 == 0 else .92), c+math.sin(a)*c*(.88 if i % 5 == 0 else .92)), (c+math.cos(a)*c*.96, c+math.sin(a)*c*.96)], k, 3 if i % 5 == 0 else 1) for i in range(60) for a in [i*math.pi/30]]
        T = ('XII I II III IIII V VI VII VIII IX X XI' if style == 'roman' else '12 1 2 3 4 5 6 7 8 9 10 11').split()
        for i, t in enumerate(T): a = math.radians(i*30-90); d.t(c+math.cos(a)*c*.72, c+math.sin(a)*c*.72, t, n*(.095 if style == 'roman' else .125), k, 'serifb' if style == 'roman' else 'bold', rot=0)
        d.t(c, c*.62, brand, n*.05, k, 'ital' if style == 'roman' else 'bold'); d.t(c, c*1.38, 'QUARTZ' if style != 'roman' else 'Tempus Fugit', n*.032, k, 'sans')
face('clockwall', 340, '#efeadb', '#1c1c1c', 'plain', 'STANDARD'); face('clockalarm', 260, '#ece4cc', '#1c2a24', 'plain', 'Dawnbell'); face('clockgrand', 340, '#e6d8ae', '#2a1a0c', 'roman', 'Thos. Wren & Son')
@label('globe', 1000, 500, '#6fa0ae', .3, .5)
def _(d):
    n = 9; r = np.random.default_rng(12); W, H = 1000*S, 500*S; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); lon = xx/W*2*np.pi; lat = (.5-yy/H)*np.pi; X, Y, Z = np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat); h = np.zeros((H, W), np.float32)
    for k in range(26):
        v = r.normal(size=3); v /= np.linalg.norm(v); f = 1.5*1.24**k; h += np.sin((X*v[0]+Y*v[1]+Z*v[2])*f*2.2+r.random()*6.28)/1.24**(k*.95)
    h = (h-h.mean())/h.std(); a = np.zeros((H, W, 3), np.float32)+np.array([.40, .58, .62]); land = h > .42; pal = np.array([[.82, .74, .46], [.80, .58, .44], [.62, .70, .44], [.86, .80, .60], [.76, .52, .50], [.66, .64, .50]]); s = r.normal(size=(34, 3)); s /= np.linalg.norm(s, axis=1)[:, None]; ids = np.argmax(np.stack([X*q[0]+Y*q[1]+Z*q[2] for q in s])+0., 0); a[land] = pal[ids % 6][land]; g = np.roll(ids, 1, 0) != ids; g |= np.roll(ids, 1, 1) != ids; a[land & g] = [.35, .22, .18]; co = land ^ np.roll(land, 2, 0) | land ^ np.roll(land, 2, 1); a[co] = [.20, .24, .26]; a *= (1-.10*np.clip(-h-.1, 0, 1))[..., None]; d.im.paste(Image.fromarray((a*255).astype(np.uint8)))
    [d.l([(i*1000/24, 0), (i*1000/24, 500)], '#5a7a80', .7) for i in range(24)]; [d.l([(0, i*500/12), (1000, i*500/12)], '#5a7a80', .7) for i in range(1, 12)]; d.l([(0, 250), (1000, 250)], '#8a2a22', 1.4); [d.t(x, y, t, z, '#2a2420', 'ital', gap=g) for x, y, t, z, g in ((180, 330, 'SOUTHERN OCEAN', 15, 3), (620, 120, 'NORTH REACH', 15, 3), (420, 236, 'Sea of Halls', 13, 1), (840, 300, 'GREAT YELLOW SEA', 14, 2))]
@label('remote', 110, 380, '#1a1a1c', .35, .1)
def _(d): d.e(55, 26, 11, None, '#b3201a'); [(d.r(12+(i % 3)*32, 62+(i//3)*34, 36+(i % 3)*32, 84+(i//3)*34, '#c9c6bb', rad=4), d.t(24+(i % 3)*32, 73+(i//3)*34, t, 14, '#222')) for i, t in enumerate('123456789') ]; [(d.r(12+(i % 3)*32, 172+(i//3)*34, 36+(i % 3)*32, 194+(i//3)*34, c, rad=4), d.t(24+(i % 3)*32, 183+(i//3)*34, t, 9, '#111')) for i, (t, c) in enumerate((('CH+', '#8aa0b8'), ('0', '#c9c6bb'), ('VOL+', '#b8a88a'), ('CH-', '#8aa0b8'), ('MUTE', '#c98a6a'), ('VOL-', '#b8a88a'), ('REW', '#8a8a86'), ('PLAY', '#8ab88a'), ('FF', '#8a8a86')))]; d.t(55, 340, 'KORVAX', 15, '#c8c6bc', 'black')

# ---- office ----
@label('keys', 820, 270, '#cfc8b4', .4, .3)
def _(d):  # laid over all the keys at once; places follow keyboard() in props3.py
    X = lambda x: (x+.205)/.410*820; Y = lambda y: (.061-y)/.125*270; rows = ['zxcvbnm,./', 'asdfghjkl;\'', 'qwertyuiop[]\\', '1234567890-=']
    for j in range(5):
        for i in range(15 if j else 14):
            if j == 0 and 3 <= i <= 8: continue
            x, y = X(-.205+i*.0195+.0085), Y(-.064+j*.026+.0105); g = i in (0, 13, 14) or j == 0; d.r(x-17, y-23, x+17, y+23, '#a49d8a' if g else '#e2dccb'); d.r(x-13, y-20, x+13, y+14, '#b0a996' if g else '#ece7d8', rad=3)
            t = ('Ctrl Alt Cmd . . . . . . Alt Fn Ctrl < v'.split()[i]) if j == 0 else ['Shift', 'Caps', 'Tab', 'Esc'][j-1] if i == 0 else ('^', '>', 'Pg', 'Bk')[j-1] if i == 13 else ('End', 'Ent', 'Del', 'Ins')[j-1] if i == 14 else rows[j-1][i-1].upper() if i-1 < len(rows[j-1]) else ''
            d.t(x-1, y-4, t, 16 if len(t) < 2 else 8.5, '#2a2824')
    d.r(X(-.146), Y(-.043), X(-.03), Y(-.064), '#e2dccb'); d.r(X(-.144), Y(-.044), X(-.032), Y(-.060), '#ece7d8', rad=3)
    for i in range(4):
        for j in range(5): x, y = X(.105+i*.026+.011), Y(-.064+j*.026+.0105); d.r(x-22, y-23, x+22, y+23, '#e2dccb'); d.r(x-18, y-20, x+18, y+14, '#ece7d8', rad=3); d.t(x, y-3, (('0', '00', '.', '='), ('1', '2', '3', '+'), ('4', '5', '6', '-'), ('7', '8', '9', '*'), ('Num', '/', '%', 'C'))[j][i], 17 if j < 4 else 11, '#2a2824')
@label('dialcard', 200, 200, '#efe8d4', .4, .3)
def _(d): d.e(100, 100, 98, None, '#efe8d4', '#777', 2); d.t(100, 82, 'EXT', 15, '#222'); d.t(100, 112, '3-0417', 28, '#1f2f6a', 'handb'); d.t(100, 144, 'LIFT HANDSET', 10, '#444')
@label('dialring', 300, 300, '#c9bd9c', .3, .3)
def _(d): d.e(150, 150, 148, None, '#c9bd9c'); [(d.e(150+math.cos(a)*108, 150+math.sin(a)*108, 26, None, '#efe8d4'), d.t(150+math.cos(a)*108, 150+math.sin(a)*108+5, str((i+1) % 10), 27, '#1c1c1c'), d.t(150+math.cos(a)*108, 150+math.sin(a)*108-14, ' ,ABC,DEF,GHI,JKL,MNO,PRS,TUV,WXY,OPER'.split(',')[i], 9, '#8a1f18')) for i in range(10) for a in [math.radians(-62-i*30)]]
@label('copypanel', 420, 110, '#cdc7b6', .35, .2)
def _(d): d.r(14, 14, 150, 60, '#10201a', '#555', 1); d.t(82, 37, 'READY  001', 19, '#63d88a', 'monob'); [(d.r(176+(i % 6)*28, 14+(i//6)*34, 198+(i % 6)*28, 40+(i//6)*34, '#efeadb', '#888', 1, 3), d.t(187+(i % 6)*28, 27+(i//6)*34, str((i+1) % 10) if i < 10 else ('C', '*')[i-10], 14, '#222')) for i in range(12)]; d.e(384, 38, 21, None, '#3f8a4a', '#2a5a30', 2); d.t(384, 72, 'COPY', 13, '#222'); d.t(80, 84, 'DUPLIMAX 300', 16, '#8a1f18', 'black', sx=.9); [d.r(180+i*24, 88, 196+i*24, 96, '#c98a2a' if i == 2 else '#8a8676') for i in range(6)]
@label('filelabel', 260, 130, '#f0ead8', .75, .4)
def _(d): d.r(6, 6, 254, 124, None, '#8a1f18', 3); d.t(130, 30, 'RECORDS STORAGE', 17, '#8a1f18', 'black'); [d.l([(20, 62+i*26), (240, 62+i*26)], '#999', 1) for i in range(3)]; d.t(130, 54, "Floors 12 - 14", 20, '#1c1c1c', 'handb'); d.t(130, 82, "do not open", 20, '#1c1c1c', 'handb'); d.t(130, 107, "1989", 18, '#1c1c1c', 'handb')
def binder(i, c, t, u):
    @label('binder%d' % i, 74, 380, c, .4, .2)
    def _(d): d.r(10, 40, 64, 214, '#f2edde'); d.t(37, 126, t, 23, '#222', 'handb' if i % 2 else 'bold', rot=90); d.r(10, 226, 64, 250, '#f2edde'); d.t(37, 238, u, 15, '#222'); d.e(37, 316, 15, None, '#9a9a94'); d.e(37, 316, 11, None, '#101010')
[binder(i, *q) for i, q in enumerate((('#8a1f1a', 'INVOICES', "'86"), ('#1c3f7a', 'Floor plans', 'B1-9'), ('#1c1c1e', 'PAYROLL', "'88"), ('#2a5a34', 'Keys + Locks', 'A-F'), ('#c9c4b4', 'CONTRACTS', '12'), ('#1c3f7a', 'Missing', "'90")))]
@label('board', 1000, 620, '#eeeee6', .12, .1)
def _(d):
    r = random.Random(6); [d.r(x, y, x+r.uniform(80, 240), y+r.uniform(20, 60), '#e6e8e6') for x, y in [(r.uniform(0, 800), r.uniform(0, 560)) for _ in range(9)]]; d.t(300, 60, 'WHERE DOES IT GO?', 48, '#22408a', 'handb'); d.l([(80, 92), (530, 88)], '#22408a', 4)
    for x, y, t in ((110, 180, 'Lobby'), (330, 180, 'Hall B'), (560, 180, 'Hall B'), (330, 330, 'stairs (?)'), (560, 330, 'Lobby')): d.r(x-80, y-34, x+80, y+34, None, '#1c1c1c', 4, 6); d.t(x, y, t, 30, '#1c1c1c', 'hand')
    for p in (((190, 180), (250, 180)), ((410, 180), (480, 180)), ((330, 214), (330, 296)), ((410, 330), (480, 330)), ((560, 296), (560, 214))): d.l(p, '#b3201a', 4); (x0, y0), (x1, y1) = p; a = math.atan2(y1-y0, x1-x0); d.p([(x1, y1), (x1-16*math.cos(a-.45), y1-16*math.sin(a-.45)), (x1-16*math.cos(a+.45), y1-16*math.sin(a+.45))], '#b3201a')
    d.e(560, 330, 112, 58, None, '#b3201a', 4); d.t(720, 410, 'same room!!', 38, '#b3201a', 'handb', rot=6); [d.t(700, 80+i*52, t, 32, '#2a6a3a', 'hand', 'lm') for i, t in enumerate(('- buy more tape', '- count the doors', '- 11:40 meeting', '- who is Alan?'))]; d.t(80, 460, '14 + 14 = 31', 40, '#22408a', 'hand', 'lm'); d.t(80, 524, 'DO NOT ERASE', 36, '#b3201a', 'handb', 'lm'); d.r(70, 494, 370, 556, None, '#b3201a', 4)
def note(i, w, h, bg, f): label('note%d' % i, w, h, bg, .85, .5)(f)
note(0, 180, 240, '#f4efdc', lambda d: (d.t(90, 28, 'LOST CAT', 29, '#1c1c1c', 'black'), d.r(28, 50, 152, 146, '#b8b09a'), d.e(90, 110, 26, 24, '#3a342c'), d.p([(68, 98), (70, 70), (86, 88)], '#3a342c'), d.p([(112, 98), (110, 70), (94, 88)], '#3a342c'), [d.e(x, 106, 4, 5, '#d8c860') for x in (81, 99)], d.t(90, 164, 'Answers to "Biscuit"', 13, '#1c1c1c', 'hand'), d.t(90, 184, 'Last seen: hallway', 13, '#1c1c1c', 'hand'), [(d.l([(i*22.5, 200), (i*22.5, 240)], '#999', .8), d.t(i*22.5+11, 220, '555-0142', 8, '#1c1c1c', rot=90)) for i in range(8)]))
note(1, 170, 170, '#f6e56a', lambda d: (d.t(85, 50, 'call back', 25, '#1f2f6a', 'handb', rot=3), d.t(85, 84, 'Mr. Clark', 25, '#1f2f6a', 'handb', rot=2), d.t(85, 124, 'URGENT', 27, '#b3201a', 'handb', rot=4)))
note(2, 210, 270, '#eef0ea', lambda d: (d.t(105, 28, 'CAFETERIA MENU', 19, '#8a1f18', 'black', sx=.9), [(d.t(16, 60+i*40, a, 14, '#222', a='lm'), d.t(16, 77+i*40, b, 14, '#444', 'ital', 'lm')) for i, (a, b) in enumerate((('MON', 'soup, bread'), ('TUE', 'soup'), ('WED', 'bread'), ('THU', 'soup of the soup'), ('FRI', 'closed')))]))
note(3, 170, 170, '#f0a8b8', lambda d: (d.t(85, 56, 'the door', 27, '#222', 'handb', rot=-3), d.t(85, 90, 'was here', 27, '#222', 'handb', rot=-3), d.l([(40, 124), (128, 118)], '#222', 3)))
note(4, 260, 190, '#e8eef2', lambda d: (d.t(130, 24, 'SHIFT SCHEDULE', 18, '#1c3a5a', 'black'), [d.l([(14, 44+i*20), (246, 44+i*20)], '#7a8a98', .8) for i in range(8)], [d.l([(14+i*29, 44), (14+i*29, 184)], '#7a8a98', .8) for i in range(9)], [d.r(16+(i*5 % 7+1)*29, 66+(i*3 % 6)*20, 41+(i*5 % 7+1)*29, 82+(i*3 % 6)*20, c) for i, c in enumerate(['#d8a24a', '#8ab07a', '#c0605a', '#7a9ac0']*3)]))
note(5, 240, 170, '#d8cba8', lambda d: (d.grad('#5a8aa8', '#d8b890', 0, 0, 240, 170), d.p([(0, 170), (0, 120), (240, 96), (240, 170)], '#c8a868'), d.l([(180, 120), (186, 50)], '#4a3a28', 6), [d.l([(186, 50), (186+math.cos(a)*36, 50+math.sin(a)*18+10)], '#3a5a34', 5) for a in (0, .7, 2.4, 3.1, 4, 5.3)], d.t(100, 40, 'Wish you', 27, '#fff', 'script'), d.t(100, 72, 'were here', 27, '#fff', 'script')))
@label('blotter', 560, 360, '#e6e2d2', .85, .5)
def _(d):
    d.r(0, 0, 560, 40, '#2a4a3a'); d.t(280, 20, 'NOVEMBER 1989', 24, '#e8e2cc', 'black', gap=3); [d.t(42+i*79, 52, t, 12, '#333') for i, t in enumerate('SUN MON TUE WED THU FRI SAT'.split())]
    for k in range(35): x, y = 3+(k % 7)*79, 62+(k//7)*58; d.r(x, y, x+79, y+58, None, '#9a9684', 1); n = k-2; 0 < n < 31 and d.t(x+11, y+11, str(n), 13, '#333')
    [d.t(x, y, t, 15, c, 'hand', rot=q) for x, y, t, c, q in ((280, 100, 'dentist', '#1f2f6a', 3), (120, 160, 'rent', '#b3201a', -2), (440, 220, 'count doors', '#1f2f6a', 5), (200, 280, 'still here', '#1f2f6a', -4))]; d.e(470, 300, 34, None, None, '#a88a5a', 3); d.e(474, 303, 31, None, None, '#b89a6a', 1.5)

# ---- shop, street, work ----
def _snack(d, x, y, w, h, i):
    r = random.Random(i*7); a, b = r.choice([('#c0281e', '#f4c430'), ('#1c4f9a', '#e8e8e8'), ('#2f7a34', '#f0d040'), ('#e08a1c', '#7a1c10'), ('#5a2a7a', '#f0a0c0'), ('#1a1a1c', '#d83a2a'), ('#e8d23a', '#1c3f8a')]); d.r(x, y, x+w, y+h, a, rad=3); d.r(x, y+2, x+w, y+5, '#ffffff'); d.e(x+w/2, y+h*.44, w*.42, h*.20, b); d.fit(x+w/2, y+h*.44, r.choice(('CRUNCH', 'PUFFS', 'Zesty', 'NUTS', 'WAFER', 'Chocco', 'GUM', 'TWIST')), w*.72, 17, f=a, n='black'); d.lines(x+5, y+h*.76, x+w-5, y+h*.92, 5, b, seed=i)
@label('vendface', 460, 800, '#0c0d0f', .1, 0)
def _(d):
    d.grad('#20262a', '#0c0d10')
    for j in range(6):
        y = 12+j*131; n = (5, 5, 6, 6, 4, 4)[j]; w = 448/n; [_snack(d, 8+i*w+w*.10, y+12, w*.8, 92, j*7+i//(1+(j == 5))) for i in range(n) if (i+j*3) % 11 != 4]; d.r(0, y+104, 460, y+122, '#c9c9c2'); [(d.r(8+i*w+w*.3, y+106, 8+i*w+w*.7, y+120, '#f4f0dc'), d.t(8+i*w+w*.5, y+113, 'ABCDEF'[j]+str(i+1)+'  .60', 9, '#111')) for i in range(n)]
@label('vendside', 130, 800, '#8a1a16', .25, .2)
def _(d):
    d.t(65, 330, 'SNACKS', 88, '#f4e4b0', 'black', rot=90, sx=.95); d.r(20, 520, 110, 566, '#06140c', '#ccc', 2); d.t(65, 543, '0.60', 27, '#54e07a', 'monob'); [(d.r(22+(i % 3)*30, 580+(i//3)*26, 48+(i % 3)*30, 602+(i//3)*26, '#e4e0d0', '#444', 1, 2), d.t(35+(i % 3)*30, 591+(i//3)*26, 'A B C D E F 1 2 3 4 5 6'.split()[i], 13, '#111')) for i in range(12)]; d.r(30, 700, 100, 716, '#0c0c0c', '#ccc', 2); d.t(65, 730, 'INSERT BILL', 10, '#f4e4b0'); d.r(58, 746, 72, 776, '#0c0c0c', '#ccc', 2)
@label('vendtop', 600, 110, '#8a1a16', .2, .1)
def _(d): d.grad('#b3281e', '#6a120e'); d.t(300, 56, 'TAKE A BREAK', 62, '#f8ecc8', 'black', sx=.92); d.l([(16, 100), (584, 100)], '#f4c430', 4)
@label('payphone', 230, 150, '#dcd8c8', .5, .5)
def _(d): d.r(0, 0, 230, 34, '#1c4f86'); d.t(115, 18, 'TELEPHONE', 21, '#fff', 'black', gap=2); [d.t(10, 50+i*18, t, 11, '#222', a='lm') for i, t in enumerate(('LOCAL CALLS 25¢', '1. Lift receiver', '2. Deposit coins', '3. Dial number', 'EMERGENCY 911  No coin'))]; d.t(180, 90, '555', 17, '#8a1f18'); d.t(180, 110, '0199', 17, '#8a1f18')
@label('phonekeys', 160, 210, '#a8a8a4', .3, .2)
def _(d): [(d.r(8+(i % 3)*50, 6+(i//3)*51, 52+(i % 3)*50, 50+(i//3)*51, '#c4c4be', rad=5), d.t(30+(i % 3)*50, 25+(i//3)*51, '123456789*0#'[i], 27, '#141414'), d.t(30+(i % 3)*50, 42+(i//3)*51, ' ,ABC,DEF,GHI,JKL,MNO,PRS,TUV,WXY, ,OPER, '.split(',')[i], 9, '#141414')) for i in range(12)]
@label('tillkeys', 360, 190, '#d8d3c4', .35, .2)
def _(d):
    for i in range(8):
        for j in range(4): c = ('#ece7d8', '#ece7d8', '#ece7d8', '#ece7d8', '#d8b040', '#4a6aa0', '#b04038', '#4a8a50')[i]; x, y = i*45, 190-(j+1)*47.5; d.r(x, y, x+45, y+47.5, c); d.t(x+20, y+21, (str(j*3+i) if i < 3 else ('TAX', 'QTY', '%', '@')[j] if i == 3 else ('DEPT', 'SUB', 'VOID', 'TOTAL')[i-4]), 19 if i < 3 else 11, '#1c1c1c' if i < 5 else '#f4efe0')
@label('tilldisplay', 260, 70, '#0a120d', .15, 0)
def _(d): d.t(240, 36, '0.00', 46, '#5ae88a', 'monob', 'rm'); d.t(12, 18, 'TOTAL', 11, '#5ae88a', a='lm')
@label('extlabel', 260, 340, '#efe9da', .4, .4)
def _(d):
    d.r(0, 0, 260, 62, '#b3201a'); d.t(130, 24, 'FIRE', 28, '#fff', 'black', gap=4); d.t(130, 48, 'EXTINGUISHER', 20, '#fff', 'black'); 
    for i, (t, c) in enumerate((('A', '#3f8a3a'), ('B', '#b3201a'), ('C', '#1c4f9a'))): x = 50+i*80; d.r(x-24, 72, x+24, 116, c, rad=4); d.t(x, 94, t, 32, '#fff', 'black')
    [(d.e(32, 146+i*42, 14, None, '#1c1c1c'), d.t(32, 146+i*42, str(i+1), 18, '#fff'), d.t(56, 146+i*42, t, 17, '#1c1c1c', a='lm')) for i, t in enumerate(('PULL THE PIN', 'AIM AT THE BASE', 'SQUEEZE & SWEEP'))]; d.r(10, 270, 250, 330, '#f4d84a', '#1c1c1c', 1.5); d.t(130, 288, 'INSPECTED  04 / 89', 15, '#1c1c1c'); d.t(130, 312, 'R. Hale', 20, '#1f2f6a', 'script')
@label('paint', 700, 200, '#f0ead8', .3, .4)
def _(d): d.r(0, 0, 700, 30, '#2a5a8a'); d.r(0, 170, 700, 200, '#2a5a8a'); [d.p([(260+i*36, 30), (296+i*36, 30), (284+i*36, 60+14*(i % 3)), (272+i*36, 60+10*(i % 2))], c) for i, c in enumerate(('#c0382a', '#e08a2a', '#e8c83a', '#5a9a4a', '#3a7ab0'))]; d.t(350, 104, 'EVERCOAT', 40, '#1c2f4a', 'black'); d.t(350, 136, 'Interior Flat · Mustard No. 4', 17, '#1c2f4a', 'ital'); d.t(350, 185, 'ONE GALLON', 14, '#fff'); d.lines(30, 50, 180, 150, 9, '#444', seed=3); d.lines(520, 50, 670, 150, 9, '#444', seed=8)
@label('gasoline', 240, 240, '#e0b01e', .4, .4)
def _(d): d.p([(120, 10), (230, 120), (120, 230), (10, 120)], '#b3201a', '#111'); d.p([(120, 46), (140, 86), (156, 74), (156, 112), (142, 136), (98, 136), (84, 112), (90, 84), (106, 96)], '#fff'); d.t(120, 158, 'GASOLINE', 24, '#fff', 'black', sx=.9); d.t(120, 184, 'DANGER', 16, '#fff')
@label('drum', 420, 240, '#1c3a72', .35, .5)
def _(d): d.t(210, 56, 'INDUSTRIAL', 34, '#d8d4c4', 'imp', gap=4); d.t(210, 100, 'LUBRICANT', 40, '#d8d4c4', 'imp', gap=4); d.t(210, 146, 'SAE 30   55 US GAL', 21, '#d8d4c4', 'imp', gap=2); d.r(120, 172, 300, 226, '#d8b42a'); d.t(210, 200, 'KEEP CLOSED', 21, '#111', 'black')
@label('carton1', 380, 380, '#a8804e', .88, .3)
def _(d): k = '#5a1a14'; d.t(190, 70, 'FRAGILE', 64, k, 'black', sx=.95); d.p([(120, 200), (160, 130), (200, 200), (176, 200), (176, 280), (144, 280), (144, 200)], k); d.p([(210, 200), (250, 130), (290, 200), (266, 200), (266, 280), (234, 280), (234, 200)], k); d.l([(100, 294), (310, 294)], k, 6); d.t(190, 330, 'THIS SIDE UP', 32, k, 'black')
@label('carton2', 380, 300, '#a8804e', .88, .3)
def _(d): d.t(190, 90, 'KITCHEN', 66, '#1c1c1c', 'handb', rot=3); d.t(190, 170, '(mom’s)', 44, '#1c1c1c', 'hand', rot=-2); d.t(300, 270, 'MOVERS CO. 18"', 17, '#5a4020', 'bold')
@label('shiplabel', 260, 180, '#f0ece0', .7, .4)
def _(d):
    d.t(12, 20, 'FROM:', 11, '#222', a='lm'); d.lines(12, 32, 120, 60, 9, '#333', seed=2); d.l([(8, 68), (252, 68)], '#222', 1.5); d.t(12, 82, 'SHIP TO:', 13, '#222', a='lm'); d.t(34, 102, 'OCCUPANT', 18, '#111', a='lm'); d.t(34, 122, 'LEVEL 0, ROOM 0', 14, '#111', a='lm'); q = random.Random(4); x = 14
    while x < 246: w = q.choice((1.2, 2, 3.4)); d.r(x, 136, x+w, 172, '#111'); x += w+q.choice((1.4, 2.4))
    d.r(190, 8, 252, 60, None, '#b3201a', 3); d.t(221, 34, '2 DAY', 17, '#b3201a', 'black')
@label('stop', 512, 512, '#a81a18', .35, .4)
def _(d): c = 256; P = lambda r: [(c+math.cos(math.radians(22.5+45*i))*r, c+math.sin(math.radians(22.5+45*i))*r) for i in range(8)]; d.r(0, 0, 512, 512, '#8a8a84'); d.p(P(276), '#ece8dc'); d.p(P(256), '#a81a18'); d.t(256, 262, 'STOP', 172, '#ece8dc', 'din', sx=1.0, o='#ece8dc', ow=3)
@label('fuselist', 220, 330, '#e6e0cc', .7, .5)
def _(d): d.t(110, 24, 'CIRCUIT DIRECTORY', 17, '#222', 'black', sx=.9); [(d.l([(10, 60+i*26), (210, 60+i*26)], '#777', .9), d.t(12, 49+i*26, str(i+1), 13, '#222', a='lm'), d.t(40, 48+i*26, t, 17, '#1f2f6a', 'hand', 'lm')) for i, t in enumerate(('lobby lights', 'hall lights', 'hall lights', 'hall lights', 'kitchen', 'hall lights', 'NOT OURS', 'hall lights', '? never off', 'pool pump'))]
@label('meter', 190, 120, '#e8e4d4', .3, .4)
def _(d): d.arc(95, 112, 84, 200, 340, '#222', 3); [d.t(95+math.cos(math.radians(200+i*35))*68, 112+math.sin(math.radians(200+i*35))*68, t, 13, '#222') for i, t in enumerate(('0', '15', '30', '45', '60'))]; d.r(50, 84, 140, 112, '#b3201a'); d.t(95, 98, 'EXPIRED', 17, '#fff', 'black', sx=.9)
@label('buoy', 300, 60, '#e8e4d8', .4, .3)
def _(d): d.t(150, 32, 'POOL LEVEL', 37, '#1c3a6a', 'black', sx=.9)
@label('coolerlabel', 220, 150, '#cfe4ee', .2, .2)
def _(d): d.p([(0, 150), (0, 96), (50, 50), (84, 86), (126, 34), (190, 92), (220, 70), (220, 150)], '#4a84b4'); d.p([(112, 52), (126, 34), (144, 50), (128, 58)], '#fff'); d.t(110, 24, 'Clear Hollow', 26, '#1c4f86', 'script'); d.t(110, 126, 'SPRING WATER', 19, '#fff', 'black')
@label('plate_mower', 240, 90, '#1c1c1e', .3, .2)
def _(d): d.t(120, 34, 'GRASSMASTER', 25, '#f0c030', 'black', sx=.95); d.t(120, 64, '3.5 HP  ·  20" CUT', 16, '#e8e4d8')
@label('plate_tools', 220, 70, '#c8c4b8', .3, .3)
def _(d): d.r(4, 4, 216, 66, None, '#8a1f18', 3, 4); d.t(110, 36, 'STURDY', 34, '#8a1f18', 'black', gap=2)
@label('gumplate', 160, 100, '#d8d4c8', .25, .3)
def _(d): d.t(80, 34, 'GUM', 38, '#a81a18', 'black'); d.t(80, 72, '25¢', 34, '#1c1c1c', 'black')
@label('roomplate', 170, 100, '#b8944a', .3, .3)
def _(d): d.r(5, 5, 165, 95, None, '#3a2a10', 2, 5); d.t(85, 52, '217', 60, '#2a1c08', 'serifb')
@label('ivbag', 150, 260, '#dfeaf0', .15, .1)
def _(d): d.t(75, 30, '0.9% SODIUM', 14, '#1c3f8a', 'black', sx=.95); d.t(75, 48, 'CHLORIDE INJ.', 13, '#1c3f8a', 'black', sx=.95); d.t(75, 68, '1000 mL', 16, '#1c3f8a'); [(d.l([(24, 90+i*18), (46 if i % 2 else 58, 90+i*18)], '#1c3f8a', 2), i % 2 == 0 and d.t(78, 90+i*18, str(i//2+1), 14, '#1c3f8a')) for i in range(9)]
@label('chart', 200, 270, '#f0eee4', .8, .3)
def _(d): d.t(100, 22, 'PATIENT CHART', 16, '#222', 'black'); [d.l([(12, 90+i*12), (188, 90+i*12)], '#c8a0a0', .6) for i in range(14)]; [d.l([(12+i*12.5, 90), (12+i*12.5, 246)], '#c8a0a0', .6) for i in range(15)]; r = random.Random(8); d.l([(12+i*12.5, 170+r.uniform(-34, 34)) for i in range(15)], '#1c3f8a', 2); d.t(14, 50, 'Name:  J. Doe', 15, '#1f2f6a', 'hand', 'lm'); d.t(14, 72, 'Room:  same', 15, '#1f2f6a', 'hand', 'lm')
def sticker(i, w, h, bg, f): label('sticker%d' % i, w, h, bg, .5, .7)(f)
sticker(0, 150, 150, '#d8c89a', lambda d: (d.e(75, 75, 73, None, '#1c5a6a', '#f0e4c0', 5), d.t(75, 48, 'GRAND', 21, '#f0e4c0', 'black'), d.t(75, 76, 'HOTEL', 27, '#f0e4c0', 'black'), d.t(75, 106, 'MARIENBERG', 13, '#f0e4c0')))
sticker(1, 190, 110, '#c8502a', lambda d: (d.r(6, 6, 184, 104, None, '#f4e2b8', 3), d.t(95, 40, 'PALM COAST', 23, '#f4e2b8', 'imp', gap=2), d.t(95, 74, 'Sunshine Airlines', 19, '#f4e2b8', 'script')))
sticker(2, 130, 150, '#1c2f5a', lambda d: (d.p([(65, 20), (112, 60), (100, 128), (30, 128), (18, 60)], '#e8b83a'), d.t(65, 78, 'SKI', 34, '#1c2f5a', 'black'), d.t(65, 108, 'ALTA', 18, '#1c2f5a', 'black')))
@label('scale', 170, 170, '#ece8dc', .2, .2)
def _(d): d.e(85, 85, 84, None, '#ece8dc', '#777', 2); [(d.l([(85+math.cos(a)*r0, 85+math.sin(a)*r0), (85+math.cos(a)*76, 85+math.sin(a)*76)], '#222', 1.6 if i % 5 == 0 else .8), i % 10 == 0 and d.t(85+math.cos(a)*50, 85+math.sin(a)*50, str(i*5), 14, '#222')) for i in range(60) for a in [math.radians(-90+i*6)] for r0 in [64 if i % 5 == 0 else 70]]; d.l([(85, 85), (85, 14)], '#b3201a', 3)
@label('sewbrand', 320, 90, '#cfc09a', .3, .2)
def _(d): d.t(160, 46, 'Seamstress', 47, '#7a1f18', 'script'); d.l([(30, 78), (290, 78)], '#a8822a', 2)
@label('treadpanel', 460, 170, '#17181a', .25, .1)
def _(d): d.r(20, 20, 250, 96, '#0a0505', '#444', 2); d.t(135, 58, '0:00  0.0', 38, '#ff4a34', 'monob'); [d.t(60+i*75, 110, t, 11, '#c8c6bc') for i, t in enumerate(('TIME', 'SPEED', 'MILES'))]; d.r(290, 24, 358, 64, '#3f8a4a', rad=6); d.t(324, 44, 'START', 15, '#fff'); d.r(376, 24, 440, 64, '#b3201a', rad=6); d.t(408, 44, 'STOP', 15, '#fff'); [(d.r(290+i*38, 84, 322+i*38, 106, '#c8c6bc', rad=4), d.t(306+i*38, 95, t, 12, '#111')) for i, t in enumerate('-+-+')]; d.t(130, 144, 'STRIDE 2000', 23, '#c8c6bc', 'black', gap=2)
# ---- play ----
@label('marquee', 600, 180, '#1a0c3a', .15, 0)
def _(d): d.grad('#3a1470', '#0c0826'); r = random.Random(2); [d.e(r.uniform(0, 600), r.uniform(0, 180), r.uniform(.6, 2), None, '#fff') for _ in range(120)]; d.t(304, 88, 'MAZE RUNNERS', 74, '#ff3a6a', 'imp', sx=1.05, gap=2); d.t(300, 84, 'MAZE RUNNERS', 74, '#ffe24a', 'imp', sx=1.05, gap=2); d.l([(24, 142), (576, 142)], '#38e0ff', 5); d.t(300, 162, '1 OR 2 PLAYERS', 17, '#38e0ff', gap=3)
@label('arcadeside', 420, 900, '#14307a', .3, .3)
def _(d): d.grad('#1c44a8', '#0c1238'); [d.p([(210+math.cos(i*.7854)*k, 420+math.sin(i*.7854)*k*1.7), (210+math.cos(i*.7854+.39)*k*.45, 420+math.sin(i*.7854+.39)*k*.8), (210, 420)], c) for k, c in ((330, '#ff8a2a'), (240, '#ffe24a')) for i in range(8)]; [d.p([(210-120*q, 420-150*q), (210+120*q, 420-150*q), (210+120*q, 420+150*q), (210-120*q, 420+150*q)], c, '#0c1238') for q, c in ((1, '#2a1a6a'), (.74, '#ff3a6a'), (.52, '#2a1a6a'), (.34, '#ff3a6a'), (.18, '#ffe24a'))]; d.t(210, 110, 'MAZE', 118, '#ffe24a', 'imp', gap=4); d.t(210, 790, 'RUNNERS', 92, '#ffe24a', 'imp', gap=2)
@label('arcadedeck', 600, 210, '#101018', .25, .2)
def _(d): d.r(8, 8, 592, 202, None, '#ff3a6a', 4, 10); d.r(16, 16, 584, 194, None, '#38e0ff', 2, 8); d.t(130, 176, 'MOVE', 17, '#fff'); [d.t(385+i*52, 176, t, 14, '#fff') for i, t in enumerate(('RUN', 'TURN', 'WAIT'))]; d.t(270, 44, '1P START   2P START', 12, '#ffe24a')
@label('backglass', 640, 520, '#2a0c3a', .1, .1)
def _(d):
    d.grad('#5a1470', '#e8602a'); d.e(320, 330, 210, None, '#ffcf4a'); [d.p([(320, 330), (320+500*math.cos(a), 330+500*math.sin(a)), (320+500*math.cos(a+.1), 330+500*math.sin(a+.1))], '#ff9a3a') for a in [i*.2 for i in range(32)]]; d.e(320, 330, 150, None, '#ffe89a'); d.p([(236, 520), (250, 330), (390, 330), (404, 520)], '#2a0c3a'); d.r(286, 380, 354, 520, '#ffe89a'); d.t(324, 94, 'THE GRAND', 78, '#1a0420', 'imp', gap=3); d.t(320, 90, 'THE GRAND', 78, '#fff3c0', 'imp', gap=3); d.t(324, 176, 'HOTEL', 100, '#1a0420', 'imp', gap=8); d.t(320, 170, 'HOTEL', 100, '#ff3a4a', 'imp', gap=8)
    [(d.r(24+i*0, 260+i*74, 170, 312+i*74, '#0c0c0c', '#fff3c0', 3), d.t(97, 287+i*74, t, 32, '#ff8a3a', 'monob')) for i, t in enumerate(('023450', '000000', '014200'))]; d.r(470, 440, 620, 496, '#0c0c0c', '#fff3c0', 3); d.t(545, 468, 'BALL 1', 27, '#ff8a3a', 'monob')
@label('playfield', 460, 900, '#1c5a6a', .12, .1)
def _(d):
    d.grad('#14384a', '#2a7a7a'); [d.e(230, 330, r, None, None, '#ffe24a', 5) for r in (200, 160)]; d.p([(230, 180), (380, 330), (230, 480), (80, 330)], '#c0382a', '#ffe24a'); d.t(230, 330, '217', 90, '#ffe24a', 'imp'); [(d.e(x, y, 36, None, '#ffe24a'), d.e(x, y, 26, None, c), d.t(x, y, t, 19, '#fff', 'black')) for x, y, c, t in ((90, 120, '#c0382a', '100'), (230, 90, '#1c3a8a', '500'), (370, 120, '#c0382a', '100'), (90, 560, '#1c3a8a', '50'), (370, 560, '#1c3a8a', '50'))]
    [d.p([(230-14, 640+i*42), (230, 616+i*42), (244, 640+i*42)], '#ff8a3a') for i in range(4)]; [(d.p([(40+s*380, 640), (40+s*380+(60 if s == 0 else -60), 760), (40+s*380, 760)], '#c0382a', '#ffe24a')) for s in (0, 1)]; d.t(230, 850, 'CHECK OUT', 40, '#ffe24a', 'imp', gap=3)
@label('titles', 480, 200, '#efe6cc', .4, .3)
def _(d):
    T = ('Dancing in the Lobby', 'Hum Along', 'Carpet Blues', 'Slow Elevator', 'Room for One', 'Yellow Paper Moon', 'Night Clerk', 'Second Floor Twist', 'Vacancy', 'Exit Sign Serenade', 'Corridor Waltz', 'Goodnight, Lamp')
    for i, t in enumerate(T): x, y = 4+(i % 3)*158, 4+(i//3)*49; d.r(x, y, x+154, y+46, '#f6eed8', '#b3201a', 1.4); d.l([(x+4, y+23), (x+150, y+23)], '#b3201a', 2); d.fit(x+77, y+12, t, 140, 13, f='#222'); d.t(x+77, y+34, ('The Vantones', 'Lou Marsh', 'Betty Lane')[i % 3], 11, '#555', 'ital'); d.t(x+9, y+34, 'ABCDEFGHJKLM'[i]+str(i % 9+1), 10, '#b3201a')
@label('painting', 460, 520, '#d8c89a', .5, .3)
def _(d):
    r = random.Random(8); d.grad('#c8b04a', '#8a7228')
    for _ in range(900): x, y, a, l = r.uniform(0, 460), r.uniform(0, 520), r.uniform(-.4, .4), r.uniform(8, 34); k = r.uniform(.8, 1.2); b = (190*k, 164*k, 70*k) if y < 330 else (120*k, 98*k, 44*k); d.l([(x, y), (x+l*math.cos(a), y+l*math.sin(a))], tuple(int(min(255, v)) for v in b), r.uniform(2, 6))
    d.p([(170, 330), (170, 150), (290, 150), (290, 330)], '#2a2210'); d.p([(186, 330), (186, 166), (276, 166), (276, 330)], '#0e0b06'); [d.l([(170, 330), (0, 470+i*6)], '#5a4818', 4) for i in range(3)]; [d.l([(290, 330), (460, 470+i*6)], '#5a4818', 4) for i in range(3)]; d.p([(120, 36), (340, 36), (310, 70), (150, 70)], '#f8f0c0'); d.t(420, 502, 'M.D.', 15, '#2a1a0a', 'script')
@label('drumhead', 380, 380, '#e9e5d8', .4, .4)
def _(d): d.e(190, 190, 186, None, '#e9e5d8', '#1c1c1c', 5); d.t(190, 150, 'THE', 27, '#1c1c1c', 'serifb'); d.t(190, 196, 'VANTONES', 59, '#8a1f18', 'imp', gap=2); d.l([(60, 236), (320, 236)], '#1c1c1c', 4)
def block(i, ch, c):
    @label('block%d' % i, 128, 128, '#e0c088', .55, .5)
    def _(d): d.r(9, 9, 119, 119, None, c, 7, 6); d.t(64, 66, ch, 86, c, 'black')
[block(i, ch, c) for i, (ch, c) in enumerate(zip('ABEOX?', ('#b3201a', '#1c4f9a', '#2f7a34', '#d8841c', '#6a2a8a', '#b3201a')))]
@label('crayon', 60, 220, '#efe8d8', .7, .4)
def _(d): d.r(0, 14, 60, 22, '#222'); d.r(0, 198, 60, 206, '#222'); d.t(30, 110, 'WAXO', 35, '#222', 'black', rot=90)
def gift(i, bg, f): label('gift%d' % i, 260, 260, bg, .3, .2)(f)
gift(0, '#a81a1c', lambda d: [(d.e(x*52+26*(y % 2), y*44+12, 11, None, '#f0e4c0'), d.e(x*52+26*(y % 2), y*44+12, 6, None, '#2f7a34')) for x in range(6) for y in range(7)])
gift(1, '#1c3f8a', lambda d: [d.p([(x*65+32*(y % 2)+math.cos(a)*(15 if k % 2 == 0 else 6), y*58+20+math.sin(a)*(15 if k % 2 == 0 else 6)) for k in range(10) for a in [k*math.pi/5-1.57]], '#e8c84a') for x in range(6) for y in range(5)])
gift(2, '#2f7a4a', lambda d: [d.p([(x*40-260, 0), (x*40-244, 0), (x*40+16, 260), (x*40, 260)], '#efe8d0' if x % 2 else '#a81a1c') for x in range(14)])
@label('tvbrand', 160, 36, '#a8905a', .3, .2)
def _(d): d.t(80, 18, 'KORVAX', 25, '#1c1408', 'black', gap=3)
@label('lectern', 220, 220, '#8a6a2a', .3, .4)
def _(d): d.e(110, 110, 106, None, '#a8843a', '#4a3410', 4); d.e(110, 110, 78, None, None, '#4a3410', 2); d.p([(110, 48), (150, 76), (140, 146), (110, 172), (80, 146), (70, 76)], '#4a3410'); d.r(98, 88, 122, 146, '#a8843a'); d.t(110, 24, 'CIVIC HALL', 15, '#2a1c08', 'serifb')
@label('camtop', 200, 60, '#c0c0bc', .25, .2)
def _(d): d.t(100, 30, 'OPTAFLEX', 30, '#111', 'black', gap=2)
@label('sewtape', 300, 30, '#f0d84a', .5, .3)
def _(d): [(d.l([(i*10, 0), (i*10, 16 if i % 2 == 0 else 9)], '#111', 1), i % 2 == 0 and d.t(i*10+7, 21, str(i//2+1), 11, '#111')) for i in range(30)]
@label('ball8', 128, 64, '#efeadb', .1, 0)
def _(d): d.e(64, 32, 15, None, '#fff'); d.t(64, 33, '8', 22, '#111', 'black')

def pack(n=2048, pad=4):
    items = sorted(ALL.items(), key=lambda q: (-q[1][0].shape[0], -q[1][0].shape[1])); pages = []
    for k, (a, r) in items:
        h, w = a.shape[:2]; W, H = w+2*pad, h+2*pad; done = False
        for i, (C, N, sky) in enumerate(pages+[None]*0):
            best = None  # lowest free place along the skyline
            for x in range(0, n-W+1, 4):
                y = int(sky[x:x+W].max())
                if y+H <= n and (best is None or y < best[1]): best = (x, y)
            if best: done = True; break
        if not done: C = np.full((n, n, 3), 128, np.uint8); N = np.zeros((n, n, 3), np.uint8)+np.array([128, 128, 150], np.uint8); sky = np.zeros(n, int); pages.append((C, N, sky)); i = len(pages)-1; best = (0, 0)
        x, y = best; sky[x:x+W] = y+H; e = np.pad(a, ((pad, pad), (pad, pad), (0, 0)), mode='edge'); C[y:y+H, x:x+W] = e; q = np.random.default_rng(1).normal(0, 4 if r > .5 else 0, (H, W)); N[y:y+H, x:x+W, 0] = np.clip(128+q, 0, 255); N[y:y+H, x:x+W, 1] = np.clip(128+q[::-1], 0, 255); N[y:y+H, x:x+W, 2] = round(r*255); ALL[k] = (i+1, (x+pad+.5)/n, 1-(y+pad+h-.5)/n, (x+pad+w-.5)/n, 1-(y+pad+.5)/n)
    for i, (C, N, sky) in enumerate(pages): Image.fromarray(C).save(f'{A}/tex/print{i+1}_c.webp', quality=92, method=4); Image.fromarray(N).save(f'{A}/tex/print{i+1}_n.webp', quality=88, method=4); print('sheet', i+1, 'filled', round(float(sky.mean())/n, 2))
    json.dump({k: [v[0], *[round(q, 6) for q in v[1:]]] for k, v in ALL.items()}, open(f'{A}/labels.json', 'w')); print(len(ALL), 'labels')
if __name__ == '__main__': pack()
