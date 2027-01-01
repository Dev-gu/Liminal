# Builds every piece of furniture and scenery. Run: blender -b --factory-startup --python blender/props.py [-- name name ...]
import sys, os, re; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import numpy as np
P = Pack(); want = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []; NEWER = {n for f in ('props5.py', 'props6.py') for n in re.findall(r'^def (\w+)\(\):', open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f), encoding='utf8').read(), re.M)}; LAST = False  # remade in props5.py and props6.py
GONE = {'houseA', 'houseB', 'houseC', 'cloud0', 'cloud1', 'cloud2', 'palm', 'swing', 'bars', 'streetlamp', 'fence', 'bush'}  # belonged to the outdoor places the game no longer has
def model(tris=9000, **extra):
    def deco(f):
        if f.__name__ in GONE or want and f.__name__ not in want or not LAST and f.__name__ in NEWER: return f
        wipe(); f(); o = join(f.__name__); reduce(o, tris); mod(o, 'WEIGHTED_NORMAL', False, keep_sharp=True, weight=70); P.add(f.__name__, o, extra); os.environ.get('SHOT') and shot(o, os.path.join(os.environ['SHOT'], f.__name__+'.png')); return f
    return deco
R = random.Random(4)
def legs(x, y, h, m, r=.022, top=0, turned=False, taper=.6):
    for a in (-1, 1):
        for b in (-1, 1):
            if turned: lathe('leg', [(r*.55, 0), (r*.8, .01), (r*.6, h*.12), (r*1.1, h*.45), (r*.7, h*.62), (r*1.15, h*.68), (r*.75, h*.74), (r*1.15, h*.82), (r*1.15, h)], m, 14, (a*x, b*y, top))
            else: box('leg', (a*x-r, b*y-r, top), (a*x+r, b*y+r, top+h), m, .003, 1, taper)

@model(15000)
def chesterfield():
    W, D = 2.05, .92; m = 'leather'
    box('base', (-W/2+.09, -D/2+.08, .13), (W/2-.09, D/2-.06, .30), m, .03, 3)
    for i in range(3): cushion('seat', (-.56+i*.56, -.10, .40), (.55, .60, .19), m, .30, .007, 7, i)
    tuft = [(x, y) for j, y in enumerate((-.13, .0, .13)) for x in np.arange(-.80+(j % 2)*.1, .82, .2)]
    cushion('back', (0, .33, .585), (1.78, .46, .20), m, .16, .005, 15, 9, (math.radians(82), 0, 0), tuft, .85)
    tube('rollback', [(-.98, .37, .80), (-.5, .385, .815), (0, .39, .82), (.5, .385, .815), (.98, .37, .80)], .085, m, 6)
    for s in (-1, 1):
        cushion('armin', (s*.90, -.03, .47), (.72, .46, .17), m, .12, .004, 7, 11+s, Matrix.Rotation(math.pi/2, 4, 'Z') @ Matrix.Rotation(math.radians(90), 4, 'X'), [(x, y) for j, y in enumerate((-.09, .07)) for x in np.arange(-.24+(j % 2)*.1, .3, .2)], .85)
        tube('roll', [(s*.955, -.44, .69), (s*.96, -.2, .70), (s*.965, .1, .715), (s*.97, .38, .80)], .082, m, 6)
        lathe('scroll', [(.001, .012), (.02, .012), (.045, .006), (.078, .008), (.084, 0), (.084, -.03)], m, 24); o = bpy.context.scene.objects[-1]; o.matrix_world = Matrix.Translation((s*.955, -.435, .69)) @ Matrix.Rotation(math.pi/2, 4, 'X')
        for z in np.arange(.2, .62, .05): lathe('nail', [(.001, .004), (.005, .003), (.007, 0)], 'brass', 8); bpy.context.scene.objects[-1].matrix_world = Matrix.Translation((s*(.955+.07), -.40, z)) @ Matrix.Rotation(math.pi/2, 4, 'X')
    legs(.86, .34, .14, 'woodDark', .032, 0, True)

@model(12000)
def couch():
    m = 'fabricA'; box('base', (-.98, -.42, .10), (.98, .42, .27), m, .025, 3)
    for i in range(3):
        c = (-.565+i*.565, -.07, .37); cushion('seat', c, (.56, .70, .20), m, .42, .009, 7, i+20); piping('pipe', c, (.56, .70, .2), m, .005, .055)
        cushion('back', (-.565+i*.565, .27, .66), (.56, .46, .20), m, .55, .012, 7, i+30, (math.radians(76+i*2), 0, 0))
    box('spine', (-.98, .30, .2), (.98, .46, .80), m, .05, 4)
    for s in (-1, 1): box('arm', (min(s*.86, s*1.06), -.44, .10), (max(s*.86, s*1.06), .46, .62), m, .055, 5)
    for i in range(16): x = -.95+i*1.9/15; box('skirt', (x-.062, -.432+.004*(i % 2), .0), (x+.062, -.42+.004*(i % 2), .13), m, .003, 1)

@model(9000)
def armchair():
    m = 'fabricB'; box('base', (-.36, -.38, .14), (.36, .36, .28), m, .025, 3); cushion('seat', (0, -.05, .40), (.56, .64, .21), m, .45, .01, 8, 3); piping('p', (0, -.05, .40), (.56, .64, .2), m, .005, .05)
    cushion('back', (0, .27, .72), (.62, .62, .20), m, .30, .008, 8, 5, (math.radians(78), 0, 0)); box('spine', (-.36, .28, .2), (.36, .42, .92), m, .05, 4)
    for s in (-1, 1):
        box('arm', (min(s*.29, s*.42), -.40, .14), (max(s*.29, s*.42), .36, .56), m, .05, 4); cushion('wing', (s*.345, .20, .78), (.30, .36, .11), m, .3, .004, 5, 8+s, (0, math.pi/2, 0)); 
    legs(.32, .32, .15, 'woodDark', .024)

@model(8000)
def waiting():  # the wooden-armed waiting room chair
    w, m = 'woodLight', 'vinyl'
    for s in (-1, 1):
        tube('arm', [(s*.31, -.34, .0), (s*.305, -.32, .3), (s*.30, -.30, .60), (s*.30, -.22, .655), (s*.30, .1, .64), (s*.30, .30, .60)], .021, w, 4); tube('hind', [(s*.31, .33, 0), (s*.30, .27, .35), (s*.285, .34, .86)], .021, w, 4); tube('rail', [(s*.305, -.31, .27), (s*.30, .28, .27)], .016, w, 3)
    tube('x', [(-.30, -.29, .33), (.30, -.29, .33)], .017, w, 3); tube('x', [(-.30, .25, .31), (.30, .25, .31)], .017, w, 3)
    cushion('seat', (0, -.04, .42), (.55, .56, .11), m, .35, .005, 7, 2, (math.radians(-4), 0, 0)); cushion('back', (0, .27, .71), (.55, .36, .09), m, .35, .005, 7, 6, (math.radians(80), 0, 0))

@model(7000)
def dinerchair():
    w = 'woodDark'; cushion('seat', (0, 0, .465), (.43, .42, .05), 'fabricB', .5, .003, 6, 1); box('frame', (-.215, -.21, .40), (.215, .21, .45), w, .006, 2); legs(.19, .185, .40, w, .021)
    for s in (-1, 1): tube('post', [(s*.195, .19, .3), (s*.195, .215, .7), (s*.18, .27, 1.02)], .018, w, 3)
    box('top', (-.20, .235, .92), (.20, .262, 1.03), w, .012, 3); box('mid', (-.19, .205, .55), (.19, .222, .59), w, .005, 2)
    for i in range(5): x = -.13+i*.065; tube('slat', [(x, .212, .58), (x*1.03, .222, .75), (x*1.05, .25, .93)], .0085, w, 2)

@model(9000)
def officechair():
    m, k = 'fabricC', 'plasticK'; cushion('seat', (0, -.02, .48), (.50, .48, .09), m, .35, .004, 7, 3); cushion('back', (0, .25, .80), (.46, .50, .07), m, .3, .004, 7, 4, (math.radians(83), 0, 0)); tube('spine', [(0, .16, .42), (0, .33, .46), (0, .335, .8)], .02, k, 3)
    cyl('gas', (0, 0, .30), .025, .30, 'steel'); cyl('hub', (0, 0, .13), .045, .1, k, 20, None, .006)
    for i in range(5):
        a = i*2*math.pi/5+.3; c, s = math.cos(a), math.sin(a); tube('leg', [(0, 0, .15), (c*.16, s*.16, .125), (c*.30, s*.30, .075)], .02, k, 2); cyl('wheel', (c*.30, s*.30, .03), .03, .045, k, 14, None, .006, 'x')
    for s in (-1, 1): tube('arm', [(s*.2, .05, .44), (s*.29, .05, .46), (s*.30, .04, .66)], .013, k, 2); box('pad', (s*.30-.03, -.13, .66), (s*.30+.03, .14, .69), k, .012, 3)

@model(5200)
def wicker():
    m = 'wicker'
    def shell(u, v):  # u around the back, v up
        a = (u-.5)*math.radians(230); r = .32+.05*v; return (math.sin(a)*r, math.cos(a)*r*.95-.02, .30+v*(.16+.36*math.cos(a/1.35)**2))
    for i in range(27): u = i/26; tube('w', [shell(u, v) for v in np.linspace(0, 1, 5)], .0055, m, 0)
    for j in range(8): tube('h', [tuple(np.array(shell(u, j/7))+(.004*math.sin(u*160), 0, 0)) for u in np.linspace(0, 1, 24)], .006 if j < 7 else .019, m, 1)
    lathe('seat', [(.001, .33), (.2, .33), (.32, .30), (.33, .27)], m, 30); cushion('pad', (0, -.03, .37), (.52, .52, .10), 'canvas', .4, .006, 6, 2); lathe('foot', [(.27, .0), (.28, .03), (.24, .16), (.30, .28)], m, 30)

