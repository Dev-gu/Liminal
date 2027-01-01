# blender -b --factory-startup -P addon/tests_follow.py : a stand-in that does what somebody in a film did, the camera turned to oneself, and a character of one's own. The person is made up
import bpy,sys,os,math
import numpy as np
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import gait,double,figure,custom,person;from mathutils import Matrix,Vector
liminal.register();s=bpy.context.scene;bad=0;fps=30
for o in list(s.objects):bpy.data.objects.remove(o)
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,flush=True)
def path(kind,n=210):
    t=np.arange(n)/fps;u=gait.ease((t-2.5)/.9);walk=1.1 if 'walk' in kind else 0
    r=np.stack([walk*t,0*t],1);body=0*t;cam=0*t;out=np.full(n,.34)
    if 'self' in kind:
        cam=math.pi*u
        if 'back' in kind:cam=cam-math.pi*gait.ease((t-5)/.8)*(-1 if 'on' in kind else 1);out=.34+.19*(u-gait.ease((t-5)/.8))
        else:out=.34+.19*u
    if 'around' in kind:body=math.pi*gait.ease((t-2.5)/1.1);cam=body.copy();r=np.cumsum(np.stack([np.cos(body),np.sin(body)],1)*walk/fps,0)
    d=np.stack([np.cos(body),np.sin(body)],1);p=np.c_[r+d*out[:,None],1.45+0*t+.01*np.sin(t*7)]
    f=np.stack([np.cos(cam),np.sin(cam),-.05+0*t],1);f/=np.linalg.norm(f,axis=1)[:,None];l=np.stack([-np.sin(cam),np.cos(cam),0*t],1);return p,f,l,np.cross(f,l),r,body
for k,want in(('walk',0),('walk around',0),('stand around',0),('walk self',1),('stand self',1),('walk self back',2),('stand self back on',2)):
    p,f,l,u,r,body=path(k);w=[];gait.holder(p,f,l,u,fps,lambda x,y,z:0.,None,1.75,'CAMCORDER',1,.34,None,w,'AUTO');W,P=w[0];o=W.own if W.own is not None else np.zeros(W.n)
    got=(bool(o[-1]>.5),bool(o.max()>.5));right=got==((want==1),(want>0));e=np.linalg.norm(W.root-r,axis=1)
    turn=np.abs(np.angle(np.exp(1j*(W.yaw-body))))
    ok('vlog hold, '+k,right and e.max()<.20 and turn[20:].max()<.6,*got,'body off %.2f m'%e.max())

# ---- somebody in a film: a walk with the shake that following a clip has, and a gap in the middle
N=150;s.frame_start,s.frame_end,s.render.fps=1,N,fps;bpy.ops.mesh.primitive_plane_add(size=60);bpy.context.object['part_of']='floor'
W,X=gait.walker(np.stack([0*np.arange(N),-np.arange(N)*1.2/fps],1),fps,lambda x,y,z:0.,np.full(N,1.2),1.75,1);rng=np.random.default_rng(3)
shake=np.cumsum(rng.normal(0,.0012,X.shape),0);shake-=np.linspace(0,1,N)[:,None,None]*shake[-1];Y=X+shake+rng.normal(0,.0015,X.shape);there=np.ones(N,bool);there[70:85]=False
ok('as tall as they are',abs(gait.size_of(Y[there],figure.made(s.liminal_double.me,1.75)['shares'])-1.75)<.12,round(float(gait.size_of(Y[there],figure.made(s.liminal_double.me,1.75)['shares'])),2))
keep=double.limbs,double.filmed;double.limbs=lambda sc:[(0,there,Y)];double.filmed=lambda sc:[]
p=s.liminal_double
for who in('suit','casual'):
    p.me.who=who;out=double.follower(s,np.zeros((N,4,3)),None);o=out[0];low,off=[],[]
    for f in(5,30,55,100,140):
        s.frame_set(f+1);e=o.evaluated_get(bpy.context.evaluated_depsgraph_get());b=np.array([e.matrix_world@Vector(c) for c in e.bound_box]);low.append(round(float(b[:,2].min()),3));off.append(float(np.linalg.norm((b[:,:2].min(0)+b[:,:2].max(0))/2-X[f,70,:2])))
    ok('feet on the floor, '+who,min(low)>-.06 and max(low)<.07,low);ok('where the person was, '+who,max(off)<.35,round(max(off),2))
    s.frame_set(78);gone=o.hide_render;s.frame_set(30);ok('away while nobody is seen, '+who,gone and not o.hide_render)
    for q in out:bpy.data.objects.remove(q)
