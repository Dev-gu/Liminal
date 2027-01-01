# Sculpts one Still Life: a person as the place half remembers one. Nobody real.
# Run: blender -b --factory-startup --python blender/people.py -- <who> [quick]
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import numpy as np, time
try: import pyopenvdb as vdb
except ImportError: import openvdb as vdb
wipe(); WHO = sys.argv[sys.argv.index('--')+1]; QUICK = 'quick' in sys.argv; PLAIN = 'plain' in sys.argv; T0 = time.time()
def log(*a): print('STEP', round(time.time()-T0, 1), *a, flush=True)
# ---- who they are: proportions, clothes, and what went wrong with the face ----
CAST = dict(
 father=dict(fat=.35, sh=1.04, hips=1.0, bust=0, top='shirt', low='trousers', hair='short', face='smear', shoes=1, cols=dict(top=(.40,.36,.27), low=(.13,.12,.12), hair=(.09,.06,.04), shoe=(.05,.03,.02))),
 mother=dict(fat=.10, sh=.90, hips=1.10, bust=.8, top='cardigan', low='skirt', hair='bob', face='small', shoes=1, cols=dict(top=(.33,.10,.10), low=(.17,.19,.23), hair=(.23,.08,.035), shoe=(.04,.03,.03))),
 worker=dict(fat=.55, sh=1.10, hips=1.02, bust=0, top='coverall', low='coverall', hair='bald', face='fold', shoes=1.15, cols=dict(top=(.12,.17,.23), low=(.12,.17,.23), hair=(.16,.13,.10), shoe=(.06,.05,.04))),
 aunt=dict(fat=.30, sh=.93, hips=1.12, bust=1, top='dress', low='dress', hair='bun', face='double', shoes=1, cols=dict(top=(.36,.34,.40), low=(.36,.34,.40), hair=(.38,.35,.32), shoe=(.07,.05,.05))),
 tall=dict(fat=-.25, sh=1.0, hips=.93, bust=0, top='coat', low='trousers', hair='long', face='hollow', shoes=1.1, cols=dict(top=(.075,.07,.065), low=(.05,.05,.055), hair=(.03,.022,.018), shoe=(.02,.02,.02))),
 # the add-on once used these two; its people now come from blender/human
 suit=dict(fat=.15, sh=1.02, hips=1.0, bust=0, top='coverall', low='coverall', hair='bald', face='none', shoes=1.12, cols=dict(top=(.74,.73,.70), low=(.74,.73,.70), hair=(.1,.1,.1), shoe=(.030,.030,.032))),
 casual=dict(fat=.05, sh=1.0, hips=.98, bust=0, top='sweater', low='trousers', hair='short', face='none', shoes=1.06, cols=dict(top=(.60,.59,.57), low=(.070,.078,.105), hair=(.055,.036,.024), shoe=(.42,.40,.37))))[WHO]
SUIT = WHO == 'suit'; WALKER = WHO in ('suit', 'casual')  # the two that walk through the add-on's rooms
C = CAST; fat = C['fat']; rnd = random.Random(WHO)
V3 = lambda *a: np.array(a, np.float32)
# ---- skeleton, A-pose, metres, facing -y ----
S = .172*C['sh']; HP = .092*C['hips']
J = dict(hips=V3(0, .005, .955), spine=V3(0, .0, 1.09), chest=V3(0, .012, 1.27), neck=V3(0, .03, 1.465), head=V3(0, .010, 1.545), top=V3(0, 0, 1.745))
for s, k in ((1, 'L'), (-1, 'R')):
    J['clav'+k] = V3(s*.03, .0, 1.425); J['arm'+k] = V3(s*S, .022, 1.415); J['fore'+k] = V3(s*(S+.178), .032, 1.200); J['hand'+k] = V3(s*(S+.330), .006, 1.000); J['hend'+k] = V3(s*(S+.415), -.012, .865)
    J['thigh'+k] = V3(s*HP, .0, .92); J['shin'+k] = V3(s*HP*1.12, -.012, .50); J['foot'+k] = V3(s*HP*1.17, .028, .085); J['toe'+k] = V3(s*HP*1.35, -.135, .03)
BONES = [('hips','hips','spine',None),('spine','spine','chest','hips'),('chest','chest','neck','spine'),('neck','neck','head','chest'),('head','head','top','neck')]
for k in 'LR': BONES += [('clav'+k,'clav'+k,'arm'+k,'chest'),('arm'+k,'arm'+k,'fore'+k,'clav'+k),('fore'+k,'fore'+k,'hand'+k,'arm'+k),('hand'+k,'hand'+k,'hend'+k,'fore'+k),('thigh'+k,'thigh'+k,'shin'+k,'hips'),('shin'+k,'shin'+k,'foot'+k,'thigh'+k),('foot'+k,'foot'+k,'toe'+k,'shin'+k)]
if WALKER:  # joints exactly where the walk of the add-on expects them (addon/liminal/gait.py)
    T = 1.745; J['hips'][2] = .534*T; S = .097*T
    for s, k in ((1, 'L'), (-1, 'R')):
        u = lambda a, b: (J[b+k]-J[a+k])/np.linalg.norm(J[b+k]-J[a+k]); ua, uf, uh = u('arm', 'fore'), u('fore', 'hand'), u('hand', 'hend')
        J['arm'+k] = V3(s*S, .022, .818*T); J['fore'+k] = J['arm'+k]+ua*.186*T; J['hand'+k] = J['fore'+k]+uf*.150*T; J['hend'+k] = J['hand'+k]+uh*.16
        J['thigh'+k] = V3(s*.052*T, .0, .534*T); J['shin'+k] = V3(s*.055*T, -.014, .534*T-.245*T); J['foot'+k] = V3(s*.055*T, .020, .045*T); J['toe'+k] = V3(s*.068*T, .020-.085*T, .012); J['tip'+k] = V3(s*.072*T, .020-.125*T, .012)
        BONES.append(('toe'+k, 'toe'+k, 'tip'+k, 'foot'+k))
# ---- distance shapes ----
def cone(P, a, b, r1, r2, sx=1):
    ab = b-a; h = np.clip(((P-a)@ab)/(ab@ab), 0, 1); d = P-a-h[:, None]*ab
    if sx != 1: d = d*np.array([1, sx, 1], np.float32)
    return np.sqrt((d*d).sum(1))-(r1+(r2-r1)*h)
def ell(P, c, r, rot=None):
    q = P-np.asarray(c, np.float32)
    if rot is not None: q = q@np.array(Matrix.Rotation(rot[1], 3, rot[0]), np.float32)
    r = np.asarray(r, np.float32); k0 = np.sqrt(((q/r)**2).sum(1)); k1 = np.sqrt(((q/(r*r))**2).sum(1)); return k0*(k0-1)/np.maximum(k1, 1e-6)
def smin(a, b, k): h = np.clip(.5+.5*(b-a)/k, 0, 1); return b+(a-b)*h-k*h*(1-h)
def smax(a, b, k): return -smin(-a, -b, k)
def noise3(P, f, seed=0, oct=3):  # cheap value noise
    out = 0; amp = 1; tot = 0; rs = np.random.RandomState(seed+17); G = rs.rand(32, 32, 32).astype(np.float32)
    for o in range(oct):
        q = P*f*(2**o)+seed*3.7; i = np.floor(q).astype(np.int32); t = q-i; t = t*t*(3-2*t); i &= 31; j = (i+1) & 31; g = lambda a, b, c: G[a, b, c]
        x0 = g(i[:,0], i[:,1], i[:,2])*(1-t[:,0])+g(j[:,0], i[:,1], i[:,2])*t[:,0]; x1 = g(i[:,0], j[:,1], i[:,2])*(1-t[:,0])+g(j[:,0], j[:,1], i[:,2])*t[:,0]; y0 = g(i[:,0], i[:,1], j[:,2])*(1-t[:,0])+g(j[:,0], i[:,1], j[:,2])*t[:,0]; y1 = g(i[:,0], j[:,1], j[:,2])*(1-t[:,0])+g(j[:,0], j[:,1], j[:,2])*t[:,0]
        a = x0*(1-t[:,1])+x1*t[:,1]; b = y0*(1-t[:,1])+y1*t[:,1]; out = out+amp*(a*(1-t[:,2])+b*t[:,2]); tot += amp; amp *= .5
    return out/tot*2-1