@model(5000)
def nightstand():
    w = 'woodLight'; box('case', (-.26, -.21, .10), (.26, .21, .50), w, .004); box('top', (-.285, -.235, .50), (.285, .225, .528), w, .008, 3); legs(.235, .185, .10, w, .024)
    box('drawer', (-.235, -.226, .345), (.235, -.20, .485), w, .006, 2); lathe('knob', [(.001, .03), (.014, .027), (.017, .02), (.009, .012), (.008, 0)], 'brass', 16); bpy.context.scene.objects[-1].matrix_world = Matrix.Translation((0, -.224, .415)) @ Matrix.Rotation(math.pi/2, 4, 'X')
    box('door', (-.235, -.224, .125), (.235, -.20, .33), w, .006, 2)

@model(6000)
def dresser():
    w = 'woodDark'; box('case', (-.62, -.23, .10), (.62, .23, .86), w, .005); box('top', (-.655, -.262, .86), (.655, .245, .893), w, .011, 3); box('foot', (-.60, -.215, 0), (.60, .215, .10), w, .004)
    for j in range(4):
        for s in (-1, 1):
            z = .125+j*.183; box('d', (s*.305-.29, -.249, z), (s*.305+.29, -.22, z+.168), w, .008, 2)
            for h in (-.12, .12): tube('pull', [(s*.305+h-.035, -.247, z+.092), (s*.305+h-.03, -.268, z+.08), (s*.305+h+.03, -.268, z+.08), (s*.305+h+.035, -.247, z+.092)], .0042, 'brass', 2)

@model(16000)
def bookcase():
    w = 'woodDark'; H, W = 2.05, 1.0
    for s in (-1, 1): box('side', (s*W/2-.014, -.15, 0), (s*W/2+.014, .15, H), w, .003, 1)
    box('back', (-W/2, .135, 0), (W/2, .15, H), w, 0); box('top', (-W/2-.025, -.165, H), (W/2+.025, .155, H+.035), w, .008, 2)
    r = random.Random(3)
    for j in range(6):
        z = .08+j*.33; box('shelf', (-W/2+.012, -.145, z-.022), (W/2-.012, .14, z), w, .002, 1)
        if j == 5: break
        x = -W/2+.025
        while x < W/2-.05:
            if r.random() < .10: x += r.uniform(.05, .16); continue
            t, h, d = r.uniform(.016, .048), r.uniform(.19, .285), r.uniform(.14, .2); lean = r.uniform(-.10, .10) if r.random() < .12 else 0
            if x+t > W/2-.02: break
            o = box('book', (0, 0, 0), (t, d, h), 'book%d' % r.randrange(5), .0025, 1); o.matrix_world = Matrix.Translation((x, -.12+r.uniform(0, .015), z)) @ Matrix.Rotation(lean, 4, 'Y'); p = box('pages', (0, 0, 0), (t-.006, d-.004, h-.008), 'paper', 0); p.matrix_world = o.matrix_world @ Matrix.Translation((.003, .006, .0065)); x += t+.0015+abs(lean)*.12

@model(5000)
def shelf():  # shop shelf, empty
    w = 'woodLight'; H = 1.75
    for s in (-1, 1): box('side', (s*.6-.018, -.22, 0), (s*.6+.018, .22, H), w, .004, 1)
    box('back', (-.6, -.008, 0), (.6, .008, H), w, 0); box('kick', (-.6, -.20, 0), (.6, .20, .10), w, .003, 1)
    for j in range(5):
        z = .13+j*.37
        for s in (-1, 1): o = box('sh', (-.583, 0, 0), (.583, .205, .02), w, .003, 1); o.matrix_world = Matrix.Translation((0, 0, z)) @ Matrix.Rotation(0 if s > 0 else math.pi, 4, 'Z') @ Matrix.Rotation(math.radians(6), 4, 'X')
    box('top', (-.63, -.235, H), (.63, .235, H+.03), w, .008, 2)

@model(3500)
def coffeetable():
    w = 'woodDark'; box('top', (-.55, -.30, .40), (.55, .30, .432), w, .010, 3); box('apron', (-.50, -.25, .33), (.50, .25, .40), w, .004); legs(.48, .23, .40, w, .026, 0, True); box('low', (-.47, -.22, .12), (.47, .22, .138), w, .004)

@model(4500)
def desk():
    w = 'laminate'; box('top', (-.75, -.36, .715), (.75, .36, .745), w, .004, 2)
    for s in (-1, 1):
        box('ped', (s*.54-.19, -.32, .02), (s*.54+.19, .33, .715), 'steelG', .006, 2)
        for j in range(3): z = .05+j*.215; box('dr', (s*.54-.178, -.338, z), (s*.54+.178, -.315, z+.2), 'steelG', .006, 2); box('grip', (s*.54-.06, -.350, z+.155), (s*.54+.06, -.336, z+.17), 'steel', .003, 1)
    box('modesty', (-.35, .28, .25), (.35, .30, .715), 'steelG', .002, 1)

@model(3500)
def cabinet():
    m = 'steelG'; box('case', (-.23, -.30, .03), (.23, .30, 1.32), m, .008, 3); box('kick', (-.21, -.28, 0), (.21, .28, .03), 'plasticK', 0)
    for j in range(4): z = .06+j*.315; box('d', (-.212, -.322, z), (.212, -.295, z+.295), m, .008, 2); box('h', (-.055, -.336, z+.195), (.055, -.318, z+.225), 'steel', .005, 2); box('l', (-.04, -.326, z+.24), (.04, -.32, z+.275), 'paper', .001, 1)

@model(12000)
def bed():
    w = 'woodDark'; box('rail', (-.72, -1.0, .18), (.72, 1.0, .30), w, .008, 2); cushion('mat', (0, 0, .42), (1.40, 1.98, .24), 'canvas', .06, .006, 10, 1, None, None, .92); o = cushion('quilt', (0, -.28, .49), (1.56, 1.52, .15), 'fabricC', .1, .020, 15, 4, None, None, .9)
    for s in (-1, 1): cushion('pillow', (s*.34, .74, .60), (.64, .42, .17), 'linen', .75, .012, 8, 6+s, (math.radians(10), 0, s*.06)); box('post', (s*.72-.035, .97, 0), (s*.72+.035, 1.04, 1.05), w, .01, 3); box('postf', (s*.72-.035, -1.04, 0), (s*.72+.035, -.97, .5), w, .01, 3)
    box('head', (-.70, .985, .35), (.70, 1.02, .98), w, .012, 3); box('foot', (-.70, -1.02, .16), (.70, -.985, .44), w, .012, 3)

@model(5000, light=[[0, 0, .43]])
def tablelamp():
    lathe('body', [(.001, 0), (.085, 0), (.088, .012), (.05, .025), (.032, .05), (.062, .11), (.075, .16), (.05, .22), (.02, .255), (.016, .30), (.001, .30)], 'ceramic', 36); cyl('stem', (0, 0, .33), .006, .1, 'brass', 10); lathe('shade', [(.17, .30), (.172, .302), (.105, .52), (.103, .52)], 'shade', 44); lathe('rim', [(.171, .297), (.175, .30), (.171, .306)], 'brass', 44)

@model(5000)
def floorlamp():
    lathe('b', [(.001, .03), (.05, .03), (.13, .018), (.14, .008), (.14, 0)], 'brass', 40); tube('stem', [(0, 0, .02), (0, 0, 1.45)], .011, 'brass', 3, False); lathe('kn', [(.012, .7), (.022, .72), (.012, .74)], 'brass', 16); lathe('shade', [(.235, 1.28), (.237, 1.282), (.15, 1.58), (.148, 1.58)], 'shade', 48)

@model(8000)
def oldtv():
    k = 'woodDark'; box('case', (-.36, -.22, .10), (.36, .22, .62), k, .016, 3); box('bez', (-.335, -.235, .135), (.19, -.215, .59), 'plasticK', .012, 3); n = 14
    bm = bmesh.new(); vs = [[bm.verts.new((-.0725+(i/n-.5)*.46, -.237-.022*(1-(2*i/n-1)**2)*(1-(2*j/n-1)**2), .3625+(j/n-.5)*.375)) for i in range(n+1)] for j in range(n+1)]
    for j in range(n):
        for i in range(n): bm.faces.new((vs[j][i], vs[j][i+1], vs[j+1][i+1], vs[j+1][i]))
    me = bpy.data.meshes.new('scr'); bm.to_mesh(me); bm.free(); smooth(obj('scr', me, 'screen'), 80)
    for z in (.50, .40): cyl('dial', (.27, -.23, z), .032, .03, 'plasticK', 24, None, .004, 'y'); cyl('cap', (.27, -.246, z), .02, .012, 'steel', 20, None, .003, 'y')
    for i in range(7): box('sl', (.215, -.226, .15+i*.022), (.325, -.219, .158+i*.022), 'plasticK', 0)
    legs(.30, .17, .11, k, .018); tube('a', [(-.02, .05, .62), (-.24, .08, 1.0)], .003, 'steel', 1, False); tube('a', [(.02, .05, .62), (.22, .06, 1.03)], .003, 'steel', 1, False)

