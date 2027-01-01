# blender -b --factory-startup -P addon/tests_sound.py : the echo follows the room somebody is in
import bpy,sys,os,time,wave,tempfile,math
import numpy as np
from mathutils import Vector as V
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import sound,echo,volume
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;bad=0;T0=time.time();D=tempfile.mkdtemp(prefix='limsnd');R=48000
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,'(%.0f s)'%(time.time()-T0),flush=True)
def clear():
    for o in list(s.objects):bpy.data.objects.remove(o)
def mat(n):return bpy.data.materials.get(n) or bpy.data.materials.new(n)
def face(P,m,part):
    me=bpy.data.meshes.new(part);me.from_pydata(P,[],[(0,1,2,3)]);me.materials.append(mat(m));o=bpy.data.objects.new(part,me);s.collection.objects.link(o);o['part_of']=part
def room(x,y,w,l,h,wall='Liminal wallA',floor='Liminal carpet',ceil='Liminal ceil',door=None):
    a,b,c,d=(x,y),(x+w,y),(x+w,y+l),(x,y+l)
    face([(*a,0),(*b,0),(*c,0),(*d,0)],floor,'floor');face([(*a,h),(*b,h),(*c,h),(*d,h)],ceil,'ceiling')
    for k,(p,q) in enumerate(((a,b),(b,c),(c,d),(d,a))):
        if k==door:  # a gap of 1.2 m in the middle
            m=[(p[i]+q[i])/2 for i in (0,1)];L=math.dist(p,q);u=[(q[i]-p[i])/L*.6 for i in (0,1)]
            for e,f in ((p,[m[0]-u[0],m[1]-u[1]]),([m[0]+u[0],m[1]+u[1]],q)):face([(*e,0),(*f,0),(*f,h),(*e,h)],wall,'walls')
        else:face([(*p,0),(*q,0),(*q,h),(*p,h)],wall,'walls')
def at(p,q=(0,.4,0)):
    bpy.context.view_layer.update();r=echo.Rooms(s,[p]);t=time.time();a=r.answer(V(p),V(p)+V(q),V((1,0,0)));return a and (*a,float((a[0]**2).sum(1).mean()),time.time()-t)
def dies(h):  # seconds until it is 60 dB weaker, from the fall between 5 and 25 dB
    e=np.cumsum((h**2).sum(0)[::-1])[::-1];e=10*np.log10(e/e[0]+1e-20);a,b=np.argmax(e<-5),np.argmax(e<-25);return (b-a)/R*3
r={}
for n,a in dict(closet=(1.6,1.6,2.6),room=(4,4,2.6),hall=(30,30,2.6),tall=(24,24,9),tiles=(12,16,5,'Liminal wTileW','Liminal fTileB','Liminal cConc'),soft=(4,4,2.6,'Liminal wSoft')).items():
    clear();room(0,0,*a);r[n]=at((a[0]*.45,a[1]*.4,1.5));print('TEST     ',n,'dies away in %.2f s, strength %.3f, %.2f s of work'%(dies(r[n][0]),r[n][2],r[n][3]))
t={k:dies(v[0]) for k,v in r.items()};e={k:v[2] for k,v in r.items()}
ok('a big room rings longer than a small one',t['hall']>1.25*t['room'] and t['tall']>1.6*t['hall'] and t['closet']<t['hall'])
ok('and answers more softly',e['closet']>2*e['room']>4*e['hall'])
ok('tiles ring for seconds',1.5<t['tiles']<6);ok('padding hardly at all',t['soft']<.75*t['room'])
def sabine(w,l,h,A):  # what the textbook says for a room with these surfaces
    S=[w*l,w*l,2*h*(w+l)];a=sum(x*q for x,q in zip(S,A));return .161*w*l*h/(-sum(S)*math.log(1-a/sum(S)))
