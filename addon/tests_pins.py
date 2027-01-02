# blender -b --factory-startup -P addon/tests_pins.py : keyframes on the handle of a shot. Camera, people and shadows follow them, the rooms stay, and nothing the add-on does drops them
import bpy,sys,os,math,types
from mathutils import Euler,Matrix,Quaternion,Vector
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import film,camtrack,volume,vfx,person
bpy.ops.wm.read_factory_settings(use_empty=True);liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;f=s.liminal_film;bad=0
def ok(t,what,more=''):
    global bad
    bad+=not t;print('TEST','ok  ' if t else 'FAIL',what,more,flush=True)
def track(turn):return types.SimpleNamespace(length=6,floor=0,at=lambda t:(Vector((math.sin(turn*t/6)*t*.5,t*.6,1.55)),Euler((math.pi/2,0,-turn*t/6)).to_quaternion(),.75))
def clip(n,turn):
    if f.place:film.stow(f)
    f.shots.add();f.now=len(f.shots)-1;f.shot=f.now
    tr=track(turn);f.place,f.camera=camtrack.make_camera(tr,s,'Clip %d'%n);s.frame_end=camtrack.many(tr,s);f.start,f.length,f.uid,f.clip=1,s.frame_end,n,'clip%d.zip'%n
    if 'settled' in f:del f['settled']
    # somebody in the shot: a picture on the camera, a body for the shadow on the handle
    for name,mark,up in(('Picture %d'%n,'liminal_person',f.camera),('Body %d'%n,'liminal_body',f.place)):
        o=bpy.data.objects.new(name,bpy.data.meshes.new(name));s.collection.objects.link(o);o.parent=up;o[mark]='1';o.location=(0,0,-2) if up is f.camera else (.2,1.5,0)
    film.stow(f)
def near(A,B,e=2e-3):return max(abs(a-b) for r,q in zip(A,B) for a,b in zip(r,q))<e
def at(k,*obs):
    s.frame_set(k);bpy.context.view_layer.update();return[o.matrix_world.copy() for o in obs]
def rooms(v):
    R=volume.root_of(v);return sorted((o.name.split('.')[0],len(o.data.polygons),*(round(x,2) for c in o.bound_box for x in c)) for o in volume.members(R) if o.type=='MESH' and o.get('part_of') in('walls','floor','ceiling'))
bpy.ops.liminal.volume();v=bpy.context.object;p=v.liminal;p.seed=3;p.theme='0';v.scale=(44,44,3)
clip(1,.8);f.along=True;film.along(bpy.context);b,cam=f.place,f.camera;body=bpy.data.objects['Body 1'];pic=bpy.data.objects['Picture 1']
before=rooms(v);R0=b.matrix_world.copy();free={k:at(k,cam,body,pic) for k in(1,60,120)}
# by hand, the way it is meant: a keyframe where it fits, another one where it does not
at(1);bpy.ops.liminal.pin(how='SET');at(120);b.location+=Vector((.12,-.07,.03));b.rotation_euler.z+=.05;b.rotation_euler.x+=.01
ok(film.loose(s,b),'a move without a keyframe is noticed');bpy.ops.liminal.pin(how='SET');ok(not film.loose(s,b),'and it is quiet once there is one')
fix={k:camtrack.placed(b,k)@R0.inverted() for k in(1,60,120)}
go=[(camtrack.placed(b,k).translation-R0.translation).length for k in(1,30,60,90,120)]
ok(near(fix[1],Matrix()) and all(x<y for x,y in zip(go,go[1:])) and .04<go[2]<.1 and abs(go[4]-.142)<.002,'the correction glides from one keyframe to the next')
ok(all(near(M,fix[k]@W) for k in fix for M,W in zip(at(k,cam,body,pic),free[k])),'camera, person and shadow body follow it together')
ok(near(camtrack.rest(b),R0),'where the shot stands without it is still known')
def kept(what,moved_=None):
    D=camtrack.rest(b)@R0.inverted();T=camtrack.times(b)
    ok(T==[1,120] and all(near(camtrack.placed(b,k),D@fix[k]@R0) for k in fix),what,'moved %.2f m'%D.translation.length if not near(D,Matrix()) else '')
