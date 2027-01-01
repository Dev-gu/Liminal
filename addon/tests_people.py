# blender -b --factory-startup -P addon/tests_people.py -- <empty folder> : several people in one shot, with made-up pictures
import bpy,sys,os,json,math
import numpy as np
from mathutils import Vector,Quaternion
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import person,film,camtrack
liminal.register();s=bpy.context.scene;D=sys.argv[-1];N,W,H=20,320,240
for o in list(s.objects):bpy.data.objects.remove(o)
def ok(n,c,*x):print('TEST','ok  ' if c else 'FAIL',n,*x,flush=True)
# the camera looks 25 degrees down from 1.6 m; somebody stands 3 m away but was measured at 4 m; a hand is .5 m away
f=s.liminal_film;f.place=bpy.data.objects.new('Shot place',None);s.collection.objects.link(f.place);c=f.camera=bpy.data.objects.new('Cam',bpy.data.cameras.new('Cam'));s.collection.objects.link(c);c.parent=f.place;s.camera=c
q=Quaternion((1,0,0),math.radians(65));c.rotation_mode='QUATERNION';z=.75
camtrack.curves(c,'location',np.tile([0,0,1.6],(N,1)));camtrack.curves(c,'rotation_quaternion',np.tile(list(q),(N,1)));camtrack.curves(c.data,'lens',np.full((N,1),z*36))
def spot(p):
    v=q.inverted()@(Vector(p)-Vector((0,0,1.6)));return .5+v.x/-v.z*z,.5-v.y/-v.z*z*W/H,-v.z
fx,fy,fd=spot((0,3,0));hx,hy,hd=spot((0,3,1.7));print('feet',fx,fy,fd,'head',hy)
def pic(name,a,raw):
    os.makedirs(D+'/'+name,exist_ok=True);im=bpy.data.images.new('t',W,H,alpha=True,float_buffer=raw)
    im.colorspace_settings.name='Non-Color' if raw else 'sRGB';im.pixels=a[::-1].astype(np.float32).ravel()
    st=s.render.image_settings;st.file_format,st.color_mode,st.color_depth='PNG','BW' if raw else 'RGBA','16' if raw else '8'
    for k in range(1,N+1):
        p=D+'/'+name+'/%04d.png'%k
        if k==1:
            im.file_format='PNG';im.filepath_raw=p
            if raw:
                s.view_settings.view_transform='Raw';im.save_render(p,scene=s)
            else:im.save()
            data=open(p,'rb').read()
        else:open(p,'wb').write(data)
    bpy.data.images.remove(im)
yy,xx=np.mgrid[0:H,0:W];yy=(yy+.5)/H;xx=(xx+.5)/W
man=(abs(xx-fx)<.08)&(yy>max(hy,0))&(yy<fy);hand=(xx-.6)**2+(yy-.5)**2<.01
for n,m,d,col in(('',man,4.,(.8,.1,.1)),(' 2',hand,.5,(.1,.8,.1))):
    a=np.zeros((H,W,4));a[...,:3]=col;a[...,3]=m
    for t in('person','light'):pic(t+n,a,False)
    a=np.zeros((H,W,4));a[...,:3]=(m*d/16)[...,None];a[...,3]=1;pic('depth'+n,a,True)
row=lambda k,m,d,feet,whole:[k,d,float(m.mean()),float(xx[m].mean()),float(yy[m].mean()),float(yy[m].max()),float(yy[m].min()),feet,whole]
json.dump({'frames':N,'size':[W,H],'scale':1,'people':[],'layers':[{'scale':1,'people':[row(k,man,4.,1,1) for k in range(1,N+1)]},{'scale':None,'people':[row(k,hand,.5,0,0) for k in range(5,N+1)]}]},open(D+'/clip.json','w'))
got=person.add(D,s,c);f.person=got[0];ok('one shape each',len(got)==2,[o.name for o in got]);who,rest=person.everyone(f.place);ok('both are found, a back each and one body below the picture',who==got and sorted(o.name.split(' (')[0] for o in rest)==['Person 2 back','Person back','Person body'],[o.name for o in rest])
s.frame_set(8);dg=bpy.context.evaluated_depsgraph_get()
def pts(o):
    e=o.evaluated_get(dg);m=e.to_mesh();return np.array([e.matrix_world@v.co for v in m.vertices])