f1 = 1+.35*fat
def torso(P):
    d = ell(P, (0, .012, 1.29), (.150*C['sh']*f1**.5, .112*f1, .185)); d = smin(d, ell(P, (0, .012, 1.10), (.128*f1, .098*f1, .15)), .07); d = smin(d, ell(P, (0, .012, .955), (.162*C['hips']*f1**.6, .110*f1, .115)), .07)
    if fat > .2: d = smin(d, ell(P, (0, -.055-.04*fat, 1.06), (.125*f1, .085*f1, .12)), .06)
    for s in (-1, 1):
        d = smin(d, ell(P, (s*.072, -.062, 1.335), (.082, .042, .062)), .035); d = smin(d, cone(P, V3(s*.045, .022, 1.445), V3(s*S*.98, .022, 1.42), .042, .056), .05); d = smin(d, ell(P, (s*.085, .072, 1.31), (.075, .038, .115)), .05)
        d = smin(d, ell(P, (s*.072, .062, .925), (.082, .075, .085)), .04)
        if C['bust']: d = smin(d, ell(P, (s*.072, -.085-.02*C['bust'], 1.275), (.066, .062, .064)), .03)
    for s in (-1, 1): d = smin(d, cone(P, V3(s*.030, .034, 1.525), V3(s*S*.86, .028, 1.432), .034, .040), .045)
    d = smin(d, cone(P, V3(0, .022, 1.42), V3(0, .004, 1.56), .062*(1+.12*fat), .054*(1+.12*fat)), .035)
    for s in (-1, 1): d = smin(d, cone(P, V3(s*.018, -.045, 1.425), V3(s*.055, .012, 1.565), .010, .012), .025)
    return d
def arm(P, s, k):
    a, e, h = J['arm'+k], J['fore'+k], J['hand'+k]; m = 1+.18*fat; d = cone(P, a, e, .049*m, .037*m); d = smin(d, ell(P, a+V3(s*.006, 0, -.02), (.056*m, .056*m, .072*m)), .04); mid = a+(e-a)*.45; d = smin(d, ell(P, mid+V3(0, -.012, 0), (.040*m, .042*m, .075)), .03)
    d = smin(d, cone(P, e, h, .038*m, .0245*m), .02); d = smin(d, ell(P, e+(h-e)*.25+V3(s*.006, 0, 0), (.040*m, .040*m, .070)), .025); return d
def hand(P, s, k):
    h, t = J['hand'+k], J['hend'+k]; ax = (t-h)/np.linalg.norm(t-h); side = V3(0, -1, 0)-ax*(V3(0, -1, 0)@ax); side /= np.linalg.norm(side); up = np.cross(ax, side)*(s if not WALKER else -s)  # the walkers hold the inside of the hand to the thigh; side: towards the thumb, up: back of the hand
    long = 1.32 if WHO == 'tall' else 1.06; pt = lambda a, b, c: h+ax*a+side*b+up*c
    d = cone(P, pt(-.01, 0, 0), pt(.03, 0, 0), .0235, .024); palm = ell(P, pt(.055, 0, 0), (1, 1, 1)) if 0 else None; q = P-pt(.050, 0, 0); L = np.stack([q@ax, q@side, q@up], 1); pd = ell(L, (0, 0, 0), (.050, .041, .0165)); d = smin(d, pd, .02)
    n = 5 if WHO in ('father', 'aunt') else 4  # some have a finger too many
    for i in range(n):
        b = .031-.062*i/(n-1); ln = [.040, .046, .043, .034, .030][i]*long; cr = .30+.10*i+rnd.uniform(-.06, .10); p0 = pt(.088, b, .002); a1 = 0; p = p0; r = .0088-.0006*i
        for j, sc in enumerate((1, .66, .5)):
            a1 += cr*(1 if j else .55); dr = ax*math.cos(a1)-up*math.sin(a1)+side*(.05*(1.5-i)); q = p+dr*ln*sc; d = smin(d, cone(P, p, q, r, r*.90), .006); p = q; r *= .90
    p0 = pt(.018, .026, -.004); p1 = pt(.050, .052, -.014); p2 = pt(.080, .060, -.024); d = smin(d, cone(P, p0, p1, .0135, .0105), .014); return smin(d, cone(P, p1, p2, .0105, .0085), .006)
def leg(P, s, k):
    a, b, c = J['thigh'+k], J['shin'+k], J['foot'+k]; m = 1+.2*fat; d = cone(P, a, b, .083*m, .052*m); d = smin(d, ell(P, a+(b-a)*.3+V3(0, -.02, 0), (.074*m, .074*m, .15)), .05); d = smin(d, cone(P, b, c, .050*m, .034), .03); return smin(d, ell(P, b+(c-b)*.30+V3(0, .024, 0), (.050*m, .050*m, .115)), .035)
def shoe(P, s, k):
    f = J['foot'+k]; z = C['shoes']; d = cone(P, f+V3(0, .012, .02), f+V3(0, .02, -.03), .043*z, .045*z); t = V3(s*.020, -.150*z, -.055); d = smin(d, cone(P, f+V3(0, .014, -.045), f+V3(s*.01, -.06, -.040), .036*z, .034*z), .03); d = smin(d, ell(P, f+t*.80, (.043*z, .088*z, .030*z)), .03); q = P-(f+V3(s*.012, -(.058 if not WALKER else .072)*z, 0)); sole = smax(np.sqrt((q[:, 0]/(.047*z))**2+(q[:, 1]/((.142 if not WALKER else .124)*z))**4)*.047-.047, np.abs(P[:, 2]-.013)-.011, .003); d = smin(d, sole, .004); return smax(d, -(P[:, 2]-.003), .003)
FW = C['face'] if not PLAIN else 'none'; Hc = V3(0, -.004, 1.632)
def headwarp(P):
    """The mistakes: where the place got the face wrong, space itself is bent before the face is drawn."""
    q = P-Hc; w = np.exp(-(q**2).sum(1)/(2*.085**2)); fr = 1/(1+np.exp((q[:, 1]+.03)/.012)); o = q.copy()
    if FW == 'smear':  # one side dragged down and across, like a thumb over wet paint
        k = fr*np.clip((q[:, 0]+.012)/.05, 0, 1); o[:, 2] += k*.034*(1+.8*np.clip(-q[:, 2]/.06, -.6, 1)); o[:, 0] -= k*.020*np.sin(q[:, 2]*26); o[:, 0] *= 1-.22*k
    elif FW == 'small': o[:, [0, 2]] = q[:, [0, 2]]*(1+.52*fr[:, None]); o[:, 2] += .012*fr
    elif FW == 'fold':  # a crease that swallows the middle of the face
        c = q[:, 0]-.010*np.sin(q[:, 2]*30); o[:, 0] = q[:, 0]+fr*.026*np.sign(c)*np.exp(-np.abs(c)/.016); o[:, 1] = q[:, 1]-fr*.026*np.exp(-(c/.0062)**2)*np.clip(1.2-np.abs(q[:, 2]+.01)/.09, 0, 1)
    elif FW == 'hollow': o[:, 2] = q[:, 2]*(1-.17*fr); o[:, 0] = q[:, 0]*(1+.14*fr)
    return o
