# blender -b --factory-startup -P addon/tests_tracked.py : a shot somebody tracked with another program comes in, in a scene with settings of its own, and what is left behind for other add-ons. Without the AI: the cutout is drawn here
import bpy,sys,os,json,subprocess,tempfile,shutil
import numpy as np
from mathutils import Vector
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import film,camtrack,person
bpy.ops.wm.read_factory_settings(use_empty=True);liminal.register();s=bpy.context.scene;f=s.liminal_film;r=s.render;bad=0
def ok(t,what,more=''):
    global bad
    bad+=not t;print('TEST','ok  ' if t else 'FAIL',what,more,flush=True)
D=tempfile.mkdtemp(prefix='liminal_tracked_');N,W,H=12,160,90
def movie(name,rate=24):
    p=os.path.join(D,name);subprocess.run(['ffmpeg','-loglevel','error','-y','-f','lavfi','-i','testsrc2=s=%dx%d:r=%d:d=%.4f'%(W,H,rate,N/rate),'-pix_fmt','yuv420p',p],check=True);return p
v,w=movie('mine.mp4'),movie('other.mp4')
def track(video,rate=24):
    """What CamTrack AR writes: walking ahead at 1.5 m"""
    key=lambda k,x,y,z:'<Key Time="%d"><Value><FXPoint3_32f X="%f" Y="%f" Z="%f"/></Value></Key>'%(round(k*1000/rate),x,y,z);q=1000/2.8352
    o='<A><MediaAsset><Filename>%s</Filename></MediaAsset><AudioVideoSettings><Width>%d</Width><Height>%d</Height><FrameRate>%d</FrameRate><FrameCount>%d</FrameCount></AudioVideoSettings><CameraLayer><PropertyManager><position><Animation>%s</Animation></position><orientation><Animation>%s</Animation></orientation><zoom><Default><float>%f</float></Default></zoom></PropertyManager></CameraLayer></A>'%(os.path.basename(video),W,H,rate,N,''.join(key(k,0,1.5*q,-k*.03*q) for k in range(N)),''.join(key(k,0,0,0) for k in range(N)),.75*W)
    d=video[:-4];os.makedirs(d,exist_ok=True);shutil.copy(video,d);p=os.path.join(d,'t.hfcs');open(p,'w').write(o);return p
# ---- somebody's scene: numbered from 1001, 25 pictures a second, a lens that bends and is shifted
r.resolution_x,r.resolution_y,r.fps,r.use_motion_blur,r.motion_blur_shutter,s.frame_start,s.frame_end=320,180,25,False,.33,1001,1008
u=bpy.data.objects.new('Solved',bpy.data.cameras.new('Solved'));s.collection.objects.link(u);s.camera=u;u.data.lens,u.data.shift_x,u.data.shift_y=26,.02,-.01
for k,(x,a) in {1001:((0,0,1.5),(1.3,0,0)),1000+N:((.6,.4,1.6),(1.4,.05,.3))}.items():
    u.location,u.rotation_euler=x,a
    for q in('location','rotation_euler'):u.keyframe_insert(q,frame=k)
c=bpy.data.movieclips.load(v);c.frame_start=1001;k=c.tracking.camera;k.sensor_width,k.focal_length,k.k1,k.k2=36,26,-.15,.03
b=u.data.background_images.new();b.source,b.clip='MOVIE_CLIP',c;s.active_clip=c
mine=lambda:(r.resolution_x,r.resolution_y,r.fps,round(r.fps_base,4),r.use_motion_blur,round(r.motion_blur_shutter,3),s.frame_start,s.frame_end);was=mine()
ok(bpy.ops.liminal.tracked()=={'FINISHED'},'one button, the clip is found behind the camera',os.path.basename(f.video))
ok(mine()==was,'the settings of the scene stay',mine());ok(f.start==1001 and f.length==N,'the clip begins where it began',(f.start,f.length))
from bpy_extras.object_utils import world_to_camera_view as see
worst=0
for q in range(1001,1001+N):
    s.frame_set(q);bpy.context.view_layer.update()
    for z in((0,0,-3),(1,.4,-4)):X=u.matrix_world@Vector(z);worst=max(worst,(see(s,f.camera,X).xy-see(s,u,X).xy).length)