double.limbs,double.filmed=keep
# ---- whoever films in a mirror: light goes through hair, so the hair has to be there for such light too
c=bpy.data.objects.new('c',bpy.data.cameras.new('c'));s.collection.objects.link(c);s.camera=c;c.rotation_euler=(math.pi/2,0,0)
for f,y in((1,0),(N,3)):c.location=(0,y,1.5);c.keyframe_insert('location',frame=f)
p.me.who='casual';double.refresh(s);L=double.shadows(s);ok('seen in mirrors, hair too',L and all(o.visible_glossy and o.visible_transmission and not o.visible_camera for o in L if o.visible_glossy) and any(o.visible_glossy for o in L),len(L))
# ---- a character of one's own: our own person with the names of another maker
NAMES={'pelvis':'Hips','spine_01':'Spine','spine_02':'Spine1','spine_03':'Spine2','neck_01':'Neck','head':'Head'}
for a,S in(('_l','Left'),('_r','Right')):NAMES|={'clavicle'+a:S+'Shoulder','upperarm'+a:S+'Arm','lowerarm'+a:S+'ForeArm','hand'+a:S+'Hand','thigh'+a:S+'UpLeg','calf'+a:S+'Leg','foot'+a:S+'Foot','ball'+a:S+'ToeBase'}
p.them.who='casual';m=figure.made(p.them,1.8);n,A,E,up=m['who'];n=list(n);a=bpy.data.armatures.new('Rig');r=bpy.data.objects.new('Rig',a);s.collection.objects.link(r);bpy.context.view_layer.objects.active=r;bpy.ops.object.mode_set(mode='EDIT')
for i,q in enumerate(n):
    if q in NAMES:b=a.edit_bones.new('mixamorig:'+NAMES[q]);b.head,b.tail=A[i],E[i] if np.linalg.norm(E[i]-A[i])>.005 else A[i]+(0,0,.03)
def over(j):
    while j>=0 and n[j] not in NAMES:j=up[j]
    return j
for i,q in enumerate(n):
    if q in NAMES and over(up[i])>=0:a.edit_bones['mixamorig:'+NAMES[q]].parent=a.edit_bones['mixamorig:'+NAMES[n[over(up[i])]]]
bpy.ops.object.mode_set(mode='OBJECT');me=bpy.data.meshes.new('Skin');me.from_pydata(m['v'].tolist(),[],[list(dict.fromkeys(q)) for q in m['f'].tolist()]);k=bpy.data.objects.new('Skin',me);s.collection.objects.link(k);k.parent=r;k.modifiers.new('a','ARMATURE').object=r
from liminal import human
low_=human.data()['twist'];G={}
for i in range(len(me.vertices)):
    for b,w in zip(m['bi'][i],m['bw'][i]):
        if w>0:G.setdefault(over(low_[b-len(n)] if b>=len(n) else b),[]).append((i,float(w)))
for b,l in G.items():
    g=k.vertex_groups.new(name='mixamorig:'+NAMES[n[b]])
    for i,w in l:g.add([i],w,'ADD')
r.scale=(.02,)*3;r.rotation_euler=(0,0,1.1);p.them.who='custom';p.them.mine=r;p.figure=True;double.refresh(s);F=double.figures(s);ok('your own character walks',len(F)==1,[o.name for o in F])
s.frame_set(40);e=F[0].evaluated_get(bpy.context.evaluated_depsgraph_get());z=[(e.matrix_world@Vector(c))[2] for c in e.bound_box];ok('on its feet and as tall as asked',abs(min(z))<.06 and abs(max(z)-min(z)-p.size)<.12,round(min(z),3),round(max(z),2));ok('its own rig stays as it is',abs(r.scale[0]-.02)<1e-6 and not r.animation_data)
ok('nothing is made twice',double.refresh(s)==0)
print('DONE',bad);sys.exit(bad)