def head(P):
    q = headwarp(P); d = ell(q, (0, .018, .030), (.0745, .094, .084)); d = smin(d, ell(q, (0, -.032, -.025), (.056, .052, .076) if WHO != 'casual' else (.052, .052, .076)), .035); jaw = 1+.10*fat
    d = smin(d, ell(q, (0, -.050, -.078), (.036*jaw, .034, .026)), .028)
    CA = WHO == 'casual'
    for s in (-1, 1): d = smin(d, cone(q, V3(s*(.056 if not CA else .050)*jaw, .010, -.052), V3(s*(.026 if not CA else .022), -.055, -.086), .017 if not CA else .014, .015 if not CA else .013), .026); d = smin(d, ell(q, (s*(.044 if not CA else .036), -.050 if not CA else -.053, -.018), (.022, .022, .016) if not CA else (.021, .019, .015)), .022)
    feat = [0] if FW != 'double' else [0, 1]
    for w in feat:
        z = w*-.040; g = 1-.12*w; ox = w*.004
        d = smin(d, cone(q, V3(-.036, -.079, .026+z*.4), V3(.036, -.079, .026+z*.4), .0085, .0085), .016) if not w else d
        for s in (-1, 1):
            ey = (.0315 if WHO != 'mother' else .034)*g; d = smax(d, -ell(q, (ox+s*ey, -.0935, .006+z), (.0175, .0155, .0112) if WHO != 'casual' else (.0165, .0130, .0100)), .014)
            d = smin(d, ell(q, (ox+s*ey, -.0735, .0045+z), (.0162, .0132, .0128)), .0045 if WHO != 'casual' else .0060)  # closed-in lids
            d = smax(d, -ell(q, (ox+s*ey, -.0885, .0045+z), (.0132, .0085, (.0040 if FW != 'hollow' else .0100) if WHO != 'casual' else .0047)), .0016)
        d = smin(d, cone(q, V3(ox, -.079, .012+z*.55), V3(ox, -.100, -.026+z*.55), .0068, .0100), .011)
        for s in (-1, 1): d = smin(d, ell(q, (ox+s*.0105, -.0905, -.030+z*.55), (.0078, .0100, .0070)), .006); d = smax(d, -ell(q, (ox+s*.0062, -.0965, -.0375+z*.55), (.0036, .0060, .0040)), .003)
    mz = -.060 if FW != 'double' else -.074; mw = .022 if FW != 'hollow' else .030
    d = smin(d, ell(q, (0, -.0800, mz+.0062), (mw, .0095, .0055)), .006); d = smin(d, ell(q, (0, -.0785, mz-.0070), (mw*.86, .0100, .0068)), .006)
    d = smax(d, -ell(q, (0, -.0915, mz), (mw*1.08, .0130, .0016 if FW != 'hollow' else .0150)), .003)
    if FW == 'hollow': d = smax(d, -ell(q, (0, -.080, mz-.006), (.021, .036, .019)), .006)
    for s in (-1, 1):  # ears
        e = ell(q, (s*.0775, .012, -.004), (.010, .0185, .0310), ('X', .22)); e = smax(e, -ell(q, (s*.087, .008, .001), (.0085, .0105, .0195)), .005); d = smin(d, e, .007)
    return d
def hair(P):
    q = P-Hc; K = C['hair']
    if WHO == 'casual':  # short and a little untidy: locks of different length that lie over each other
        d = smin(ell(q, (0, .018, .030), (.0745, .094, .084)), ell(q, (0, .040, -.010), (.066, .070, .070)), .03)-.004; w = q*np.array([1, 1, .55], np.float32); lock = noise3(w+noise3(P, 20, 9, 1)[:, None]*.012, 70, 11, 2); up = np.clip((q[:, 2]-.02)/.07, 0, 1)
        d = d-lock*(.0015+.002*up)-.006*up*np.clip(.6-q[:, 1]*6, 0, 1); rag = .007*noise3(P, 85, 15, 2); line = .058+rag-.9*np.clip(np.abs(q[:, 0])-.050, 0, .012)
        face = np.where(q[:, 1] < -.012, line-q[:, 2], np.where(q[:, 1] < .004, np.minimum(-.022+rag-q[:, 2], 9), np.where(q[:, 1] < .030, .030+rag-q[:, 2], -.050+rag-q[:, 2]))); return smax(d, face*.6, .006)
    if K == 'bald': return smax(ell(q, (0, .034, -.006), (.079, .083, .052)), q[:, 2]-.016, .02)
    d = ell(q, (0, .024, .038), (.0835, .100, .0855)); lim = smax(-(q[:, 1]+.060)-np.clip(q[:, 2]-.045, -.2, .05)*1.2, -(q[:, 2]+.02+np.clip(.03-q[:, 1], 0, .1)*.0), .02)
    front = .055+.35*np.clip(np.abs(q[:, 0])-.02, 0, 1); d = smax(d, np.where(q[:, 1] < .0, -(q[:, 2]-front+(q[:, 1]+.06)*.55), -(q[:, 2]+.062))*.8, .012)
    if K in ('bob', 'long'):
        L = .105 if K == 'bob' else .235; b = ell(q, (0, .042, -.03-L*.35), (.088, .062, .085+L*.55))
        for s in (-1, 1): b = smin(b, cone(q, V3(s*.070, .0, .05), V3(s*(.080 if K == 'bob' else .068), -.018, -.05-L*.75), .026, .017), .03)
        if K == 'long':
            for s in (-1, 1): b = smin(b, cone(q, V3(s*.045, -.055, .078), V3(s*.071, -.062, -.06), .016, .010), .03)
        d = smin(d, smax(b, -(q[:, 2]+.055+L), .01), .02)
    if K == 'bun': d = smin(d, ell(q, (0, .115, .052), (.042, .036, .042)), .012)
    ang = np.arctan2(q[:, 0], q[:, 1]+.02); st = np.sin(ang*46+6*noise3(P, 9, 3)+q[:, 2]*7)*.5+np.sin(ang*97+q[:, 2]*22)*.3; fine = np.sin(ang*170+9*noise3(P, 13, 8)+q[:, 2]*30); return d-.0019*st-.0012*fine-.0035*noise3(P*np.array([1, 1, .25], np.float32), 26, 5)
def mesh(f, lo, hi, vx, name, m, iso=0.):
    n = [int((b-a)/vx)+1 for a, b in zip(lo, hi)]; out = np.empty(n, np.float32)
    for i in range(0, n[0], 24):
        xs = np.arange(i, min(i+24, n[0])); g = np.stack(np.meshgrid(xs, np.arange(n[1]), np.arange(n[2]), indexing='ij'), -1).reshape(-1, 3).astype(np.float32)*vx+np.asarray(lo, np.float32); out[xs[0]:xs[-1]+1] = f(g).reshape(len(xs), n[1], n[2])
    g = vdb.FloatGrid(1.0); g.copyFromArray(np.clip(out, -vx*4, vx*4)); pts, qu = g.convertToQuads(iso); me = bpy.data.meshes.new(name); me.from_pydata((pts*vx+np.asarray(lo)).tolist(), [], qu[:, ::-1].tolist()); me.update(); o = obj(name, me, m); bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free(); smooth(o, 180); return o
Q = 1.6 if QUICK else 1; ARMS = ((1, 'L'), (-1, 'R'))
body = lambda P: smin(torso(P), np.minimum.reduce([smin(arm(P, s, k), leg(P, s, k), .001) for s, k in ARMS]), .03)
def whole(P): return smin(body(P), head(P), .02)
skinH = mesh(lambda P: smin(smin(head(P), cone(P, V3(0, .028, 1.40), V3(0, .008, 1.56), .066*(1+.12*fat), .053*(1+.12*fat)), .022), torso(P), .02), (-.13, -.15, 1.36), (.13, .16, 1.79), .0021*Q, 'headH', 'skin'); log('head', len(skinH.data.vertices))
hands = [mesh(lambda P, s=s, k=k: smin(hand(P, s, k), cone(P, J['fore'+k]+(J['hand'+k]-J['fore'+k])*.45, J['hand'+k], .031, .0245), .012), np.minimum(J['hand'+k], J['hend'+k])-.12, np.maximum(J['hand'+k], J['hend'+k])+V3(.12, .12, .13), .0021*Q, 'hand'+k, 'skin') for s, k in ARMS]; log('hands')
hairO = mesh(hair, (-.14, -.13, 1.36), (.14, .20, 1.80), .0026*Q, 'hair', 'hair'); shoes = [mesh(lambda P, s=s, k=k: shoe(P, s, k), J['foot'+k]-V3(.10, .27, .10), J['foot'+k]+V3(.10, .12, .10), .0035*Q, 'shoe'+k, 'shoe') for s, k in ARMS]; log('hair and shoes')
# eyes: wet, and not quite looking at anything
def unwarp(p):
    x = np.array([p], np.float32)
    for _ in range(30): e = headwarp(x)-(np.array([p], np.float32)-Hc); x = x-e*.7
    return x[0]