@model(5000)
def fan():  # ceiling fan, hangs down from z=0
    lathe('rose', [(.001, 0), (.065, 0), (.06, -.03), (.015, -.045)], 'brass', 28); tube('rod', [(0, 0, -.03), (0, 0, -.22)], .012, 'brass', 3, False); lathe('mot', [(.02, -.20), (.09, -.21), (.12, -.235), (.12, -.275), (.08, -.30), (.05, -.31), (.045, -.33), (.001, -.335)], 'brass', 36)
    for i in range(5):
        o = box('blade', (.15, -.065, -.006), (.63, .065, .003), 'woodDark', .012, 2); a = i*2*math.pi/5; o.matrix_world = Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((0, 0, -.265)) @ Matrix.Rotation(math.radians(11), 4, 'X'); t = box('iron', (.09, -.018, -.271), (.20, .018, -.263), 'brass', .003, 1); t.matrix_world = Matrix.Rotation(a, 4, 'Z')

@model(3500)
def sconce():  # wall lamp, wall at y=0
    lathe('pl', [(.001, .012), (.04, .012), (.05, 0)], 'brass', 24); bpy.context.scene.objects[-1].matrix_world = Matrix.Rotation(math.pi/2, 4, 'X'); tube('arm', [(0, -.01, 0), (0, -.09, -.03), (0, -.12, .02), (0, -.12, .05)], .007, 'brass', 3); lathe('sh', [(.085, .03), (.086, .032), (.05, .16), (.048, .16)], 'shade', 30, (0, -.12, 0))

@model(3000)
def picture():  # empty dark painting in a gilt frame, wall at y=0
    for a, b, c, d in ((-.33, -.25, .33, -.20), (-.33, .20, .33, .25), (-.33, -.20, -.28, .20), (.28, -.20, .33, .20)): box('f', (a, -.035, b), (c, 0, d), 'brass', .012, 3)
    box('cv', (-.285, -.012, -.205), (.285, -.004, .205), 'painting', 0)

@model(9000)
def payphone():
    box('box', (-.13, -.12, 1.05), (.13, 0, 1.62), 'steelG', .012, 3); box('face', (-.105, -.128, 1.30), (.105, -.118, 1.58), 'plasticK', .006, 2)
    for j in range(4):
        for i in range(3): box('key', (-.045+i*.036, -.136, 1.345+j*.034), (-.019+i*.036, -.126, 1.369+j*.034), 'steel', .003, 1)
    tube('hand', [(-.165, -.12, 1.55), (-.17, -.15, 1.48), (-.17, -.15, 1.38), (-.165, -.12, 1.31)], .017, 'plasticK', 4); tube('cord', [(-.165+.012*math.cos(i*1.3), -.10+.012*math.sin(i*1.3), 1.30-.42*math.sin(i/80*math.pi)) if 0 else (-.165+.17*i/80+.011*math.cos(i*1.6), -.13+.011*math.sin(i*1.6), 1.29-.38*math.sin(i/80*math.pi)) for i in range(81)], .0045, 'steel', 1)
    box('tray', (-.05, -.14, 1.10), (.05, -.115, 1.16), 'steel', .005, 2); cyl('post', (0, -.05, .52), .035, 1.05, 'steel', 20); cyl('foot', (0, -.05, .012), .14, .024, 'steel', 28)

@model(6000)
def plant():
    lathe('pot', [(.001, 0), (.11, 0), (.15, .24), (.165, .24), (.168, .28), (.148, .28), (.14, .25), (.001, .25)], 'clay', 36); r = random.Random(2)
    for i in range(26):
        a = i*2.4+r.uniform(-.3, .3); L = r.uniform(.5, .95); up = r.uniform(.5, 1.0); bm = bmesh.new(); N = 9; row = []
        for k in range(N+1):
            t = k/N; x = L*.62*t**1.3; z = .25+up*(1.05*t-.62*t*t*(1.4-up*.5)); w = .036*math.sin(math.pi*min(1, t*.93+.07))**.8+.002; row.append([bm.verts.new((x*math.cos(a)-s*w*math.sin(a), x*math.sin(a)+s*w*math.cos(a), z+.012*abs(s))) for s in (-1, 0, 1)])
        for p, q in zip(row, row[1:]):
            for s in (0, 1): bm.faces.new((p[s], p[s+1], q[s+1], q[s]))
        me = bpy.data.meshes.new('leaf'); bm.to_mesh(me); bm.free(); smooth(obj('leaf', me, 'houseleaf'), 80)

@model(9000)
def officechair():
    m, k = 'fabricC', 'plasticK'; cushion('seat', (0, -.02, .48), (.50, .48, .09), m, .35, .004, 7, 3); cushion('back', (0, .25, .80), (.46, .50, .07), m, .3, .004, 7, 4, (math.radians(83), 0, 0)); tube('spine', [(0, .16, .42), (0, .33, .46), (0, .335, .8)], .02, k, 3)
    cyl('gas', (0, 0, .30), .025, .30, 'steel'); cyl('hub', (0, 0, .13), .045, .1, k, 20, None, .006)
    for i in range(5):
        a = i*2*math.pi/5+.3; c, s = math.cos(a), math.sin(a); tube('leg', [(0, 0, .15), (c*.16, s*.16, .125), (c*.30, s*.30, .075)], .02, k, 2); cyl('wheel', (c*.30, s*.30, .03), .03, .045, k, 14, None, .006, 'x')
    for s in (-1, 1): tube('arm', [(s*.2, .05, .44), (s*.29, .05, .46), (s*.30, .04, .66)], .013, k, 2); box('pad', (s*.30-.03, -.13, .66), (s*.30+.03, .14, .69), k, .012, 3)

@model(5200)
def wicker():
    m = 'wicker'
    def shell(u, v):  # u around the back, v up
        a = (u-.5)*math.radians(230); r = .32+.05*v; return (math.sin(a)*r, math.cos(a)*r*.95-.02, .30+v*(.16+.36*math.cos(a/1.35)**2))
    for i in range(27): u = i/26; tube('w', [shell(u, v) for v in np.linspace(0, 1, 5)], .0055, m, 0)
    for j in range(8): tube('h', [tuple(np.array(shell(u, j/7))+(.004*math.sin(u*160), 0, 0)) for u in np.linspace(0, 1, 24)], .006 if j < 7 else .019, m, 1)
    lathe('seat', [(.001, .33), (.2, .33), (.32, .30), (.33, .27)], m, 30); cushion('pad', (0, -.03, .37), (.52, .52, .10), 'canvas', .4, .006, 6, 2); lathe('foot', [(.27, .0), (.28, .03), (.24, .16), (.30, .28)], m, 30)

@model(5000)
def nightstand():
    w = 'woodLight'; box('case', (-.26, -.21, .10), (.26, .21, .50), w, .004); box('top', (-.285, -.235, .50), (.285, .225, .528), w, .008, 3); legs(.235, .185, .10, w, .024)
    box('drawer', (-.235, -.226, .345), (.235, -.20, .485), w, .006, 2); lathe('knob', [(.001, .03), (.014, .027), (.017, .02), (.009, .012), (.008, 0)], 'brass', 16); bpy.context.scene.objects[-1].matrix_world = Matrix.Translation((0, -.224, .415)) @ Matrix.Rotation(math.pi/2, 4, 'X')
    box('door', (-.235, -.224, .125), (.235, -.20, .33), w, .006, 2)

@model(6000)
def dresser():
    w = 'woodDark'; box('case', (-.62, -.23, .10), (.62, .23, .86), w, .005); box('top', (-.655, -.262, .86), (.655, .245, .893), w, .011, 3); box('foot', (-.60, -.215, 0), (.60, .215, .10), w, .004)
    for j in range(4):
        for s in (-1, 1):
            z = .125+j*.183; box('d', (s*.305-.29, -.249, z), (s*.305+.29, -.22, z+.168), w, .008, 2)
            for h in (-.12, .12): tube('pull', [(s*.305+h-.035, -.247, z+.092), (s*.305+h-.03, -.268, z+.08), (s*.305+h+.03, -.268, z+.08), (s*.305+h+.035, -.247, z+.092)], .0042, 'brass', 2)

@model(16000)
def bookcase():
    w = 'woodDark'; H, W = 2.05, 1.0
    for s in (-1, 1): box('side', (s*W/2-.014, -.15, 0), (s*W/2+.014, .15, H), w, .003, 1)
    box('back', (-W/2, .135, 0), (W/2, .15, H), w, 0); box('top', (-W/2-.025, -.165, H), (W/2+.025, .155, H+.035), w, .008, 2)
    r = random.Random(3)
    for j in range(6):
        z = .08+j*.33; box('shelf', (-W/2+.012, -.145, z-.022), (W/2-.012, .14, z), w, .002, 1)
        if j == 5: break
        x = -W/2+.025
        while x < W/2-.05:
            if r.random() < .10: x += r.uniform(.05, .16); continue
            t, h, d = r.uniform(.016, .048), r.uniform(.19, .285), r.uniform(.14, .2); lean = r.uniform(-.10, .10) if r.random() < .12 else 0
            if x+t > W/2-.02: break
            o = box('book', (0, 0, 0), (t, d, h), 'book%d' % r.randrange(5), .0025, 1); o.matrix_world = Matrix.Translation((x, -.12+r.uniform(0, .015), z)) @ Matrix.Rotation(lean, 4, 'Y'); p = box('pages', (0, 0, 0), (t-.006, d-.004, h-.008), 'paper', 0); p.matrix_world = o.matrix_world @ Matrix.Translation((.003, .006, .0065)); x += t+.0015+abs(lean)*.12

