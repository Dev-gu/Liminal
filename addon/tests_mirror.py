# blender -b --factory-startup -P addon/tests_mirror.py -- result.bin outdir : looks into the mirrors of a generated place, with a red ball and a blue box in front of them
import bpy,sys,os,math
from mathutils import Vector
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'));a=sys.argv[sys.argv.index('--')+1:]
from liminal import world,volume
s=bpy.context.scene
for o in list(s.objects):bpy.data.objects.remove(o)
s.world=None;root,head=world.build(os.path.abspath(a[0]),'node',s);volume.setup_render(s,64);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
M=[o for o in s.objects if o.get('mirror')];print('MIR',len(M),{o.get('model') for o in M})
cam=bpy.data.objects.new('C',bpy.data.cameras.new('C'));s.collection.objects.link(cam);s.camera=cam;cam.data.angle=math.radians(75);cam.data.clip_start=.02;s.render.resolution_x,s.render.resolution_y=640,480
bpy.ops.mesh.primitive_uv_sphere_add(radius=.15);ball=bpy.context.object;mt=bpy.data.materials.new('red');mt.use_nodes=True;mt.node_tree.nodes['Principled BSDF'].inputs[0].default_value=(.8,.02,.02,1);ball.data.materials.append(mt)
n=0
for o in M:
    c=[o.matrix_world@Vector(v) for v in o.bound_box];m=sum(c,Vector())/8;best=None
    for k in range(24):
        d=Vector((math.cos(k*math.pi/12),math.sin(k*math.pi/12),0));h=s.ray_cast(dg,m+d*.25,d,distance=5);q=h[1]-m if h[0] else d*5
        if best is None or q.length>best[0]:best=(q.length,d)
    # its face is the side with the larger flat extent
    e=[(c[i]-c[0]).length for i in(4,3,1)];ax=[(c[i]-c[0]).normalized() for i in(4,3,1)];z=min(range(3),key=lambda i:e[i]);f=ax[z]
    free=lambda d:(lambda h:(h[1]-m).length if h[0] else 9)(s.ray_cast(dg,m+d*(e[z]/2+.004),d,distance=9))
    f=max((f,-f),key=free)
    if free(f)<1.6 or abs(f.z)>.5:continue
    side=f.cross(Vector((0,0,1)));p=m+f*1.5+side*.55;p.z=m.z+.1;ball.location=m+f*.7-side*.35;cam.location=p;cam.rotation_euler=(m-p).to_track_quat('-Z','Y').to_euler()
    s.render.filepath=os.path.join(os.path.abspath(a[1]),'mir%d.png'%n);bpy.ops.render.render(write_still=True);print('MIR',n,o.get('model'),[round(x,2) for x in e]);n+=1
    if n==4:break