eyes = []
for w in ([0] if FW != 'double' else [0, 1]):
    for s in (-1, 1):
        ey = (.0315 if WHO != 'mother' else .034)*(1-.12*w); c = unwarp(Hc+V3(w*.004+s*ey, -.0722 if WHO != 'casual' else -.0716, .0045-w*.040)); e = lathe('eye', [(max(.0002, .0118*math.sin(t*math.pi/40)), .0118*math.cos(t*math.pi/40)) for t in range(0, 41)], 'eye', 32); r = .86 if FW == 'small' else 1; e.matrix_world = Matrix.Translation([float(x) for x in c]) @ Matrix.Rotation(math.pi/2+rnd.uniform(-.12, .12), 4, 'X') @ Matrix.Rotation(rnd.uniform(-.2, .2) if WHO != 'casual' else 0, 4, 'Y') @ Matrix.Scale(r, 4); eyes.append(e)
if SUIT:
    for o in (skinH, hairO, *eyes, *hands): bpy.data.objects.remove(o)
    skinH = hairO = None; eyes = []
    window = lambda q: np.sqrt((q[:, 0]/.066)**2+((q[:, 2]-.016+.10*np.maximum(0, np.abs(q[:, 0])-.03))/.040)**4)-1  # one wide window, a little lower at the sides
    shellf = lambda q, g: smin(ell(q, (0, .012, .012), (.082+g, .104+g, .098+g)), ell(q, (0, -.040, -.062), (.050+g, .052+g, .040+g)), .035)
    def mask(P):
        q = P-Hc; d = smax(shellf(q, .004), q[:, 1]+.030+.25*np.maximum(0, -q[:, 2]-.05), .006); d = smax(d, -shellf(q, -.005), .002)
        w = window(q)*.04; rim = np.sqrt((shellf(q, .004))**2+w**2)-.0058; d = smax(d, -smax(-(w+.000), q[:, 1]+.05, .003)*-1 if 0 else -(-w-.0), .002) if 0 else smax(d, -w*1.0-.0, .0015); d = smin(d, smax(rim, q[:, 1]+.02, .002), .003)
        a, b = V3(0, -.085, -.062), V3(0, -.128, -.074); d = smin(d, cone(q, a, b, .030, .031), .014)
        for s in (-1, 1): a, b = V3(s*.040, -.075, -.060), V3(s*.066, -.104, -.072); d = smin(d, cone(q, a, b, .021, .022), .010); d = smin(d, cone(q, V3(s*.060, -.050, .050), V3(s*.078, -.020, .058), .0055, .0055), .004)
        for z in np.linspace(-.088, -.060, 4): d = smin(d, smax(np.abs(q[:, 2]-z)-.0014, smax(np.abs(q[:, 0])-.020, np.abs(q[:, 1]+.157)-.006, .002), .001), .002)
        return d
    def cans(P):
        q = P-Hc; out = 9
        for s in (-1, 1):
            a, b = V3(s*.064, -.102, -.071), V3(s*.094, -.136, -.085); ax = (b-a)/np.linalg.norm(b-a); k = (q-a)@ax; rr = np.linalg.norm(q-a-k[:, None]*ax, axis=1); L = np.linalg.norm(b-a)
            d = smax(rr-.0385, np.abs(k-L/2)-L/2, .005); d = smax(d, -smax(np.abs(rr-.0375)-.0016, np.abs(k-L*.55)-.0022, .001), .001); d = smax(d, -smax(rr-.030, L-.004-k, .001), .0015); an = np.arctan2(*(q-a-k[:, None]*ax)[:, [0, 2]].T); d = smin(d, smax(smax(rr-.031, np.abs(k-L+.005)-.0012, .001), np.minimum(np.abs(np.sin(an*4))*rr-.0016, np.abs(rr-.017)-.0014), .001), .001); out = np.minimum(out, d)
        return out
    def hoodf(P): q = P-Hc; hd = smin(ell(q, (0, .022, .018), (.094, .112, .111)), cone(q, V3(0, .016, -.05), V3(0, .020, -.16), .088, .080), .045); return hd-.0045*np.sin(np.arctan2(q[:, 0], q[:, 1])*9+q[:, 2]*26+4*noise3(P, 7, 5, 2))*np.clip((.06-q[:, 2])/.10, .15, 1)
    def strap(P):
        q = P-Hc; d = np.abs(hoodf(P)-.0035)-.0030; b = np.abs(q[:, 2]-.050-.18*q[:, 1])-.010; return smax(smax(d, b, .002), -q[:, 1]-.046, .002)
    def glove(P, s, k): a, h = J['fore'+k], J['hand'+k]; ab = h-a; t = (P-a)@ab/(ab@ab); d = smin(hand(P, s, k)-.0028, cone(P, h-ab*.10, h+ab*.06, .036, .031), .018); cuff = smax(cone(P, a+ab*.50, h, .074, .045), smax(.58-t, t-1.02, .01)*.26, .004); cuff = smin(cuff, cone(P, a+ab*.58, a+ab*.585, .0, .0)+9, .001); return smin(d, smax(cuff, -smax(cone(P, a+ab*.45, h-ab*.15, .071, .044), t-.84, .004), .002), .012)-.0012*noise3(P, 60, 4, 2)
    def boot(P, s, k): f = J['foot'+k]; sh = cone(P, f+V3(0, .010, .01), V3(f[0]*.98, .012, .300), .049, .056); sh = smax(sh, P[:, 2]-.300, .004); sh = smax(sh, -smax(cone(P, f+V3(0, .010, .10), V3(f[0]*.98, .012, .32), .044, .051), .17-P[:, 2], .004), .002); rim = np.hypot(np.hypot(P[:, 0]-f[0]*.98, P[:, 1]-.012)-.056, P[:, 2]-.297)-.0045; fold = .0035*np.sin(P[:, 2]*95+5*noise3(P, 9, 2, 2))*np.exp(-((P[:, 2]-.14)/.05)**2); return smin(smin(shoe(P, s, k), sh+fold, .030), rim, .003)
    for o in shoes: bpy.data.objects.remove(o)
    shoes = [mesh(lambda P, s=s, k=k: boot(P, s, k), J['foot'+k]-V3(.12, .28, .09), J['foot'+k]+V3(.12, .14, .25), .0032*Q, 'shoe'+k, 'shoe') for s, k in ARMS]
    hands = [mesh(lambda P, s=s, k=k: glove(P, s, k), np.minimum(J['hand'+k], J['hend'+k])-.16, np.maximum(J['hand'+k], J['hend'+k])+V3(.16, .14, .20), .0021*Q, 'hand'+k, 'glove') for s, k in ARMS]; log('gloves and boots')
    maskO = mesh(mask, Hc-V3(.13, .18, .13), Hc+V3(.13, .03, .13), .0016*Q, 'mask', 'mask'); canO = mesh(cans, Hc-V3(.16, .20, .15), Hc+V3(.16, .0, .0), .0016*Q, 'cans', 'can'); strapO = mesh(strap, Hc-V3(.13, .10, .09), Hc+V3(.13, .16, .15), .0022*Q, 'straps', 'strap')
    glassO = mesh(lambda P: smax(np.abs(shellf(P-Hc, .0035))-.0014, smax(window(P-Hc)*.04-.002, (P-Hc)[:, 1]+.03, .002), .001), Hc-V3(.10, .14, .06), Hc+V3(.10, .0, .09), .0018*Q, 'glass', 'glass'); log('mask')
