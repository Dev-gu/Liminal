# blender -b --factory-startup -P addon/tests_stops.py : the breakdown that stops at points, everything that needs no footage
import bpy,sys,os,time,math,random
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import volume,film,vfx,flight
from mathutils import Euler,Vector
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;bad=0;T=time.time()
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,'(%.0f s)'%(time.time()-T),flush=True)
for o in list(s.objects):bpy.data.objects.remove(o)
# the row of pictures
six=['footage','track','cutout','gray','lit','final'];R,H=vfx.rows(1,100,[(30,six),(100,['footage','track','gray','final'])],30,2,.75,90,60)
plays=[q[0] for a,b,n in H for q in R[a:a+n]];ok('the film is there once and in order',plays==list(range(1,101)),H);ok('sound goes with the pictures',all(R[a][0]==b and R[a+n-1][0]==b+n-1 for a,b,n in H))
ok('it stops at the points',[q[0] for q in R[30:H[1][0]]]==[30]*(H[1][0]-30) and R[-1][0]==100)
ok('all stages in order',[k for k,g in __import__('itertools').groupby(q[2] for q in R if len(q)==5 and q[2] not in('fly','build'))]==['footage','track','cutout','lit','final','footage','track','final']);ok('each mask gets all the way',all(max(q[3] for q in R if len(q)==5 and q[2] not in('fly','build') and q[4]==w)>.97 for w in {q[4] for q in R if len(q)==5 and q[2] not in('fly','build')}))
f=[q for q in R if len(q)==5 and q[2]=='fly'];b=[q for q in R if len(q)==5 and q[2]=='build'];ok('the rooms are built up once at each point',len(b)==120 and [q[3] for q in b[:60]]==list(range(60)) and b[0][1]=='cutout' and b[60][1]=='track');ok('the flight fades in and out',len(f)==180 and f[0][4]<.3 and f[89][4]<.3 and f[45][4]==1)
w=vfx.named(R,[(30,six),(100,six)]);ok('names only while it stands still',w[0][1]>30 and all(a<b for _,a,b in w) and all(p[2]<=q[1] for p,q in zip(w,w[1:])) and [x[0] for x in w][:8]==['The rooms of this shot, taken apart','Final picture','Footage','Camera track','Cutout','Plain rooms','Lit rooms','Final picture'],[x for x in w])
R,H=vfx.rows(5,50,[],30,2,.75,90);ok('without points it is the film',[q[0] for q in R]==list(range(5,51)) and H==[[0,5,46]])
R,H=vfx.rows(1,50,[(10,['final'])],30,2,.75,0);ok('nothing but a pause',len(R)>50 and all(len(q)==2 for q in R))
# points are markers
s.frame_start,s.frame_end=1,200;vfx.place(s,[50,20,50]);ok('points in order, each once',vfx.points(s)==[20,50]);s.timeline_markers.new('mine',frame=70);ok('other markers are left alone',vfx.points(s)==[20,50])
# rooms, one floor and two
def world(seed,size,hi=3):
    for o in [o for o in bpy.data.objects]:bpy.data.objects.remove(o)
    bpy.ops.liminal.volume();v=bpy.context.object;v.liminal.seed=seed;v.liminal.place=(40,-25);v.scale=(size,size,hi);bpy.context.view_layer.update();bpy.ops.liminal.generate();return v
def cam(at,e):
    c=bpy.data.objects.new('c',bpy.data.cameras.new('c'));s.collection.objects.link(c);c.location,c.rotation_euler=at,e;s.camera=c;bpy.context.view_layer.update();return c
