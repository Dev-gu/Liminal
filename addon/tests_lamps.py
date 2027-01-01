# blender -b --factory-startup -P addon/tests_lamps.py : nothing lies across the lamps in the ceiling, neither under the plastic nor between it and the tubes
import bpy,sys,os
import numpy as np
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import volume,ui
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;bad=0
def look(seed,theme,warp,loose,size):
    global bad
    bpy.ops.liminal.volume();v=bpy.context.object;p=v.liminal;p.seed=seed;p.place=(310+seed,-77);p.warp=warp;v.scale=size
    p.theme=theme;p.loose=loose;p.lamps='panel' if theme!='-1' and any(i[0]=='panel' for i in ui.LAMPS) else 'any'
    bpy.ops.liminal.generate();bpy.context.view_layer.update();R=volume.root_of(v);P,lens,own=[],[],[]
    for o in volume.members(R):
        if o.type!='MESH' or o.get('part_of') not in('ceiling','lamps','walls','tile','tile frame'):continue
        M=o.matrix_world;C=[M@q.co for q in o.data.vertices];names=[m.name if m else '' for m in o.data.materials]
        for f in o.data.polygons:
            t=[C[i] for i in f.vertices]
            if o.get('part_of')=='lamps':
                if names and 'lens' in names[f.material_index]:lens.append((o.name,t))
            else:P.append(t);own.append((o.name,o.get('part_of')))
    vs=[q for t in P for q in t];n=0;F=[]
    for t in P:F.append(tuple(range(n,n+len(t))));n+=len(t)
    T=BVHTree.FromPolygons(vs,F);hit={};lit=set()
    for name,t in lens:
        c=sum(t,V())/len(t);key=tuple(round(x,1) for x in c);lit.add(key)
        for a in np.linspace(.04,.96,12):
            for b in np.linspace(.04,.96,12):
                if len(t)==4:q=(t[0]*(1-a)+t[1]*a)*(1-b)+(t[3]*(1-a)+t[2]*a)*b
                elif a+b<1:q=t[0]*(1-a-b)+t[1]*a+t[2]*b
                else:continue
                h=T.ray_cast(q-V((0,0,.06)),V((0,0,1)),.14)
                rim=min((q-t[i]).cross(t[(i+1)%len(t)]-t[i]).length/max((t[(i+1)%len(t)]-t[i]).length,1e-9) for i in range(len(t)))  # in rooms that lean the lamp's own frame covers a hair of it
                if h[0] is not None and rim>.001:hit.setdefault(key,[]).append((round(h[0].z-q.z,4),own[h[2]]))
    bad+=bool(hit) or not lens;print('TEST','FAIL' if hit or not lens else 'ok  ','seed',seed,'warp',warp,'size',size,':',len(lit),'pieces of plastic,',len(hit),'with something across',flush=True)
    for k in list(hit)[:3]:print('     ',k,len(hit[k]),hit[k][:3],flush=True)
    volume.clear(v);bpy.data.objects.remove(v)
for tiles,(seed,theme,warp,loose,size) in [('CALM',q) for q in((1,'0',0,0,(44,44,3)),(2,'0',0,1,(44,44,3)),(3,'0',1,.35,(44,44,3)),(4,'1',0,.35,(44,44,3)),(5,'2',1,1,(44,44,3)),(6,'-1',2,.35,(44,44,3)),(7,'-1',1,.35,(60,30,9)),(8,'0',0,.35,(30,60,6)),(9,'-1',0,.35,(44,44,3)),(10,'0',2,.35,(44,44,3)))]+[('LORE',q) for q in((1,'0',0,0,(44,44,3)),(3,'0',1,.35,(44,44,3)),(5,'2',1,1,(44,44,3)),(10,'0',2,.35,(44,44,3)))]:volume.LOOKS=(tiles,);look(seed,theme,warp,loose,size)
liminal.unregister();print('TEST done,',bad,'bad')