# ---- clothes, draped with the cloth solver over the body ----
def apart(d, P, g=.011): return smax(d, np.where(P[:, 2] < .85, np.minimum(g-np.abs(P[:, 0]), .805-P[:, 2]), -1), .012)  # the legs of the walkers do not grow together below the crotch
col = mesh(lambda P: body(P)-.003, (-.62, -.24, .02), (.62, .24, 1.56), .013, 'collider', 'skin'); mod(col, 'COLLISION', False); col.collision.thickness_outer = .004; col.collision.cloth_friction = 12; log('collider', len(col.data.vertices))
def cut(o, keep):
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not keep(v.co)], context='VERTS')
    L = []; seen = set()
    for v in bm.verts:
        if v in seen: continue
        g = [v]; seen.add(v)
        for q in g:
            for e in q.link_edges:
                w = e.other_vert(q)
                if w not in seen: seen.add(w); g.append(w)
        L.append(g)
    L.sort(key=len); bmesh.ops.delete(bm, geom=[v for g in L[:-1] for v in g], context='VERTS')
    for _ in range(5): bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if v.is_boundary], factor=.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(o.data); bm.free()
def along(co, k):  # 0 at the elbow, 1 at the wrist
    a, b = J['fore'+k], J['hand'+k]; p = np.array(co, np.float32); ab = b-a; return float((p-a)@ab/(ab@ab))
def drape(o, pin, frames=26, grow=.05, mass=.25, bend=.6, name=''):
    g = o.vertex_groups.new(name='pin')
    for v in o.data.vertices:
        w = pin(v.co)
        if w > 0: g.add([v.index], w, 'REPLACE')
    m = o.modifiers.new('cloth', 'CLOTH'); c = m.settings; c.quality = 5; c.mass = mass; c.air_damping = 2; c.tension_stiffness = c.compression_stiffness = 12; c.shear_stiffness = 4; c.bending_stiffness = bend; c.vertex_group_mass = 'pin'; c.shrink_min = -grow; m.collision_settings.distance_min = .004; m.collision_settings.collision_quality = 2 if not WALKER else 3; m.collision_settings.use_self_collision = False; m.point_cache.frame_end = frames
    sc = bpy.context.scene; sc.frame_end = frames
    for f in range(1, frames+1): sc.frame_set(f)
    active(o); bpy.ops.object.modifier_apply(modifier='cloth'); sc.frame_set(1); log('draped', name, len(o.data.vertices))
cl = []; top, low = C['top'], C['low']; VX = .0095*Q
if top in ('shirt', 'cardigan', 'coat', 'coverall', 'dress', 'sweater'):
    loose = dict(sweater=.027, shirt=.020, cardigan=.030, coat=.036, coverall=.028, dress=.014)[top]; hem = dict(sweater=.865, shirt=.90, cardigan=.86, coat=.62, coverall=.10, dress=.46)[top]; cuff = dict(sweater=1.0, shirt=.93, cardigan=.96, coat=1.02, coverall=.9, dress=.30)[top]
    def g(P):
        d = smin(torso(P), np.minimum(arm(P, 1, 'L')+loose*.25, arm(P, -1, 'R')+loose*.25), .030)
        if top == 'coverall': e = .012+(.011*np.clip((.42-P[:, 2])/.16, 0, 1) if SUIT else 0); d = smin(d, np.minimum(leg(P, 1, 'L')-e, leg(P, -1, 'R')-e), .03)
        if top in ('coat', 'dress'):
            t = np.clip((1.02-P[:, 2])/.6, 0, 1); q = P-V3(0, .012, 0); rx = (.185+.10*t)*C['hips']; ry = .135+.10*t; an = np.arctan2(q[:, 1], q[:, 0]); r = np.sqrt((q[:, 0]/rx)**2+(q[:, 1]/ry)**2); sk = (r-1-.07*t*np.sin(an*9+1))*np.minimum(rx, ry); d = smin(d, smax(sk, P[:, 2]-1.0, .05), .05)
        if SUIT:  # the hood, with the folds cloth has where it is gathered
            hd = hoodf(P); d = smin(d-loose, hd, .05)+loose
        if top == 'sweater': d = d+.0238*np.clip((P[:, 2]-1.47)/.04, 0, 1)-.004*np.clip((P[:, 2]-1.512)/.004, 0, 1)  # a rolled collar close to the neck
        if top == 'sweater': d = d-.003*np.exp(-((P[:, 2]-.895)/.030)**2)*(np.abs(P[:, 0]) < .24)  # gathered at the ribbed band
        return apart(d-loose, P, .013) if SUIT else d-loose
    o = mesh(g, (-.64, -.36, max(.02, hem-.06)), (.64, .36, 1.57 if not WALKER else 1.80), VX, 'top', 'top')
    if SUIT: hem, cuff = .20, .80
    nk = (lambda c: c.z > 1.546+.35*c.y) if top == 'sweater' else (lambda c: c.y < -.022 and ((c.x/.071)**2+((c.z-1.622)/(.080 if c.z > 1.622 else .100))**2) < 1) if SUIT else lambda c: math.hypot(c.x, (c.y-.012)*1.05) < .076 and c.z > 1.42 or c.z > 1.535 or (top in ('cardigan', 'coat') and c.y < -.02 and abs(c.x) < .012+.20*max(0, c.z-(1.20 if top == 'coat' else 1.28)) and c.z > hem)
    cut(o, lambda c: c.z > hem and not nk(c) and not any(along(c, k) > cuff and c.x*s > S+.20 for s, k in ARMS)); drape(o, lambda c: max(.002, min(1, max(0, (c.z-1.447)/.045))*min(1, max(0, (S*1.02-abs(c.x))/.06))) if WALKER and c.z > 1.447 and abs(c.x) < S*1.02 else 1 if c.z > 1.42 and abs(c.x) < S*1.06 else .35 if SUIT and (c.z < .26 or any(along(c, k) > .72 and c.x*s > S for s, k in ARMS)) else .25 if top == 'coverall' and 1.0 < c.z < 1.05 else .9 if top == 'dress' and 1.08 < c.z < 1.12 else 0, 14 if QUICK else 30, .13 if top != 'coat' else .07, .3 if top != 'coat' else .5, .10 if top != 'coat' else 1.2, 'top'); cl.append(o)
if low in ('trousers', 'skirt'):
    if low == 'trousers':
        o = mesh(lambda P: smin(smax(torso(P), P[:, 2]-1.06, .01), np.minimum(leg(P, 1, 'L')-.011, leg(P, -1, 'R')-.011), .035)-.010 if not WALKER else apart(smin(smax(torso(P), P[:, 2]-1.06, .01), np.minimum(leg(P, 1, 'L')-.007-.030*np.clip((.34-P[:, 2])/.24, 0, 1), leg(P, -1, 'R')-.007-.030*np.clip((.34-P[:, 2])/.24, 0, 1)), .035)-.008+.012*np.clip((P[:, 2]-.82)/.06, 0, 1), P, .010), (-.27, -.24, .02), (.27, .24, 1.10), VX, 'low', 'low'); cut(o, lambda c: .075 < c.z < 1.035)
    else:
        def g(P): t = np.clip((1.0-P[:, 2])/.55, 0, 1); q = P-V3(0, .012, 0); an = np.arctan2(q[:, 1], q[:, 0]); rx = (.170+.085*t)*C['hips']; ry = .122+.115*t; return (np.sqrt((q[:, 0]/rx)**2+(q[:, 1]/ry)**2)-1-.09*t*np.sin(an*11))*np.minimum(rx, ry)
        o = mesh(g, (-.36, -.34, .38), (.36, .36, 1.08), VX, 'low', 'low'); cut(o, lambda c: .43 < c.z < 1.03)
    drape(o, lambda c: 1 if c.z > .985 else 0, 14 if QUICK else 30, .10, .3, .10, 'low'); cl.append(o)
    if top in ('shirt', 'coat', 'sweater'):
        bm = bmesh.new(); bm.from_mesh(o.data); lim = dict(shirt=.955, coat=.80, sweater=.895)[top]; bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > lim], context='VERTS'); bm.to_mesh(o.data); bm.free()
def outside(o, f, d, where):  # cloth that fell into something hard is pushed out of it again
    n = len(o.data.vertices); co = np.empty(n*3, np.float32); o.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    for _ in range(4):
        i = np.flatnonzero(where(co)); q = co[i]; v = f(q)-d; e = .002; g = np.stack([f(q+V3(*(e*(k == a) for k in range(3))))-d-v for a in range(3)], 1); g /= np.linalg.norm(g, axis=1, keepdims=True)+1e-9; co[i] = q-g*np.minimum(v, 0)[:, None]
    o.data.vertices.foreach_set('co', co.ravel()); o.data.update()
