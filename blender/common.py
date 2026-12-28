# Shared helpers for building the game's models in Blender and saving them in the game's own format.
import bpy, bmesh, math, json, struct, os, random
import numpy as np
from mathutils import Vector, Matrix, noise
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'assets')

def wipe():
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete()
    for c in (bpy.data.meshes, bpy.data.materials, bpy.data.curves):
        for d in list(c):
            if not d.users: c.remove(d)

def mat(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)

def obj(name, me, m=None):
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    if m: o.data.materials.append(mat(m))
    return o

def active(o):
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o

def mod(o, kind, apply=True, **kw):
    m = o.modifiers.new(kind.lower(), kind)
    for k, v in kw.items(): setattr(m, k, v)
    if apply: active(o); bpy.ops.object.modifier_apply(modifier=m.name)
    return m

def smooth(o, angle=40):
    for p in o.data.polygons: p.use_smooth = True
    active(o); bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle))

def box(name, lo, hi, m, bevel=.004, seg=2, taper=None):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        t = [(v.co[i] + .5) for i in range(3)]
        v.co = Vector([lo[i] + (hi[i] - lo[i]) * t[i] for i in range(3)])
        if taper:  # taper: scale of the bottom face around its middle
            k = taper + (1 - taper) * t[2]
            for i in (0, 1):
                c = (lo[i] + hi[i]) / 2; v.co[i] = c + (v.co[i] - c) * k
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = obj(name, me, m)
    if bevel: mod(o, 'BEVEL', width=bevel, segments=seg, limit_method='ANGLE')
    smooth(o, 35); return o

def cyl(name, p, r, h, m, n=24, r2=None, bevel=0, axis='z'):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r if r2 is None else r2, depth=h)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = obj(name, me, m)
    if bevel: mod(o, 'BEVEL', width=bevel, segments=2, limit_method='ANGLE')
    o.matrix_world = Matrix.Translation(p) @ {'z': Matrix(), 'x': Matrix.Rotation(math.pi/2, 4, 'Y'), 'y': Matrix.Rotation(math.pi/2, 4, 'X')}[axis]
    smooth(o, 50); return o

def tube(name, pts, r, m, res=3, smoothing=True, cyclic=False):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = res; cu.use_fill_caps = True
    s = cu.splines.new('NURBS' if smoothing else 'POLY'); s.points.add(len(pts) - 1)
    for q, p in zip(s.points, pts): q.co = (*p, 1)
    if smoothing: s.order_u = 3; s.use_endpoint_u = True; s.resolution_u = 6
    s.use_cyclic_u = cyclic
    o = bpy.data.objects.new(name, cu); bpy.context.collection.objects.link(o); active(o); bpy.ops.object.convert(target='MESH'); o = bpy.context.object
    o.data.materials.clear(); o.data.materials.append(mat(m)); smooth(o, 60); return o

