# blender -b --factory-startup -P addon/tests_stack.py -- folder : several clips in one film. The folder holds one.zip and two.zip, cut out already (private footage)
import bpy,sys,os,math,time
import numpy as np
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import volume,film,person,camtrack
from mathutils import Vector
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;D=sys.argv[-1];V=bpy.context.view_layer;bad=0;T=time.time()
for o in list(s.objects):bpy.data.objects.remove(o)
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,'(%.0f s)'%(time.time()-T),flush=True)
film.begin=lambda kind,args,folder,after,keep=(),older=False:after()   # the people are cut out already
film.ai_ready=lambda:True
one,two=D+'/one.zip',D+'/two.zip'
bpy.ops.liminal.volume();v=bpy.context.object;v.liminal.seed=7;v.liminal.place=(40,-25);f=s.liminal_film;f.tall,f.rate='720','30';bpy.ops.liminal.generate()
bpy.ops.liminal.clip(filepath=one);n1=s.frame_end;bpy.ops.liminal.cut();ok('one clip',len(f.shots)==1 and f.person is not None and s.frame_end==n1,n1)
box=tuple(v.scale)
bpy.ops.liminal.next(filepath=two);n2=f.length;ok('second clip after the first',len(f.shots)==2 and s.frame_end==n1+n2 and f.start==n1+1,s.frame_end,film.JOB_LAST['text'],'box',box,tuple(v.scale))
ok('second one is cut out too',f.person is not None and f.person!=f.shots[0].person)
a,b=f.shots
def eye(q,k):
    s.frame_set(k);m=q.camera.matrix_world;w=m.to_quaternion()@Vector((0,0,-1));return m.translation.copy(),camtrack.heading(m.to_quaternion())
P,h=eye(a,n1);Q,g=eye(b,n1+1);ok('starts where the last one ended',(P-Q).xy.length<5,'%.2f m, %.0f degrees'%((P-Q).xy.length,math.degrees((g-h+math.pi)%math.tau-math.pi)))
def who(k):
    s.frame_set(k);V.update();dg=bpy.context.evaluated_depsgraph_get();out=[]
    for i,q in enumerate(f.shots):
        for o in film.cast(q):
            e=o.evaluated_get(dg);z=e.matrix_world.translation.z
            if 'limbs' in o.name:  # its shape moves, not the object
                m=e.to_mesh();z=max(((e.matrix_world@q.co).z for q in m.vertices),default=-99);e.to_mesh_clear()
            if z>-20:out.append((i,o.name))
    return out
