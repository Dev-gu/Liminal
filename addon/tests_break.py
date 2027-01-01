# blender -b --factory-startup -P addon/tests_break.py : break shapes, used the way a person would
import bpy,sys,os,time
import numpy as np
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import volume,breaks;from mathutils import Vector as V
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;bad=0;T=time.time()
for o in list(s.objects):bpy.data.objects.remove(o)
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,'(%.0f s)'%(time.time()-T),flush=True)
def step():  # what the timer does while Blender is open: a quick hole first, then the fine one
    bpy.context.view_layer.update()
    for _ in range(12):
        if breaks.catch_up() is None:return
        time.sleep(.15)
def parts(k):return[o for o in volume.members(volume.root_of(v)) if o.get('part_of')==k]
def faces():return{o.name:len(o.data.polygons) for k in('walls','floor','ceiling') for o in parts(k)}
def holes():return sorted({o['part_of'] for k in('walls','floor','ceiling') for o in parts(k) if o.get('hole')})
def shown(k):return sum(not o.hide_viewport for o in parts(k))
def sound():  # nothing broken in the meshes
    for k in('walls','floor','ceiling','in walls','in floor','in ceiling'):
        for o in parts(k):
            c=np.empty(len(o.data.vertices)*3);o.data.vertices.foreach_get('co',c)
            if not np.isfinite(c).all() or o.data.validate():return False
    return True
bpy.ops.liminal.volume();v=bpy.context.object;p=v.liminal;p.seed=11;p.place=(310,-77);v.scale=(20,20,3);v.location=(4,-3,2)
bpy.ops.liminal.generate();M=volume.root_of(v).matrix_world.copy();plain=faces()
def click(at,way,**k):
    for q,x in k.items():setattr(p,q,x)
    bpy.context.view_layer.objects.active=v;t=time.time();r=bpy.ops.liminal.tear(at=M@V(at),n=V(way));return bpy.context.object,time.time()-t
a,t=click((6.6,3,1.35),(1,0,0));ok('a click breaks a wall open',a.liminal_break.on and holes()==['walls'] and shown('in walls')>0,'%.1f s'%t)
ok('it starts as a plain box without noise',len(a.data.vertices)==8 and a.liminal_break.rough==0)
def shot(on):  # the rendered view of Blender draws what the final render leaves out, so the shape has to stay unseen by itself
    a.hide_render=not on;c=s.camera or bpy.data.objects.new('c',bpy.data.cameras.new('c'));s.camera=c
    if not c.users_collection:s.collection.objects.link(c)
    c.matrix_world=M@__import__('mathutils').Matrix.Translation((7.4,2.6,1.4))@V((1,.15,0)).to_track_quat('-Z','Y').to_matrix().to_4x4();s.render.engine='CYCLES';s.cycles.samples=8;s.render.resolution_x=s.render.resolution_y=128;s.render.resolution_percentage=100
    s.render.filepath=os.path.join(bpy.app.tempdir,'q.png');s.render.image_settings.file_format='PNG';bpy.ops.render.render(write_still=True);im=bpy.data.images.load(s.render.filepath);q=np.array(im.pixels);bpy.data.images.remove(im);a.hide_render=True;return q