B=sabine(12,16,5,(.05,.05,.05));m=dies(np.stack([sound.filt(x,600,1600) for x in r['tiles'][0]]));ok('close to the formula for a hard room',.8*B<m<1.25*B,round(m,2),round(B,2))
clear();room(0,0,30,30,2.6);a,b=at((1.,15,1.5)),at((15,15,1.5));f=lambda h:np.argmax(np.cumsum((h[0]**2).sum(0))>.02*(h[0]**2).sum());ok('close by a wall it comes back sooner',f(a)<f(b)*1.05,f(a),f(b));ok('and more to the ear that faces it',(a[0][0]**2).sum()>1.1*(a[0][1]**2).sum())
clear();ok('no rooms: no echo of any',echo.Rooms(s,[(0,0,1)]).tree is None);face([(0,0,0),(9,0,0),(9,9,0),(0,9,0)],'Liminal carpet','floor');x=at((4,4,1.5));ok('out in the open next to nothing comes back',x is None or x[2]<.16,x and x[2])
# from a small room through a door into a big one, saying the same short thing all along
clear();room(0,0,3,3,2.6,door=1);room(3,-12,27,27,4.5,door=3)
c=bpy.data.cameras.new('c');cam=bpy.data.objects.new('c',c);s.collection.objects.link(cam);s.camera=cam;s.render.fps=30;s.frame_start,s.frame_end=1,300
for f,x in ((1,1.2),(120,1.2),(180,14),(300,14)):cam.location=(x,1.5,1.5);cam.rotation_euler=(math.pi/2,0,0);cam.keyframe_insert('location',frame=f)
N=R*10;v=np.zeros(N);g=np.random.default_rng(2)
for k in range(10):v[k*R+4000:k*R+7000]=g.standard_normal(3000)*np.hanning(3000)*.5
p=D+'/v.wav'
with wave.open(p,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(R);w.writeframes((v*32000).clip(-32767,32767).astype('<i2').tobytes())
def bake(**k):
    q=D+'/o.wav';t=time.time();sound.bake(s,q,hum=0,air=0,clip=p,**k)
    with wave.open(q) as w:return np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,2).T/32767.,time.time()-t
y,t=bake();d,_=bake(echo=0.);late=lambda k:(y[:,k*R+7000+4800:k*R+7000+24000]**2).sum()/(y[:,k*R+4000:k*R+7000]**2).sum();print('TEST      tails',['%.5f'%late(k) for k in range(10)],'%.1f s of work'%t)
ok('the tail grows on the way into the big room',np.mean([late(k) for k in (7,8,9)])>2.*np.mean([late(k) for k in (0,1,2)]));ok('it stays as it is while standing',max(late(k) for k in (0,1,2))<2*min(late(k) for k in (0,1,2)))
ok('nothing clicks',np.abs(np.diff(y[:,R*4+16000:R*5+3000])).max()<.05);ok('echo 0: only the voice',(d[:,7000+4800:R]**2).sum()<1e-4)
clear();s.camera=None;bpy.ops.liminal.volume();o=bpy.context.object;o.liminal.seed=11;o.liminal.place=(310,-77);o.scale=(20,20,3);bpy.ops.liminal.generate();M=volume.root_of(o).matrix_world;q=M@V((5.2,1,1.5));t=time.time();h=echo.Rooms(s,[q]);n=time.time()-t;x=h.answer(q,q+V((0,.4,0)),V((1,0,0)));ok('real rooms answer',x is not None and .15<dies(x[0])<2,'%.2f s, strength %.3f, reading them took %.1f s, the echo %.2f s'%(dies(x[0]),(x[0]**2).sum(1).mean(),n,time.time()-t-n))
names={m.name for o in s.objects if o.get('part_of') in echo.SURFACES for m in o.data.materials if m};ok('surfaces are known',tuple(echo.swallows('Liminal carpet.003'))!=tuple(echo.PAPER)!=tuple(echo.swallows('Liminal wConc')),len(names))
import shutil;shutil.rmtree(D,ignore_errors=True);liminal.unregister();print('TEST done,',bad,'bad')
