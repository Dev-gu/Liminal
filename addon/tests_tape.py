# The VHS effect on everything Blender renders, not only on one picture: a single picture, a row of pictures, a video with Blender's own command, and the film through our button
import bpy,sys,os,tempfile,shutil
sys.path.insert(0,os.environ.get('LIMINAL_AT') or os.path.join(os.path.dirname(os.path.abspath(__file__)),'out'));sys.path.insert(0,os.path.expanduser('~/LiminalAI/python'))
bpy.ops.wm.read_factory_settings(use_empty=True)
import liminal;liminal.register()
import cv2,numpy as np
from liminal import film,post,vfx
bad=0
def ok(n,c,x=''):
    global bad;bad+=not c;print('TEST','ok ' if c else 'BAD',n,x if not c else '',flush=True)
T=tempfile.mkdtemp();s=bpy.context.scene;r=s.render;r.resolution_x,r.resolution_y=320,240;r.engine='BLENDER_WORKBENCH';s.frame_start,s.frame_end=1,7
c=bpy.data.objects.new('c',bpy.data.cameras.new('c'));s.collection.objects.link(c);s.camera=c;c.location=(0,0,6)
bpy.ops.mesh.primitive_cube_add();o=bpy.context.object
for k in(1,7):o.location.x=(k-4)*.3;o.keyframe_insert('location',frame=k)
s.liminal_vhs.on=True
if not post.works():print('TEST ok  no VHS effect on this system');sys.exit()
def video(f):
    v=cv2.VideoCapture(f);out=[]
    while True:
        a,b=v.read()
        if not a:return out
        out.append(b)
r.image_settings.media_type='IMAGE';r.image_settings.file_format='PNG';r.filepath=os.path.join(T,'row','')
bpy.ops.render.render(animation=True)
d=os.path.join(T,'row with VHS');ok('a row of pictures: every one gets it',len([n for n in os.listdir(d) if n.endswith('.png')])==7 if os.path.isdir(d) else False)
r.image_settings.media_type='VIDEO';r.image_settings.file_format='FFMPEG';r.ffmpeg.format='MPEG4';r.ffmpeg.codec='H264'
for name in('own.mp4','ends'):  # with an ending, and without one, where Blender adds the pictures' numbers
    d=os.path.join(T,name.split('.')[0]+'_');os.makedirs(d);r.filepath=os.path.join(d,name);bpy.ops.render.render(animation=True);made=os.listdir(d)
    tape=[n for n in made if n.endswith('VHS.mp4')];plain=[n for n in made if n not in tape]
    ok('a video of ones own ('+name+'): one more with the effect, nothing else left',len(tape)==1 and len(plain)==1,made)
    if tape and plain:
        a,b=video(os.path.join(d,plain[0])),video(os.path.join(d,tape[0]));far=[float(np.abs(x.astype(float)-y).mean()) for x,y in zip(a,b)]
        ok('it has every picture',len(a)==len(b)==7,(len(a),len(b)));ok('and the effect is on every one of them, not only on one',min(far)>1.5,[round(q,2) for q in far])
n=[];real=post.whole;post.whole=lambda *a:n.append(a);s.liminal_vhs.on=False;bpy.ops.render.render(animation=True);ok('switched off, nothing happens',not n);post.whole=real
# the button: film, then breakdown, without another click
f=s.liminal_film;p=s.liminal_vfx;calls=[];j,m,t=film.join,vfx.make,post.tape_on
film.join=lambda *a,**k:calls.append('film') or 'x';vfx.make=lambda c:calls.append('breakdown');f.camera=c;f.place=o
film.exr.develop=lambda sc,g:g()
film.together(s,True);ok('after the film comes the breakdown by itself, both in one video',calls==['film','breakdown'] and p.both,calls)
calls.clear();film.together(s);ok('making the video again makes no new breakdown',calls==['film'],calls)
p.auto=False;calls.clear();film.together(s,True);ok('it can be switched off',calls==['film'],calls);ok('the breakdown stays clean by default',not p.tape)
film.join,vfx.make=j,m;shutil.rmtree(T,ignore_errors=True);print('TEST end, %d bad'%bad)
