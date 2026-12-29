# blender -b --factory-startup -P addon/tests_shot.py -- result.bin outdir : loads a generated volume, looks for good places to stand, renders them small
import bpy,sys,os,time,math,random
from mathutils import Vector
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
a=sys.argv[sys.argv.index('--')+1:];src,out=a[0],os.path.abspath(a[1]);mode=a[2] if len(a)>2 else 'look'
bpy.ops.wm.read_factory_settings(use_empty=True)
from liminal import world,nodes
s=bpy.context.scene;t=time.time();root,head=world.build(os.path.abspath(src),'node',s);print('SHOT built',round(time.time()-t,1),'s objects',len(bpy.data.objects),'materials',len(bpy.data.materials))
s.world=None;s.render.engine='CYCLES';p=bpy.context.preferences.addons['cycles'].preferences;p.compute_device_type='OPTIX';p.get_devices()
for d in p.devices:d.use=d.type=='OPTIX'
c=s.cycles;c.device='GPU';c.use_denoising=True;c.denoiser='OPENIMAGEDENOISE';c.max_bounces=8;c.diffuse_bounces=5;c.glossy_bounces=5;c.sample_clamp_indirect=8
s.view_settings.view_transform='AgX';s.view_settings.exposure=float(os.environ.get('EV','-1.2'))
cam=bpy.data.cameras.new('Camera');cam.lens_unit='FOV';cam.angle=math.radians(78);cam.clip_start=.02;co=bpy.data.objects.new('Camera',cam);s.collection.objects.link(co);s.camera=co
bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
def shoot(f,w,h,n):s.render.resolution_x,s.render.resolution_y,c.samples,s.render.filepath=w,h,n,os.path.join(out,f);t=time.time();bpy.ops.render.render(write_still=True);print('SHOT',f,round(time.time()-t,1),'s',flush=True)
def spots(n):
    r=random.Random(5);good=[]
    big=[q for q in head['rooms'] if q.get('area',0)>40]
    for _ in range(1500):
        q=r.choice(big);x=r.uniform(q['bb'][0],q['bb'][2]);y=r.uniform(q['bb'][1],q['bb'][3]);z=q['level']*3+q['fz']+1.6;o=Vector((x,y,z))
        near=min((lambda h:(h[1]-o).length if h[0] else 0)(s.ray_cast(dg,o,Vector((math.cos(k*.785),math.sin(k*.785),0)))) for k in range(8))
        if near<.6:continue
        y=r.uniform(0,6.283);D=[(lambda h:(h[1]-o).length if h[0] else 99)(s.ray_cast(dg,o,Vector((math.cos(y+d),math.sin(y+d),-.04)))) for d in(-.5,-.25,0,.25,.5)]
        if max(D)>90:continue
        good.append((sum(D)+3*(max(D)-min(D))*.3,o,y))
    good.sort(key=lambda g:-g[0]);pick=[]
    for g in good:
        if all((g[1]-p[1]).length>3 for p in pick):pick.append(g)
        if len(pick)==n:break
    return pick
def aim(o,y,pitch=-.05):co.location=o;co.rotation_euler=(math.pi/2+pitch,0,y-math.pi/2)
if mode=='look':
    P=os.environ.get('PICK')
    for i,(v,o,y) in enumerate(spots(int(a[3]) if len(a)>3 else 6)):
        if P and int(P)!=i:continue
        aim(o,y);print('SHOT spot',i,[round(k,2) for k in o],round(y,3));shoot('look%d.png'%i,*((1620,1080,256) if P else (480,320,48)))
elif mode=='one':
    aim(Vector([float(k) for k in a[3].split(',')]),float(a[4]));shoot(a[5],int(os.environ.get('W','1620')),int(os.environ.get('H','1080')),int(os.environ.get('N','512')))
elif mode=='cut':
    top=max(r.get('level',0) for r in head['rooms'])
    for ob in bpy.data.objects:
        if ob.get('part_of') in('ceiling','lamps'):
            r=head['rooms'][ob['room']]
            if r.get('level',0)==top:ob.visible_camera=False
    d=Vector((-1,-1.25,1.25)).normalized();m=Vector((0,0,1.5+1.5*top));co.location=m+d*62;co.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler();cam.angle=math.radians(38);cam.clip_end=500;shoot(a[3],1620,1080,256)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out,'test.blend')) if os.environ.get('SAVE') else None