@model(5000)
def shelf():  # shop shelf, empty
    w = 'woodLight'; H = 1.75
    for s in (-1, 1): box('side', (s*.6-.018, -.22, 0), (s*.6+.018, .22, H), w, .004, 1)
    box('back', (-.6, -.008, 0), (.6, .008, H), w, 0); box('kick', (-.6, -.20, 0), (.6, .20, .10), w, .003, 1)
    for j in range(5):
        z = .13+j*.37
        for s in (-1, 1): o = box('sh', (-.583, 0, 0), (.583, .205, .02), w, .003, 1); o.matrix_world = Matrix.Translation((0, 0, z)) @ Matrix.Rotation(0 if s > 0 else math.pi, 4, 'Z') @ Matrix.Rotation(math.radians(6), 4, 'X')
    box('top', (-.63, -.235, H), (.63, .235, H+.03), w, .008, 2)

@model(3500)
def coffeetable():
    w = 'woodDark'; box('top', (-.55, -.30, .40), (.55, .30, .432), w, .010, 3); box('apron', (-.50, -.25, .33), (.50, .25, .40), w, .004); legs(.48, .23, .40, w, .026, 0, True); box('low', (-.47, -.22, .12), (.47, .22, .138), w, .004)

@model(4500)
def desk():
    w = 'laminate'; box('top', (-.75, -.36, .715), (.75, .36, .745), w, .004, 2)
    for s in (-1, 1):
        box('ped', (s*.54-.19, -.32, .02), (s*.54+.19, .33, .715), 'steelG', .006, 2)
        for j in range(3): z = .05+j*.215; box('dr', (s*.54-.178, -.338, z), (s*.54+.178, -.315, z+.2), 'steelG', .006, 2); box('grip', (s*.54-.06, -.350, z+.155), (s*.54+.06, -.336, z+.17), 'steel', .003, 1)
    box('modesty', (-.35, .28, .25), (.35, .30, .715), 'steelG', .002, 1)

@model(3500)
def cabinet():
    m = 'steelG'; box('case', (-.23, -.30, .03), (.23, .30, 1.32), m, .008, 3); box('kick', (-.21, -.28, 0), (.21, .28, .03), 'plasticK', 0)
    for j in range(4): z = .06+j*.315; box('d', (-.212, -.322, z), (.212, -.295, z+.295), m, .008, 2); box('h', (-.055, -.336, z+.195), (.055, -.318, z+.225), 'steel', .005, 2); box('l', (-.04, -.326, z+.24), (.04, -.32, z+.275), 'paper', .001, 1)

@model(12000)
def bed():
    w = 'woodDark'; box('rail', (-.72, -1.0, .18), (.72, 1.0, .30), w, .008, 2); cushion('mat', (0, 0, .42), (1.40, 1.98, .24), 'canvas', .06, .006, 10, 1, None, None, .92); o = cushion('quilt', (0, -.28, .49), (1.56, 1.52, .15), 'fabricC', .1, .020, 15, 4, None, None, .9)
    for s in (-1, 1): cushion('pillow', (s*.34, .74, .60), (.64, .42, .17), 'linen', .75, .012, 8, 6+s, (math.radians(10), 0, s*.06)); box('post', (s*.72-.035, .97, 0), (s*.72+.035, 1.04, 1.05), w, .01, 3); box('postf', (s*.72-.035, -1.04, 0), (s*.72+.035, -.97, .5), w, .01, 3)
    box('head', (-.70, .985, .35), (.70, 1.02, .98), w, .012, 3); box('foot', (-.70, -1.02, .16), (.70, -.985, .44), w, .012, 3)

@model(5000, light=[[0, 0, .43]])
def tablelamp():
    lathe('body', [(.001, 0), (.085, 0), (.088, .012), (.05, .025), (.032, .05), (.062, .11), (.075, .16), (.05, .22), (.02, .255), (.016, .30), (.001, .30)], 'ceramic', 36); cyl('stem', (0, 0, .33), .006, .1, 'brass', 10); lathe('shade', [(.17, .30), (.172, .302), (.105, .52), (.103, .52)], 'shade', 44); lathe('rim', [(.171, .297), (.175, .30), (.171, .306)], 'brass', 44)

@model(5000)
def floorlamp():
    lathe('b', [(.001, .03), (.05, .03), (.13, .018), (.14, .008), (.14, 0)], 'brass', 40); tube('stem', [(0, 0, .02), (0, 0, 1.45)], .011, 'brass', 3, False); lathe('kn', [(.012, .7), (.022, .72), (.012, .74)], 'brass', 16); lathe('shade', [(.235, 1.28), (.237, 1.282), (.15, 1.58), (.148, 1.58)], 'shade', 48)

@model(8000)
def oldtv():
    k = 'woodDark'; box('case', (-.36, -.22, .10), (.36, .22, .62), k, .016, 3); box('bez', (-.335, -.235, .135), (.19, -.215, .59), 'plasticK', .012, 3); n = 14
    bm = bmesh.new(); vs = [[bm.verts.new((-.0725+(i/n-.5)*.46, -.237-.022*(1-(2*i/n-1)**2)*(1-(2*j/n-1)**2), .3625+(j/n-.5)*.375)) for i in range(n+1)] for j in range(n+1)]
    for j in range(n):
        for i in range(n): bm.faces.new((vs[j][i], vs[j][i+1], vs[j+1][i+1], vs[j+1][i]))
    me = bpy.data.meshes.new('scr'); bm.to_mesh(me); bm.free(); smooth(obj('scr', me, 'screen'), 80)
    for z in (.50, .40): cyl('dial', (.27, -.23, z), .032, .03, 'plasticK', 24, None, .004, 'y'); cyl('cap', (.27, -.246, z), .02, .012, 'steel', 20, None, .003, 'y')
    for i in range(7): box('sl', (.215, -.226, .15+i*.022), (.325, -.219, .158+i*.022), 'plasticK', 0)
    legs(.30, .17, .11, k, .018); tube('a', [(-.02, .05, .62), (-.24, .08, 1.0)], .003, 'steel', 1, False); tube('a', [(.02, .05, .62), (.22, .06, 1.03)], .003, 'steel', 1, False)

@model(5000)
def fan():  # ceiling fan, hangs down from z=0
    lathe('rose', [(.001, 0), (.065, 0), (.06, -.03), (.015, -.045)], 'brass', 28); tube('rod', [(0, 0, -.03), (0, 0, -.22)], .012, 'brass', 3, False); lathe('mot', [(.02, -.20), (.09, -.21), (.12, -.235), (.12, -.275), (.08, -.30), (.05, -.31), (.045, -.33), (.001, -.335)], 'brass', 36)
    for i in range(5):
        o = box('blade', (.15, -.065, -.006), (.63, .065, .003), 'woodDark', .012, 2); a = i*2*math.pi/5; o.matrix_world = Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((0, 0, -.265)) @ Matrix.Rotation(math.radians(11), 4, 'X'); t = box('iron', (.09, -.018, -.271), (.20, .018, -.263), 'brass', .003, 1); t.matrix_world = Matrix.Rotation(a, 4, 'Z')

@model(3500)
def sconce():  # wall lamp, wall at y=0
    lathe('pl', [(.001, .012), (.04, .012), (.05, 0)], 'brass', 24); bpy.context.scene.objects[-1].matrix_world = Matrix.Rotation(math.pi/2, 4, 'X'); tube('arm', [(0, -.01, 0), (0, -.09, -.03), (0, -.12, .02), (0, -.12, .05)], .007, 'brass', 3); lathe('sh', [(.085, .03), (.086, .032), (.05, .16), (.048, .16)], 'shade', 30, (0, -.12, 0))

@model(3000)
def picture():  # empty dark painting in a gilt frame, wall at y=0
    for a, b, c, d in ((-.33, -.25, .33, -.20), (-.33, .20, .33, .25), (-.33, -.20, -.28, .20), (.28, -.20, .33, .20)): box('f', (a, -.035, b), (c, 0, d), 'brass', .012, 3)
    box('cv', (-.285, -.012, -.205), (.285, -.004, .205), 'painting', 0)

@model(9000)
def payphone():
    box('box', (-.13, -.12, 1.05), (.13, 0, 1.62), 'steelG', .012, 3); box('face', (-.105, -.128, 1.30), (.105, -.118, 1.58), 'plasticK', .006, 2)
    for j in range(4):
        for i in range(3): box('key', (-.045+i*.036, -.136, 1.345+j*.034), (-.019+i*.036, -.126, 1.369+j*.034), 'steel', .003, 1)
    tube('hand', [(-.165, -.12, 1.55), (-.17, -.15, 1.48), (-.17, -.15, 1.38), (-.165, -.12, 1.31)], .017, 'plasticK', 4); tube('cord', [(-.165+.012*math.cos(i*1.3), -.10+.012*math.sin(i*1.3), 1.30-.42*math.sin(i/80*math.pi)) if 0 else (-.165+.17*i/80+.011*math.cos(i*1.6), -.13+.011*math.sin(i*1.6), 1.29-.38*math.sin(i/80*math.pi)) for i in range(81)], .0045, 'steel', 1)
    box('tray', (-.05, -.14, 1.10), (.05, -.115, 1.16), 'steel', .005, 2); cyl('post', (0, -.05, .52), .035, 1.05, 'steel', 20); cyl('foot', (0, -.05, .012), .14, .024, 'steel', 28)