for k in (1,n1//2,n1,n1+1,n1+2,n1+n2//2,n1+n2):
    w=who(k);i=int(k>n1);ok('picture %d: right camera, nobody from the other clip'%k,s.camera==f.shots[i].camera and all(x[0]==i for x in w),s.camera.name,len(w))
s.frame_set(n1+1);pic=[(n.image_user.frame_start) for o in film.cast(b) if o.get('liminal_person') for n in o.modifiers[0].node_group.nodes if n.type=='SET_MATERIAL' for n in n.inputs['Material'].default_value.node_tree.nodes if n.type=='TEX_IMAGE']
ok('its pictures start with it',set(pic)=={n1+1},set(pic))
# moving the second anywhere, it stays there; the first moves on, the second stays because it was put by hand
s.cursor.location=v.location;film.pick(f,1);bpy.ops.liminal.move(how='CURSOR');V.update();at=f.place.matrix_world.translation.copy();film.line_up(bpy.context);ok('put anywhere by hand, it stays',(f.place.matrix_world.translation-at).length<1e-4)
bpy.ops.liminal.row(how='JOIN');Q,g=eye(b,n1+1);ok('back to where the last one ended',(P-Q).xy.length<5)
r=s.render;r.use_motion_blur=True;r.resolution_percentage=50;s.cycles.samples=24;r.image_settings.file_format='JPEG'
try:volume.use_card(s)
except Exception as e:print(e)
for k in (n1,n1+1,n1+n2//2):
    s.frame_set(k);r.filepath=D+'/cut_%d.jpg'%k;bpy.ops.render.render(write_still=True)
ok('pictures round the cut',True)
s.frame_set(1);t=film.bake(s);ok('sound over both',True,t);V.update();ok('knows its place',not film.moved(f))
f.only=True;ok('camera only: nobody there',all(o.hide_render and o.hide_viewport for q in f.shots for o in film.cast(q)) and film.moved(f));f.only=False;ok('and back',not any(o.hide_render for q in f.shots for o in film.cast(q)))
# each clip on its own: with or without people
hid=lambda q:[o.hide_render and o.hide_viewport for o in film.cast(q)];one_,two_=f.shots[0],f.shots[1]
film.pick(f,1);f.people=False;ok('one clip without people, the other keeps them',all(hid(f)) and hid(one_) and not any(hid(one_)))
film.pick(f,0);ok('the same after choosing another clip',f.people and not two_.people and all(hid(two_)) and not any(hid(f)))
two_.people=True;ok('switched in the list, they are back',not any(hid(two_)));film.pick(f,1);ok('and stay',f.people and not any(hid(f)+hid(f.shots[0])))
bpy.ops.liminal.row(how='UP');ok('other order',f.shots[0].camera==b.camera or f.shots[0].start==1 and f.shots[0].length==n2 and f.shots[1].start==n2+1,[(q.name,q.start,q.length) for q in f.shots]);w=who(n2+1);ok('people follow the order',all(x[0]==1 for x in w),len(w))
# a new cutout puts only the pictures aside that it changed, and only once
import json,shutil
W=D+'/again';shutil.rmtree(W,ignore_errors=True);pics=os.path.join(W,'video','pictures');os.makedirs(pics);was,film.out_folder=film.out_folder,lambda scene:os.path.join(W,'video')
for k in range(1,31):open(os.path.join(pics,'%04d.png'%k),'w').close()
body=os.path.join(W,'video','vfx','body');os.makedirs(body);[open(os.path.join(body,'%04d.png'%k),'w').close() for k in(11,12,15)];json.dump({'again':[2,5,12]},open(W+'/clip.json','w'));q=f.shots[1];keep=q.start,q.length;q.start,q.length=11,10
n=film.outdated(s,q,W);left={k for k in range(1,31) if not os.path.exists(os.path.join(pics,'%04d.png'%k))};ok('only changed pictures are rendered again',n==2 and left=={12,15},n,left);ok('and only their people in the breakdown',os.listdir(body)==['0011.png'])
open(os.path.join(pics,'0012.png'),'w').close();ok('and only once',film.outdated(s,q,W)==0 and os.path.exists(os.path.join(pics,'0012.png')))
q.start,q.length=keep;film.out_folder=was;shutil.rmtree(W)
bpy.ops.liminal.row(how='REMOVE');ok('take one out',len(f.shots)==1 and s.frame_end==n1 and f.camera==s.camera and not [m for m in s.timeline_markers],s.frame_end);w=who(5);ok('the other plays from the start',f.start==1)
bpy.ops.liminal.next(filepath=one);bpy.ops.liminal.next(filepath=two);ok('three in a row',len(f.shots)==3 and [q.start for q in f.shots]==[1,n1+1,2*n1+1] and s.frame_end==2*n1+n2)
asked=[];cut_,film.cut=film.cut,lambda s,after=None:asked.append(s.liminal_film.now) or (after and after())
f.cut_new=False;bpy.ops.liminal.next(filepath=two);ok('a new clip is not searched when that is switched off',len(f.shots)==4 and not asked and not f.people and f.person is None and [q.people for q in film.reel(f)]==[True]*3+[False],asked)
bpy.ops.liminal.cut();ok('pressing Cut me out asks for it again',asked==[3] and f.people);f.cut_new=True;asked.clear();bpy.ops.liminal.next(filepath=two);ok('and is when it is on',asked==[4] and f.people,asked);film.cut=cut_
bpy.ops.wm.save_as_mainfile(filepath=D+'/stack.blend',copy=True)
liminal.unregister();print('TEST done,',bad,'bad')
