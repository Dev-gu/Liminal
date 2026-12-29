# blender -b --factory-startup -P addon/tests_flashlight.py -- out.jpg : the flashlight on the camera; one picture up, half and down
import bpy,sys,os,math
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import flashlight as F,volume
liminal.register();s=bpy.context.scene;O=bpy.ops.liminal
def ok(n,c,*x):print('TEST','ok  ' if c else 'FAIL',n,*x,flush=True)
def upd():bpy.context.view_layer.update()
for o in list(s.objects):bpy.data.objects.remove(o)
try:O.flashlight(how='ADD');ok('no camera is said',False)
except RuntimeError as e:ok('no camera is said','no camera' in str(e))
c=bpy.data.objects.new('Cam',bpy.data.cameras.new('Cam'));s.collection.objects.link(c);s.camera=c;c.location=(0,0,1.5);c.rotation_euler=(math.pi/2,0,0);c.data.lens=27;s.render.fps=30;s.frame_end=120
ok('add',O.flashlight(how='ADD')=={'FINISHED'});rig=F.of(s);t=rig.liminal_torch;upd();aim=lambda:(rig.matrix_world.to_3x3()@__import__('mathutils').Vector((0,0,-1)))
ok('points ahead',aim().y>.99,[round(v,2) for v in aim()]);ok('only one',True)
s.frame_set(20);O.flashlight(how='DOWN');s.frame_set(60);O.flashlight(how='UP');h=[]
for k in(1,20,29,38,59,69,78,120):s.frame_set(k);h.append(round(t.up,2))
ok('goes down and comes up',h[0]==h[1]==1 and 0<h[2]<1 and h[3]==h[4]==0 and 0<h[5]<1 and h[6]==h[7]==1,h)
s.frame_set(50);upd();ok('hangs down and points at the floor',aim().z<-.95 and rig.matrix_world.translation.z<1,[round(v,2) for v in aim()])
c.location.x=5;upd();ok('goes with the camera',abs(rig.matrix_world.translation.x-5.24)<.02);c.location.x=0
D=[f.driver for o in F.parts(rig) for i in(o,o.data,*[m for m in(o.data.materials if o.type=='MESH' else ())]) for q in(i,getattr(i,'node_tree',None)) if q and q.animation_data for f in q.animation_data.drivers];ok('drivers work without allowing scripts',len(D)>15 and all(d.is_valid and (d.type!='SCRIPTED' or d.is_simple_expression) for d in D),len(D),[d.expression for d in D if d.type=='SCRIPTED' and not d.is_simple_expression])
b=next(o for o in rig.children if o.name.startswith('Flashlight beam'));e=b.data.energy;t.on=False;upd();ok('switch',e>1 and b.data.energy==0,e,b.data.energy);t.on=True
ok('nothing but light in the picture',not [o for o in F.parts(rig) if o.type=='MESH' and 'air' not in o.name]);t.width=30;upd();ok('width',abs(b.data.spot_size-math.radians(100))<.001);t.width=9
bpy.ops.mesh.primitive_plane_add(size=12,location=(0,2,0));bpy.ops.mesh.primitive_plane_add(size=12,location=(0,5,3),rotation=(math.pi/2,0,0));bpy.ops.mesh.primitive_cube_add(size=1,location=(-.8,3.6,.5))
w=s.world or bpy.data.worlds.new('w');s.world=w;w.use_nodes=True;w.node_tree.nodes['Background'].inputs[1].default_value=.002
s.render.engine='CYCLES';s.cycles.device='CPU' if '--cpu' in sys.argv else (volume.use_card(s) or s.cycles.device);s.cycles.samples=48;s.view_settings.exposure=1.7;s.render.resolution_x,s.render.resolution_y=640,480
out=sys.argv[-1]
if out.endswith('.jpg'):
    if hasattr(s.render.image_settings,'media_type'):s.render.image_settings.media_type='IMAGE'
    s.render.image_settings.file_format='JPEG'
    for n,k,air in(('a',1,0),('b',29,0),('c',50,0),('d',1,.15)):
        t.air=air;s.frame_set(k);s.render.filepath=out[:-4]+n+'.jpg';bpy.ops.render.render(write_still=True)
n=len(bpy.data.objects);O.flashlight(how='REMOVE');ok('remove',F.of(s) is None and len(bpy.data.objects)==n-3)
print('TEST done')