ok(worst<1e-4,'the camera is taken over exactly','%.6f'%worst)
m=[b.clip for b in f.camera.data.background_images if b.source=='MOVIE_CLIP'];ok(m==[c] and s.active_clip==c and len(bpy.data.movieclips)==1,'their own clip is used, no second one',len(bpy.data.movieclips))
# ---- the lens: both ways, and the shape of somebody in the picture
E=person.Eye(f.camera,W,H);x,y=.93,.07;_,d=E.ray(1003,x,y);L=E.glass
ok(abs(L[0]-.02)<1e-5 and abs(L[2])>.1,'the bend of the lens is known',[round(q,3) for q in L])
X,Y=camtrack.straight(L,.4,.2);g=camtrack.bent(L,X,Y);ok(abs(g[0]-.4)+abs(g[1]-.2)<1e-6,'there and back')
ok(np.abs(E.rays(1003,np.array([x]),np.array([y]))[0]-np.array(d)).max()<1e-5,'one spot or many')
out=os.path.join(f.folder,'cutout')
def pic(name,a,raw):
    h_,w_=a.shape[:2];im=bpy.data.images.new('t',w_,h_,alpha=True,is_data=raw);im.pixels.foreach_set(np.ascontiguousarray(a[::-1],np.float32).ravel());os.makedirs(os.path.join(out,name),exist_ok=True)
    for i in range(1,N+1):im.filepath_raw=os.path.join(out,name,'%04d.png'%i);im.file_format='PNG';im.save()
    bpy.data.images.remove(im)
a=np.zeros((H,W,4));a[4:70,125:155]=(.5,.4,.3,1);z=np.zeros((H,W,4));z[...,3]=1;z[4:70,125:155,:3]=2/16
for name,q in(('person',a),('light',a),('depth',z)):pic(name,q,name=='depth')
rows=[[i,2.,.1,.87,.4,.77,.05,0,1,0,0,0,0] for i in range(1,N+1)]
json.dump({'size':[W,H],'frames':N,'people':rows,'source':24,'shutter':.5},open(os.path.join(out,'clip.json'),'w'))
at=f.start;film.shift(f,1);ob=(person.add(out,s,f.camera) or [None])[0];film.shift(f,at);f.person=ob;film.stage(s);s.frame_set(1004);bpy.context.view_layer.update()
e=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());V=np.array([q.co for q in e.data.vertices]);V=V[V[:,2]<-.1];zoom=f.camera.data.lens/36;X,Y=camtrack.bent(L,V[:,0]/-V[:,2]*zoom,V[:,1]/-V[:,2]*zoom);box=[X.min()+.5,X.max()+.5,.5-Y.max()*W/H,.5-Y.min()*W/H]
ok(len(V)>500 and np.abs(np.array(box)-[125/W,155/W,4/H,70/H]).max()<.015,'somebody at the edge of a bent picture stands on the lines of sight of their own pixels',np.round(box,3))
T=f.camera.matrix_world
E=person.Eye(f.camera,W,H);p,d=E.ray(1004,.87,.4);M=f.place.matrix_world;h=person.hit(ob,M@p,M.to_3x3()@d);ok(h and abs(h[1]-.87)<.003 and abs(h[2]-.4)<.003,'a click finds the pixel again',h)
ok(mine()==was,'the settings still stay',mine())
# ---- another clip behind it, then out again
film.bring(s,track(w),True);ok(f.start==1001+N and (s.frame_start,s.frame_end)==(1001,1000+2*N) and r.fps==25,'the next one goes behind it',(f.start,s.frame_end));bpy.ops.liminal.row(how='REMOVE');bpy.ops.liminal.row(how='REMOVE');ok(set(bpy.data.movieclips)=={c} and u.name in s.objects,'taken out, theirs is left',[q.name for q in bpy.data.movieclips])
# ---- an ordinary import leaves a clip for other add-ons
s.active_clip=None;bpy.data.cameras.remove(u.data);bpy.data.movieclips.remove(c);s.frame_start=1;film.bring(s,track(v));film.bring(s,track(w),True)
got=[(next(b.clip for b in q.camera.data.background_images if b.source=='MOVIE_CLIP'),q.start) for q in film.reel(f)];ok(len({q[0].name for q in got})==2 and all(q[0].frame_start==q[1] for q in got) and s.active_clip==got[1][0],'every clip lies behind its camera, at its place',[(q[0].name,q[0].frame_start) for q in got])
ok(not any(b.show_background_image for q in film.reel(f) for b in q.camera.data.background_images if b.source=='MOVIE_CLIP'),'and is not shown unless somebody wants it')
bpy.ops.liminal.row(how='UP');ok(sorted(c.frame_start for c in bpy.data.movieclips)==[1,1+N] and next(b.clip for b in f.camera.data.background_images).frame_start==1,'it moves with its clip')
bpy.ops.liminal.row(how='REMOVE');ok(len(bpy.data.movieclips)==1,'and goes with it')
f.rate='30';f.tall='CLIP';film.bring(s,track(movie('fast.mp4',60),60));ok(r.fps==30 and not bpy.data.movieclips,'a clip at another speed than the film is not left: it would run wrong',[q.name for q in bpy.data.movieclips])
liminal.unregister();shutil.rmtree(D,ignore_errors=True);print('TEST done,',bad,'bad')