if WALKER:
    hard = (lambda P: np.minimum(boot(P, 1, 'L'), boot(P, -1, 'R'))) if SUIT else lambda P: np.minimum(shoe(P, 1, 'L'), shoe(P, -1, 'R'))
    outside(cl[-1], hard, .007, lambda c: c[:, 2] < (.34 if SUIT else .18))
    if not SUIT:  # the waist of the trousers stays well under the sweater
        o = cl[-1]; bm = bmesh.new(); bm.from_mesh(o.data); bm.normal_update()
        for v in bm.verts: v.co -= v.normal*.011*min(1, max(0, (v.co.z-.825)/.035))
        bm.to_mesh(o.data); bm.free()
bare = []
if top in ('cardigan', 'coat'): u = mesh(lambda P: torso(P)-.006, (-.24, -.24, .86), (.24, .24, 1.52), .007*Q, 'under', 'under'); cut(u, lambda c: c.z > .90 and c.z < 1.47 and not math.hypot(c.x, c.y-.012) < .070); smooth(u, 180); bare.append(u)
if low in ('skirt', 'dress'): bare += [mesh(lambda P, s=s, k=k: leg(P, s, k), (min(0, s*.26), -.17, .06), (max(0, s*.26), .17, .72), .006*Q, 'leg'+k, 'stocking') for s, k in ARMS]
if cuff < .5 if top == 'dress' else False: bare += [mesh(lambda P, s=s, k=k: arm(P, s, k), np.minimum(J['arm'+k], J['hand'+k])-.09, np.maximum(J['arm'+k], J['hand'+k])+.06, .005*Q, 'arm'+k, 'skin') for s, k in ARMS]
for o in cl: mod(o, 'SMOOTH', factor=.4, iterations=2); mod(o, 'SUBSURF', levels=1, render_levels=1) if not QUICK else None; mod(o, 'SOLIDIFY', thickness=.0035, offset=-1); smooth(o, 180)
if top in ('shirt', 'coat', 'coverall', 'cardigan') and not SUIT:  # collar and buttons follow the cloth
    n = []; r = .074*(1+.10*fat)
    for i in range(33): a = -math.pi/2+.30+(2*math.pi-.60)*i/32; n.append((math.cos(a)*r*1.02, .018+math.sin(a)*r*1.0, 1.512-.055*max(0, -math.sin(a))**1.5))
    bm = bmesh.new(); H = .040 if top != 'coat' else .060; rows = [[bm.verts.new((x*k, .016+(y-.016)*k, z+h)) for x, y, z in n] for k, h in ((1.02, -.030), (.97, H*.45), (1.03, H*.60), (1.27, -H*.35), (1.36, -H*.72))]
    for p, q in zip(rows, rows[1:]):
        for i in range(32): bm.faces.new((p[i], p[i+1], q[i+1], q[i]))
    me = bpy.data.meshes.new('collar'); bm.to_mesh(me); bm.free(); o = obj('collar', me, 'top'); mod(o, 'SUBSURF', levels=1); mod(o, 'SOLIDIFY', thickness=.004, offset=0); smooth(o, 180); cl.append(o)
bpy.data.objects.remove(col); parts = [skinH, *hands, hairO, *shoes, *eyes, *cl, *bare] if not SUIT else [*hands, *shoes, *cl, maskO, canO, strapO, glassO]; log('all parts')
# ---- skeleton and weights by distance to the bones, worked out once for every vertex ----
def weights(co):
    names = [b[0] for b in BONES]; D = np.empty((len(co), len(names)), np.float32)
    for i, (n, a, b, _) in enumerate(BONES):
        a, b = J[a], J[b]; ab = b-a; h = np.clip(((co-a)@ab)/(ab@ab), 0, 1); D[:, i] = np.linalg.norm(co-a-h[:, None]*ab, axis=1)
        r = dict(hips=.10, spine=.10, chest=.12, neck=.045, head=.09, clav=.05, arm=.045, fore=.035, hand=.03, thigh=.075, shin=.05, foot=.045, toe=.035)[n.rstrip('LR') if n[-1] in 'LR' else n]; D[:, i] = np.maximum(D[:, i]-r*.55, .004)
        if n[-1] in 'LR': s = 1 if n[-1] == 'L' else -1; D[:, i] += np.clip(-s*co[:, 0]-.0, 0, 1)*3
        if n[:3] == 'arm' or n[:4] in ('fore', 'hand'): D[:, i] += np.clip(S*.72-np.abs(co[:, 0]), 0, 1)*1.6
        if n in ('hips', 'spine', 'chest'): D[:, i] += np.clip(np.abs(co[:, 0])-S*1.05, 0, 1)*2.5
        if WALKER and n[:3] == 'toe' : D[:, i] += np.clip(co[:, 1]-J[n][1], 0, 1)*3+np.clip(co[:, 2]-.10, 0, 1)*3
        if WALKER and n[:4] == 'foot': D[:, i] += np.clip(J['toe'+n[-1]][1]-co[:, 1], 0, 1)*3+np.clip(co[:, 2]-.16, 0, 1)*2
        if n == 'head': D[:, i] += np.clip(1.530-co[:, 2], 0, 1)*2.2
        if n in ('neck', 'chest') or n[:4] == 'clav': D[:, i] += np.clip(co[:, 2]-1.522, 0, 1)*(4 if n != 'neck' else 1.6)
        if n[:5] == 'thigh' or n[:4] == 'shin': D[:, i] += np.clip(co[:, 2]-.96, 0, 1)*.8
    W = 1/D**4; W /= W.sum(1, keepdims=True); o = np.argsort(-W, 1)[:, :4]; w = np.take_along_axis(W, o, 1); w[w < .03] = 0; return o, w/w.sum(1, keepdims=True), names
