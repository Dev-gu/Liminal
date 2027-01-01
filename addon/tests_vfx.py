# blender -b --factory-startup -P addon/tests_vfx.py -- folder [size percent] [samples] : the VFX breakdown on a short piece (private footage; the folder is the one tests_stack.py uses)
import bpy,sys,os,time,json
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import volume,film,person,vfx
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;D,size,smp=sys.argv[-3],int(sys.argv[-2]),int(sys.argv[-1]);bad=0;T=time.time()
for o in list(s.objects):bpy.data.objects.remove(o)
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,'(%.0f s)'%(time.time()-T),flush=True)
# the plan by itself
q=vfx.schedule(538,1,['a','b','c','d','e','f'],30,3,.75);ok('every picture has a stage',len(q)==538 and q[1]==[0,None,0.] and q[538]==[5,None,0.],sum(v[0]==5 for v in q.values()));ok('each mask gets all the way',all(max(v[2] for v in q.values() if v[0]==i)>.97 for i in range(5)))
q=vfx.schedule(40,1,['a','b','c'],30,3,.75);ok('short clips too',q[40][0]==2 and sum(v[0]==2 for v in q.values())>=10);ok('spans',vfx.spans([5,1,2,3,9])==[[1,3],[5,5],[9,9]])
q=vfx.over([(1,680),(681,919)],1,1599,['a','b','c','d','e','f'],30,5,.75);ok('every clip goes through all stages',len(q)==1599 and all([k for k in r if q[k][0]==i] for r in (range(1,681),range(681,1600)) for i in range(6)) and q[680][0]==5 and q[681]==[0,None,0.])
w=vfx.words(q,['a','b','c','d','e','f'],1);ok('and the names follow',[x[0] for x in w]==list('abcdef')*2 and w[0][1]==1 and w[-1][2]==1600 and all(x[2]==y[1] for x,y in zip(w,w[1:])) and w[6][1]==681,w)
begin=film.begin;film.begin=lambda kind,a,folder,after,keep=(),older=False:after() if kind=='cutout' else begin(kind,a,folder,after,keep);film.ai_ready=lambda:True
bpy.ops.liminal.volume();v=bpy.context.object;v.liminal.seed=7;v.liminal.place=(40,-25);f=s.liminal_film;f.tall,f.rate,f.kind='1080','30','0';bpy.ops.liminal.generate()
bpy.ops.liminal.clip(filepath=D+'/two.zip');bpy.ops.liminal.cut();f.samples=smp;s.render.resolution_percentage=size;s.frame_start,s.frame_end=(int(x) for x in os.environ.get('SPAN','230 380').split())
s.liminal_vfx.way='PLAYS';bpy.ops.liminal.expose();s.render.use_motion_blur=True
before=lambda:[s.render.engine,s.frame_start,s.frame_end,s.render.filepath,s.cycles.samples,s.view_settings.view_transform,round(s.view_settings.exposure,3),s.render.use_motion_blur,s.render.image_settings.file_format,s.render.image_settings.color_depth,tuple(s.world.color) if s.world else 0,s.view_layers[0].use_pass_position,[(o.hide_render,o.visible_camera) for o in film.cast(f)]]
k=vfx.Kept();vfx.prepare(k,s,'lit',s.frame_start,s.frame_end);who=film.cast(f);ok('in the lit rooms the people only throw their shadows',who and all(not o.visible_camera and not o.visible_glossy for o in who) and not all(o.hide_render for o in who));k.back();ok('no wireframe unless it is asked for',not s.liminal_vfx.wire)
was=before();vfx.make(bpy.context);print(film.JOB_LAST);ok('video',film.JOB_LAST['text'].startswith('VFX breakdown ready'));ok('all settings are back',before()==was,[(a,b) for a,b in zip(was,before()) if a!=b])
import hashlib;F=film.out_folder(s)+'/vfx/footage/';n=os.listdir(F);ok('the filmed pictures move on',len({hashlib.md5(open(F+x,'rb').read()).digest() for x in n})>.9*len(n),len(n));print('TEST progress',open(film.out_folder(s)+'/vfx/progress.json').read())
# both in one video: the film whole, then the breakdown
import glob
s.liminal_vfx.both=True;O=film.out_folder(s)+'/';old=set(glob.glob(O+'*.mp4'));vfx.make(bpy.context);print(film.JOB_LAST);new=sorted(set(glob.glob(O+'*.mp4'))-old);print(new)
both=[x for x in new if 'with vfx' in x];ok('one video with both',len(both)==1 and film.JOB_LAST['text'].endswith('.mp4') and 'with vfx' in film.JOB_LAST['text'])
n=s.frame_end-s.frame_start+1;c=bpy.data.movieclips.load(both[0]);ok('twice as long',c.frame_duration==2*n,c.frame_duration,n)
ok('every picture of the film is there',not vfx.missing(s,'final',range(s.frame_start,s.frame_end+1)))
ok('settings are back again',before()==was)
ok('the film is not put together twice',film.joined(s));os.utime(film.out_folder(s)+'/pictures/%04d.png'%s.frame_start);ok('but again when a picture is new',not film.joined(s))
liminal.unregister();print('TEST done,',bad,'bad')