@model(6000)
def plant():
    lathe('pot', [(.001, 0), (.11, 0), (.15, .24), (.165, .24), (.168, .28), (.148, .28), (.14, .25), (.001, .25)], 'clay', 36); r = random.Random(2)
    for i in range(26):
        a = i*2.4+r.uniform(-.3, .3); L = r.uniform(.5, .95); up = r.uniform(.5, 1.0); bm = bmesh.new(); N = 9; row = []
        for k in range(N+1):
            t = k/N; x = L*.62*t**1.3; z = .25+up*(1.05*t-.62*t*t*(1.4-up*.5)); w = .036*math.sin(math.pi*min(1, t*.93+.07))**.8+.002; row.append([bm.verts.new((x*math.cos(a)-s*w*math.sin(a), x*math.sin(a)+s*w*math.cos(a), z+.012*abs(s))) for s in (-1, 0, 1)])
        for p, q in zip(row, row[1:]):
            for s in (0, 1): bm.faces.new((p[s], p[s+1], q[s+1], q[s]))
        me = bpy.data.meshes.new('leaf'); bm.to_mesh(me); bm.free(); smooth(obj('leaf', me, 'houseleaf'), 80)

@model(26000)
def tree():
    r = random.Random(8); tips = []
    def grow(p, d, L, rad, dep):
        pts = [p]; q = p.copy(); e = d.copy()
        for k in range(4): e = (e+Vector((r.uniform(-.22, .22), r.uniform(-.22, .22), r.uniform(-.02, .16)))).normalized(); q = q+e*L/4; pts.append(q.copy())
        cu = tube('b', [tuple(x) for x in pts], rad, 'bark', 1 if dep > 1 else 3)
        if dep >= 3: tips.append((q, e)); return
        for i in range(4 if dep else 5): a = i*2.4+r.random(); s = Vector((math.cos(a), math.sin(a), r.uniform(.25, .85))); grow(pts[-1 if i < 2 else 3], (e*.55+s*.8).normalized(), L*r.uniform(.58, .74), rad*.58, dep+1)
    grow(Vector((0, 0, -.1)), Vector((0, .03, 1)), 1.7, .10, 0); bm = bmesh.new()
    for p, e in tips:
        for i in range(30):
            c = p+Vector([r.gauss(0, .24) for _ in range(3)]); n = Vector([r.gauss(0, 1) for _ in range(3)]).normalized(); t = n.orthogonal().normalized(); b = n.cross(t); s = r.uniform(.035, .06); bm.faces.new([bm.verts.new(c+t*x*s+b*y*s*.55) for x, y in ((-1, 0), (0, -1), (1, 0), (0, 1))])
    me = bpy.data.meshes.new('lv'); bm.to_mesh(me); bm.free(); obj('lv', me, 'treeleaf')

@model(7000)
def palm():
    tube('t', [(0, 0, -.1), (.08, 0, 1.4), (.05, 0, 2.8), (.22, 0, 4.2)], .085, 'bark', 4); r = random.Random(5); bm = bmesh.new()
    for i in range(17):
        a = i*2.4; up = r.uniform(.1, .95); L = r.uniform(1.5, 2.0); ca, sa = math.cos(a), math.sin(a); f = lambda t: Vector((.22+ca*L*t*(.95-.2*up), sa*L*t*(.95-.2*up), 4.2+up*L*.75*t-1.15*L*t*t*.8))
        for k in range(26):
            t = .1+.9*k/26; c = f(t); d = (f(t+.02)-c).normalized()
            for s in (-1, 1): side = d.cross(Vector((0, 0, 1))).normalized()*s; l = .44*math.sin(math.pi*min(1, t*.85+.12)); q = c+(side*.85+d*.55+Vector((0, 0, -.35))).normalized()*l; bm.faces.new([bm.verts.new(x) for x in (c-d*.012, c+d*.012, q)])
    me = bpy.data.meshes.new('fr'); bm.to_mesh(me); bm.free(); obj('fr', me, 'treeleaf')

@model(9000)
def swing():
    m = 'paintY'
    for x in (-1.9, 1.9):
        for s in (-1, 1): tube('l', [(x*1.04, s*.95, 0), (x, 0, 2.35)], .032, m, 4, False)
        tube('c', [(x*1.02, -.55, .99), (x*1.02, .55, .99)], .02, m, 3, False)
    tube('top', [(-2.05, 0, 2.35), (2.05, 0, 2.35)], .036, m, 4, False)
    for i, x in enumerate((-.95, .75)):
        for s in (-1, 1):
            for k in range(40): z = 2.31-k*.0455; o = tube('ch', [(x+s*.22+(.007 if k % 2 else 0), 0, z), (x+s*.22, (0 if k % 2 else .007), z-.046)], .0042, 'steel', 0, False)
        tube('seat', [(x-.23, 0, .50), (x-.1, 0, .445), (x+.1, 0, .445), (x+.23, 0, .50)], .02, 'plasticK', 1); o = bpy.context.object
        for v in o.data.vertices: v.co.y *= 4.2

@model(3000)
def bars():
    for x in (-1.2, 0, 1.2): tube('p', [(x, 0, -.1), (x, 0, 2.2+.25*(x == 0))], .035, 'paintY', 4, False)
    tube('b', [(-1.2, 0, 2.1), (0, 0, 2.1)], .02, 'steel', 3, False); tube('b', [(0, 0, 1.6), (1.2, 0, 1.6)], .02, 'steel', 3, False)

@model(12000)
def lifeguard():
    w = 'boards'
    for x in (-1, 1):
        for y in (-.9, .9): box('post', (x-.06, y-.06, -.3), (x+.06, y+.06, 1.5), w, .006, 1)
        tube('br', [(x, -.9, .1), (x, .9, 1.4)], .03, w, 2, False)
    for i in range(18): y = -1.55+i*.165; box('fl', (-1.2, y, 1.5), (1.2, y+.155, 1.54), w, .004, 1)
    for i in range(13): z = 1.56+i*.155; [box('wl', a, b, 'boardsB', .004, 1) for a, b in (((-1.1, .85, z), (1.1, .89, z+.15)), ((-1.1, -.5, z), (-1.06, .87, z+.15)), ((1.06, -.5, z), (1.1, .87, z+.15)))]
    for i in range(8):
        if i in (0, 1, 6, 7): box('fw', (-1.1+i*.275, -.52, 1.55), (-1.1+i*.275+.27, -.48, 3.55), 'boardsB', .004, 1)
    box('lin', (-.55, -.52, 3.1), (.55, -.48, 3.55), 'boardsB', .004, 1); r = box('roof', (-1.4, -1.6, 0), (1.4, 1.15, .06), 'boards', .01, 1); r.matrix_world = Matrix.Translation((0, 0, 3.66)) @ Matrix.Rotation(math.radians(-5), 4, 'X')
    for x in (-1.15, 1.15): tube('rl', [(x, -1.5, 1.5), (x, -1.5, 2.4), (x, -.5, 2.4)], .025, 'white2', 2, False)
    for s in (-1, 1): box('str', (s*.35-.03, -3.0, -.05), (s*.35+.03, -1.5, .06), w, .004, 1); o = bpy.context.scene.objects[-1]; o.matrix_world = Matrix.Translation((0, -1.5, 1.45)) @ Matrix.Rotation(math.radians(47), 4, 'X') @ Matrix.Translation((0, 1.0, 0))
    for k in range(6): t = (k+.5)/6; box('step', (-.36, -1.5-1.45*t-.11, 1.5-1.55*t), (.36, -1.5-1.45*t+.11, 1.53-1.55*t), w, .004, 1)

@model(4500)
def streetlamp():
    lathe('b', [(.001, .5), (.06, .5), (.09, .42), (.10, .06), (.16, .04), (.16, 0)], 'ironK', 24); tube('p', [(0, 0, .4), (0, 0, 4.6), (0, .05, 5.2), (0, .5, 5.55), (0, 1.1, 5.6)], .045, 'ironK', 4); box('hd', (-.13, .85, 5.56), (.13, 1.5, 5.68), 'ironK', .04, 3); box('gl', (-.10, .93, 5.545), (.10, 1.42, 5.562), 'streetglow', 0)

@model(4000)
def fence():  # 2.4 m of white pickets, foot at z=0
    for x in (-1.2,): box('post', (x-.05, -.05, -.2), (x+.05, .05, 1.08), 'white2', .008, 2); lathe('cap', [(.001, .09), (.04, .06), (.03, .035), (.06, .02), (.06, 0)], 'white2', 16, (x, 0, 1.08))
    for z in (.25, .78): box('rail', (-1.2, .012, z), (1.2, .045, z+.07), 'white2', .003, 1)
    for i in range(17):
        x = -1.08+i*.14; o = box('pk', (x-.038, -.012, .05), (x+.038, .012, .96), 'white2', .003, 1); bm = bmesh.new(); vs = [bm.verts.new((x+a*.038, b, c)) for a, c in ((-1, .955), (1, .955), (0, 1.02)) for b in (-.012, .012)]
        for f in ((0, 2, 4), (1, 5, 3), (0, 4, 5, 1), (2, 3, 5, 4)): bm.faces.new([vs[k] for k in f])
        me = bpy.data.meshes.new('tip'); bm.to_mesh(me); bm.free(); obj('tip', me, 'white2')