def lathe(name, prof, m, n=40, p=(0, 0, 0)):
    bm = bmesh.new(); vs = [bm.verts.new((max(r, 1e-5), 0, z)) for r, z in prof]
    es = [bm.edges.new((vs[i], vs[i+1])) for i in range(len(vs)-1)]
    bmesh.ops.spin(bm, geom=vs+es, axis=(0, 0, 1), cent=(0, 0, 0), steps=n, angle=2*math.pi, use_merge=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = obj(name, me, m); o.location = p; smooth(o, 45); return o

def cushion(name, c, s, m, puff=.35, wrinkle=.006, cuts=5, seed=0, rot=None, tuft=None, square=.72):
    """A stuffed cushion: rounded box, fuller in the middle, with pulled seams and creases that run out of the corners."""
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2); bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=cuts*2+1, use_grid_fill=True)
    o3 = Vector((seed*7.3, seed*3.1, seed*1.7)); hx, hy, hz = s[0]/2, s[1]/2, s[2]/2
    for v in bm.verts:
        x, y, z = v.co; ex, ey = 1-abs(x)**3.0, 1-abs(y)**3.0; f = max(0, ex*ey)**.5  # 0 at the seam, 1 in the middle
        rx = math.copysign(abs(x)**1.0, x)*(1-.05*(1-abs(z))**2*0); L = (abs(x)**8+abs(y)**8)**(1/8) or 1; k = max(abs(x), abs(y))/L
        side = 1-.045*abs(z)**6
        X, Y = x*k*side, y*k*side
        Z = z*(square+(1-square)*f+puff*f*abs(z)*.55)
        p = Vector((X*hx, Y*hy, Z*hz)); q = p*4.5+o3
        rad = math.atan2(y, x); wr = noise.noise(Vector((rad*3.1, f*1.6, z+seed)))*(1-f)**.7 + .55*noise.noise(q*1.3)
        p.z += wrinkle*wr*2.2*(1 if z > 0 else .5); p += v.co.normalized()*wrinkle*.8*noise.noise(q*3.1)
        if tuft and z > .5:
            for tx, ty in tuft:
                d = math.hypot(X*hx-tx, Y*hy-ty); p.z -= .030*math.exp(-(d/.032)**2)+.016*math.exp(-(d/.085)**2)
        v.co = p
    if rot: bmesh.ops.transform(bm, matrix=Matrix.Rotation(rot[0], 4, 'X') @ Matrix.Rotation(rot[1], 4, 'Y') @ Matrix.Rotation(rot[2], 4, 'Z') if len(rot) == 3 else rot, verts=bm.verts)
    bmesh.ops.translate(bm, vec=c, verts=bm.verts); me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = obj(name, me, m); smooth(o, 80); return o

def piping(name, c, s, m, r=.005, z=0, rot=None):
    pts = []; hx, hy, k = s[0]/2*.985, s[1]/2*.985, .05
    for a in range(48):
        t = a/48*2*math.pi; ct, st = math.cos(t), math.sin(t); L = (abs(ct)**8+abs(st)**8)**(1/8); pts.append(Vector((ct/L*hx, st/L*hy, z)))
    if rot: R = Matrix.Rotation(rot[0], 4, 'X'); pts = [R @ p for p in pts]
    return tube(name, [tuple(p+Vector(c)) for p in pts], r, m, 1, False, True)

def join(name, objs=None):
    objs = objs or [o for o in bpy.context.scene.objects if o.type == 'MESH']
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    for o in objs: o.data = o.data if o.data.users == 1 else o.data.copy()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); bpy.ops.object.join(); o = bpy.context.object; o.name = name; return o

def uvbox(o, scale=1.0):
    """UVs in metres, projected from the side each face looks to. Keeps grain and weave the right size."""
    me = o.data; uv = me.uv_layers.active or me.uv_layers.new(name='UV')
    for p in me.polygons:
        n = p.normal; ax = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            c = me.vertices[me.loops[li].vertex_index].co; uv.data[li].uv = ((c.y, c.z) if ax == 0 else (c.x, c.z) if ax == 1 else (c.x, c.y))

def reduce(o, tris):
    n = sum(len(p.vertices)-2 for p in o.data.polygons)
    if n <= tris: return
    prints = {i for i, m in enumerate(o.data.materials) if m and ':' in m.name}; kept = {v for p in o.data.polygons if p.material_index in prints for v in p.vertices}  # labels keep every corner, or they sink into what they are stuck on
    if kept: g = o.vertex_groups.new(name='less'); g.add([i for i in range(len(o.data.vertices)) if i not in kept], 1, 'REPLACE'); mod(o, 'DECIMATE', ratio=tris/n, use_collapse_triangulate=True, vertex_group='less')
    else: mod(o, 'DECIMATE', ratio=tris/n, use_collapse_triangulate=True)