for seed,size,hi,rot in ((7,24,3,(1.5,.1,2.)),(12,30,3,(.3,0,-1.)),(5,24,7,(2.2,-.2,.4))):
    v=world(seed,size,hi);r=volume.root_of(v);z=min((flight.plate(o)[1].z for o in volume.members(r) if o.get('part_of')=='floor'),default=0);fl=[o for o in volume.members(r) if o.get('part_of')=='floor'];a,b=flight.plate(fl[0]);c=cam(((a.x+b.x)/2,(a.y+b.y)/2,b.z+1.4),rot);s.render.resolution_x,s.render.resolution_y=1920,1440
    names=sorted(o.name for o in bpy.data.objects);hid={o.name:o.hide_render for o in bpy.data.objects};nm=len(bpy.data.meshes);en={l.name:l.energy for l in bpy.data.lights}
    K=vfx.Kept();t=time.time();F=flight.Flight(s,v,1,8,60,K);n='%d %d m:'%(seed,size);ok(n+' taken apart',len(F.pieces)>50,'%.1f s'%(time.time()-t),len(F.pieces),{k:sum(q.kind==k for q in F.pieces) for k in ('ceiling','wall','up','thing')});ok(n+' no jump at the start or end',max(max(float(abs(q.g[1:]-q.g[:-1]).max()) for q in F.pieces),0)<2.2/round(flight.QUICK*F.fps) and max(float(max(q.g[1],q.g[-2])) for q in F.pieces)<.01)
    # nothing is lost: the surface of the copies is the surface of the originals
    dg=bpy.context.evaluated_depsgraph_get()
    def area(obs):return sum(p.area for o in obs for p in o.evaluated_get(dg).to_mesh().polygons)
    for part in ('walls','ceiling'):
        x=area([o for o in volume.members(r) if o.get('part_of')==part and not hid[o.name]]);kind={'walls':('Panel',)}
    old=area([o for o in volume.members(r) if o.type=='MESH' and not hid[o.name] and o.hide_render]);new=area([o for o in F.made if o.type=='MESH' and not o.name.startswith('Breakdown')]);ok(n+' no surface is lost',abs(old-new)<.002*old,round(old,2),round(new,2))
    M=F.path[0][0];ok(n+' starts and ends where the film camera is',(M.translation-c.matrix_world.translation).length<1e-4 and (F.path[-1][0].translation-c.matrix_world.translation).length<1e-4 and M.to_quaternion().rotation_difference(c.matrix_world.to_quaternion()).angle<1e-3)
    P=[m.translation for m,_ in F.path];Q=[m.to_quaternion() for m,_ in F.path];st=[(y-x).length for x,y in zip(P,P[1:])];tu=[x.rotation_difference(y).angle for x,y in zip(Q,Q[1:])];jerk=max(abs(y-x) for x,y in zip(tu,tu[1:]))
    ok(n+' no jump on the way',max(tu)<.12 and jerk<.02,'turn at most %.3f, changes by %.4f'%(max(tu),jerk));ok(n+' never below the floor',min(p.z for p in P)>b.z+.2,round(min(p.z for p in P),2))
    m=F.N//2;up=math.degrees(math.asin(-(F.path[m][0].to_3x3()@Vector((0,0,-1))).z));ok(n+' from above',abs(up-35.26)<1,round(up,1))
    hit=[(i,q.kind) for i in range(F.N) for q in F.pieces if q.g[i]<.6 and (q.kind not in('wall','thing') and abs(P[i].z-q.mid.z)<.15 and max(abs(P[i].x-q.mid.x),abs(P[i].y-q.mid.y))<.65 or q.face and abs(P[i].z-q.mid.z)<1.4 and flight.Flight.away(q.face,P[i])<.08) and (P[i]-P[0]).length>.12];ok(n+' never through a panel',not hit,hit[:3])
    F.show(m);bpy.context.view_layer.update();ok(n+' the ceiling is off',all(q.g[m]>.99 for q in F.pieces if q.kind not in('wall','thing')),sum(q.kind=='wall' and q.g[m]>.99 for q in F.pieces),'of',sum(q.kind=='wall' for q in F.pieces),'wall panels too')
    F.show(F.N-1);bpy.context.view_layer.update();ok(n+' everything is back in its place',all((q.ob.matrix_world.translation-q.home.translation).length<1e-4 for q in F.pieces));F.stack(60);al=F.pieces+F.floor;F.put(0);n0=sum(not q.ob.hide_render for q in al);F.put(30);n1=sum(not q.ob.hide_render for q in al);F.put(59);bpy.context.view_layer.update();ok(n+' built up piece by piece',n0<len(al)*.15 and n0<n1 and all(not q.ob.hide_render and (q.ob.matrix_world.translation-q.home.translation).length<1e-4 for q in al),n0,n1,len(al));F.close()
    ok(n+' and nothing stays behind',sorted(o.name for o in bpy.data.objects)==names and {o.name:o.hide_render for o in bpy.data.objects}==hid and len(bpy.data.meshes)==nm and s.camera==c and all(abs(l.energy-en[l.name])<1e-4 for l in bpy.data.lights))