for k in(1,120):
    at(k);bpy.ops.liminal.generate();kept('Generate at picture %d keeps the keyframes'%k);ok(rooms(v)==before,'and gives the same rooms')
bpy.context.view_layer.objects.active=v;bpy.ops.liminal.spot();kept('Another spot, rooms built round the walk')
f.along=False;bpy.ops.liminal.spot();kept('Another spot in the rooms that are there')
at(77);s.cursor.location=(3,4,0);bpy.ops.liminal.move(how='CURSOR');kept('Start at 3D cursor');ok((camtrack.rest(b).translation-Vector((3,4,0))).length<1e-3,'and it is there')
b.location.x+=.5;bpy.ops.liminal.pin(how='ALL');kept('Move all keyframes along');ok(abs(camtrack.rest(b).translation.x-3.5)<2e-3,'and they did')
# the breakdown sees the same camera as the film
q=film.reel(f)[0];M=camtrack.rest(b).inverted()@camtrack.placed(b,60);x,r=camtrack.pose(cam,60);W=camtrack.rest(b)@Matrix.LocRotScale(M@x,M.to_quaternion()@r,None);ok(near(W,at(60,cam)[0].normalized()),'the VFX breakdown gets the corrected camera')
was=film.stands(f);c=camtrack.steps(b)['location',0];c.keyframe_points[1].co.y+=.05;c.update();ok(film.stands(f)!=was,'a changed keyframe makes the sound anew');c.keyframe_points[1].co.y-=.05;c.update()
# a second clip goes on where the corrected first one ends, and the keyframes move with their clip on the timeline
n=f.length;clip(2,-.5);film.stage(s);f.along=True;film.along(bpy.context);b2=f.place;e,g=at(n,cam)[0],at(n+1,f.camera)[0];ok((e.translation-g.translation).xy.length<.02,'the next clip starts where the corrected one ended')
at(n+1);bpy.ops.liminal.pin(how='SET');at(n+90);b2.location.x+=.1;bpy.ops.liminal.pin(how='SET');T=camtrack.times(b2)
f.shots.move(0,1);f.now=0;f.shot=0;film.stage(s);ok(camtrack.times(b2)==[t-n for t in T] and camtrack.times(b)==[1+n,120+n],'clips change places and take their keyframes with them',camtrack.times(b2))
# taking them away again
F=camtrack.rest(b2);s.frame_set(int(T[1]-n));bpy.ops.liminal.pin(how='REMOVE');ok(len(camtrack.times(b2))==1,'one keyframe deleted');bpy.ops.liminal.pin(how='CLEAR');ok(not camtrack.times(b2) and near(b2.matrix_world,F),'all deleted, the shot stands where it stood')
# made with Blender's own key I, on one axis only
b2.keyframe_insert('location',index=0,frame=5);b2.location.x+=.2;b2.keyframe_insert('location',index=0,frame=50);A=[camtrack.placed(b2,k) for k in(5,30,50)];D=Matrix.Translation((2,1,0))@Matrix.Rotation(.7,4,'Z');camtrack.put(b2,D@camtrack.rest(b2));ok(all(near(camtrack.placed(b2,k),D@a,.01) for k,a in zip((5,30,50),A)),"keyframes made with Blender's own key I turn along too")
d=os.path.join(bpy.app.tempdir,'pins.blend');P=camtrack.placed(b,n+60);bpy.ops.wm.save_as_mainfile(filepath=d);bpy.ops.wm.open_mainfile(filepath=d);b=bpy.data.objects['Clip 1 place'];ok(near(camtrack.placed(b,n+60),P),'saved and opened again')
print('TEST done,',bad,'bad')
