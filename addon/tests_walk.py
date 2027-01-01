# blender -b --factory-startup -P addon/tests_walk.py -- out folder clip.zip [clip.zip ...] : rooms built round the walk (private footage)
import bpy,sys,os,math,time
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import volume,film,camtrack
from mathutils import Vector
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;V=bpy.context.view_layer;A=sys.argv[sys.argv.index('--')+1:];D,clips=A[0],A[1:];bad=0;T0=time.time();os.makedirs(D,exist_ok=True)
for o in list(s.objects):bpy.data.objects.remove(o)
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,'(%.0f s)'%(time.time()-T0),flush=True)
bpy.ops.liminal.volume();v=bpy.context.object;v.liminal.seed=11;v.liminal.place=(310,-77);v.liminal.theme='0';v.location=(3,-2,1);v.rotation_euler=(0,0,.4);V.update();f=s.liminal_film;f.rate='30';f.along=True
bpy.ops.liminal.generate();bpy.ops.liminal.clip(filepath=clips[0])
for c in clips[1:]:bpy.ops.liminal.next(filepath=c)
def fits(name):
    root=volume.root_of(v);V.update();was=film.cleared(s,v,root);dg=bpy.context.evaluated_depsgraph_get()
    for i,q in enumerate(film.reel(f)):
        w=list(q.place.get('liminal_wall') or []);path=[camtrack.pose(q.camera,k)[0] for k in range(q.start,q.start+q.length,8)];M=q.place.matrix_world.copy()
        n=camtrack.clear(s,dg,M,path,M.translation.z,M@Vector(w[:3]) if w else None);ok('%s: clip %d fits, room round it'%(name,i+1),n>0,'%.2f m'%n)
        if not n:
            pts=[M@p for p in path]
            for j,(a,b) in enumerate(zip(pts,pts[1:])):
                d=b-a;h=s.ray_cast(dg,a,d.normalized(),distance=d.length+(.06 if w and (b-M@Vector(w[:3])).length<1.5 else .25)) if d.length>1e-4 else [0]
                if h[0]:print('   way',j,[round(x,2) for x in a],'hits',h[4].name,h[4].get('part_of'),[round(x,2) for x in h[1]],'next',[round(x,2) for x in b],'spot',w and [round(x,2) for x in M@Vector(w[:3])]);break
            for j,p in enumerate(pts[::6]):
                m=[(round((h[1]-p).length,2),h[4].name) for k in range(8) for h in [s.ray_cast(dg,p,Vector((math.cos(k*.785),math.sin(k*.785),0)),distance=.35)] if h[0]];h=s.ray_cast(dg,p,Vector((0,0,-1)),distance=4)
                near=w and (p-M@Vector(w[:3])).length<1.5
                m=[x for x in m if not near or x[0]<(.06 if p.z-M.translation.z<.4 else .16)]
                if m or not h[0] or abs(h[1].z-M.translation.z)>.25:print('   at',j,[round(x,2) for x in p-M.translation],m,h[0] and (round(h[1].z-M.translation.z,2),h[4].name));break
    for o,h in was:o.hide_viewport=h
    return root,dg
fits('built');n0=len(v.liminal.rooms);a=film.walk(v);print(len(v.liminal.rooms),'rooms, box',tuple(round(x,1) for x in v.scale),len(a['lines']),'ways')
if len(clips)>1:   # the second one lay at a wall
    q=f.shots[1];q.place['liminal_wall']=[.84,1.32,.08,-.67,-.74,.10,-.9,1.0];film.pick(f,1);film.goes_on(bpy.context);root,dg=fits('with a wall');M=q.place.matrix_world;w=list(q.place['liminal_wall']);n=(M.to_3x3()@Vector((w[3],w[4],0))).normalized();p=M@Vector(w[:3])
    was=film.cleared(s,v,root);h=s.ray_cast(dg,p,-n,distance=1);ok('a wall stands behind the phone',h[0] and abs((h[1]-p).length-w[5])<.02 and abs(h[2].dot(n))>.99,(h[1]-p).length if h[0] else None)
    for o,x in was:o.hide_viewport=x
at=[q.place.matrix_world.copy() for q in film.reel(f)];ids={r.id for r in v.liminal.rooms};bpy.ops.liminal.generate();ok('Generate again: the same rooms, the walk stays',{r.id for r in v.liminal.rooms}==ids and all((a.translation-q.place.matrix_world.translation).length<1e-4 for a,q in zip(at,film.reel(f))));fits('again')
bpy.ops.liminal.spot();fits('another spot')
v.liminal.rooms[0].theme='3';bpy.ops.liminal.generate();fits('one room changed by hand')
film.pick(f,0);f.place.location.x+=1.7;f.place.rotation_euler.z+=.5;V.update();bpy.ops.liminal.generate();fits('moved by hand, the rooms come along')
r=s.render;film.through(s,True);volume.setup_render(s,32)
root=volume.root_of(v)
bpy.ops.wm.save_as_mainfile(filepath=D+'/walk.blend',copy=True)
c=bpy.data.objects.new('top',bpy.data.cameras.new('top'));s.collection.objects.link(c)
import json;json.dump({'walk':film.walk(v),'rooms':[[q.name,q.kind,list(q.mid),q.area] for q in v.liminal.rooms]},open(D+'/walk.json','w'))
for k in (1,s.frame_end//3,s.frame_end//2,s.frame_end*3//4):
    s.frame_set(k);r.resolution_percentage=40;s.cycles.samples=24;r.image_settings.file_format='JPEG';r.filepath=D+'/w_%04d.jpg'%k
    if '--render' in sys.argv or os.environ.get('SHOW'):bpy.ops.render.render(write_still=True)
f.along=False;bpy.ops.liminal.generate();ok('switched off: ordinary rooms',film.walk(v) is None)
liminal.unregister();print('TEST done,',bad,'bad')