# saved in the middle of it: opening the file again brings everything back
import tempfile
snap=lambda:({o.name:(o.hide_render,o.hide_viewport) for o in bpy.data.objects},{l.name:round(l.energy,4) for l in bpy.data.lights if l.users},bpy.context.scene.render.engine,bpy.context.scene.render.use_motion_blur,bpy.context.scene.render.use_compositing,round(bpy.context.scene.view_settings.exposure,4),bpy.context.scene.view_settings.view_transform,bpy.context.scene.camera.name,sum(m.users>0 for m in bpy.data.meshes))
s.timeline_markers.clear();s.view_settings.exposure=1.5;m0=s.timeline_markers.new('cut',frame=3);m0.camera=c;v.select_set(True);bpy.context.view_layer.objects.active=v;f0=os.path.join(tempfile.mkdtemp(prefix='limpost'),'mid.blend')
was=snap();K=vfx.Kept();K.set(s.render,use_compositing=False);vfx.png(K,s.render);vfx.clay(K,s);F=flight.Flight(s,v,1,8,60,K);F.stack(20);F.put(8);mid=snap();bpy.ops.wm.save_as_mainfile(filepath=f0)
F.close();K.back();s.camera=c;now=snap();ok('closing brings all back',now==was and not any('liminal_kept' in q for q in (*bpy.data.objects,*bpy.data.scenes,*bpy.data.lights)),[a for a,b in zip(was,now) if a!=b][:2] if now!=was else '')
bpy.ops.wm.open_mainfile(filepath=f0);s=bpy.context.scene;now=snap();ok('a file saved in the middle is whole again',mid!=was and now==was and s.timeline_markers[0].camera==s.camera and not any(o.get('liminal_flight') for o in bpy.data.objects),[(x,y) for x,y in zip(was[1:],now[1:]) if x!=y][:3],[(k,v,now[0].get(k)) for k,v in was[0].items() if now[0].get(k)!=v][:4],s.timeline_markers[0].camera,s.camera)
# a render that never starts: it is tried again, and after a few times everything is put back
import types
calls=[];real=bpy.app;closed=[];gen=(lambda:(yield))
def steps():
    try:yield 1
    finally:closed.append(1)
g=steps();next(g);vfx.RUN.update(steps=g,scene=s.name,busy=True,kept=None);h=bpy.app.handlers;h.render_complete.append(vfx.done);h.render_cancel.append(vfx.cancelled);vfx.go(lambda:calls.append(1))
for _ in range(30):
    if vfx.watch() is None:break
ok('a render that never starts is tried again, then given up cleanly',len(calls)==6 and closed==[1] and not vfx.RUN and vfx.done not in h.render_complete and 'stopped' in film.JOB_LAST['text'],len(calls));bpy.app.timers.is_registered(vfx.watch) and bpy.app.timers.unregister(vfx.watch)
g=steps();next(g);vfx.RUN.update(steps=g,scene=s.name,busy=True,kept=None);h.render_complete.append(vfx.done);vfx.go(lambda:calls.append(1));[vfx.watch() for _ in range(7)];vfx.done();vfx.watch();ok('one that starts after all goes on',vfx.RUN.get('tries')==0 and vfx.RUN and vfx.RUN['idle']==0);vfx.RUN.clear()
# an undo in the middle: all that was held on to is gone
was=snap();c=s.camera;v=next(o for o in s.objects if o.type=='MESH' and o.liminal.is_volume);K=vfx.Kept()
def steps():
    F=None
    try:
        vfx.clay(K,s);F=flight.Flight(s,v,1,8,60,K);F.stack(20);F.put(8);yield 1
    finally:
        F.close();K.back()
g=steps();next(g);bpy.ops.ed.undo_push(message='x') if not bpy.app.background else None
g.gi_frame.f_locals['F'].mats.append(bpy.data.materials.new('gone'));bpy.data.materials.remove(bpy.data.materials['gone']);K.was=[];g.gi_frame.f_locals['F'].made.clear()
vfx.RUN.update(steps=g,scene=s.name);vfx.halt();now=snap();ok('whole again when the notes here are lost',now==was and not vfx.RUN,[i for i,(x,y) in enumerate(zip(was,now)) if x!=y])
liminal.unregister();print('TEST done,',bad,'bad')
