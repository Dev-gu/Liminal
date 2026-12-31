# The filmed clip in the 3D view: right picture, right framing, never in a render, everything back when switched off.
# blender -b --factory-startup -P addon/tests_clipview.py
import sys,os,tempfile,subprocess
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'out'))
import bpy,numpy as np,liminal
from liminal import film,clipview
bad=0
def ok(c,t,x=''):
    global bad;bad+=not c;print('ok ' if c else 'BAD',t,x,flush=True)
bpy.ops.wm.read_factory_settings(use_empty=True);liminal.register()
s=bpy.context.scene;f=s.liminal_film;d=tempfile.mkdtemp(prefix='lim_view_')
def movie(name,rate,n,color):
    p=os.path.join(d,name);subprocess.run(['ffmpeg','-loglevel','error','-y','-f','lavfi','-i','color=%s:s=320x240:r=%d:d=%.4f'%(color,rate,n/rate),'-pix_fmt','yuv420p',p],check=True);return p
A,B=movie('a.mp4',60,120,'red'),movie('b.mp4',60,120,'lime')
def cam(name):
    o=bpy.data.objects.new(name,bpy.data.cameras.new(name));e=bpy.data.objects.new(name+' place',None)
    for x in(o,e):s.collection.objects.link(x)
    o.parent=e;o.data.sensor_width,o.data.sensor_fit=36,'HORIZONTAL';return e,o
s.render.fps,s.render.fps_base=60,1;s.render.resolution_x,s.render.resolution_y=320,240
def add(v,n):
    film.stow(f);q=f.shots.add();q.uid=len(f.shots);f.now=f.shot=len(f.shots)-1;film.copy(q,f);f.place,f.camera=cam('C%d'%len(f.shots));f.video,f.clip,f.start,f.length=v,v,1,n;film.stow(f);film.stage(s)
add(A,120);own=f.camera.data.background_images.new();own.alpha=.3;ok(clipview.pane(f.camera.data) is None,'nothing there before')
f.show_clip=True;b=clipview.pane(f.camera.data);u=b.image_user
ok(b and b.image.source=='MOVIE' and b.display_depth=='FRONT' and abs(b.alpha-1)<1e-6,'the clip lies in front of the camera')
ok(f.camera.data.show_background_images and u.frame_start==1 and u.frame_offset==0 and u.frame_duration>=119,'from its first picture on',(u.frame_start,u.frame_duration))
f.clip_mix=.4;ok(abs(b.alpha-.4)<1e-6 and abs(own.alpha-.3)<1e-6,'the slider blends it, and what was there of your own stays')
add(B,100);c=[q.camera.data for q in film.reel(f)];us=[clipview.pane(x).image_user for x in c]
ok([x.frame_start for x in us]==[1,121],'a second clip begins where it begins in the film',[x.frame_start for x in us])
ok(len({clipview.pane(x).image.name for x in c})==2,'each camera shows its own')
s.render.fps=30;clipview.lay(s);s.frame_set(131);bpy.context.view_layer.update();o=[clipview.pane(x).image_user.frame_offset for x in c]
ok(o[1]==10,'filmed at 60, video at 30: every second picture',o);s.render.fps=60;clipview.lay(s);s.frame_set(131);ok(clipview.pane(c[1]).image_user.frame_offset==0 and not len(c[1].animation_data.drivers if c[1].animation_data else ()),'and straight again')
s.render.resolution_x=640;clipview.lay(s);ok(clipview.pane(c[0]).frame_method=='CROP','a wide video: as wide as the camera sees');s.render.resolution_x=320;clipview.lay(s);ok(clipview.pane(c[0]).frame_method=='FIT','same shape: all of it')
s.camera=f.camera;f.clip_mix=1;r=s.render;r.engine='CYCLES';s.cycles.samples=1;s.cycles.device='CPU';r.resolution_percentage=25;r.filepath=os.path.join(d,'r.png');r.image_settings.file_format='PNG';bpy.ops.render.render(write_still=True)
im=bpy.data.images.load(r.filepath);p=np.array(im.pixels[:]).reshape(-1,4)[:,:3];ok(p[:,1].max()<.3,'a render does not have it',p.max(0).round(2))
q=os.path.join(d,'x.blend');bpy.ops.wm.save_as_mainfile(filepath=q);bpy.ops.wm.open_mainfile(filepath=q);s=bpy.context.scene;f=s.liminal_film;ok(f.show_clip and clipview.pane(f.camera.data).image.source=='MOVIE','kept in the file')
f.show_clip=False;ok(all(clipview.pane(x.camera.data) is None for x in film.reel(f)) and not [i for i in bpy.data.images if i.get('liminal_view')],'switched off: all of it is gone')
ok(any(len(x.camera.data.background_images)==1 for x in film.reel(f)),'but not your own picture')
f.video=os.path.join(d,'gone.mp4');film.stow(f);f.show_clip=True;ok(clipview.pane(f.camera.data) is None,'a clip that is not on the disk any more does no harm')
print('TEST done,',bad,'bad')