x,y=shot(True),shot(False);ok('the shape itself is never seen',abs(x-y).max()<.02 and x.std()>.02,round(float(abs(x-y).max()),3),round(float(x.std()),3))
ok('every mesh is sound',sound());one=faces()
a.location.y+=.4;step();two=faces();ok('the hole follows',two!=one and holes()==['walls'] and not any(o.get('draft') for o in parts('walls')))
a.liminal_break.rough=.2;step();ok('noise changes the edge',faces()!=two)
t=time.time();a.rotation_euler.x+=.3;step();ok('turned',holes()==['walls'],'%.1f s'%(time.time()-t))
b,t=click((6.9,1.2,1.5),(0,0,-1));ok('and a floor',holes()==['floor','walls'] and shown('in floor')>0,'%.1f s'%t)
c,t=click((8,5,1.5),(0,0,1),tear_form='ROCK');ok('and a ceiling',holes()==['ceiling','floor','walls'] and shown('in ceiling')>0,'%.1f s'%t);ok('still sound',sound())
bpy.ops.mesh.primitive_torus_add(location=M@V((9.7,7,1.4)),major_radius=.5,minor_radius=.2,rotation=(0,1.5708,0));o=bpy.context.object;was=faces()
bpy.ops.liminal.shape();ok('any mesh can be one',o.liminal_break.on and faces()!=was);step()
bpy.data.objects.remove(o);bpy.context.view_layer.update();step();ok('a deleted shape closes its hole',faces()==was)
bpy.context.view_layer.objects.active=v;f=faces();bpy.ops.liminal.generate();step();ok('still there after Generate',holes()==['ceiling','floor','walls'] and faces()==f)
F=os.path.join(bpy.app.tempdir,'b.blend');bpy.ops.wm.save_as_mainfile(filepath=F);bpy.ops.wm.open_mainfile(filepath=F);v=next(o for o in bpy.data.objects if o.type=='MESH' and o.liminal.is_volume);p=v.liminal
ok('saved with the file',holes()==['ceiling','floor','walls'] and faces()==f);volume.refresh(v)
bpy.context.view_layer.objects.active=v;bpy.ops.liminal.mend(all=True);ok('all closed again',holes()==[] and faces()==plain and not shown('in walls'))
ok('no meshes left over',not [m for m in bpy.data.meshes if m.name.split('.')[0].endswith('broken') and m.users==0])
# a wall with short walls hanging from the ceiling beside it: the timber in those must not show through their undersides
from mathutils.bvhtree import BVHTree
p.seed=649250;p.place=(-433,-272);p.depth=10;v.location=(0,0,0);v.scale=(26,26,3);bpy.context.view_layer.update();bpy.context.view_layer.objects.active=v;bpy.ops.liminal.generate();M=volume.root_of(v).matrix_world.copy()
a,t=click((9.2558,-3.6,.91),(0,-1,0),tear_form='TUBE');ok('a round hole',holes()!=[] and shown('in walls')>0,'%.1f s'%t)
def through():
    P,F=[],[]
    for k in('walls','floor','ceiling'):
        for o in parts(k):n=len(P);m=breaks.whole(o);P+=[q.co for q in m.vertices];F+=[tuple(n+i for i in f.vertices) for f in m.polygons]
    T,much=BVHTree.FromPolygons(P,F),0
    for o in parts('in walls'):
        for f in breaks.whole(o).polygons:
            if f.area>.002:
                q=T.find_nearest(f.center,.004)
                if q[0] is not None and abs(q[1].dot(f.normal))>.97 and (q[0]-f.center).length<.0013:much+=f.area
    return much
q=next(o for o in bpy.data.objects if o.type=='MESH' and o.liminal_break.on);k=q.scale.copy();q.scale=k*2.4;bpy.context.view_layer.update();step();ok('one big shape opens wall, floor and ceiling',holes()==['ceiling','floor','walls'],holes());q.scale=k;bpy.context.view_layer.update();step()
much=through();ok('no timber level with a surface',much<.05,round(much,3))
import json
z=json.loads(volume.root_of(v)['inside'])[1];n=sum(len(o.data.polygons) for o in parts('in ceiling'));ok('only what is near is made',len(z)==1,z)
old=a.location.copy();a.location.x-=14;step();y=json.loads(volume.root_of(v)['inside'])[1];ok('and more when the shape goes elsewhere',y!=z and holes()!=[] and sound())
a.location=old;step();p.ceiling_off=True;volume.refresh(v);ok('everywhere when a ceiling is taken off',json.loads(volume.root_of(v)['inside'])[1] is None and sum(len(o.data.polygons) for o in parts('in ceiling'))>n)
p.ceiling_off=False;volume.refresh(v)
# nothing that belongs above a ceiling hangs into the room, on one storey and under another
bpy.ops.liminal.mend(all=True)
def hangs():
    def tree(k,down):
        P,F=[],[]
        for o in parts(k):n=len(P);m=breaks.whole(o);P+=[q.co for q in m.vertices];F+=[tuple(n+i for i in f.vertices) for f in m.polygons if not down or f.normal.z<-.7]
        return BVHTree.FromPolygons(P,F)
    T,W,worst=tree('ceiling',True),tree('walls',False),0
    for k in('in ceiling','in floor'):
        for o in parts(k):
            for q in list(breaks.whole(o).vertices)[::3]:
                h=T.ray_cast(q.co,V((0,0,1)),.6)
                if h[0] is None or h[3]<.004 or T.ray_cast(q.co,V((0,0,-1)),.35)[0] is not None:continue
                w=W.find_nearest(q.co,.2)  # what is inside a wall cannot be seen
                if w[0] is None or (q.co-w[0]).dot(w[1])>.001:worst=max(worst,h[3])
    return worst
for z,at in((3,(.74016,1.2611,2.3)),(6,(.9,2.5,2.3))):
    p.seed=136418;p.place=(-501,738);p.depth=0;v.location=(0,0,0);v.scale=(24,24,z);bpy.context.view_layer.update();bpy.context.view_layer.objects.active=v;bpy.ops.liminal.generate();M=volume.root_of(v).matrix_world.copy()
    a,t=click(at,(0,0,1),tear_form='ROCK');h=hangs();n=sum(q.name.startswith('Liminal duct') for o in parts('in ceiling') for q in o.data.materials if q);ok('nothing from above the ceiling hangs into the room, %d m'%z,shown('in ceiling')>0 and h<.004,round(h,3));ok('and there are ducts',n>0);bpy.ops.liminal.mend(all=True)
print('TEST done,',bad,'bad');sys.stdout.flush()