P,Q=pts(got[0]),pts(got[1]);ok('feet are on the floor',abs(P[:,2].min())<.12 and abs(P[P[:,2].argmin()][1]-3)<.35,'lowest',P[P[:,2].argmin()].round(2),'factor',round(got[0]['feet'],3));ok('hand is near, person far',np.median(Q[:,1])<1<np.median(P[:,1]),round(float(np.median(Q[:,1])),2),round(float(np.median(P[:,1])),2))
bo=next(o for o in rest if 'body' in o.name.split(' (')[0]);ok('no second body inside somebody seen whole',bo.evaluated_get(dg).matrix_world.translation.z<-9)
ok('nobody is below the floor',P[:,2].min()>0,round(float(P[:,2].min()),3));bk=pts(next(o for o in rest if o.name.startswith('Person back')));ok('a body as thick as a body',.05<np.percentile(bk[:,1],90)-np.median(P[:,1])<.4 and bk[:,2].min()>0,round(float(np.percentile(bk[:,1],90)-np.median(P[:,1])),2))
# somebody seen only from the hips down, measured at 2 m, in the same layer as somebody measured rightly; and a hand from below
E=person.Eye(c,W,H);hang=[[k,2.,.01,fx,fy-.1,fy,0.,0,0] for k in range(1,9)];tall=[[k,3.2,.05,fx,.5,fy,.3,1,1] for k in range(13,21)];up=[[k,.5,.05,.6,.8,.999,.6,0,0] for k in range(1,9)]
ok('legs from above are somebody standing',person.legs(hang+tall)==set(range(1,9)) and not person.legs(up)and not person.legs(tall));m=person.stand(hang+tall,E,N);want=-1.6/E.ray(1,fx,fy)[1].z;ok('each one stands on the floor by themselves',m is not None and abs(m[3]*2-want)<.05*want and abs(m[15]*3.2-want)<.05*want,None if m is None else (m[[3,10,15]].round(2),round(want,2)));ok('a hand stands nowhere',person.stand(up,E,N) is None)
# the own leg, looked down at: comes in from below, its tip is the foot on the floor; the same rows without the word leg are a hand
own=[[k,.3,.09,fx,.8,.999,fy,0,0,1,fx,.33] for k in range(1,9)];m=person.stand(own,E,N);pos,d=E.ray(1,fx,fy);z=pos.z+d.z*.33*m[3] if m is not None else 9;ok('the own foot is on the floor',abs(z)<.1,round(float(z),3));ok('without the word leg it is a hand',person.stand([q[:9]+[0]+q[10:] for q in own],E,N) is None)
# the filmed floor as a ruler: the model says everything is twice as far away, a table stands in the picture; then the same leg without any word for it, and an arm that hangs down
gx,gy=np.meshgrid((np.arange(96)+.5)/96,(np.arange(72)+.5)/72);G=np.zeros((N,72,96),np.float16)
for k in range(1,N+1):
    t=np.array([[-1.6/min(-.05,E.ray(k,x,y)[1].z) for x in gx[0]] for y in gy[:,0]]);t=np.minimum(t,9);t[20:44,60:]*=.6;G[k-1]=2*t
np.savez(D+'/place.npz',k=np.arange(1,N+1),d=G);T=person.ruler(D,[],E,N);ok('the floor says how far things are',T is not None and abs(T-.5).max()<.03,None if T is None else T[[0,9]].round(3))
far=-1.6/E.ray(1,fx,fy)[1].z;leg=[[k,.3,.09,fx,.8,.999,fy,0,0,0,fx,.3*far*2/2.,2.] for k in range(1,9)];m=person.stand(leg,E,N,None,T);z=1.6+E.ray(1,fx,fy)[1].z*leg[0][11]*m[3];ok('a foot is known by its distance alone',abs(z-.05)<.02,round(float(z),3))
arm=[[k,.3,.09,fx,.8,.999,fy,0,0,0,fx,.36,1.] for k in range(1,9)];m=person.stand(arm,E,N,None,T);ok('an arm stays an arm, at its true distance',abs(m[3]*.3-.5)<.03,round(float(m[3]*.3),3));m=person.stand([q[:12]+[3.] for q in arm],E,N,None,T);ok('and is never longer than an arm',m[3]*.36<.82,round(float(m[3]*.36),3))
big=[[k,1.,.3,.5,.5,.999,.1,0,1,0,.5,1.,3.,.2 if k in(3,7) else 0] for k in range(1,9)];m=person.stand(big,E,N,None,T);ok('a head says it better than the floor',abs(m[4]-.6)<.02,round(float(m[4]),3));os.remove(D+'/place.npz')
lean=np.zeros((H,W,4));lean[...,:3]=(man*np.clip(4-1.2*(yy-.5),3,5)/16)[...,None];lean[...,3]=1;keep={k:open(D+'/depth/%04d.png'%k,'rb').read() for k in range(1,N+1)};pic('depth',lean,True);l2=person.upright(D+'/depth',json.load(open(D+'/clip.json'))['layers'][0]['people'],person.Eye(c,W,H),N,None);ok('a measured lean is noticed',l2 is not None and l2[7,0]>.15,None if l2 is None else l2[7].round(2))
for k,q in keep.items():open(D+'/depth/%04d.png'%k,'wb').write(q)
got[1]['distance']=2.;got[1].update_tag();s.frame_set(9);s.frame_set(8);dg=bpy.context.evaluated_depsgraph_get();ok('farther slider',abs(np.median(pts(got[1])[:,1])/np.median(Q[:,1])-2)<.1);got[1]['distance']=1.
for o in s.objects:
    if o.type=='LIGHT':bpy.data.objects.remove(o)