def window(x, y, z, w, h, rot=0, glow=False, name='win'):  # looks to -y
    L = []; fr = lambda a, b, m='white2', bv=.006: L.append(box(name, a, b, m, bv, 1))
    fr((-w/2-.08, -.05, -.10), (w/2+.08, 0, 0)); fr((-w/2-.08, -.04, h), (w/2+.08, 0, h+.10)); fr((-w/2-.08, -.04, 0), (-w/2, 0, h)); fr((w/2, -.04, 0), (w/2+.08, 0, h)); fr((-w/2, -.03, h/2-.02), (w/2, 0, h/2+.02)); fr((-.012, -.024, 0), (.012, 0, h), bv=0)
    L.append(box(name, (-w/2, -.012, 0), (w/2, -.006, h), 'winlit' if glow else 'windark', 0))
    for o in L: o.matrix_world = Matrix.Translation((x, y, z)) @ Matrix.Rotation(rot, 4, 'Z') @ o.matrix_world
def frontdoor(x, y, z, m='doorpaint'):
    box('df', (x-.56, y-.05, z), (x-.46, y, z+2.16), 'white2', .006, 1); box('df', (x+.46, y-.05, z), (x+.56, y, z+2.16), 'white2', .006, 1); box('df', (x-.56, y-.05, z+2.06), (x+.56, y, z+2.2), 'white2', .006, 1); box('dl', (x-.46, y-.02, z), (x+.46, y, z+2.06), m, 0)
    for a in (-.21, .21):
        for b, c in ((.15, .75), (.88, 1.45), (1.55, 1.95)): box('pn', (x+a-.16, y-.032, z+b), (x+a+.16, y-.018, z+c), m, .009, 2)
    lathe('kn', [(.001, .05), (.025, .045), (.03, .03), (.012, .015), (.012, 0)], 'brass', 16); bpy.context.scene.objects[-1].matrix_world = Matrix.Translation((x+.38, y-.02, z+1.0)) @ Matrix.Rotation(math.pi/2, 4, 'X')
def gable(w, d, h0, rise, over=.35, axis='x', off=(0, 0), wallm='pastel', roofm='roof', t=.12):
    """A house body: walls and a pitched roof with the ridge along x (or y)."""
    a, b = (w, d) if axis == 'x' else (d, w); bm = bmesh.new(); V = lambda x, y, z: bm.verts.new((x, y, z)); q = [V(-a/2, -b/2, 0), V(a/2, -b/2, 0), V(a/2, b/2, 0), V(-a/2, b/2, 0), V(-a/2, -b/2, h0), V(a/2, -b/2, h0), V(a/2, b/2, h0), V(-a/2, b/2, h0), V(-a/2, 0, h0+rise), V(a/2, 0, h0+rise)]
    for f in ((0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 9, 5), (3, 0, 4, 8, 7)): bm.faces.new([q[i] for i in f])
    me = bpy.data.meshes.new('walls'); bm.to_mesh(me); bm.free(); W = [obj('walls', me, wallm)]
    for s in (-1, 1):
        L = math.hypot(b/2, rise); o = box('roof', (-a/2-over, 0, 0), (a/2+over, L*(1+over/(b/2)), t), roofm, .01, 1); an = math.atan2(rise, b/2); o.matrix_world = Matrix.Translation((0, 0, h0+rise)) @ (Matrix() if s > 0 else Matrix.Rotation(math.pi, 4, 'Z')) @ Matrix.Rotation(-an, 4, 'X'); W.append(o)
        f = box('fascia', (-a/2-over, L*(1+over/(b/2))-.01, -.10), (a/2+over, L*(1+over/(b/2))+.02, t+.02), 'white2', .004, 1); f.matrix_world = o.matrix_world.copy(); W.append(f)
        for e in (-1, 1): g = box('barge', (e*(a/2+over)-.02, 0, -.12), (e*(a/2+over)+.02, L*(1+over/(b/2)), t+.03), 'white2', .004, 1); g.matrix_world = o.matrix_world.copy(); W.append(g)
    for o in W: o.matrix_world = Matrix.Translation((*off, 0)) @ (Matrix() if axis == 'x' else Matrix.Rotation(math.pi/2, 4, 'Z')) @ o.matrix_world
def corners(w, d, h, off=(0, 0)):
    for a in (-1, 1):
        for b in (-1, 1): box('cb', (off[0]+a*w/2-.07, off[1]+b*d/2-.07, 0), (off[0]+a*w/2+.07, off[1]+b*d/2+.07, h), 'white2', .004, 1)

@model(9000)
def houseA():  # small gabled house, front to -y
    gable(7.4, 6.4, 3.0, 2.6); corners(7.4, 6.4, 3.0); box('fnd', (-3.75, -3.25, -.8), (3.75, 3.25, .02), 'stoneG', .01, 1); frontdoor(.9, -3.2, .05); window(-1.7, -3.2, .95, 1.5, 1.3, 0, True); window(2.8, -3.2, 1.0, .9, 1.2)
    for s in (-1, 1): window(s*3.7, -1, 1, 1.1, 1.2, s*math.pi/2); window(s*3.7, 1.6, 1, 1.1, 1.2, s*math.pi/2); window(s*3.7, 0, 3.4, .8, 1.0, s*math.pi/2)
    window(-1.8, 3.2, 1, 1.2, 1.2, math.pi); window(1.6, 3.2, 1, 1.2, 1.2, math.pi); box('step', (.2, -4.1, -.4), (1.6, -3.2, -.02), 'stoneG', .02, 2); box('ch', (1.6, .8, 3.2), (2.3, 1.5, 6.5), 'brick', .01, 1)
    box('porch', (.05, -4.3, 2.45), (1.75, -3.15, 2.57), 'roof', .01, 1)
    for x in (.12, 1.68): box('pp', (x-.05, -4.25, -.1), (x+.05, -4.15, 2.45), 'white2', .006, 1)

@model(11000)
def houseB():  # two storeys with a cross gable
    gable(8.4, 6.6, 5.4, 2.3); gable(3.6, 1.6, 5.4, 1.9, .3, 'y', (-1.9, -4.0)); corners(8.4, 6.6, 5.4); corners(3.6, 1.6, 5.4, (-1.9, -4.0)); box('fnd', (-4.25, -3.35, -.8), (4.25, 3.35, .02), 'stoneG', .01, 1); box('fnd', (-3.75, -4.85, -.8), (-.05, -3.3, .02), 'stoneG', .01, 1)
    frontdoor(1.2, -3.3, .05); window(-1.9, -4.8, .9, 1.8, 1.4, 0, True); window(-1.9, -4.8, 3.5, 1.4, 1.2); window(1.3, -3.3, 3.5, 1.1, 1.2, 0, True); window(3.2, -3.3, 3.5, .9, 1.2); window(3.2, -3.3, 1.0, 1.0, 1.3)
    for s in (-1, 1):
        for z in (1, 3.5): window(s*4.2, -1.2, z, 1.0, 1.2, s*math.pi/2); window(s*4.2, 1.5, z, 1.0, 1.2, s*math.pi/2)
    for z in (1, 3.5): window(-2, 3.3, z, 1.2, 1.2, math.pi); window(2, 3.3, z, 1.2, 1.2, math.pi)
    box('band', (-4.24, -3.34, 2.75), (4.24, 3.34, 2.9), 'white2', .01, 1); box('porch', (.0, -4.7, 2.55), (4.1, -3.2, 2.68), 'roof', .01, 1); box('deck', (.0, -4.7, -.5), (4.1, -3.2, .0), 'stoneG', .02, 1)
    for x in (.1, 2.0, 4.0): box('pp', (x-.06, -4.65, 0), (x+.06, -4.53, 2.55), 'white2', .008, 2)

@model(9000)
def houseC():  # tall narrow, steep roof
    gable(5.4, 6.8, 5.2, 3.6, .3, 'y'); corners(5.4, 6.8, 5.2); box('fnd', (-2.75, -3.45, -.8), (2.75, 3.45, .02), 'stoneG', .01, 1); frontdoor(-1.2, -3.4, .05); window(1.1, -3.4, .9, 1.3, 1.5, 0, True); window(-1.2, -3.4, 3.4, .9, 1.3); window(1.1, -3.4, 3.4, .9, 1.3); window(0, -3.4, 6.0, .9, 1.1)
    for s in (-1, 1):
        for z in (1, 3.4): window(s*2.7, -1.3, z, .9, 1.2, s*math.pi/2); window(s*2.7, 1.5, z, .9, 1.2, s*math.pi/2)
    box('ch', (.9, 1.0, 5), (1.6, 1.7, 9.6), 'brick', .01, 1); box('step', (-1.9, -4.2, -.4), (-.5, -3.4, -.02), 'stoneG', .02, 2)

