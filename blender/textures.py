"""Paints every surface of the game as tileable maps: <name>_c (colour with contact shading) and <name>_n (normal x, normal y, roughness).
Everything is built from a height field in metres, so the shading, the wear and the colour all agree. Run: python textures.py [names]"""
import numpy as np, sys, os, math
from PIL import Image, ImageDraw
from concurrent.futures import ProcessPoolExecutor
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'tex')
F = np.float32
CLEAN = True  # clean surfaces hold nothing large: no stains, no patches, so nothing gives the repeat away. Dirt is laid over them in the game
class T:
    """One square tile: S pixels, W metres wide"""
    def __init__(s, S, W, seed): s.S, s.W, s.p = S, W, W/S; s.r = np.random.default_rng(seed)
    def freq(s): f = np.fft.fftfreq(s.S, 1/s.S).astype(F); return f[:, None], np.fft.rfftfreq(s.S, 1/s.S).astype(F)[None]
    def noise(s, size, slope=1.8, ax=1, ay=1, lo=None):
        """Fractal noise whose largest blobs are about size metres, 0..1 with mean .5"""
        if CLEAN and size >= .1: return np.full((s.S, s.S), .5, F)
        fy, fx = s.freq(); k = np.sqrt((fx*ax)**2+(fy*ay)**2)*(size/s.W); slope = slope+(.55 if size > .09 else 0); a = np.where(k < .5, 0, (1+k)**-slope); a[0, 0] = 0; a = a*np.exp(-(np.sqrt((fx*ax)**2+(fy*ay)**2)/s.W*(.0045 if size > .09 else 0)*2)**2)
        if lo: a = a*np.exp(-(k*lo/size)**2*2)
        n = np.fft.irfft2(np.fft.rfft2(s.r.standard_normal((s.S, s.S), dtype=F))*a, s=(s.S, s.S)).astype(F); return np.clip(.5+n/(n.std()*5+1e-9), 0, 1)
    def blur(s, h, m, my=None): fy, fx = s.freq(); q = m/s.W*2*math.pi/1; qy = (my if my is not None else m)/s.W*2*math.pi; return np.fft.irfft2(np.fft.rfft2(h)*np.exp(-.5*((fx*q)**2+(fy*qy)**2)), s=h.shape).astype(F)
    def grid(s): a = (np.arange(s.S, dtype=F)+.5)*s.p; return a[None].repeat(s.S, 0), a[:, None].repeat(s.S, 1)
    def splat(s, x, y, z, *ch):
        """Topmost point wins. x, y in metres"""
        o = np.argsort(z, kind='stable'); i = (np.floor(y[o]/s.p).astype(np.int64) % s.S)*s.S+(np.floor(x[o]/s.p).astype(np.int64) % s.S); H = np.full(s.S*s.S, np.nan, F); H[i] = z[o]; r = [H.reshape(s.S, s.S)]
        for c in ch: C = np.zeros(s.S*s.S, F); C[i] = c[o]; r.append(C.reshape(s.S, s.S))
        return r
    def dots(s, n, rad, h, prof=2., chunk=60000):
        """Domes of random size: returns the height field"""
        H = np.zeros(s.S*s.S, F); x, y = s.r.random((2, n))*s.S; R = np.array(rad(n))/s.p; z = np.array(h(n)); m = int(np.ceil(R.max())); 
        oy, ox = np.mgrid[-m:m+1, -m:m+1]; ox = ox.ravel(); oy = oy.ravel(); o = np.argsort(R); lim = np.array_split(o, max(1, n*len(ox)//20000000+1))
        for q in lim:
            k = int(np.ceil(R[q].max())); g = (abs(ox) <= k) & (abs(oy) <= k); X = np.floor(x[q])[:, None]+ox[g]; Y = np.floor(y[q])[:, None]+oy[g]; d = ((X+.5-x[q][:, None])**2+(Y+.5-y[q][:, None])**2)/(R[q][:, None]**2); v = (z[q][:, None]*np.clip(1-d**(prof/2), 0, 1)**.5).ravel(); i = ((Y.astype(np.int64) % s.S)*s.S+X.astype(np.int64) % s.S).ravel(); g = v > 0; i, v = i[g], v[g]; o = np.argsort(v); t = np.zeros(s.S*s.S, F); t[i[o]] = v[o]; H = np.maximum(H, t)
        return H.reshape(s.S, s.S)
    def strokes(s, n, L, w, bend, ang=None, x=None, y=None):
        """Curved strokes: returns 0..1 mask, soft at the edge"""
        r = s.r; x = r.random(n)*s.W if x is None else x; y = r.random(n)*s.W if y is None else y; a = r.random(n)*6.283 if ang is None else ang(n); L = L(n); W = w(n); k = r.normal(0, bend, n)/L; m = int(np.ceil(L.max()/s.p*1.1)); t = np.linspace(-.5, .5, m)[None]; th = a[:, None]+k[:, None]*L[:, None]*t; step = L[:, None]/m
        X = x[:, None]+np.cumsum(np.cos(th)*step, 1); Y = y[:, None]+np.cumsum(np.sin(th)*step, 1); v = np.sqrt(np.clip(1-(2*t)**4, 0, 1)); M = np.zeros((s.S, s.S), F); q = int(np.ceil(W.max()/s.p/2))+1
        for dy in range(-q, q+1):
            for dx in range(-q, q+1):
                e = np.clip(1.2-np.hypot(dx, dy)/np.maximum(W[:, None]*v/s.p/2, .3), 0, 1)*v; g = e > 0
                if not g.any(): continue
                i = np.floor(Y/s.p).astype(np.int64)+dy; j = np.floor(X/s.p).astype(np.int64)+dx; i, j, e = (i % s.S)[g], (j % s.S)[g], e[g]; o = np.argsort(e); t2 = np.zeros((s.S, s.S), F); t2[i[o], j[o]] = e[o]; M = np.maximum(M, t2)
        return M
    def fibres(s, pitch, tall, lean, nf, twist=.5, jit=.45, n=12, thick=1):
        """Carpet pile: tufts of nf fibres each. Returns height, tuft shade 0..1, fibre shade 0..1"""
        r = s.r; N = round(s.W/pitch); g = (np.arange(N)+.5)*s.W/N; gx, gy = np.meshgrid(g, g); gx = (gx+(np.arange(N) % 2)[:, None]*pitch/2).ravel()+r.normal(0, jit*pitch*.5, N*N); gy = gy.ravel()+r.normal(0, jit*pitch*.5, N*N); f1 = s.noise(.5, 1.5); f2 = s.noise(.5, 1.5); ii = (gy/s.p).astype(int) % s.S; jj = (gx/s.p).astype(int) % s.S; a = f1[ii, jj]*14; b = (.35+f2[ii, jj]*1.3)*lean; tz = tall*r.uniform(.72, 1.05, N*N); idt = r.random(N*N); H = None
        for part in range(nf):
            ph = r.random(N*N)*6.283; rd = pitch*r.uniform(.15, .55, N*N); L = tz*r.uniform(.8, 1.05, N*N); sp = r.normal(0, .35, N*N); t = np.linspace(.15, 1, n)[None]; ang = ph[:, None]+twist*1.6*t; rr = rd[:, None]*(.55+.95*t); X = gx[:, None]+rr*np.cos(ang)+(np.cos(a)*b)[:, None]*L[:, None]*t**1.6; Y = gy[:, None]+rr*np.sin(ang)+(np.sin(a)*b)[:, None]*L[:, None]*t**1.6; Z = L[:, None]*np.sin(t*1.45)*(1+0*X); fs = r.random(N*N); C = np.broadcast_to(idt[:, None], X.shape); D = np.broadcast_to(fs[:, None], X.shape)
            for dx in range(thick):
                h, c, d = s.splat((X+dx*s.p).ravel(), Y.ravel(), Z.ravel(), C.ravel(), D.ravel())
                if H is None: H, CC, DD = h, c, d
                else: g = ~(h <= H) & ~np.isnan(h); H = np.where(g, h, H); CC = np.where(g, c, CC); DD = np.where(g, d, DD)
        return np.nan_to_num(H, nan=0), CC, DD
    def ao(s, h, r, k): return np.clip(1-np.clip(s.blur(h, r)-h, 0, None)*k, .12, 1)
    def save(s, name, col, h, rough, strength=1., q=82):
        nx = -(np.roll(h, -1, 1)-np.roll(h, 1, 1))/(2*s.p)*strength; ny = (np.roll(h, -1, 0)-np.roll(h, 1, 0))/(2*s.p)*strength; l = 1/np.sqrt(nx*nx+ny*ny+1); os.makedirs(OUT, exist_ok=True)  # image rows run down, v runs up
        col = np.clip(col, 0, 1); col = np.where(col <= .0031308, col*12.92, 1.055*np.power(np.maximum(col, 1e-6), 1/2.4)-.055)
        Image.fromarray((col*255+.5+(s.r.random(col.shape[:2])[..., None]-.5)*.6).clip(0, 255).astype(np.uint8)).save(f'{OUT}/{name}_c.webp', quality=q, method=2); Image.fromarray((np.stack([nx*l*.5+.5, ny*l*.5+.5, np.broadcast_to(rough, h.shape)], -1)*255+.5).clip(0, 255).astype(np.uint8)).save(f'{OUT}/{name}_n.webp', quality=q-8, method=2)
        print(name, s.S, round((os.path.getsize(f'{OUT}/{name}_c.webp')+os.path.getsize(f'{OUT}/{name}_n.webp'))/1e6, 2), 'MB', flush=True)
C = lambda *a: np.array(a, F)
def mix(a, b, t): t = np.asarray(t, F); t = t[..., None] if t.ndim == 2 else t; return a*(1-t)+b*t
ss = lambda a, b, x: (lambda t: t*t*(3-2*t))(np.clip((x-a)/(b-a), 0, 1))
def tide(n, lvl, w=.012):
    """Old water: a faint wash inside, a dark sharp rim where it dried"""
    inside = ss(lvl, lvl+.03, n); return inside*.35+np.exp(-((n-lvl-.012)/w)**2)*.9
def raster(S, cells, draw, ss_=2):
    """A repeating printed motif drawn as vectors: draw(d, w, h) paints one cell, white on black"""
    w = S*ss_//cells[0]; h = S*ss_//cells[1]; im = Image.new('L', (w, h)); draw(ImageDraw.Draw(im), w, h); a = np.asarray(im.resize((S//cells[0], S//cells[1]), Image.LANCZOS), F)/255; a = np.tile(a, (cells[1], cells[0])); a = np.pad(a, ((0, S-a.shape[0]), (0, S-a.shape[1])), mode='wrap'); return a
def leafy(d, x, y, r, a, f=255): 
    p = [(x+math.cos(a+t)*r*k, y+math.sin(a+t)*r*k) for t, k in ((0, 1), (.42, .62), (.9, .22), (3.14, .1), (-.9, .22), (-.42, .62))]; d.polygon(p, fill=f)
def petal(d, x, y, L, w, a, f=255, bend=0):
    """A teardrop that can curl, the building block of the damasks"""
    A, B = [], []; px, py = x, y; n = 26
    for i in range(n+1): t = i/n; q = a+bend*t*t; ww = w*(math.sin(math.pi*min(1, t*.96+.04)**.62))**.9; A.append((px-math.sin(q)*ww, py+math.cos(q)*ww)); B.append((px+math.sin(q)*ww, py-math.cos(q)*ww)); px += math.cos(q)*L/n; py += math.sin(q)*L/n
    d.polygon(A+B[::-1], fill=f)
WALL = (.83, .735, .315)
def paper(t, name, a, b, prn, strips=4, emb=None, age=.55, gloss=.52):
    """Printed wallpaper: ink that missed here and there, embossing, seams that have started to lift, bubbles in the paste, damp"""
    x, y = t.grid(); W = t.W/strips; fib = t.noise(.0016, .7, 1, 2.2); spk = t.noise(.0009, .3); mot = t.noise(.35, 1.7); fine = t.noise(.03, 1.4); ink = np.clip(prn*(1.12-.55*ss(.52, .85, spk))-.10*ss(.6, .9, fine), 0, 1)
    d = np.abs((x+W/2) % W-W/2); wav = (t.noise(.12, 1.6)-.5)*.0016; seam = np.exp(-((d+np.abs(wav)*.5)/.00055)**2); lift = np.exp(-(d/.006)**2)*ss(.55, .8, t.noise(.25, 1.6, 1, .6)); bub = t.dots(46, lambda n: t.r.uniform(.006, .022, n), lambda n: t.r.uniform(.0004, .0011, n))
    e = emb if emb is not None else t.blur(prn, .0005); h = fib*.00013+spk*.00004+e*.00022+lift*.0008-seam*.0007+t.blur(bub, .0012)+(t.noise(.10, 1.5)-.5)*.0009+(t.noise(.6, 1.6)-.5)*.004
    st = tide(t.noise(.45, 1.35), .66)*age+tide(t.noise(.16, 1.3), .73)*age*.7; drip = ss(.62, .80, t.noise(.5, 1.5, .8, 9))*age*.55; scuff = t.strokes(260, lambda n: t.r.uniform(.01, .09, n), lambda n: t.r.uniform(.0005, .0014, n), .5, lambda n: t.r.normal(0, .5, n))*.35
    strip = np.floor(x/W); tone = 1+.035*np.sin(strip*2.4+1)[..., None]; c = mix(a, b, ink)*tone; c = c*(1-.10*(fine-.5)[..., None]*2)*(1-.12*(fib-.5)[..., None]); c = mix(c, c*C(.80, .62, .36), ss(.42, .75, mot)*.55*age); c = mix(c, c*C(.52, .36, .17), np.clip(st, 0, 1)); c = mix(c, c*C(.66, .50, .28), drip); c = mix(c, C(.30, .25, .17), scuff*.6*(age > 9)); c = mix(c, C(.13, .09, .04), np.clip(seam*.16, 0, 1)); c *= t.ao(h, .003, 420)[..., None]
    t.save(name, c, h, np.clip(gloss+.18*(fib-.5)-.10*ink+.14*st+.1*(mot-.5), .2, .95), 1.)
def chev(name, a, b, seed, cols, rows, depth):
    """Faded arrows standing in columns between bundles of thin lines, tone on tone, like an old office wallpaper"""
    S = 4096; t = T(S, 2.12, seed); rr = np.random.default_rng(seed)
    def lay(d, w, h, W, H):
        for i in range(cols):
            for k, (o, v) in enumerate(((-.085, 120), (-.045, 185), (-.012, 215), (.022, 150), (.052, 200), (.088, 105))): x = (i+o)*w; [d.line((x+q, 0, x+q, H), fill=min(255, int(v*1.15)), width=max(3, int(w*(.016+.010*(k % 2))))) for q in (0, W)]
            for j in range(-2, rows+2):
                x = (i+.5)*w; y = (j+.5*(i % 2))*h
                for q, (dy, th, v) in enumerate(((0, .13, 215), (.30, .085, 140), (.52, .05, 80))):
                    e = w*.335; y0 = y+dy*h; g = h*.46; m = th*h; d.polygon([(x-e, y0+g), (x, y0), (x+e, y0+g), (x+e, y0+g+m*1.5), (x, y0+m), (x-e, y0+g+m*1.5)], fill=v)
    im = Image.new('L', (S, S), 0); d = ImageDraw.Draw(im); lay(d, S/cols, S/rows, S, S); q = np.asarray(im, F)/255
    q = t.blur(q, .0011, .0045); wash = t.noise(.09, 1.6); q = np.clip(q*(.62+.76*(wash-.5)*1.6+.1), 0, 1)*depth
    fib = t.noise(.0016, .7, 1, 2.2); lin = t.noise(.004, .5, 1, .03); fine = t.noise(.02, 1.2); W = t.W/4; x, y = t.grid(); dd = np.abs((x+W/2) % W-W/2); seam = np.exp(-(dd/.0006)**2)
    h = fib*.00011+lin*.00005+q*.00009-seam*.00025; c = mix(a, b, q)*(1+.035*(fib-.5)+.030*(lin-.5)+.022*(fine-.5))[..., None]; c = mix(c, c*.80, seam*.5); t.save(name, c, h, np.clip(.62+.10*(fib-.5)-.05*q, .3, .9), 1., 88)
def yellowA(): chev('yellowA', C(*WALL), C(WALL[0]*.80, WALL[1]*.755, WALL[2]*.62), 1, 12, 5, .36)
def yellowB(): chev('yellowB', C(WALL[0]*1.02, WALL[1]*1.03, WALL[2]*1.14), C(WALL[0]*.82, WALL[1]*.79, WALL[2]*.70), 2, 18, 9, .30)
def damask(name, a, b, S, seed, cells, gloss, age):
    t = T(S, 2.12, seed)
    def m(d, w, h):
        for cx, cy in ((w*.5, h*.5), (0, 0), (w, 0), (0, h), (w, h)):
            for s in (-1, 1):
                for k in range(7): aa = -math.pi/2+s*(.25+k*.42); petal(d, cx+s*w*.02*k, cy+h*(.02+k*.014), w*(.36-.030*k), w*.050, aa, 235, s*.9)
                [petal(d, cx+s*w*.015, cy+h*(.10+.035*q), w*(.20-.04*q), w*.03, math.pi/2-s*(.35+.55*q), 225, -s*1.3) for q in range(3)]
            d.ellipse((cx-w*.05, cy-h*.10, cx+w*.05, cy+h*.02), fill=0); d.ellipse((cx-w*.03, cy-h*.075, cx+w*.03, cy-h*.005), fill=235); petal(d, cx, cy+h*.12, w*.25, w*.035, math.pi/2, 235); petal(d, cx, cy-h*.06, w*.40, w*.055, -math.pi/2, 255); petal(d, cx, cy-h*.09, w*.26, w*.024, -math.pi/2, 60)
    paper(t, name, a, b, raster(S, cells, m), gloss=gloss, age=age)
def hotel(): damask('hotel', C(.50, .355, .185), C(.375, .225, .105), 4096, 3, (12, 8), .60, .0)
def floral():
    t = T(2048, 2.12, 4)
    def m(d, w, h):
        r = np.random.default_rng(9)
        for i in range(15):
            x, y, R = r.random()*w, r.random()*h, w*r.uniform(.035, .10); n = r.integers(5, 8)
            for X in (x-w, x, x+w):
                for Y in (y-h, y, y+h):
                    for k in range(n): a = k*6.283/n+i; q = R*.55; d.ellipse((X+math.cos(a)*R*.55-q, Y+math.sin(a)*R*.55-q, X+math.cos(a)*R*.55+q, Y+math.sin(a)*R*.55+q), fill=int(140+R/w*900))
                    d.ellipse((X-R*.28, Y-R*.28, X+R*.28, Y+R*.28), fill=30)
                    for s in (0, 2.2): leafy(d, X+math.cos(i+s)*R*1.2, Y+math.sin(i+s)*R*1.2, R*1.3, i+s, 110)
    paper(t, 'floral', C(.60, .52, .36), C(.42, .17, .075), raster(2048, (5, 5), m), age=.8)
def nursery():
    t = T(2048, 2.12, 5)
    def m(d, w, h):
        for cx, cy, f in ((w*.25, h*.25, 0), (w*.75, h*.75, 1)):
            if f: [d.ellipse((cx+dx*w-r*w, cy-dy*h-r*w, cx+dx*w+r*w, cy-dy*h+r*w), fill=200) for dx, dy, r in ((-.1, 0, .06), (0, .05, .085), (.1, 0, .06), (0, -.01, .06))]
            else: d.polygon([(cx-w*.14, cy+h*.05), (cx+w*.14, cy+h*.05), (cx+w*.09, cy+h*.12), (cx-w*.09, cy+h*.12)], fill=235); d.line((cx, cy+h*.05, cx, cy-h*.15), fill=235, width=int(w*.012)); d.polygon([(cx+w*.015, cy-h*.14), (cx+w*.12, cy+h*.02), (cx+w*.015, cy+h*.02)], fill=170); d.polygon([(cx-w*.015, cy-h*.10), (cx-w*.09, cy+h*.02), (cx-w*.015, cy+h*.02)], fill=210)
    paper(t, 'nursery', C(.56, .60, .56), C(.17, .27, .38), raster(2048, (7, 7), m), age=.85)
def office():
    t = T(2048, 1.6, 6); x, y = t.grid(); p = .0021; w = np.sin(x/p*math.pi*round(t.W/p)/(t.W/p))*np.sin(y/p*math.pi*round(t.W/p)/(t.W/p)); wv = np.abs(np.sin(math.pi*round(t.W/p)*x/t.W))**.5*np.where(w > 0, 1, .55); n = t.noise(.05, 1.3, 1, 6); g = t.noise(.5, 1.6); h = wv*.0003+t.noise(.0012, .4)*.0002+(t.noise(.5, 1.6)-.5)*.003; c = mix(C(.60, .565, .47), C(.76, .725, .62), wv*.6+n*.4)*(1-.25*ss(.5, .8, g))[..., None]*t.ao(h, .002, 700)[..., None]; t.save('officewall', c, h, .62+.15*(g-.5))
def plaster(name='plaster', a=C(.60, .555, .465), S=4096, seed=7, amp=1.):
    """Brushed and patched many times over, as in an old house: trowel ridges, orange peel, hairline cracks"""
    t = T(S, 2.4, seed); peel = t.blur(t.noise(.0055, .55), .0006); tro = t.noise(.22, 1.9, 2.2, .8); tr2 = t.noise(.06, 1.7, 1, 2); br = t.noise(.02, 1., 14, .6); pit = t.dots(900, lambda n: t.r.uniform(.0006, .0022, n), lambda n: t.r.uniform(.0004, .0012, n)); n1 = t.noise(.55, 1.5); cr = np.exp(-((n1-.5)/.0035)**2)*ss(.60, .72, t.noise(.7, 1.6)); g = t.noise(.8, 1.7)
    h = (peel*.0008+(tro-.5)*.011+(tr2-.5)*.0022+br*.00018)*amp-pit-cr*.0012; st = tide(t.noise(.6, 1.35), .69); c = a*(1+.10*(tro-.5)[..., None]+.08*(br-.5)[..., None]); c = mix(c, c*C(.80, .66, .44), ss(.45, .8, g)*.7); c = mix(c, c*C(.55, .40, .22), st*.7); c = mix(c, C(.16, .12, .08), np.clip(cr*.8+(pit > .0003)*.35, 0, 1)); t.save(name, c*t.ao(h, .004, 160)[..., None], h, np.clip(.60+.25*(peel-.5)-.12*(tro-.5), .3, .9))
def popcorn():
    t = T(2048, 1.5, 8); h = t.dots(62000, lambda n: t.r.gamma(3, .0011, n).clip(.0014, .009), lambda n: t.r.uniform(.0014, .0046, n), 2.2); h = h+t.dots(120000, lambda n: t.r.uniform(.0008, .0018, n), lambda n: t.r.uniform(.0004, .0014, n)); h = t.blur(h, .0005)+t.noise(.0014, .5)*.0004; g = t.noise(.5, 1.6); st = tide(t.noise(.5, 1.3), .68); c = C(.66, .62, .53)*(.93+.14*t.noise(.002, .4))[..., None]; c = mix(c, c*C(.78, .62, .40), ss(.45, .8, g)*.6); c = mix(c, c*C(.60, .43, .23), st); t.save('popcorn', c*t.ao(h, .0028, 210)[..., None], h, .95)
def ceiltile():
    """Mineral fibre board: worm tracks and pinholes, every board turned another way. Four boards of .61 m"""
    t = T(4096, 2.44, 9); f = t.strokes(38000, lambda n: t.r.gamma(3, .0026, n).clip(.003, .020), lambda n: t.r.uniform(.0014, .0038, n), .8, lambda n: t.r.normal(0, .35, n)+np.where(t.r.random(n) < .5, 0, .2)); pin = t.dots(170000, lambda n: t.r.uniform(.0004, .0009, n), lambda n: t.r.uniform(.3, 1, n)); x, y = t.grid(); B = .61; q = (np.floor(x/B)+np.floor(y/B)).astype(int) % 2; f = np.where(q == 1, np.roll(f.T, 977, 0), f); gr = t.noise(.004, .8); g = t.noise(.7, 1.6)
    h = -f*.0011-pin*.0008+gr*.00055; st = tide(t.noise(.55, 1.3), .69, .010)+tide(t.noise(.2, 1.3), .75)*.6; b = (np.sin(np.floor(x/B)*12.9+np.floor(y/B)*78.2)*43.7 % 1); c = C(.82, .785, .675)*(1-.018*b)[..., None]*(1+.10*(gr-.5))[..., None]; c = mix(c, c*C(.82, .68, .47), ss(.42, .8, g)*.6); c = mix(c, c*C(.58, .38, .17), np.clip(st, 0, 1)); c = mix(c, C(.10, .08, .055), np.clip(f*.30+pin*.34, 0, .5)); t.save('ceiltile', c, t.blur(h, .0004), .93)
t_soft = lambda t, c: np.stack([t.blur(c[..., k], t.p*.5) for k in range(3)], -1)
def pile(name, S, W, seed, a, b, dk, pitch, tall, lean, nf, damp=0, pat=None, rough=1., thick=1, lift=.48):
    t = T(S, W, seed); h, tu, fi = t.fibres(pitch, tall, lean, nf, thick=thick); g = t.noise(.45, 1.6); lo = t.noise(.9, 1.5); c = mix(a, b, np.clip(tu*.55+fi*.55-.05, 0, 1)); c = mix(c, pat(t, c), 1.) if pat else c
    h = t.blur(h, t.p*.55); c = t_soft(t, c); c = c*(lift+(1.1-lift)*np.clip(h/tall, 0, 1))[..., None]*t.ao(h, pitch*.9, .8/tall)[..., None]; c = mix(c, c*dk, ss(.48, .78, g)*.75); spot = tide(t.noise(.3, 1.3), .72)*.8; c = mix(c, c*C(.42, .34, .24), spot); crumbs = t.dots(420, lambda n: t.r.uniform(.0008, .0024, n), lambda n: t.r.uniform(.5, 1, n)); c = mix(c, C(.50, .44, .33), (crumbs > .2)*0); c = c*(1+.34*(t.noise(.009, 1.1)-.5)+.26*(t.noise(.034, 1.2)-.5))[..., None]; wet = ss(.60, .72, lo)*damp; c = mix(c, c*.42, wet); h = h+0+(lo-.5)*.006; t.save(name, c, h, np.clip(rough-.62*wet, .2, 1), .75, 76)
def carpet(): pile('carpet', 4096, 1.72, 10, C(.56, .475, .27), C(.80, .715, .455), C(1, 1, 1), .0044, .0080, 1.0, 15, thick=2, lift=.42)
def redcarpet(): pile('redcarpet', 2048, 1.2, 11, C(.17, .034, .026), C(.44, .135, .092), C(.62, .58, .50), .0052, .010, 1., 13, thick=2)
def browncarpet(): pile('browncarpet', 2048, 1.2, 12, C(.115, .068, .036), C(.33, .225, .135), C(.65, .6, .5), .0052, .010, 1., 13, thick=2)
def officecarpet():
    def pat(t, c): x, y = t.grid(); n = np.floor((x % .5)/.5*7+y*0); q = ((np.floor(x/.6)+np.floor(y/.6)) % 2)[..., None]; s = np.where(q > 0, np.sin(x*2*math.pi/.6*9)[..., None], np.sin(y*2*math.pi/.6*9)[..., None]); return c*(1+.16*s)*np.where(q > 0, .92, 1.05)
    pile('officecarpet', 2048, 1.2, 13, C(.095, .108, .122), C(.225, .235, .245), C(.75, .7, .6), .0040, .0040, .15, 6, pat=pat)
def hallcarpet():
    def m(d, w, h):
        for cx, cy in ((w/2, h/2), (0, 0), (w, 0), (0, h), (w, h)):
            for k in range(8): petal(d, cx+math.cos(k*math.pi/4)*w*.17, cy+math.sin(k*math.pi/4)*w*.17, w*.17, w*.022, k*math.pi/4+.5, 150, .9); petal(d, cx+math.cos(k*math.pi/4)*w*.17, cy+math.sin(k*math.pi/4)*w*.17, w*.17, w*.022, k*math.pi/4-.5, 150, -.9); petal(d, cx, cy, w*.27, w*.042, k*math.pi/4, 235)
            d.ellipse((cx-w*.07, cy-w*.07, cx+w*.07, cy+w*.07), fill=40); d.ellipse((cx-w*.03, cy-w*.03, cx+w*.03, cy+w*.03), fill=255)
        for k in (0, 1): d.line((w*.5*k*2, 0, w*.5*k*2, h), fill=90, width=int(w*.015)); d.line((0, h*k, w, h*k), fill=90, width=int(w*.015))
    def pat(t, c): q = raster(t.S, (3, 3), m, 1); return c*np.where((q > .75)[..., None], C(3.2, 3.1, 1.6), np.where((q > .45)[..., None], C(2.0, .75, .62), np.where((q > .2)[..., None], C(1.7, 1.1, .8), 1)))
    pile('hallcarpet', 2048, 1.8, 14, C(.060, .016, .020), C(.125, .038, .042), C(.7, .65, .6), .0046, .0060, .3, 7, pat=pat)
def shopcarpet():
    def pat(t, c): x, y = t.grid(); u = ((x+y) % .30)/.30; v = ((x-y) % .30)/.30; e = np.minimum(np.abs(u-.5), np.abs(v-.5)); d = np.hypot((x % .30)-.15, (y % .30)-.15); return c*np.where((d < .035)[..., None], C(6., 3.0, .8), np.where((e > .455)[..., None], C(1.6, 2.0, 1.5), 1))
    pile('shopcarpet', 2048, 1.2, 15, C(.025, .055, .125), C(.065, .13, .24), C(.75, .75, .7), .0044, .0050, .2, 7, pat=pat)
def wood(name, a, b, seed, S=2048, W=1.2, planks=0, gloss=.34, S2=0):
    """Boards sawn from logs: every board cuts its own log somewhere else, so some show straight grain and some show tall pointed arches"""
    t = T(S, W, seed); x, y = t.grid(); n = planks or 4; pw = W/n; k = np.floor(x/pw); rnd = lambda q: (np.sin(k*q*7.31+q*3.7+seed)*4375.85) % 1
    if planks: off = rnd(1.3)*W; yy = (y+off) % W; row = np.floor(yy/(W/2)*1.0) if planks > 9 else 0*x; L = W/2 if planks > 9 else W; ey = np.minimum(yy % L, L-yy % L)
    else: row = 0*x; ey = 0*x+1
    r2 = lambda q: (np.sin((k*3.1+row*5.7+1)*q*7.31+q*3.7+seed)*4375.85) % 1
    ex = np.minimum(x % pw, pw-x % pw); seam = np.maximum(np.exp(-(ex/.0010)**2), np.exp(-(ey/.0010)**2)) if planks else np.exp(-(ex/.0004)**2)*.25; tone = r2(2.1)
    long1 = t.noise(.8, 2.3, 1.3, 4)-.5; long2 = t.noise(.7, 2.3, 1.5, 4.5)-.5; fine = t.noise(.06, 1.7, 1, 14)-.5
    c0 = (r2(3.3)-.5)*pw*1.5; dep = .012+.11*r2(4.7)**1.5; X = (x % pw)-pw/2-c0+long1*.10; D = np.hypot(X, dep+long2*.16)+fine*.0035; sp = .0050+.0050*r2(5.9); f = (D/sp) % 1; ring = f**2.6*(1-ss(.93, 1., f)); fib = t.noise(.0014, .35, 1, 60); fib2 = t.noise(.005, .6, 1, 45); por = ss(.66, .84, t.noise(.0012, .4, 1, 34))*(.35+.65*(1-f)); bright = t.noise(.03, 1.2, 1, 7)
    v = np.clip(.72-.52*ring+.22*(fib-.5)+.34*(fib2-.5)+.16*(bright-.5)+.62*(tone-.5), 0, 1); c = mix(a, b, v); c = c*(1+.10*(r2(6.1)-.5))[..., None]*np.stack([1+0*x, 1+.05*(r2(7.7)-.5), 1+.12*(r2(8.3)-.5)], -1); c = mix(c, a*.42, por*.55); c = mix(c, a*.18, np.clip(seam*.95, 0, 1)); h = -por*.00010-ring*.00004+fib*.00003-seam*.0010
    t.save(name, c, h, np.clip(gloss+.12*por+.07*ring+.05*(fib2-.5)+.25*seam, .1, .95), 3.2 if name in ('oak', 'walnut') else 1.)
def oak(): wood('oak', C(.255, .135, .055), C(.52, .325, .165), 16)
def walnut(): wood('walnut', C(.060, .026, .013), C(.195, .092, .042), 17, gloss=.28)
def parquet(): wood('parquet', C(.20, .10, .042), C(.44, .25, .115), 18, 2048, 1.6, 16, .30)
def panel(): wood('panel', C(.17, .082, .034), C(.34, .185, .083), 19, 2048, 1.6, 8, .33)
def deck(): wood('deck', C(.16, .125, .095), C(.40, .33, .265), 20, 2048, 1.6, 11, .72)
def tiles(name, S, W, n, a, b, seed, ro, grout=C(.33, .32, .28), g=.0032, dirt=.6, wavy=.0006):
    t = T(S, W, seed); x, y = t.grid(); P = W/n; i = np.floor(x/P); j = np.floor(y/P); ex = np.minimum(x % P, P-x % P); ey = np.minimum(y % P, P-y % P); r = .0035; dx = np.clip(g/2+r-ex, 0, None); dy = np.clip(g/2+r-ey, 0, None); d = np.hypot(dx, dy); T_ = ss(r+.0006, r-.0006, d); rn = np.stack([(np.sin(i*k1+j*k2)*4375.5) % 1 for k1, k2 in ((12.99, 78.23), (39.35, 11.14), (73.16, 52.24))]); tilt = ((x % P)/P-.5)*(rn[1]-.5)+((y % P)/P-.5)*(rn[2]-.5); gr = t.noise(.0018, .5); dn = t.noise(.6, 1.5); fn = t.noise(.02, 1.2); h = np.where(T_ > .5, -np.clip(d, 0, r)**2/(2*r)*.6+tilt*.0011+(t.noise(.03, 1.5)-.5)*wavy, -.0022+gr*.0005); h = t.blur(h, W/S*.8); chip = t.dots(120, lambda n: t.r.uniform(.001, .004, n), lambda n: np.ones(n)) > .3
    c = mix(a, b, rn[0])*(1+.05*(fn-.5))[..., None]; c = mix(c, c*C(.72, .64, .48), ss(.45, .78, dn)*dirt*.7); gc = grout*(.75+.5*gr)[..., None]; gc = mix(gc, gc*C(.42, .36, .24), ss(.35, .7, dn)*dirt); c = mix(gc, c, T_); c = mix(c, grout*.55, chip*T_*.8); t.save(name, c*t.ao(h, .004, 90)[..., None], h, np.clip(np.where(T_ > .5, ro+.22*ss(.45, .8, dn)*dirt+.05*fn, .85), .04, 1))
def whitetile(): tiles('whitetile', 2048, 1.2, 8, C(.60, .635, .60), C(.70, .73, .69), 21, .09)
def smalltile(): tiles('smalltile', 2048, .8, 16, C(.50, .60, .60), C(.66, .73, .71), 22, .10, g=.0028)
def darktile(): tiles('darktile', 2048, 1.2, 8, C(.050, .078, .072), C(.115, .150, .138), 23, .09, C(.06, .065, .06))
def malltile(): tiles('malltile', 2048, 1.6, 4, C(.34, .30, .25), C(.44, .395, .335), 24, .08, C(.16, .14, .115), dirt=.45)
def lino():
    t = T(2048, 1.22, 25); x, y = t.grid(); P = .305; q = (np.floor(x/P)+np.floor(y/P)) % 2; m = t.noise(.03, 1.1, 1, 2.4); m2 = t.noise(.012, .8); s = np.minimum(np.minimum(x % P, P-x % P), np.minimum(y % P, P-y % P)); seam = np.exp(-(s/.0008)**2); g = t.noise(.5, 1.5); scr = t.strokes(500, lambda n: t.r.uniform(.01, .12, n), lambda n: np.full(n, .0009), .4)*.5; c = np.where(q[..., None] > 0, mix(C(.50, .435, .32), C(.62, .56, .44), m), mix(C(.215, .10, .065), C(.30, .155, .10), m)); c = mix(c, c*.72, ss(.6, .75, m2)*.6); c = mix(c, c*C(.60, .50, .36), ss(.45, .8, g)*.7); c = mix(c, C(.08, .06, .045), seam*.8); h = -seam*.0006-scr*.00015+(t.noise(.2, 1.6)-.5)*.0012; t.save('lino', c, h, np.clip(.22+.30*ss(.4, .8, g)+.25*scr+.3*seam, .1, .9))
def concrete():
    t = T(2048, 2.4, 26); a = t.noise(.7, 1.45); b = t.noise(.03, 1.); f = t.noise(.0022, .4); pit = t.dots(5200, lambda n: t.r.gamma(2, .0011, n).clip(.0008, .009), lambda n: t.r.uniform(.4, 1, n)*.0022); cr = np.exp(-((t.noise(.8, 1.4)-.5)/.003)**2)*ss(.58, .7, t.noise(.8, 1.6)); h = f*.0004+(b-.5)*.0012-pit-cr*.002; c = mix(C(.255, .245, .222), C(.43, .415, .38), a*.6+b*.4)*(.92+.16*f)[..., None]; c = mix(c, C(.05, .045, .04), np.clip((pit > .0003)*.6+cr*.9, 0, 1)); t.save('concrete', c, h, np.clip(.78+.2*(b-.5), .3, 1))
def asphalt():
    t = T(2048, 2., 27); h = t.dots(120000, lambda n: t.r.uniform(.0016, .0050, n), lambda n: t.r.uniform(.001, .0036, n)); e = t.noise(.0022, .3); g = t.noise(.8, 1.5); idc = t.noise(.004, .2); cr = np.exp(-((t.noise(.7, 1.35)-.5)/.006)**2)*ss(.52, .62, t.noise(.9, 1.5)); c = mix(C(.030, .030, .032), mix(C(.10, .098, .095), C(.24, .23, .215), idc), ss(.0008, .0026, h))*(.8+.4*g)[..., None]; c = mix(c, C(.012, .012, .012), cr*.9); h = h+e*.0004-cr*.006; t.save('asphalt', c*t.ao(h, .003, 160)[..., None], h, .86)
def brick():
    t = T(2048, 1.72, 28); x, y = t.grid(); bw, bh = .215, t.W/round(t.W/.075); j = np.floor(y/bh); X = x+(j % 2)*bw/2; i = np.floor(X/bw); i = i % round(t.W/bw); w = (t.noise(.01, 1.2)-.5)*.004; ex = np.minimum(X % bw, bw-X % bw)+w; ey = np.minimum(y % bh, bh-y % bh)+w; m = ss(.0042, .0068, np.minimum(ex, ey)); r1 = (np.sin(i*12.99+j*78.2)*4375) % 1; r2 = (np.sin(i*39.3+j*11.1)*4375) % 1; f = t.noise(.0025, .6); g = t.noise(.03, 1.1); pit = t.dots(3000, lambda n: t.r.uniform(.001, .005, n), lambda n: t.r.uniform(.001, .003, n)); h = np.where(m > .5, .006+r2*.0018+(g-.5)*.002+f*.0009-pit, f*.002); h = t.blur(h, .0011); c = mix(mix(C(.155, .048, .030), C(.36, .135, .080), r1), C(.10, .045, .035), (r2 > .82)*.7)*(.78+.44*g)[..., None]*(.86+.28*f)[..., None]; c = mix(C(.36, .33, .285)*(.7+.6*f)[..., None], c, m); t.save('brick', c*t.ao(h, .006, 90)[..., None], h, .9)
def terrazzo():
    t = T(2048, 1.6, 29); r = t.r; col = np.zeros((t.S, t.S, 3), F)+C(.43, .395, .335); pal = [C(.62, .57, .49), C(.19, .13, .09), C(.30, .28, .25), C(.40, .20, .12), C(.72, .69, .63), C(.12, .115, .11)]
    im = Image.new('RGB', (t.S, t.S), tuple(int(255*v) for v in (.43, .395, .335))); d = ImageDraw.Draw(im)
    for k in range(9000):
        x, y = r.random(2)*t.S; R = min(26, r.gamma(2.2, 3.4)+2); n = r.integers(4, 8); a = np.sort(r.random(n)*6.283); q = R*r.uniform(.6, 1.1, n); cc = tuple(int(255*v*r.uniform(.85, 1.1)) for v in pal[r.integers(6)])
        for X in ((x,) if R < x < t.S-R else (x, x-t.S, x+t.S)):
            for Y in ((y,) if R < y < t.S-R else (y, y-t.S, y+t.S)): d.polygon([(X+math.cos(b)*u, Y+math.sin(b)*u) for b, u in zip(a, q)], fill=cc)
    c = np.asarray(im, F)/255; x, y = t.grid(); P = .8; s = np.minimum(np.minimum(x % P, P-x % P), np.minimum(y % P, P-y % P)); br = ss(.0028, .0018, s); g = t.noise(.5, 1.5); c = mix(c, C(.42, .30, .13), br); c = c*(.93+.14*t.noise(.003, .5))[..., None]; c = mix(c, c*C(.74, .66, .52), ss(.45, .8, g)*.6); h = (t.noise(.25, 1.6)-.5)*.0008+br*.0001; t.save('terrazzo', c, h, np.clip(.10+.24*ss(.42, .8, g)+.1*t.noise(.01, 1), .05, .8))
def ground():
    """What lies between the blades of a lawn: soil, thatch and short grass, so lawns stay solid at any distance"""
    t = T(2048, 1.6, 30); n = 150000; r = t.r; m = 16; x = r.random(n)*t.W; y = r.random(n)*t.W; a = r.random(n)*6.283; L = r.uniform(.012, .034, n); z0 = r.random(n)*.012; u = np.linspace(0, 1, m)[None]; k = r.normal(0, .9, n); X = x[:, None]+np.cos(a[:, None]+k[:, None]*u)*L[:, None]*u; Y = y[:, None]+np.sin(a[:, None]+k[:, None]*u)*L[:, None]*u; Z = z0[:, None]+.018*np.sin(u*2.2); id_ = np.broadcast_to(r.random(n)[:, None], X.shape); up = np.broadcast_to(u, X.shape); hs = []
    H, I, U = t.splat(np.concatenate([X.ravel(), X.ravel()+t.p]), np.concatenate([Y.ravel()]*2), np.concatenate([Z.ravel()]*2), np.concatenate([id_.ravel()]*2), np.concatenate([up.ravel()]*2)); hole = np.isnan(H); H = np.nan_to_num(H, nan=0); g = t.noise(.5, 1.5); c = mix(mix(C(.030, .075, .012), C(.135, .235, .042), I), C(.27, .235, .10), (I > .86)*.8)*(.35+.75*U)[..., None]; c = np.where(hole[..., None], C(.045, .032, .018), c); c = c*(.75+.5*g)[..., None]; h = t.blur(H, .0006); t.save('ground', c*t.ao(h, .006, 55)[..., None], h, .85, .6)
def sand():
    t = T(2048, 2.4, 31); wob = t.noise(.6, 1.7); x, y = t.grid(); r = np.sin((y+(wob-.5)*.55)*2*math.pi*round(t.W/.085)/t.W); f = t.noise(.0014, .15); g = t.noise(.25, 1.5); h = r*.0035*(.5+g)+(t.noise(.35, 1.6)-.5)*.035+f*.0008; c = mix(C(.42, .325, .205), C(.64, .53, .37), f*.65+.35*g)*(.93+.07*r)[..., None]; sh = t.dots(60, lambda n: t.r.uniform(.002, .007, n), lambda n: t.r.uniform(.001, .004, n)); c = mix(c, C(.72, .66, .56), (sh > .0005)*.8); t.save('sand', c*t.ao(h, .01, 22)[..., None], h+sh, .92)
def grime():
    """Not a surface: masks laid over the others in big sweeps. Red old water, green runs from above, blue scuffs and dust"""
    t = T(2048, 7.3, 32); a = np.clip(tide(t.noise(1.6, 1.25), .63, .008)+tide(t.noise(.7, 1.25), .70, .008)*.8, 0, 1); b = ss(.56, .80, t.noise(1.5, 1.45, .7, 9)); s = np.clip(ss(.5, .85, t.noise(1.2, 1.2))+t.strokes(900, lambda n: t.r.uniform(.05, .5, n), lambda n: t.r.uniform(.004, .012, n), .7)*.5, 0, 1); Image.fromarray((np.stack([a, b, s], -1)*255).astype(np.uint8)).save(f'{OUT}/grime_c.webp', quality=86); print('grime', flush=True)
def lamp():
    """The light panel as you see it from below: prismatic acrylic over two pairs of tubes, dust and dead flies lying on top. 1.22 x .61 m on a 2:1 picture. Colour is brightness"""
    S = 2048; x = (np.arange(S)+.5)/S*1.22; y = (np.arange(S)+.5)/S*.61; X, Y = np.meshgrid(x, y); t = T(S, 1.22, 33); E = np.zeros((S, S), F)+.62
    for c in (.105, .235, .375, .505): e = np.abs(Y-c); ends = ss(.02, .10, X)*ss(.02, .10, 1.22-X); E += (np.exp(-(e/.030)**2)*.20+np.exp(-(e/.075)**2)*.18)*(.35+.65*ends)*(1 if c != .375 else .90)
    p = .0048; u = (X/p) % 1-.5; v = (Y/p) % 1-.5; fx = np.where(np.abs(u) > np.abs(v), np.sign(u), 0); fy = np.where(np.abs(u) > np.abs(v), 0, np.sign(v)); E = E*(1+.10*fy+.06*fx-.22*(np.maximum(np.abs(u), np.abs(v)) > .43)); g = t.noise(.25, 1.5); E *= 1-.16*ss(.45, .85, g); r = t.r; c = np.stack([E, E*.99, E*.93], -1); im = Image.fromarray((np.clip(c, 0, 1.35)/1.35*255).astype(np.uint8)); d = ImageDraw.Draw(im, 'RGBA')
    for k in range(2):
        x0, y0 = r.random()*S, (r.random()**.6 if r.random() < .5 else 1-r.random()**.6)*S; a = r.random()*6.28; L = r.uniform(4, 11)
        for s in (-1, 1): d.ellipse((x0+math.cos(a+s*.6)*L*.6-L*.5, y0+2*math.sin(a+s*.6)*L*.6-L*.9, x0+math.cos(a+s*.6)*L*.6+L*.5, y0+2*math.sin(a+s*.6)*L*.6+L*.9), fill=(60, 45, 20, 70))
        for q in range(5): X0 = x0+math.cos(a)*(q-2)*L*.33; Y0 = y0+2*math.sin(a)*(q-2)*L*.33; d.ellipse((X0-L*.28, Y0-L*.56, X0+L*.28, Y0+L*.56), fill=(30, 20, 8, 190))
    im.save(f'{OUT}/lamp_c.webp', quality=90); n = np.stack([fx*.42*.5+.5, fy*.42*.5+.5, np.full((S, S), .25)], -1); Image.fromarray((n*255).astype(np.uint8)).save(f'{OUT}/lamp_n.webp', quality=88); print('lamp', flush=True)
def fabric():
    t = T(2048, .5, 34); x, y = t.grid(); n = 170; a = np.sin(math.pi*n*x/t.W); b = np.sin(math.pi*n*y/t.W); up = ((np.floor(x*n/t.W)+np.floor(y*n/t.W)) % 2); warp = np.abs(a)**.6*np.where(up > 0, 1, .4); weft = np.abs(b)**.6*np.where(up > 0, .4, 1); h = np.maximum(warp, weft)*.0005; tw = t.noise(.0009, .3); fuzz = t.strokes(5000, lambda n: t.r.uniform(.002, .008, n), lambda n: np.full(n, .0002), 2.5); h = h+tw*.00012+fuzz*.0003; g = t.noise(.12, 1.4); v = np.clip(.40+.42*np.maximum(warp, weft)+.25*(tw-.5)+.12*fuzz+.18*(g-.5), 0, 1); t.save('fabric', np.stack([v]*3, -1)*t.ao(h, .0012, 900)[..., None], h, .93)
def leather():
    t = T(2048, .5, 35); r = t.r; n = 9000; p = r.random((n, 2))*t.S; g = np.full((t.S, t.S), 1e9, F); g2 = g.copy(); m = 46; oy, ox = np.mgrid[-m:m+1:1, -m:m+1:1]
    for q in p:
        i = (int(q[1])+oy) % t.S; j = (int(q[0])+ox) % t.S; d = np.hypot(ox+int(q[0])-q[0], oy+int(q[1])-q[1]).astype(F); a, b = g[i, j], g2[i, j]; g2[i, j] = np.where(d < a, a, np.minimum(b, d)); g[i, j] = np.minimum(a, d)
    e = np.clip((g2-g)/7, 0, 1); h = t.blur(e**.5, .0002)*.00055+t.noise(.0012, .5)*.0001; cr = t.noise(.05, 1.4, 1, 3); w = ss(.5, .8, t.noise(.15, 1.5)); v = np.clip(.42+.42*e+.16*(cr-.5)+.20*w, 0, 1); t.save('leather', np.stack([v]*3, -1), h+(cr-.5)*.002, np.clip(.36+.20*(1-e)+.14*w, .2, .8))
def metal():
    t = T(2048, .8, 36); br = t.noise(.05, .9, 1, .02); g = t.noise(.2, 1.4); ru = ss(.66, .76, t.noise(.10, 1.2)); scr = t.strokes(700, lambda n: t.r.uniform(.005, .08, n), lambda n: np.full(n, .0004), .3)*.7; v = np.clip(.72+.12*(br-.5)-.25*ss(.5, .8, g)+.2*scr, 0, 1); c = mix(np.stack([v]*3, -1), C(.23, .105, .045)*(.6+.8*t.noise(.004, .6))[..., None], ru*.9); h = -scr*.0001+ru*t.noise(.003, .8)*.0007; t.save('metal', c, h, np.clip(.30+.18*(br-.5)+.25*ss(.5, .8, g)+.45*ru, .08, 1))
# ---- what things are made of ----
def plastic():
    t = T(2048, .24, 50); g = t.noise(.0009, .5); sm = t.noise(.05, 1.2); sc = t.strokes(900, lambda n: t.r.uniform(.003, .05, n), lambda n: np.full(n, .00016), .5)*.55; sc = np.maximum(sc, t.strokes(60, lambda n: t.r.uniform(.004, .03, n), lambda n: np.full(n, .0005), .8)); v = .745+.03*(g-.5)+.05*(sm-.5)+.07*sc
    t.save('plastic', np.stack([v]*3, -1), g*.000028-sc*.00004+(t.noise(.02, 1.)-.5)*.00006, np.clip(.34+.18*(sm-.5)+.10*(g-.5)+.22*sc, .1, .9))
def enamel():
    t = T(2048, .4, 51); p = t.noise(.0045, 1.4); sm = t.noise(.07, 1.2); ch = t.dots(15, lambda n: t.r.gamma(1.6, .0012, n).clip(.0008, .0048), lambda n: np.ones(n), 2); ch = ss(.42, .50, ch*.75+(t.noise(.0035, 1.1)-.5)*1.7*(ch > 0)+(t.noise(.0012, 1.6)-.5)*.10*(ch > 0)); hal = np.clip(t.blur(ch, .0022)*1.7, 0, 1); sc = t.strokes(420, lambda n: t.r.uniform(.004, .07, n), lambda n: np.full(n, .00022), .4)*.5
    c = np.stack([.755+.03*(sm-.5)+.05*sc]*3, -1); c = mix(c, c*C(.86, .66, .46), hal*.75); c = mix(c, mix(C(.035, .030, .028), C(.17, .07, .03), t.noise(.0015, .7)), ch); t.save('enamel', c, (p-.5)*.00010-ch*.00022-sc*.00003, np.clip(.17+.10*(sm-.5)+.2*sc+.55*ch+.12*hal, .06, .95))
def chrome():
    t = T(2048, .3, 52); sm = t.noise(.04, 1.2); sc = t.strokes(2600, lambda n: t.r.uniform(.002, .03, n), lambda n: np.full(n, .00015), .9)*.5; pit = ss(.3, .7, t.dots(170, lambda n: t.r.gamma(1.3, .00012, n).clip(.0001, .0005), lambda n: np.ones(n))); dr = t.dots(26, lambda n: t.r.uniform(.0015, .005, n), lambda n: np.ones(n)); ring = np.exp(-((dr-.45)/.13)**2)*.35
    c = np.stack([.80+.03*(sm-.5)-.05*ring]*3, -1); c = mix(c, C(.16, .10, .065), pit*.85); t.save('chrome', c, -sc*.000035-pit*.00012, np.clip(.085+.13*np.clip(sm-.35, 0, 1)+.16*sc+.16*ring+.6*pit, .03, .95))
def glaze():
    t = T(2048, .3, 53); sm = t.noise(.05, 1.2); wv = t.noise(.03, 2.); sp = ss(.4, .7, t.dots(260, lambda n: t.r.gamma(1.3, .00012, n).clip(.0001, .0005), lambda n: np.ones(n))); cz = np.exp(-((t.noise(.016, 1.6)-.5)/.0045)**2)*ss(.5, .66, t.noise(.06, 1.2)); c = np.stack([.775+.02*(sm-.5)]*3, -1); c = mix(c, c*C(.52, .40, .27), sp*.45); c = mix(c, c*C(.72, .62, .48), cz*.55)
    t.save('glaze', c, (wv-.5)*.00022-cz*.00002, np.clip(.07+.10*np.clip(sm-.4, 0, 1)+.25*sp, .04, .8))
def card():
    t = T(2048, .5, 54); x, y = t.grid(); n = 78; fl = .5+.5*np.sin(2*math.pi*n*y/t.W+(t.noise(.05, 1.4)-.5)*1.5); a = t.strokes(9000, lambda n: t.r.uniform(.001, .006, n), lambda n: np.full(n, .00028), 1.2); b = t.strokes(2600, lambda n: t.r.uniform(.001, .005, n), lambda n: np.full(n, .0004), 1.2); g = t.noise(.06, 1.1); f = t.noise(.0012, .5)
    c = mix(C(.40, .265, .150), C(.55, .395, .245), .35+.35*(g-.5)+.35*(f-.5)+.12*fl); c = mix(c, c*1.22, a*.35); c = mix(c, c*.62, b*.45); c = mix(c, c*.4, ss(.6, .8, t.dots(500, lambda n: t.r.uniform(.0002, .0009, n), lambda n: np.ones(n)))*.6); t.save('card', c, fl*.00016+f*.00005+a*.00003, np.clip(.86+.1*(f-.5), .5, 1))
def weave():
    t = T(2048, .2, 55); x, y = t.grid(); n = 132; wob = (t.noise(.012, 1.2)-.5)*.0006; X = x+wob; Y = y+(t.noise(.012, 1.2)-.5)*.0006; a = np.abs(np.sin(math.pi*n*X/t.W)); b = np.abs(np.sin(math.pi*n*Y/t.W)); i, j = np.floor(X*n/t.W) % n, np.floor(Y*n/t.W) % n; up = (i+j) % 2; ri = ((np.sin(i*17.3+3)*4375.8) % 1)-.5; rj = ((np.sin(j*23.9+7)*4375.8) % 1)-.5
    wa = a**.7*np.where(up > 0, 1, .35)*(1+.25*ri); we = b**.7*np.where(up > 0, .35, 1)*(1+.25*rj); h = np.maximum(wa, we); tw = t.noise(.0005, .2); fz = t.strokes(7000, lambda n: t.r.uniform(.001, .005, n), lambda n: np.full(n, .00012), 2.5); v = np.clip(.40+.34*h+.22*(tw-.5)+.16*np.where(wa > we, ri, rj)+.16*fz, 0, 1); H = h*.00042+tw*.00006+fz*.00022; t.save('weave', np.stack([v]*3, -1)*t.ao(H, .0008, 1100)[..., None], H, .93)
def blank():
    t = T(2048, .3, 56); f = t.noise(.0011, .5); a = t.strokes(6000, lambda n: t.r.uniform(.0008, .004, n), lambda n: np.full(n, .00018), 1.6); g = t.noise(.06, 1.2); c = mix(C(.72, .69, .60), C(.80, .775, .70), .5+.8*(g-.5)+.4*(f-.5))*(1-.05*a)[..., None]; t.save('paper', c, f*.00004+a*.00002+(t.noise(.03, 1.8)-.5)*.0005, np.clip(.82+.1*(f-.5), .5, 1))
def castiron():
    t = T(2048, .25, 57); g = t.noise(.0016, .9); m = t.noise(.03, 1.2); pit = t.dots(1500, lambda n: t.r.gamma(1.5, .0004, n).clip(.0003, .002), lambda n: t.r.uniform(.3, 1, n)); ru = ss(.68, .8, t.noise(.02, 1.)); v = .72+.18*(g-.5)+.10*(m-.5)-.2*pit; c = mix(np.stack([v]*3, -1), C(1, .48, .22)*.8, ru*.55); t.save('castiron', c, g*.00026-pit*.0003, np.clip(.52+.2*(m-.5)+.2*ru, .2, .95))
ALL = [plastic, enamel, chrome, glaze, card, weave, blank, castiron, yellowA, yellowB, hotel, plaster, ceiltile, carpet, floral, nursery, office, popcorn, redcarpet, browncarpet, officecarpet, hallcarpet, shopcarpet, oak, walnut, parquet, panel, deck, whitetile, smalltile, darktile, malltile, lino, concrete, asphalt, brick, terrazzo, ground, sand, grime, lamp, fabric, leather, metal]
def run(i): 
    global CLEAN, tide; CLEAN = ALL[i].__name__ not in ('grime', 'ground', 'sand', 'concrete', 'asphalt', 'brick', 'oak', 'walnut', 'parquet', 'panel', 'deck', 'lamp')
    if ALL[i].__name__ != 'grime': tide = lambda n, lvl, w=.012: np.zeros_like(n)
    try: ALL[i]()
    except Exception:
        import traceback; print('FAILED', ALL[i].__name__, traceback.format_exc()[-500:], flush=True)
if __name__ == '__main__':
    want = sys.argv[1:]; os.makedirs(OUT, exist_ok=True); L = [i for i, f in enumerate(ALL) if not want or f.__name__ in want]
    with ProcessPoolExecutor(min(6, len(L))) as ex: list(ex.map(run, L))