def _altitudes(P):  # of every triangle (n,3,3): how far each corner is from the edge opposite to it, and the plain normals
    e = np.stack([P[:, 1]-P[:, 0], P[:, 2]-P[:, 1], P[:, 0]-P[:, 2]], 1); N = np.cross(e[:, 0], -e[:, 2]); A = np.linalg.norm(N, axis=1); L = np.maximum(np.linalg.norm(e, axis=2), 1e-9)
    return A[:, None]/L, N/np.maximum(A, 1e-12)[:, None], A
def wear(co, vi, nr):
    """What the years need to know. Per triangle 8 bytes: how sharp its three edges are (0 plain, 1-127 inner corner, 128-255 outer edge), which loose part it belongs to, how hidden its three corners are, spare"""
    n = len(vi); P = co[vi]; alt, N, area = _altitudes(P); diag = float(np.linalg.norm(co.max(0)-co.min(0))); r0 = min(.016, max(.003, diag*.012))
    a, b = vi, vi[:, [1, 2, 0]]; key = np.minimum(a, b).astype(np.int64)*len(co)+np.maximum(a, b); K = key.ravel(); o = np.argsort(K, kind='stable'); S = K[o]; first = np.flatnonzero(np.r_[True, S[1:] != S[:-1]]); cnt = np.diff(np.r_[first, len(S)]); f = first[cnt == 2]; i, j = o[f], o[f+1]; ti, ei, tj, ej = i//3, i % 3, j//3, j % 3
    cosa = np.clip((N[ti]*N[tj]).sum(1), -1, 1); ang = np.arccos(cosa); far = P[tj, (ej+2) % 3]-P[ti, ei]; out = (far*N[ti]).sum(1) < 0
    va = vi[ti, ei]; ca = nr[ti, ei]; cb = np.where((vi[tj, ej] == va)[:, None], nr[tj, ej], nr[tj, (ej+1) % 3]); hard = (ca*cb).sum(1) < .94
    w = np.minimum(alt[ti, ei], alt[tj, ej]); r = w/np.maximum(ang, 1e-3); t = np.clip((r0*2.4-r)/(r0*1.8), 0, 1); s = np.where(hard & (ang > .4), 1., t*t*(3-2*t))*np.clip((ang-.12)/.15, 0, 1); q = np.where(s < .02, 0, np.where(out, 128+s*127, 1+s*126)).astype(np.uint8)
    E = np.zeros((n, 3), np.uint8); E[ti, ei] = q; E[tj, ej] = q
    root = np.arange(len(co))  # loose parts
    while True:
        m = root[vi].min(1); new = root.copy()
        for k in range(3): np.minimum.at(new, vi[:, k], m)
        new = new[new]
        if (new == root).all(): break
        root = new
    _, part = np.unique(root[vi[:, 0]], return_inverse=True); part = part.reshape(-1)
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons([tuple(map(float, c)) for c in co], [tuple(map(int, t)) for t in vi[area > 1e-12]], all_triangles=True); dist = min(.10, max(.010, diag*.08)); floor = co[:, 2].min() > -.02 and co[:, 2].min() < .02
    keys = np.concatenate([vi.reshape(-1, 1), np.round(nr.reshape(-1, 3)*8).astype(np.int64)+64], 1).astype(np.int64); code = ((keys[:, 0]*129+keys[:, 1])*129+keys[:, 2])*129+keys[:, 3]; _, fi, inv = np.unique(code, return_index=True, return_inverse=True); inv = inv.reshape(-1)
    D = [(math.sqrt(1-z*z)*math.cos(p), math.sqrt(1-z*z)*math.sin(p), z) for z, p in [(math.sqrt(1-(k+.5)/11), k*2.39996) for k in range(11)]]; cp = vi.reshape(-1)[fi]; cn = nr.reshape(-1, 3)[fi]; H = np.zeros(len(fi))
    for m in range(len(fi)):
        nn = Vector(cn[m]).normalized(); p = Vector(co[cp[m]])+nn*(dist*.03+2e-4); tx = nn.orthogonal().normalized(); ty = nn.cross(tx); h = 0
        for d in D:
            v = tx*d[0]+ty*d[1]+nn*d[2]; hit = tree.ray_cast(p, v, dist); g = hit[3] if hit[0] is not None else dist
            if hit[0] is not None and hit[1].dot(v) > 0: g *= .5
            if floor and v.z < 0: g = min(g, max(0, p.z)/-v.z)
            h += 1-g/dist
        H[m] = h/len(D)
    big = np.clip(3*dist/np.maximum(alt.min(1), 1e-6), 0, 1)[:, None]; H = np.clip(H[inv].reshape(n, 3)*1.25*(.35+.65*big), 0, 1)
    return np.concatenate([E, ((part*73+17) % 255+1).astype(np.uint8)[:, None], np.round(H*255).astype(np.uint8), np.zeros((n, 1), np.uint8)], 1), part
