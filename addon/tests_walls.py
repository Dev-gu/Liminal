# blender -b --factory-startup -P addon/tests_walls.py -- out_folder : walls that can be taken away on every side, and what must stay
import bpy,sys,os,math,time
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import volume
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;out=os.path.abspath(sys.argv[-1]);os.makedirs(out,exist_ok=True)
for o in list(s.objects):bpy.data.objects.remove(o)
bad=0
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,flush=True)
bpy.ops.liminal.volume();v=bpy.context.object;p=v.liminal;p.seed=11;p.place=(12,-7);bpy.ops.liminal.generate();root=volume.root_of(v);V=bpy.context.view_layer
W=[o for o in volume.members(root) if o['part_of']=='walls']
def faces():
    V.update();dg=bpy.context.evaluated_depsgraph_get();n=[0]*5;A=0
    for o in W:
        e=o.evaluated_get(dg);m=e.to_mesh()
        for q in m.polygons:
            x,y=q.normal.x,q.normal.y;A+=q.area
            for i,c in enumerate((y>.35,y<-.35,x>.35,x<-.35)):n[i]+=c
        e.to_mesh_clear()
    return n,A
full,A0=faces();ok('there are walls on every side',min(full[:4])>50,full[:4])
for i,k in enumerate(volume.WALLS):
    t=time.time();setattr(p,k,True);n,A=faces();other=[j for j in range(4) if j//2!=i//2]
    ok('%s: these walls are gone, the opposite ones stay'%k,n[i]<3 and n[i^1]>.99*full[i^1],n[:4],'%.2f s'%(time.time()-t));setattr(p,k,False)
ok('all back',faces()[0]==full and not any(o.modifiers for o in W))
f=p.floors[0];f.wall_front=True;ok('one floor',faces()[0][0]==sum(0 for _ in W));f.wall_front=False
r=p.rooms[0];r.wall_left=True;n=faces()[0];ok('one room only',0<n[2]<full[2],n[2],full[2]);r.wall_left=False
p.wall_front=True;air=[o for o in volume.members(root) if o.get('cutaway')];ok('what hung there is gone too',all(o.hide_render and o.hide_viewport for o in air),len(air),sorted({o['model'] for o in air})[:8])
left=[o for o in volume.members(root) if o['part_of']=='light' and o.hide_render];ok('lamps still shine',not left)
p.wall_render=False;ok('view only',all(not m.show_render for o in W for m in o.modifiers) and not any(o.hide_render for o in air));p.wall_render=True
with volume.whole(root):ok('measuring sees all walls',faces()[0]==full and not any(o.hide_viewport for o in air))
ok('and after it they are open again',faces()[0][0]==0)
p.wall_far=6;n6,A6=faces();ok('further in cuts more',A6<A0*.95 and n6[1]<full[1],n6[:4]);p.wall_far=0
bpy.ops.liminal.generate();W=[o for o in volume.members(volume.root_of(v)) if o['part_of']=='walls'];ok('stays open after Generate',faces()[0][0]==0);root=volume.root_of(v)
# pictures from two sides and from above
x0,y0,x1,y1=volume.reach(root);cam=bpy.data.objects.new('c',bpy.data.cameras.new('c'));s.collection.objects.link(cam);s.camera=cam;cam.data.type='ORTHO';cam.data.clip_end=500;volume.setup_render(s,48);s.render.resolution_x,s.render.resolution_y=1280,560;mx,my=(x0+x1)/2,(y0+y1)/2
def pic(name,at,rot,wide):
    cam.location,cam.rotation_euler,cam.data.ortho_scale=at,rot,wide;s.render.filepath=os.path.join(out,name);bpy.ops.render.render(write_still=True)
s.render.image_settings.file_format='JPEG'
pic('front.jpg',(mx,y0-12,2.8),(math.radians(82),0,0),x1-x0+1)
p.wall_far=7;pic('front_7m.jpg',(mx,y0-12,2.8),(math.radians(82),0,0),x1-x0+1);p.wall_far=0
p.wall_front=False;p.wall_right=True;pic('right.jpg',(x1+12,my,2.8),(math.radians(82),0,math.radians(90)),y1-y0+1)
p.wall_front=True;p.open_top=p.roof_render=True;s.render.resolution_y=900;pic('corner.jpg',(x1+18,y0-18,24),(math.radians(52),0,math.radians(45)),(x1-x0)*1.45)
ok('roof out of the render, lamps on',all(o.hide_render for o in volume.members(root) if o['part_of']=='ceiling') and not any(o.hide_render for o in volume.members(root) if o['part_of']=='light'))
p.roof_render=False;ok('roof back in the render',not any(o.hide_render for o in volume.members(root) if o['part_of']=='ceiling'))
liminal.unregister();print('TEST done,',bad,'bad')
