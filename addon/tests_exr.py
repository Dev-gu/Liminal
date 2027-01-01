# blender -b --factory-startup -P addon/tests_exr.py : one switch for all effects, and OpenEXR files the video is made from
import bpy,sys,os,time,hashlib,tempfile,glob,shutil
import numpy as np
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import film,post,volume,exr
import OpenImageIO as oiio
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;bad=0;T=time.time();D=tempfile.mkdtemp(prefix='limexr')
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,'(%.0f s)'%(time.time()-T),flush=True)
for o in list(s.objects):bpy.data.objects.remove(o)
c=bpy.data.cameras.new('c');cam=bpy.data.objects.new('c',c);s.collection.objects.link(cam);s.camera=cam
bpy.ops.liminal.volume();v=bpy.context.object;v.liminal.seed=11;v.liminal.place=(310,-77);v.scale=(20,20,3);bpy.ops.liminal.generate();V=volume.root_of(v).matrix_world
cam.location=V@cam.location.__class__((5.2,1,1.5));cam.rotation_euler=(1.6,0,.7)
f=s.liminal_film;f.folder=D;f.camera=cam;f.length=3;film.moved=lambda f:False;volume.use_card=lambda s:None;film.out_folder=lambda s:D
s.cycles.device='CPU';f.samples=4;s.cycles.denoising_use_gpu=False;s.cycles.use_animated_seed=False;s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage=320,240,100;s.frame_start,s.frame_end=1,3
def px(p):
    b=oiio.ImageBuf(p);return b.get_pixels(oiio.FLOAT)
md=lambda d:{n:(os.path.getmtime(d+'/'+n),hashlib.md5(open(d+'/'+n,'rb').read()).hexdigest()) for n in os.listdir(d) if n.endswith('.png')}
P,C,X=D+'/pictures',D+'/pictures clean',D+'/OpenEXR'
now=lambda:[s.render.image_settings.file_format,s.render.use_compositing,s.render.filepath,s.view_layers[0].use_pass_z,s.view_layers[0].use_pass_cryptomatte_object]
# as before: plain pictures, with and without effects
film.shoot(bpy.context);a=px(P+'/0001.png');one=md(P);ok('the film as before',len(one)==3 and 'clean' not in s['liminal_result'],s['liminal_result']);was=now()
f.effects=False;ok('one switch: compositor empty, no tape',s.compositing_node_group is None and post.tape_sign(s) is None and s.liminal_post.on);ok('the film is not this one',not film.joined(s))
film.shoot(bpy.context);b=px(C+'/0001.png');ok('clean pictures have their own folder',len(md(C))==3 and md(P)==one);ok('and the video its own name','clean' in os.path.basename(s['liminal_result']) and film.joined(s));ok('they differ',abs(a-b).mean()>.004,float(abs(a-b).mean()))
f.effects=True;ok('on again, the settings are as before',s.compositing_node_group is not None and abs(s.liminal_post.soften-.108)<1e-6 and film.finished_so_far(s)==3)
# files
e=s.liminal_exr;e.on=True;shutil.rmtree(P);shutil.rmtree(C);all_,rest=exr.size(s);ok('size is told before',all_==rest>0 and 'MB' in exr.gigabytes(all_),exr.gigabytes(all_),exr.gigabytes(exr.spare(s)))
film.shoot(bpy.context);ok('files, pictures and video',len(glob.glob(X+'/*.exr'))==3 and len(md(P))==3 and film.joined(s),film.JOB_LAST['text']);ok('render settings are back',now()[0]=='PNG' and now()[1:2]+now()[3:]==was[1:2]+was[3:],now(),was)
d=px(P+'/0001.png');ok('looks like the direct render',abs(a-d).max()<.03 and abs(a-d).mean()<.002,float(abs(a-d).max()),float(abs(a-d).mean()))
i=oiio.ImageBuf(X+'/0001.exr');q=i.spec();h=i.get_pixels(oiio.FLOAT);ok('half floats, brighter than white, linear',str(q.format)=='half' and h[...,:3].max()>1.5,str(q.format),q.getattribute('compression'),float(h[...,:3].max()),q.channelnames);print('TEST size',exr.gigabytes(all_),sum(os.path.getsize(x) for x in glob.glob(X+'/*.exr'))/3/(320*240),'bytes a dot');ok('a note on how to open them',os.path.exists(X+'/how to open these files.txt'))
two=md(P);rows=[];h_=lambda *x:rows.append(1);bpy.app.handlers.render_write.append(h_)
f.effects=False;t0={n:os.path.getmtime(n) for n in glob.glob(X+'/*.exr')};bpy.ops.liminal.tape_join();d=px(C+'/0001.png');ok('switched off: clean video without a render',len(md(C))==3 and 'clean' in s['liminal_result'] and md(P)==two and {n:os.path.getmtime(n) for n in glob.glob(X+'/*.exr')}==t0);ok('the same as a clean render',abs(b-d).max()<.02,float(abs(b-d).max()))
f.effects=True;ok('and back: nothing to do',exr.todo(s)==[]);s.liminal_post.vignette_strength=.9;ok('other settings: all pictures anew',exr.todo(s)==[1,2,3] and not film.joined(s));bpy.ops.liminal.tape_join();g=px(P+'/0001.png');ok('from the files',g[:12,:12].mean()<a[:12,:12].mean()*.8 and exr.todo(s)==[] and film.joined(s))
os.remove(X+'/0002.exr');film.shoot(bpy.context,False);ok('Go on makes only what is missing',{os.path.basename(n) for n in glob.glob(X+'/*.exr') if os.path.getmtime(n)!=t0.get(n)}=={'0002.exr'} and film.joined(s))
bpy.app.handlers.render_write.remove(h_)
# layers
e.layers='LAYERS'
try:film.shoot(bpy.context,False);ok('no mixture of both kinds',False)
except RuntimeError as x:ok('no mixture of both kinds',True,x)
s.frame_end=1;film.shoot(bpy.context);i=oiio.ImageInput.open(X+'/0001.exr');n=[]
k=0
while i.seek_subimage(k,0):
    q=i.spec();n+=[(q.channelnames[j],str(q.channelformat(j))) for j in range(q.nchannels)];k+=1
i.close();ok('all layers',all(any(w in m for m,_ in n) for w in('Combined','Depth','Normal','Diffuse','Glossy','Crypto')),n);ok('depth and Cryptomatte are exact',all(t=='float' for m,t in n if 'Crypto' in m or 'Depth' in m));ok('the passes are off again',not s.view_layers[0].use_pass_cryptomatte_object);print('TEST size',os.path.getsize(X+'/0001.exr')/(320*240),'bytes a dot')
d=px(P+'/0001.png');ok('pictures come out of them as well',abs(d-g).mean()<.004,float(abs(d-g).mean()))
for l in('LAYERS','PICTURE'):
    e.layers,e.pack=l,'DWAA';film.shoot(bpy.context);print('TEST size',l,'DWAA',os.path.getsize(X+'/0001.exr')/(320*240),'bytes a dot')
sp=exr.spare;exr.spare=lambda s:10**9
try:film.shoot(bpy.context);ok('no room: it says so first',False)
except RuntimeError as x:ok('no room: it says so first',os.path.exists(X+'/0001.exr'),x)
exr.spare=sp;e.on=False;film.shoot(bpy.context);ok('without files again: the old ones no longer count',exr.there(s)==set() and exr.todo(s)==[] and os.path.exists(X+'/0001.exr') and film.joined(s))
shutil.rmtree(D,ignore_errors=True);liminal.unregister();print('TEST done,',bad,'bad')