try: LABELS = json.load(open(os.path.join(ASSETS, 'labels.json')))
except Exception: LABELS = {}
def printed(kind, rect, P, N, area, part):
    """Lays a printed label over triangles P. L: flat on each loose part, turned the way one reads it. LA: one print over all parts together. LC: wrapped round an upright can. LS: round a globe"""
    uv = np.zeros((len(P), 3, 2)); x0, y0, x1, y1 = rect
    for g in [np.arange(len(P))] if kind == 'LA' else [np.flatnonzero(part == k) for k in np.unique(part)]:
        Q = P[g]; lo, hi = Q.min((0, 1)), Q.max((0, 1)); c = (lo+hi)/2
        if kind in ('LC', 'LS'):
            u = .5+np.arctan2(Q[..., 0]-c[0], -(Q[..., 1]-c[1]))/(2*math.pi); m = Q.mean(1); um = .5+np.arctan2(m[:, 0]-c[0], -(m[:, 1]-c[1]))/(2*math.pi); u = u-np.round(u-um[:, None]); v = (Q[..., 2]-lo[2])/max(1e-6, hi[2]-lo[2])
            if kind == 'LS': v = .5+np.arcsin(np.clip(v*2-1, -1, 1))/math.pi
        else:
            A = (np.abs(N[g])*area[g][:, None]).sum(0); ax = int(A.argmax()); sg = np.sign(N[g][:, ax]); s = -1. if (sg*area[g]).sum() < -1e-12 or ax == 1 else 1.; k = np.abs(N[g][:, ax]) > .5; n = (N[g][k]*(area[g][k]*np.where(sg[k] == s, 1, 0))[:, None]).sum(0); n = n/max(1e-12, np.linalg.norm(n)) if k.any() else np.eye(3)[ax]*s
            up = np.array([0., 0, 1]) if ax < 2 else np.array([0., 1, 0]); up = up-n*(up@n); up /= np.linalg.norm(up); right = np.cross(up, n); a, b = Q@right, Q@up; best = None
            for d in range(-44, 45):
                q = math.radians(d); U = a*math.cos(q)+b*math.sin(q); V = b*math.cos(q)-a*math.sin(q); sz = np.ptp(U)*np.ptp(V)*(1+abs(d)*1e-4)
                if best is None or sz < best[0]*.9995: best = (sz, U, V)
            _, U, V = best; u = (U-U.min())/max(1e-6, np.ptp(U)); v = (V-V.min())/max(1e-6, np.ptp(V)); u = np.where((N[g]@n < -.5)[:, None], 1-u, u)
        uv[g] = np.stack([x0+np.clip(u, 0, 1)*(x1-x0), y0+np.clip(v, 0, 1)*(y1-y0)], -1)
    return uv