@model(24000)
def escalator():  # rises 4.6 m towards +y over 9.6 m, foot at the origin, 1.0 m wide steps
    rise, a = 4.6, math.radians(30); run = rise/math.tan(a); y0, y1 = 1.1, 1.1+run; n = int(rise/.2)
    for i in range(n+1): y = y0+(i)*.2/math.tan(a); z = min(rise, (i)*.2); [box('tr', (-.5+k*.1, y-.02, z-.02), (-.5+k*.1+.055, y+.36, z), 'steel', 0) for k in range(10)]; box('ri', (-.5, y-.02, z-.22), (.5, y, z-.02), 'steelG', 0); box('nose', (-.5, y-.022, z-.004), (.5, y-.004, z+.002), 'paintY', 0); box('sub', (-.5, y-.0, z-.045), (.5, y+.36, z-.02), 'plasticK', 0)
    box('pl', (-.5, -.4, -.02), (.5, y0, .004), 'steel', 0); box('pl', (-.5, y1+.2, rise-.02), (.5, y1+1.7, rise+.004), 'steel', 0)
    for s in (-1, 1):
        x = s*.60; P0 = [(-.35, .0), (y0+.15, .0), (y1+.15, rise), (y1+1.6, rise)]; path = [(-.35, .35), (-.45, .7), (-.25, .95), (y0-.1, .95), (y0+.5, 1.12), (y1-.3, rise+.80), (y1+.35, rise+.95), (y1+1.5, rise+.95), (y1+1.7, rise+.7), (y1+1.6, rise+.35)]
        tube('rub', [(x, y, z) for y, z in path], .035, 'plasticK', 3); bm = bmesh.new(); N = 40
        def zz(y): return 0 if y < y0 else rise if y > y1 else (y-y0)*math.tan(a)
        ys = np.linspace(-.3, y1+1.55, N+1)
        for m, lo, hi, dx in (('glassP', .16, .91, .006), ('steelP', -.35, .17, .05)):
            bm = bmesh.new(); rows = [[bm.verts.new((x+e, y, zz(y)+h)) for e, h in ((-dx, lo), (dx, lo), (dx, hi), (-dx, hi))] for y in ys]
            for p, q in zip(rows, rows[1:]):
                for k in range(4): bm.faces.new((p[k], q[k], q[(k+1) % 4], p[(k+1) % 4]))
            bm.faces.new(rows[0]); bm.faces.new(rows[-1][::-1]); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); me = bpy.data.meshes.new(m); bm.to_mesh(me); bm.free(); smooth(obj(m, me, m), 30)
        box('gl', (x-s*.052-.004, -.28, .10), (x-s*.052+.004, .6, .125), 'tubeglow', 0)
        for i in range(12): y = y0+.3+i*(run-.3)/12; o = box('gl', (x-s*.055-.004, 0, 0), (x-s*.055+.004, (run-.3)/12/math.cos(a)*.97, .022), 'tubeglow', 0); o.matrix_world = Matrix.Translation((0, y, zz(y)+.12)) @ Matrix.Rotation(a, 4, 'X')

@model(5000)
def ladder():  # 3.4 m, hangs from z=0 down
    for s in (-1, 1): tube('r', [(s*.21, 0, .25), (s*.21, 0, -3.4)], .02, 'steel', 3, False)
    for i in range(12): z = -.05-i*.29; tube('s', [(-.21, 0, z), (.21, 0, z)], .014, 'steel', 3, False)

@model(8000)
def baluster():  # a metre of stone balustrade along x
    box('top', (-.5, -.10, .86), (.5, .10, .98), 'plasterW', .025, 3); box('bot', (-.5, -.10, 0), (.5, .10, .10), 'plasterW', .015, 2)
    for i in range(4): lathe('b', [(.055, .10), (.055, .14), (.03, .17), (.034, .2), (.066, .33), (.06, .42), (.032, .58), (.028, .68), (.045, .72), (.045, .76), (.055, .80), (.055, .86)], 'plasterW', 20, (-.375+i*.25, 0, 0))

@model(5000)
def column():  # 1 m tall, scaled up by the game
    lathe('c', [(.30, 0), (.30, .02), (.27, .03), (.285, .045), (.24, .06), (.232, .08), (.22, .92), (.235, .935), (.225, .945), (.29, .97), (.29, 1)], 'plasterW', 48)

@model(3500)
def hoteldoor():
    m = 'doorpaint'; frontdoor(0, 0, 0); box('num', (-.05, -.03, 1.50), (.05, -.02, 1.55), 'brass', .002, 1)

@model(7000)
def cart():
    r = lambda pts, k=.004, m='steel': tube('w', pts, k, m, 1, False); q = lambda z, g: [(-.26-g, -.42-g, z), (.26+g, -.42-g, z), (.23+g, .40+g*2, z), (-.23-g, .40+g*2, z)]
    for z, g in ((.42, 0), (.55, .015), (.68, .03), (.81, .045), (.92, .06)): p = q(z, g); r(p+[p[0]], .006 if z > .9 else .004)
    for e in range(4):
        a, b, c, d = q(.42, 0)[e], q(.42, 0)[(e+1) % 4], q(.92, .06)[e], q(.92, .06)[(e+1) % 4]
        for k in range(12): t = k/12; r([tuple(Vector(a).lerp(Vector(b), t)), tuple(Vector(c).lerp(Vector(d), t))], .0028)
    for k in range(14): t = k/13; a, b, c, d = map(Vector, q(.42, 0)); r([tuple(a.lerp(b, t)), tuple(d.lerp(c, t))], .003)
    for s in (-1, 1): tube('f', [(s*.24, .36, .42), (s*.26, .40, .15), (s*.24, .0, .12), (s*.2, -.42, .15)], .012, 'steel', 2); [cyl('wh', (s*.22, y, .06), .06, .03, 'plasticK', 16, None, .005, 'x') for y in (-.38, .38)]
    tube('h', [(-.30, .52, .98), (.30, .52, .98)], .014, 'plasticR', 3, False)

@model(6500)
def clock():
    w = 'woodDark'; box('base', (-.26, -.17, 0), (.26, .17, .45), w, .012, 3); box('body', (-.20, -.13, .45), (.20, .13, 1.5), w, .008, 2); box('head', (-.25, -.16, 1.5), (.25, .16, 2.02), w, .012, 3); box('cor', (-.29, -.2, 2.02), (.29, .19, 2.08), w, .02, 3); box('win', (-.14, -.136, .55), (.14, -.128, 1.4), 'windark', .003, 1); lathe('bob', [(.001, .008), (.05, .006), (.055, 0)], 'brass', 28); bpy.context.scene.objects[-1].matrix_world = Matrix.Translation((.03, -.14, .8)) @ Matrix.Rotation(math.pi/2, 4, 'X'); tube('rod', [(.0, -.139, 1.38), (.03, -.139, .8)], .004, 'brass', 1, False)
    lathe('face', [(.001, .008), (.17, .008), (.18, .012), (.19, .008), (.19, 0)], 'paper', 48); bpy.context.scene.objects[-1].matrix_world = Matrix.Translation((0, -.16, 1.77)) @ Matrix.Rotation(math.pi/2, 4, 'X')
    for i in range(12): a = i*math.pi/6; o = box('t', (-.004, -.174, .13), (.004, -.169, .155), 'plasticK', 0); o.matrix_world = Matrix.Translation((0, 0, 1.77)) @ Matrix.Rotation(a, 4, 'Y')
    for a, L in ((1.3, .09), (3.4, .13)): o = box('hnd', (-.005, -.178, -.01), (.005, -.174, L), 'plasticK', 0); o.matrix_world = Matrix.Translation((0, 0, 1.77)) @ Matrix.Rotation(a, 4, 'Y')

@model(9000)
def piano():
    m = 'lacquer'; box('b', (-.74, -.05, .0), (.74, .28, 1.22), m, .01, 3); box('key', (-.74, -.36, .60), (.74, -.02, .70), m, .012, 3); box('lid', (-.76, -.07, 1.22), (.76, .30, 1.25), m, .008, 2)
    for i in range(52): x = -.68+i*.0262; box('w', (x, -.33, .70), (x+.0248, -.17, .718), 'paper', .001, 1); (i % 7 in (0, 2, 3, 5, 6)) and box('k', (x+.018, -.27, .718), (x+.032, -.17, .728), 'plasticK', .001, 1)
    for s in (-1, 1): box('ck', (s*.71-.03, -.36, .70), (s*.71+.03, -.03, .77), m, .01, 3); box('lg', (s*.68-.03, -.34, 0), (s*.68+.03, -.27, .60), m, .01, 2)
    box('ms', (-.4, -.085, .86), (.4, -.055, 1.1), m, .006, 2)


@model(9000)
def crib():
    w = 'woodLight'
    for x in (-.66, .66):
        for y in (-.36, .36): box('post', (x-.025, y-.025, 0), (x+.025, y+.025, 1.02), w, .008, 2); lathe('kn', [(.001, .055), (.022, .045), (.028, .025), (.016, .006), (.02, 0)], w, 14, (x, y, 1.02))
    for y in (-.36, .36):
        for z in (.30, .93): box('r', (-.65, y-.014, z), (.65, y+.014, z+.05), w, .007, 2)
        for i in range(13): cyl('b', (-.57+i*.095, y, .64), .0085, .60, w, 10)
    for x in (-.66, .66):
        for z in (.30, .93): box('r', (x-.014, -.35, z), (x+.014, .35, z+.05), w, .007, 2)
        for i in range(6): cyl('b', (x, -.25+i*.1, .64), .0085, .60, w, 10)
    cushion('mat', (0, 0, .40), (1.26, .66, .11), 'linen', .1, .004, 7, 3); cushion('blanket', (.18, .02, .475), (.72, .62, .05), 'fabricC', .3, .018, 9, 5)