l=bpy.data.objects.new('L',bpy.data.lights.new('L','SUN'));l.data.energy=4;s.collection.objects.link(l);l.rotation_euler=(.5,0,0)
s.render.engine='CYCLES';s.cycles.samples=16;s.cycles.device='CPU';s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage=W,H,100;s.view_settings.view_transform='Standard';s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8'
def shot(n):
    s.render.filepath=D+'/'+n;bpy.ops.render.render(write_still=True);im=bpy.data.images.load(D+'/'+n+'.png');a=np.array(im.pixels[:]).reshape(H,W,4)[::-1][...,:3];return a
s.frame_set(8);A=shot('both');at=lambda a,x,y:a[int(y*H),int(x*W)];g=at(A,.6,.5);r=at(A,fx,.35);ok('hand is in front, person behind',g[1]>g[0]*2 and r[0]>r[1]*2,g.round(2),r.round(2))
bpy.ops.liminal.hide_person(name=got[1].name);B=shot('one');g=at(B,.6,.5);ok('hiding one leaves the other',g[1]<=g[0]*1.5 and at(B,fx,.35)[0]>.05,g.round(2));bpy.ops.liminal.hide_person(name=got[1].name);ok('and back',not got[1].hide_render)
P0=camtrack.filmed(f.place);ok('the shot knows where people stand',len(P0)>3 and all(abs(p.y-3)<.4 and abs(p.x)<.2 for _,p in P0),P0[0][1].to_tuple(2))
me=bpy.data.meshes.new('w');me.from_pydata([(-9,-9,0),(9,-9,0),(9,9,0),(-9,9,0)],[],[(0,1,2,3)]);fl=bpy.data.objects.new('floor',me);s.collection.objects.link(fl);[setattr(o,'hide_viewport',True) for o in got+rest];bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();ok('free floor is fine',camtrack.roomy(s,dg,f.place.matrix_world,P0))
me=bpy.data.meshes.new('w');me.from_pydata([(-9,3.1,0),(9,3.1,0),(9,3.1,3),(-9,3.1,3)],[],[(0,1,2,3)]);wa=bpy.data.objects.new('wall',me);s.collection.objects.link(wa);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();ok('a wall in their back is not',not camtrack.roomy(s,dg,f.place.matrix_world,P0))
# a wall half a hand before the person: brought out in the chosen pictures, covering the same spot, and only there
s.frame_start,s.frame_end=1,N;me=bpy.data.meshes.new('w');me.from_pydata([(-9,2.8,-1),(9,2.8,-1),(9,2.8,4),(-9,2.8,4)],[],[(0,1,2,3)])
if person.everyone(f.place)[0]:
    o=person.everyone(f.place)[0][0];o.hide_viewport=False;w=bpy.data.objects.new('near wall',me);s.collection.objects.link(w)
    def seen(k):s.frame_set(k);p=pts(o);e=o.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world;q=np.array([e.inverted()@Vector(x) for x in p]);q=q[q[:,2]<-.01];return p[:,1].max(),np.percentile(q[:,0]/-q[:,2],[0,50,100]),np.percentile(q[:,1]/-q[:,2],[0,50,100])
    a,b=seen(15),seen(2);n,near=person.in_front(s,o,15,16);c2,d=seen(15),seen(2);ok('in front of the wall',n==2 and a[0]>2.8>c2[0]+.02 and .5<near<1,n,round(near,3),round(float(a[0]),2),round(float(c2[0]),2));ok('covers the same spot',np.allclose(a[1],c2[1],atol=1e-3) and np.allclose(a[2],c2[2],atol=1e-3));ok('other pictures stay',abs(b[0]-d[0])<1e-3);ok('nothing to do is nothing done',person.in_front(s,o,15,16)[0]==0)
else:print('TEST FAIL nobody left for the wall test')
bpy.data.objects.remove(w)
e=bpy.data.objects.new('Mine',None);s.collection.objects.link(e);film.join_group(f,s,[e]);film.drop(f);ok('all go together, own things stay','Mine' in s.objects and not [o for o in s.objects if o.get('liminal_person') or o.get('liminal_body')])
liminal.unregister();print('TEST done')