# ---- colours painted in 3D, then baked with the fine folds onto a lighter copy ----
def paint(o):
    m = o.data.materials[0].name; n = len(o.data.vertices); co = np.empty(n*3, np.float32); o.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3); M = np.array(o.matrix_world, np.float32); co = co@M[:3, :3].T+M[:3, 3]; cN = lambda f, s=0, k=3: noise3(co, f, s, k)[:, None]; K = C['cols']
    if m == 'skin':
        base = np.array([.50, .335, .265]) if WHO != 'tall' else np.array([.44, .37, .32]); c = base*(1+.10*cN(16, 1))*(1+.05*cN(90, 2)); q = headwarp(co); bl = lambda x, y, z, r: np.exp(-(((q-np.array([x, y, z]))**2).sum(1))/(2*r*r))[:, None]
        for s in (-1, 1): c = c+bl(s*.042, -.066, -.022, .016)*np.array([.075, -.015, -.02]); c = c*(1-.42*bl(s*.032, -.082, .004, .0125))*(1-.0*bl(0, 0, 0, 1)); c = c*(1-.55*bl(s*.033, -.090, .029, .0062)) ; c = c+bl(s*.080, .012, -.004, .018)*np.array([.05, -.012, -.015])
        if WHO == 'casual':  # brows, and the shadow of a beard
            for s in (-1, 1):
                for i, x in enumerate(np.linspace(.016, .046, 9)): c = c*(1-.34*bl(s*x, -.094+.25*x, .0245+.0035*math.sin(i*.4), .0034))
            c = c*(1-.13*np.clip(bl(0, -.05, -.075, .034)+.5*bl(0, -.09, -.045, .012), 0, 1)*(.7+.6*cN(260, 7, 1)))
        mz = -.060 if FW != 'double' else -.074
        for x in np.linspace(-.016, .016, 7): c = c*(1-.11*bl(x, -.088, mz, .0052)*np.array([.5, 1.15, 1.0]))
        c = c+bl(0, -.100, -.026, .010)*np.array([.05, -.01, -.01])
        if WHO in ('father', 'worker'): c = c*(1-.20*np.clip(bl(0, -.06, -.082, .034)+.6*bl(0, -.09, -.045, .012), 0, 1)*(.8+.4*cN(260, 7, 1)))
        hz = np.clip((1.05-co[:, 2:3])/.1, 0, 1); c = c*(1-.0*hz)+hz*np.array([.03, -.015, -.012]); v = np.clip(1-np.abs(cN(11, 9, 2))*16, 0, 1)*.10; c = c*(1-v*np.array([1.2, .7, .4])); ro = .46+.10*cN(40, 4)
    elif m in ('top', 'low'):
        c = np.array(K[m])*(1+.14*cN(9, 3)); ang = np.arctan2(co[:, 0], co[:, 1])
        if m == 'top' and top == 'shirt': st = (np.sin(co[:, 0]*260)*.5+.5)[:, None]**6; c = c*(1-.35*st)
        if top == 'dress': f = np.clip(cN(38, 12, 1)*3-1.15, 0, 1); c = c*(1-f)+f*np.array([.62, .56, .46]); f2 = np.clip(cN(47, 15, 1)*3-1.3, 0, 1); c = c*(1-f2)+f2*np.array([.40, .13, .13])
        if top == 'sweater' and m == 'top':  # knitted: fine rows, ribs on the bands, pale where it is rubbed
            b = np.exp(-((co[:, 2]-.895)/.022)**2)*(np.abs(co[:, 0]) < .25)+np.clip((co[:, 2]-1.508)/.006, 0, 1); b = np.clip(b, 0, 1)
            c = c*(1+.05*np.sin(co[:, 2]*900+1.5*np.sin(ang*300))*(1-b)-.20*b*(np.sin(ang*110) > .2))[:, None]*(1+.10*cN(110, 31, 2)); c = c*np.array([1.0, .99, .96])
        if WHO == 'casual' and m == 'low':  # worn denim: paler at the knees and the seat, dark seams
            for s, k in ARMS: q = co-J['shin'+k]-V3(0, -.07, .03); c = c*(1+1.1*np.exp(-((q/np.array([.06, .06, .12]))**2).sum(1))[:, None]); u = co[:, 0]-s*(.145-.045*np.clip((.95-co[:, 2])/.5, 0, 1)); c = c*(1-.5*(np.exp(-((co[:, 1]-.01)/.002)**2)*(co[:, 0]*s > .09))[:, None])
            c = c*(1+.30*cN(70, 33, 2))*(1+.35*np.clip(cN(8, 35)*1.3, -.5, 1))
        if top == 'cardigan' and m == 'top': c = c*(1+.10*np.sin(co[:, 2:3]*620))
        d = np.clip(cN(5, 21)*1.4-.15, 0, 1); c = c*(1-(.35 if not WALKER else .10)*d)
        if SUIT:  # dirt where one kneels and wipes one's hands, and the zip under its flap
            for s, k in ARMS: q = co-J['shin'+k]-V3(0, -.08, -.02); c = c*(1-.30*np.exp(-((q/np.array([.07, .07, .11]))**2).sum(1))[:, None]*(.6+.6*cN(30, 8, 2)))
            z = (np.abs(co[:, 0]) < .0235) & (co[:, 1] < 0) & (co[:, 2] > .90) & (co[:, 2] < 1.50); e = np.exp(-((np.abs(co[:, 0])-.0215)/.0016)**2)[:, None]*z[:, None]; c = c*(1-.55*e)
        c = c*(1-.25*np.clip((.35-co[:, 2:3])/.3, 0, 1)); ro = np.full((n, 1), .88)
    elif m == 'hair': q = co-Hc; an = np.arctan2(q[:, 0], q[:, 1]+.02); sk = np.sin(an*150+8*noise3(co, 14, 8)+q[:, 2]*26)*np.sin(an*61+q[:, 2]*18); c = np.array(K['hair'])*(1+.55*sk[:, None])*(1+.3*cN(30, 2)); ro = np.full((n, 1), .42)
    elif m in ('glove', 'mask', 'can', 'strap', 'glass'):
        c = dict(glove=(.055, .058, .060), mask=(.028, .028, .030), can=(.30, .31, .28), strap=(.05, .05, .05), glass=(.02, .02, .02))[m]; c = np.array(c)*(1+.16*cN(22, 3)); w = np.clip(cN(7, 9)*1.5-.3, 0, 1)*(.25 if m != 'glass' else 0); c = c*(1-w)+w*np.array([.20, .17, .11]); ro = np.full((n, 1), .5)
    elif m == 'shoe': c = np.array(K['shoe'])*(1+.3*cN(30, 2)) if WHO != 'casual' else np.where(co[:, 2:3] < .027, np.array([[.62, .60, .55]]), np.array([K['shoe']]))*(1+.14*cN(30, 2))*(1-.35*np.clip(cN(12, 5)*1.5, 0, 1)); ro = np.full((n, 1), .32)
    elif m == 'under': c = np.array([.46, .42, .34] if WHO != 'tall' else [.24, .22, .20])*(1+.10*cN(14, 2)); c = c*(1-.35*np.clip(cN(6, 5)*1.4, 0, 1)); ro = np.full((n, 1), .85)
    elif m == 'stocking': c = np.array([.20, .155, .125])*(1+.06*cN(30, 2)); ro = np.full((n, 1), .6)
    elif m == 'eye':
        lc = np.empty(n*3, np.float32); o.data.vertices.foreach_get('co', lc); lc = lc.reshape(-1, 3); r = np.hypot(lc[:, 0], lc[:, 1])/.0118; f = lc[:, 2] > 0; c = np.tile(np.array([.56, .50, .44]), (n, 1)); c[(r > .8)|(~f)] = (.50, .36, .32); c[(r < .62) & f] = (.08, .06, .045); c[(r < .54) & f] = (.15, .115, .085); c[(r < .30) & f] = (.008, .008, .008); ro = np.full((n, 1), .06)
    a = o.data.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT'); a.data.foreach_set('color', np.concatenate([np.clip(c, .004, .95), np.clip(ro, .03, 1)], 1).astype(np.float32).ravel())
for o in parts: paint(o)
log('painted')
# every part gets its own share of detail: faces and hands most, loose cloth less
SHARE = dict(mask=3200, cans=1800, straps=500, glass=420, headH=5200, handL=1500, handR=1500, hair=2600, shoeL=420 if not WALKER else 1500, shoeR=420 if not WALKER else 1500, top=5200 if not SUIT else 9000, low=3000 if not WALKER else 4200, legL=420, legR=420, armL=600, armR=600, collar=500, under=900)
lows = []
for o in parts:
    q = o.copy(); q.data = o.data.copy(); bpy.context.collection.objects.link(q); n = sum(len(f.vertices)-2 for f in q.data.polygons); t = SHARE.get(o.name.split('.')[0], 0)
    if t and n > t: mod(q, 'DECIMATE', ratio=t/n, use_collapse_triangulate=True)
    lows.append(q)
high = join('high', parts); high.vertex_groups.clear(); lowp = join('lowp', lows); lowp.vertex_groups.clear(); log('high', len(high.data.polygons), 'low', len(lowp.data.polygons))
for l in list(lowp.data.uv_layers): lowp.data.uv_layers.remove(l)
lowp.data.uv_layers.new(name='UV'); active(lowp); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=.0025, area_weight=.3)
# the head gets twice the room on the sheet
bpy.ops.object.mode_set(mode='OBJECT'); uvl = lowp.data.uv_layers.active.data; bm = bmesh.new(); bm.from_mesh(lowp.data); L = bm.loops.layers.uv.active; seen = set()
for f in bm.faces:
    if f.index in seen: continue
    isl = [f]; seen.add(f.index)
    for q in isl:
        for l in q.loops:
            for w in l.vert.link_faces:
                if w.index not in seen and any(m.vert == l.vert and (m[L].uv-l[L].uv).length < 1e-6 for m in w.loops): seen.add(w.index); isl.append(w)
    z = sum(q.calc_center_median().z for q in isl)/len(isl); k = 1.9 if z > 1.53 else 1.0
    c = sum((l[L].uv for q in isl for l in q.loops), Vector((0, 0)))/sum(len(q.loops) for q in isl)
    if k != 1:
        for q in isl:
            for l in q.loops: l[L].uv = c+(l[L].uv-c)*k