def puff(n, sx, sz, seed, m='cloudM'):
    r = random.Random(seed); bpy.ops.object.metaball_add(type='BALL', radius=1); mb = bpy.context.object; mb.data.resolution = .11; mb.data.elements.remove(mb.data.elements[0])
    for i in range(n):
        a = r.uniform(0, 6.28); d = r.uniform(0, 1)**.6; rr = r.uniform(.35, .85)*(1.15-.6*d); e = mb.data.elements.new(); e.co = (math.cos(a)*d*sx, math.sin(a)*d*sx*.7, rr*.55+r.uniform(0, sz)*(1-d)**.7); e.radius = rr*1.25
    active(mb); bpy.ops.object.convert(target='MESH'); o = bpy.context.object; o.data.materials.clear(); o.data.materials.append(mat(m))
    for k, (sc, st) in enumerate(((.55, .22), (.22, .09), (.10, .035))): t = bpy.data.textures.new('t%d' % k, 'CLOUDS'); t.noise_scale = sc; t.noise_depth = 2; mod(o, 'DISPLACE', texture=t, strength=st, mid_level=.45, texture_coords='GLOBAL')
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -.35], context='VERTS'); bm.to_mesh(o.data); bm.free(); smooth(o, 180)
@model(9000)
def cloud0(): puff(16, 1.5, 1.3, 1)
@model(9000)
def cloud1(): puff(22, 2.4, 1.0, 2)
@model(9000)
def cloud2(): puff(12, .9, 1.9, 3)
@model(6000)
def slide():
    m = 'enamelR'; n = 26; pts = [(0, -.2, 2.2), (0, .25, 2.2)]+[(0, .25+2.9*t, 2.2-1.95*(3*t*t-2*t**3)-.0*t) for t in np.linspace(.08, 1, 12)]+[(0, 3.6, .24)]
    bm = bmesh.new(); rows = []
    for k, p in enumerate(pts):
        rows.append([bm.verts.new((.27*math.sin(a), p[1], p[2]+.23*(1-math.cos(a))*(1.0 if abs(a) > .4 else .55))) for a in np.linspace(-1.5, 1.5, 13)])
    for p, q in zip(rows, rows[1:]):
        for i in range(12): bm.faces.new((p[i], q[i], q[i+1], p[i+1]))
    me = bpy.data.meshes.new('ch'); bm.to_mesh(me); bm.free(); o = obj('ch', me, m); mod(o, 'SOLIDIFY', thickness=.012); smooth(o, 60)
    for s in (-1, 1): tube('l', [(s*.24, -.62, 0), (s*.24, -.22, 2.2), (s*.24, -.18, 2.9), (s*.24, .25, 2.75), (s*.27, .35, 2.4)], .019, 'steel', 3); tube('s', [(s*.2, 2.1, .85), (s*.34, 2.1, 0)], .018, 'steel', 2)
    for i in range(8): z = .22+i*.26; tube('st', [(-.24, -.62+.4*z/2.2, z), (.24, -.62+.4*z/2.2, z)], .017, 'steel', 2, False)
@model(1600)
def ring():
    bpy.ops.mesh.primitive_torus_add(major_radius=.40, minor_radius=.125, major_segments=44, minor_segments=16); o = bpy.context.object; o.location.z = .115; bpy.ops.object.transform_apply(location=True); o.data.materials.append(mat('enamelR')); smooth(o, 180)
@model(3000)
def bench():
    for i in range(5): y = -.22+i*.1; box('s', (-.8, y, .43), (.8, y+.08, .465), 'woodLight', .008, 2)
    for i in range(4): z = .56+i*.1; o = box('b', (-.8, 0, 0), (.8, .025, .08), 'woodLight', .008, 2); o.matrix_world = Matrix.Translation((0, .28+i*.022, z)) @ Matrix.Rotation(math.radians(-12), 4, 'X')
    for s in (-1, 1): tube('l', [(s*.68, -.25, 0), (s*.68, -.23, .42), (s*.68, .26, .42), (s*.68, .37, .95)], .02, 'ironK', 3); tube('l', [(s*.68, .30, 0), (s*.68, .24, .42)], .02, 'ironK', 2)
@model(3500)
def vending():
    box('c', (-.47, -.38, .04), (.47, .40, 1.86), 'enamelR', .02, 3); box('b', (-.45, -.36, 0), (.45, .38, .05), 'plasticK', 0); box('f', (-.42, -.392, .62), (.20, -.375, 1.78), 'vendglow', .006, 2); box('p', (.24, -.392, .62), (.43, -.375, 1.78), 'plasticK', .006, 2); box('t', (-.40, -.395, .16), (.40, -.37, .42), 'plasticK', .012, 3)
    for i in range(8): box('k', (.28, -.402, 1.50-i*.07), (.39, -.39, 1.545-i*.07), 'steel', .004, 1)
    box('sl', (.30, -.402, 1.62), (.37, -.39, 1.66), 'steel', .003, 1)
@model(12000, light=[[.33, .30, 1.62]])
def wheelchair():
    k = 'steel'
    for s in (-1, 1):
        bpy.ops.mesh.primitive_torus_add(major_radius=.295, minor_radius=.016, major_segments=48, minor_segments=8, location=(s*.31, .12, .311), rotation=(0, math.pi/2, 0)); o = bpy.context.object; o.data.materials.append(mat('plasticK')); smooth(o, 180)
        bpy.ops.mesh.primitive_torus_add(major_radius=.262, minor_radius=.008, major_segments=40, minor_segments=6, location=(s*.345, .12, .311), rotation=(0, math.pi/2, 0)); o = bpy.context.object; o.data.materials.append(mat(k)); smooth(o, 180)
        for i in range(12): a = i*math.pi/6; tube('sp', [(s*.31, .12, .311), (s*.31, .12+.285*math.cos(a), .311+.285*math.sin(a))], .0022, k, 0, False)
        cyl('ax', (s*.31, .12, .311), .03, .05, k, 16, None, .004, 'x'); cyl('cw', (s*.24, -.36, .075), .075, .03, 'plasticK', 24, None, .008, 'x'); tube('fk', [(s*.24, -.36, .075), (s*.24, -.33, .26)], .010, k, 1, False)
        tube('fr', [(s*.235, -.42, .16), (s*.235, -.36, .47), (s*.235, .24, .47), (s*.235, .30, .98), (s*.235, .42, .98)], .012, k, 3); tube('ar', [(s*.265, -.18, .47), (s*.265, -.18, .70), (s*.265, .24, .70)], .011, k, 3); box('pad', (s*.265-.026, -.20, .70), (s*.265+.026, .16, .73), 'vinyl', .01, 3); tube('lo', [(s*.235, -.30, .25), (s*.235, .28, .25), (s*.235, .27, .5)], .011, k, 2); box('fp', (s*.13-.09, -.52, .12), (s*.13+.09, -.38, .135), k, .004, 1); tube('gr', [(s*.235, .38, .98), (s*.235, .46, .98)], .017, 'plasticK', 1, False)
    cushion('se', (0, -.04, .485), (.44, .46, .05), 'vinyl', .3, .004, 6, 2); cushion('bk', (0, .275, .76), (.44, .42, .025), 'vinyl', .3, .004, 6, 4, (math.radians(84), 0, 0))
    tube('lp', [(.265, .27, .5), (.31, .30, 1.0), (.33, .30, 1.5)], .010, 'brass', 3); lathe('sh', [(.15, 1.50), (.152, 1.502), (.09, 1.70), (.088, 1.70)], 'shade', 36, (.33, .30, 0))
@model(4000)
def parasol():
    cyl('p', (0, 0, 1.25), .02, 2.5, 'white2', 14); lathe('base', [(.001, .09), (.05, .08), (.24, .05), (.25, 0)], 'plasterW', 28); bm = bmesh.new(); N = 48; top = bm.verts.new((0, 0, 2.52)); prev = [top]*N
    for r, z in ((.35, 2.46), (.75, 2.33), (1.15, 2.13), (1.42, 1.96), (1.42, 1.84)):
        ring_ = [bm.verts.new((r*math.cos(i*2*math.pi/N)*(1-.035*math.cos(8*i*2*math.pi/N)), r*math.sin(i*2*math.pi/N)*(1-.035*math.cos(8*i*2*math.pi/N)), z-.03*(1-math.cos(8*i*2*math.pi/N))*r)) for i in range(N)]
        for i in range(N): j = (i+1) % N; bm.faces.new([v for v in (prev[i], ring_[i], ring_[j]) ] if prev[i] is top else (prev[i], ring_[i], ring_[j], prev[j]))
        prev = ring_
    me = bpy.data.meshes.new('cl'); bm.to_mesh(me); bm.free(); o = obj('cl', me, 'canvas'); mod(o, 'SOLIDIFY', thickness=.004); smooth(o, 40)
@model(5000)
def bush():
    r = random.Random(3); bm = bmesh.new()
    for i in range(2300):
        d = Vector([r.gauss(0, 1) for _ in range(3)]).normalized(); c = Vector((d.x*.62, d.y*.62, .52+d.z*.5))*(1-.22*r.random()**2); n = (d+Vector([r.gauss(0, .5) for _ in range(3)])).normalized(); t = n.orthogonal().normalized(); b = n.cross(t); a = r.random()*6.28; t, b = t*math.cos(a)+b*math.sin(a), b*math.cos(a)-t*math.sin(a); s = r.uniform(.03, .05); bm.faces.new([bm.verts.new(c+t*x*s+b*y*s*.55) for x, y in ((-1, 0), (0, -1), (1, 0), (0, 1))])
    me = bpy.data.meshes.new('lv'); bm.to_mesh(me); bm.free(); obj('lv', me, 'houseleaf')

HERE = os.path.dirname(os.path.abspath(__file__))
for f in ('props2.py', 'props3.py', 'props4.py', 'props5.py', 'props6.py'):
    LAST = f in ('props5.py', 'props6.py')
    if os.path.exists(os.path.join(HERE, f)): exec(compile(open(os.path.join(HERE, f), encoding='utf8').read(), f, 'exec'))
P.save('props.bin' if not want else 'test.bin')