class Pack:
    """One file for many models: a JSON head with names, sizes and material names, then the raw arrays."""
    def __init__(self): self.head = {}; self.blob = bytearray(); self.mats = []
    def put(self, arr): at = len(self.blob); self.blob += arr.tobytes(); self.blob += b'\0'*((-len(self.blob)) % 4); return at
    def add(self, name, o, extra=None, keepuv=False):
        dg = bpy.context.evaluated_depsgraph_get(); me = o.evaluated_get(dg).to_mesh(); me.transform(o.matrix_world); me.calc_loop_triangles(); n = len(me.loop_triangles)
        if not keepuv or not me.uv_layers.active:
            uvbox_src = None
        co = np.empty(len(me.vertices)*3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
        vi = np.empty(n*3, np.int32); me.loop_triangles.foreach_get('vertices', vi); li = np.empty(n*3, np.int32); me.loop_triangles.foreach_get('loops', li)
        nr = np.array([c.vector[:] for c in me.corner_normals], np.float32)[li]
        mi = np.empty(n, np.int32); me.loop_triangles.foreach_get('material_index', mi)
        pos = co[vi]; fn = np.cross(pos[1::3]-pos[0::3], pos[2::3]-pos[0::3])
        if keepuv and me.uv_layers.active:
            u = np.empty(len(me.loops)*2, np.float32); me.uv_layers.active.data.foreach_get('uv', u); uv = u.reshape(-1, 2)[li]
        else:
            ax = np.abs(fn).argmax(1).repeat(3); uv = np.where(ax[:, None] == 0, pos[:, [1, 2]], np.where(ax[:, None] == 1, pos[:, [0, 2]], pos[:, [0, 1]]))
        V3 = vi.reshape(n, 3); wr, part = wear(co, V3, nr.reshape(n, 3, 3)); names = [m.name if m else 'plain' for m in o.data.materials] or ['plain']; ids = []; ar = np.linalg.norm(fn, axis=1); fu = fn/np.maximum(ar, 1e-12)[:, None]
        if not keepuv:  # grain and brushing run along every part: its longer side becomes u
            uv = uv.astype(np.float64).reshape(n, 3, 2); F3 = pos.reshape(n, 3, 3); dim = np.zeros((part.max()+1, 3)); ax3 = np.abs(fn).argmax(1)
            for k in range(part.max()+1): q = F3[part == k]; dim[k] = np.ptp(q.reshape(-1, 3), 0)
            d = dim[part]; ua = np.where(ax3 == 0, 1, 0); va = np.where(ax3 == 2, 1, 2); g = d[np.arange(n), va] > d[np.arange(n), ua]*1.05; uv[g] = np.stack([uv[g][..., 1], -uv[g][..., 0]], -1); uv = uv.reshape(-1, 2)
        for k, q in enumerate(names):
            if ':' not in q: continue
            kind, lab = q.split('.')[0].split(':'); g = np.flatnonzero(mi == k)
            if lab not in LABELS: print('NO LABEL', lab, 'in', name); names[k] = 'paper'; continue
            pg, *rect = LABELS[lab]; names[k] = 'print%d' % pg
            if len(g): uv = uv.astype(np.float64); uv.reshape(n, 3, 2)[g] = printed(kind, rect, pos.reshape(n, 3, 3)[g].astype(np.float64), fu[g], ar[g], part[g])
        for q in names:
            if q not in self.mats: self.mats.append(q)
            ids.append(self.mats.index(q))
        mt = np.array(ids, np.uint8)[np.clip(mi, 0, len(ids)-1)]
        lo, hi = co.min(0), co.max(0); span = np.maximum(hi-lo, 1e-6); q = np.round((pos-lo)/span*65535).astype(np.uint16)
        nn = np.round(np.clip(nr, -1, 1)*127).astype(np.int8)
        self.head[name] = dict(n=int(n), lo=[float(x) for x in lo], span=[float(x) for x in span], pos=self.put(q), nrm=self.put(nn), uv=self.put(uv.astype(np.float32)), mat=self.put(mt), wr=self.put(wr), **(extra or {}))
        print('MODEL', name, n, 'tris', [round(float(x), 2) for x in span]); return n
    def save(self, file, more=None):
        os.makedirs(ASSETS, exist_ok=True); h = json.dumps(dict(models=self.head, mats=self.mats, **(more or {}))).encode(); h += b' '*((-len(h)) % 4)
        with open(os.path.join(ASSETS, file), 'wb') as f: f.write(b'LIM1'+struct.pack('<I', len(h))+h+self.blob)
        print('SAVED', file, round((len(h)+len(self.blob))/1e6, 2), 'MB')

def preview(path, cols=6, size=(1500, 1000), cam=(0, -1, .55)):
    """A quick look at everything in the scene, for checking by eye."""
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.samples = 48; sc.cycles.use_denoising = True
    p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'OPTIX'; p.get_devices()
    for d in p.devices: d.use = d.type != 'CPU'
    sc.cycles.device = 'GPU'; sc.render.resolution_x, sc.render.resolution_y = size; sc.render.filepath = path; bpy.ops.render.render(write_still=True)

COLORS = dict(leather=(.16,.055,.03), woodDark=(.13,.06,.03), woodLight=(.42,.26,.13), fabricA=(.35,.27,.17), fabricB=(.22,.28,.24), fabricC=(.12,.15,.2), vinyl=(.05,.05,.05), brass=(.6,.42,.15), steel=(.55,.55,.55), plasticK=(.03,.03,.03), white2=(.8,.8,.76), roof=(.16,.12,.11), pastel=(.75,.5,.55), paintY=(.8,.55,.06), treeleaf=(.1,.2,.05), houseleaf=(.08,.2,.06), shade=(.85,.75,.55), linen=(.75,.73,.68), canvas=(.7,.64,.52), wicker=(.42,.28,.14), plasterW=(.75,.72,.64), boards=(.4,.3,.2), boardsB=(.3,.45,.5), bark=(.16,.1,.07), clay=(.45,.2,.12), paper=(.75,.7,.55), skin=(.55,.38,.30), windark=(.05,.07,.1), winlit=(.9,.65,.3), lacquer=(.02,.015,.015))
def shot(o, path, res=360, turn=.62, lens=58, tilt=.22):
    """One studio picture of one model."""
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.samples = 24; sc.cycles.use_denoising = True; p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'OPTIX'; p.get_devices()
    for d in p.devices: d.use = d.type != 'CPU'
    sc.cycles.device = 'GPU'; sc.render.resolution_x = sc.render.resolution_y = res; w = sc.world or bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.5, .52, .56, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .55
    for m in o.data.materials:
        m.use_nodes = True; c = COLORS.get(m.name, (.4, .4, .4)); b = m.node_tree.nodes.get('Principled BSDF')
        if b and not b.inputs['Base Color'].is_linked: b.inputs['Base Color'].default_value = (*c, 1); b.inputs['Roughness'].default_value = .35 if m.name in ('leather', 'brass', 'lacquer', 'vinyl') else .7
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]; lo = Vector([min(b[i] for b in bb) for i in range(3)]); hi = Vector([max(b[i] for b in bb) for i in range(3)]); c = (lo+hi)/2; r = (hi-lo).length/2
    cd = bpy.data.cameras.new('c'); cd.lens = lens; co = bpy.data.objects.new('c', cd); sc.collection.objects.link(co); d = Vector((math.sin(turn)*1, -math.cos(turn), tilt)).normalized(); co.location = c+d*r*2.0*lens/36*1.02; co.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler(); sc.camera = co
    l = bpy.data.lights.new('l', 'SUN'); l.energy = 3; l.angle = .15; lo2 = bpy.data.objects.new('l', l); sc.collection.objects.link(lo2); lo2.rotation_euler = (math.radians(48), 0, math.radians(-30))
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)
    for q in (co, lo2): bpy.data.objects.remove(q)