bm.to_mesh(lowp.data); bm.free(); active(lowp); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(rotate=True, margin=.0022); bpy.ops.object.mode_set(mode='OBJECT'); log('unwrapped')
SZ = 1024 if QUICK else 2048; sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.samples = 1; p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'OPTIX'; p.get_devices()
for d in p.devices: d.use = d.type != 'CPU'
sc.cycles.device = 'GPU' if not os.environ.get('CPU') else 'CPU'; imC = bpy.data.images.new('c', SZ, SZ, float_buffer=False); imN = bpy.data.images.new('n', SZ, SZ); imN.colorspace_settings.name = 'Non-Color'; imR = bpy.data.images.new('r', SZ, SZ); imR.colorspace_settings.name = 'Non-Color'
def node_mat(kind):
    m = bpy.data.materials.new('b'+kind); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); out = nt.nodes.new('ShaderNodeOutputMaterial'); em = nt.nodes.new('ShaderNodeEmission'); at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_name = 'Col'; nt.links.new(at.outputs['Color' if kind == 'c' else 'Alpha'], em.inputs[0]); nt.links.new(em.outputs[0], out.inputs[0]); return m
def target(o, im):
    for m in o.data.materials:
        m.use_nodes = True; nt = m.node_tree; t = nt.nodes.get('T') or nt.nodes.new('ShaderNodeTexImage'); t.name = 'T'; t.image = im; nt.nodes.active = t
keep = [m for m in high.data.materials]
def split(o, name):
    i = [m.name.replace('L_', '') for m in o.data.materials].index('eye' if not SUIT else 'glass'); q = o.copy(); q.data = o.data.copy(); bpy.context.collection.objects.link(q); q.name = name
    for w, k in ((o, False), (q, True)):
        bm = bmesh.new(); bm.from_mesh(w.data); bmesh.ops.delete(bm, geom=[f for f in bm.faces if (f.material_index == i) != k], context='FACES'); bm.to_mesh(w.data); bm.free()
    return q
def bake(kind, im):
    for H, L, ex, cl in ((hB, lB, .010, True), (hE, lE, .0012, False)): bake1(kind, im, H, L, ex, cl)
def bake1(kind, im, high, lowp, ex, clear):
    target(lowp, im); bpy.ops.object.select_all(action='DESELECT'); high.hide_render = lowp.hide_render = False; high.select_set(True); lowp.select_set(True); bpy.context.view_layer.objects.active = lowp
    if kind != 'NORMAL':
        b = node_mat(kind)
        for i in range(len(high.data.materials)): high.data.materials[i] = b
    bpy.ops.object.bake(type='NORMAL' if kind == 'NORMAL' else 'EMIT', use_selected_to_active=True, cage_extrusion=ex, max_ray_distance=ex*3, margin=6, use_clear=clear, normal_space='TANGENT')
    for i, m in enumerate(keep): high.data.materials[i] = m
OWN = [m.name for m in lowp.data.materials]  # the light copy may count its materials in another order
for i, m in enumerate(OWN): lowp.data.materials[i] = bpy.data.materials.new('L_'+m)
hB = high.copy(); hB.data = high.data.copy(); lB = lowp.copy(); lB.data = lowp.data.copy(); [bpy.context.collection.objects.link(q) for q in (hB, lB)]; hE = split(hB, 'hE'); lE = split(lB, 'lE'); bake('NORMAL', imN); bake('c', imC); bake('a', imR); [bpy.data.objects.remove(q) for q in (hB, lB, hE, lE)]; log('baked')
a = np.empty(SZ*SZ*4, np.float32); imR.pixels.foreach_get(a); r = a.reshape(-1, 4)[:, 0].copy(); imC.pixels.foreach_get(a); c = a.reshape(-1, 4).copy(); os.makedirs(ASSETS, exist_ok=True)
def png(name, arr):
    im = bpy.data.images.new(name, SZ, SZ); im.colorspace_settings.name = 'Non-Color' if 'n' in name.split('_')[-1] else 'sRGB'; im.pixels.foreach_set(arr.astype(np.float32).ravel()); im.filepath_raw = os.path.join(ASSETS, name+'.jpg'); im.file_format = 'JPEG'; sc.render.image_settings.quality = 92; im.save()
c[:, 3] = 1; png('p_%s_c' % WHO, c); imN.pixels.foreach_get(a); n = a.reshape(-1, 4).copy(); n[:, 3] = 1; png('p_%s_n' % WHO, n)
# ---- save: shared vertices, so the game can bend them ----
me = lowp.data; me.calc_loop_triangles(); T = len(me.loop_triangles); vi = np.empty(T*3, np.int32); me.loop_triangles.foreach_get('vertices', vi); li = np.empty(T*3, np.int32); me.loop_triangles.foreach_get('loops', li); mi = np.empty(T, np.int32); me.loop_triangles.foreach_get('material_index', mi); u = np.empty(len(me.loops)*2, np.float32); me.uv_layers.active.data.foreach_get('uv', u); u = u.reshape(-1, 2)[li]; co = np.empty(len(me.vertices)*3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3); nr = np.empty(len(me.vertices)*3, np.float32); me.vertices.foreach_get('normal', nr) if hasattr(me.vertices[0], 'normal') else None
bi, bw, names = weights(co); PK = Pack(); h = dict(verts=len(co), tris=T, co=PK.put(co), nr=PK.put(nr.astype(np.float32)), idx=PK.put(vi.astype(np.uint32)), uv=PK.put(u.astype(np.float32)), mat=PK.put(mi.astype(np.uint32)), bi=PK.put(bi.astype(np.uint8)), bw=PK.put(bw.astype(np.float32)))
PK.save('p_%s.bin' % WHO, dict(person=h, parts=OWN, bones=[dict(n=b[0], a=[float(x) for x in J[b[1]]], b=[float(x) for x in J[b[2]]], p=names.index(b[3]) if b[3] else -1) for b in BONES]))
# a picture of the finished light copy with its baked sheets
if os.environ.get('SHOT'):
    sc.cycles.samples = 48
    for m in lowp.data.materials:
        nt = m.node_tree; b = nt.nodes.get('Principled BSDF'); t = nt.nodes['T']; t.image = imC; nt.links.new(t.outputs[0], b.inputs['Base Color']); tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = imN; nm = nt.nodes.new('ShaderNodeNormalMap'); nm.space = 'TANGENT'; nm.uv_map = 'UV'; nt.links.new(tn.outputs[0], nm.inputs['Color']); nt.links.new(nm.outputs[0], b.inputs['Normal']); b.inputs['Roughness'].default_value = {'L_eye': .05, 'L_skin': .5, 'L_hair': .4, 'L_shoe': .3}.get(m.name, .9)
    bpy.data.objects.remove(high); D = os.environ['SHOT']; shot(lowp, os.path.join(D, 'P_%s_1.png' % WHO), 640, .45, 70, .05); shot(lowp, os.path.join(D, 'P_%s_2.png' % WHO), 640, 2.6, 70, .1)
    hd = lowp; bb = None; cd = bpy.data.cameras.new('c'); cd.lens = 90; ca = bpy.data.objects.new('c', cd); sc.collection.objects.link(ca); ca.location = (.42, -1.05, 1.66); ca.rotation_euler = (Vector((0, 0, 1.63))-ca.location).to_track_quat('-Z', 'Y').to_euler(); sc.camera = ca; l = bpy.data.lights.new('l', 'AREA'); l.energy = 14; l.size = .6; lo = bpy.data.objects.new('l', l); sc.collection.objects.link(lo); lo.location = (-.6, -1.1, 2.1); lo.rotation_euler = (Vector((0, 0, 1.6))-lo.location).to_track_quat('-Z', 'Y').to_euler(); sc.world.node_tree.nodes['Background'].inputs[1].default_value = .25; sc.render.filepath = os.path.join(D, 'P_%s_3.png' % WHO); bpy.ops.render.render(write_still=True)
log('done')
