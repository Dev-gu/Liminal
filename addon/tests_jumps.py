# blender -b --factory-startup -P addon/tests_jumps.py [-- recording.hfcs ...] : jumps in the phone's tracking are found and taken out, real fast movement is not touched
import bpy,sys,os,math,types
import numpy as np
from mathutils import Euler,Matrix,Vector
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import film,camtrack
bpy.ops.wm.read_factory_settings(use_empty=True);liminal.register();s=bpy.context.scene;f=s.liminal_film;bad=0
def ok(t,what,more=''):
    global bad
    bad+=not t;print('TEST','ok  ' if t else 'FAIL',what,more,flush=True)
class T:
    """A made up recording: P, one place for each picture"""
    def __init__(q,P,fps=60):
        q.pos=[Vector(p) for p in P];q.fps,q.frames,q.length,q.floor,q.w=fps,len(P),len(P)/fps,0.,1
    def at(q,t):
        x=min(max(t*q.fps,0),len(q.pos)-1);i=min(int(x),len(q.pos)-2);return q.pos[i].lerp(q.pos[i+1],x-i),Euler((math.pi/2,0,0)).to_quaternion(),.75
def walk(n,fps=60):
    t=np.arange(n)/fps;return np.c_[.5*np.sin(t*.8),t*.9,1.5+.02*np.sin(t*11)]
def leap(P,at,d,shape=(.72,.93,1)):
    P=P.copy()
    for i,x in enumerate(shape):P[at+i:at+i+1]+=np.array(d)*x
    P[at+len(shape):]+=d;return P
n=1200;W=walk(n);t=np.arange(n)/60
J=leap(leap(W,400,(.05,-.17,.065)),800,(-.03,.05,0));g=camtrack.jumps(T(J))
ok([a for a,*_ in g]==[400,800] and all(np.linalg.norm(o-np.array(d))<.006 for (_,_,o,_),d in zip(g,((.05,-.17,.065),(-.03,.05,0)))),'two leaps in a walk are found, with how far they go',[(a,b,[round(float(x),3) for x in o]) for a,b,o,_ in g])
C=J-camtrack.slips(T(J),g);d=np.linalg.norm(np.diff(C,axis=0),axis=1)
ok(np.abs(C-W)[:,:2].max()<.012 and d.max()<.03,'without them the walk is what it really was','%.1f cm at most'%(100*np.abs(C-W)[:,:2].max()))
ok(np.abs(C[:200,2]-W[:200,2]).max()<1e-3 and np.abs(C[-300:,2]-J[-300:,2]).max()<1e-3 and np.abs(np.diff(C[:,2]-W[:,2])).max()<.0012,'the height stays the one the phone measured, before and after')
g30=camtrack.jumps(T(leap(walk(600,30),300,(.2,.1,0)),30));ok(len(g30)==1 and g30[0][0]==300,'also at 30 pictures a second')
fast={'waving the phone about':W+np.c_[.35*np.sin(t*2*math.pi*1.8)*np.exp(-((t-10)/2)**2),0*t,0*t],
 'running off all at once':np.c_[0*t,np.where(t<8,0,2.2*np.clip(t-8,0,.12)**2/.24+2.2*np.clip(t-8.12,0,None)),0*t+1.5],
 'stopping dead':np.c_[0*t,np.minimum(t,9)*1.6,0*t+1.5],
 'a knock against something':W+np.c_[0*t,.02*np.exp(-np.clip(t-9,0,None)*18)*np.sin(np.clip(t-9,0,None)*60)*(t>9),0*t],
 'being put down on the floor hard':np.c_[0*t,0*t,np.maximum(.05,1.5-4.9*np.clip(t-6,0,None)**2)],
 'the small corrections every phone makes':sum((leap(W,k,(.004*(-1)**k,.006,0),(.6,.85,1))-W for k in range(60,1140,12)),W)}
Z=W.copy();Z[500:530]=Z[500];fast['a track that stood still and caught up']=Z
for k,P in fast.items():ok(not camtrack.jumps(T(P)),'left alone: '+k)
both=W+np.c_[.35*np.sin(t*2*math.pi),0*t,0*t];g=camtrack.jumps(T(leap(both,610,(0,.15,0))));ok(len(g)==1 and abs(g[0][0]-610)<2 and np.linalg.norm(g[0][2]-np.array((0,.15,0)))<.03,'a leap in the middle of fast movement is found, the movement stays',[q[:3] for q in g])
# with the camera, somebody and their shadow body
def clip(steady,start=1):
    global b,cam,body
    f.shots.clear();f.shots.add();f.now=f.shot=0;f.steady=steady;tr=T(J);f.place,f.camera=camtrack.make_camera(tr,s,'Clip');s.frame_end=camtrack.many(tr,s);f.start,f.length,f.uid,f.clip=1,s.frame_end,1,'x.zip'
    b,cam=f.place,f.camera;body=bpy.data.objects.new('Body',bpy.data.meshes.new('Body'));s.collection.objects.link(body);body.parent=b;body['liminal_body']='1';body.location=(.2,1,0)
    film.leaps(f,tr)
    if steady:film.mend(f,True,tr)
    film.stow(f);return tr
s.render.fps=60
tr=clip(True);ok([q[:2] for q in film.jumps(f)][0][0]==400 and cam['mended'],'a new clip gets it by itself',film.jumps(f))
way=lambda:np.array([camtrack.pose(cam,k)[0] for k in range(1,f.length+1)])
A=way();ok(np.linalg.norm(np.diff(A,axis=0),axis=1).max()<.03,'the camera does not leap any more')
s.frame_set(1000);bpy.context.view_layer.update();x=np.array(body.matrix_world.translation);film.mend(f,False,tr);B=way();s.frame_set(1000);bpy.context.view_layer.update();y=np.array(body.matrix_world.translation)
ok(np.allclose((y-x)[:2],(B-A)[999][:2],atol=1e-3) and abs(y[2]-x[2])<1e-5,'the shadow body goes along over the floor and stays on it')
ok(np.linalg.norm(np.diff(B,axis=0),axis=1).max()>.1,'put back: as the phone wrote it');film.mend(f,True,tr);ok(np.allclose(way(),A,atol=2e-4),'and out again, the same as before')
tr=clip(False);ok(film.jumps(f) and not cam.get('mended'),'switched off: only told, nothing changed')
b.keyframe_insert('location',frame=399);b.location.x+=.1;b.keyframe_insert('location',frame=403);k0=[camtrack.placed(b,k) for k in(1,401,900)];film.mend(f,True,tr);ok(all(m==w for m,w in zip(k0,[camtrack.placed(b,k) for k in(1,401,900)])),'keyframes made by hand stay as they are')
film.stage(s);ok(len(film.stands(f))>1,'the sound knows')
for p in sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else ():
    r=camtrack.Track(p);g=camtrack.jumps(r);C=np.array([tuple(q) for q in r.pos])-camtrack.slips(r,g);print('REAL',os.path.basename(p),[(a,b,round(float(np.linalg.norm(o))*100,1)) for a,b,o,_ in g],'longest step before %.1f after %.1f cm'%tuple(100*np.linalg.norm(np.diff(Q,axis=0),axis=1).max() for Q in(np.array([tuple(q) for q in r.pos]),C)))
print('TEST done,',bad,'bad')
