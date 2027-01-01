# blender -b --factory-startup -P addon/tests_addon.py : uses the add-on the way a person would and checks what comes out
import bpy,sys,os,time,json,math
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import volume,ui
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene
for o in list(s.objects):bpy.data.objects.remove(o)
def ok(n,c,*x):print('TEST','ok  ' if c else 'FAIL',n,*x,flush=True)
bpy.ops.liminal.volume();v=bpy.context.object;p=v.liminal;p.seed=7;p.place=(40,-25);p.depth=2;v.scale.z=6
t=time.time();ok('generate',bpy.ops.liminal.generate()=={'FINISHED'},round(time.time()-t,1),'s');root=volume.root_of(v);M=volume.members(root)
ok('floors',len(p.floors)==2,len(p.floors),'rooms',len(p.rooms),'things',len(M));kinds={}
for o in M:kinds[o['part_of']]=kinds.get(o['part_of'],0)+1
ok('parts',set(kinds)>={'walls','floor','ceiling','lamps','object','light'},kinds)
L=[o for o in M if o['part_of']=='light'];ok('lights hang on lamps',sum(o.parent!=root for o in L)>len(L)*.9,sum(o.parent!=root for o in L),'of',len(L))
bpy.context.view_layer.update();ok('inside the box',all(abs(o.matrix_world.translation.x)<14.8 and abs(o.matrix_world.translation.y)<14.8 and -.2<o.matrix_world.translation.z<6 for o in M))
D=[o for o in L if o.get('down')];p.beam=100;ok('light angle '+str(len(D))+' of '+str(len(L)),len(D)>0 and all(abs(o.data.spread-__import__('math').radians(100 if o.get('down') else 180))<1e-3 for o in L if o.data.type=='AREA'));p.beam=130;p.stops=0;e=L[0].data.energy;p.stops=1;ok('light slider',abs(L[0].data.energy/e-2)<1e-3);r=p.rooms[[q.index for q in p.rooms].index(L[0]['room'])];r.stops=-1;ok('room light slider',abs(L[0].data.energy/e-1)<1e-3);r.lights_on=False;ok('room lamps off',L[0].data.energy==0);r.lights_on=True;p.stops=0;r.stops=0
W=[o for o in M if o['part_of']=='walls'];p.paper=0;ok('wallpaper print goes',len(W)>0 and all(o['print']==-1 for o in W));p.paper=1;ok('and comes back',all(o['print']==0 for o in W))
ok('tubes are a little green',any(o['glow'][1]>.97 and o['glow'][0]<.97 and o['glow'][2]<.8 for o in L),sorted({tuple(round(q,2) for q in o['glow']) for o in L})[:4])
p.density=.4;n=sum(o.hide_render for o in M);p.density=1;ok('density',n>0 and sum(o.hide_render for o in M)==0,n)
lev={r.index:r.level for r in p.rooms};top=lambda n:[o for o in M if lev.get(o.get('room'))==n and (o['part_of'] in('ceiling','lamps','tile','tile frame') or o.get('lamp_model'))];f1,f2=p.floors;f2.open_top=True
ok('roof off, one floor',len(top(2))>0 and all(o.hide_viewport and not o.hide_render for o in top(2)) and not any(o.hide_viewport for o in top(1)),len(top(2)));ok('the rest stays',not any(o.hide_viewport for o in M if o not in top(2)))
f1.open_top=True;ok('lower floor opens too',all(o.hide_viewport for o in M if lev.get(o.get('room'))==2) and all(o.hide_viewport for o in top(1)) and not any(o.hide_viewport for o in M if lev.get(o.get('room'))==1 and o not in top(1)) and not any(o.hide_render for o in M));f1.open_top=False
bpy.ops.liminal.generate();root=volume.root_of(v);M=volume.members(root);ok('roof stays off after Generate',p.floors[1].open_top and all(o.hide_viewport for o in top(2)));p.floors[1].open_top=False;ok('roof back',not any(o.hide_viewport for o in M));L=[o for o in M if o['part_of']=='light'];r=p.rooms[[q.index for q in p.rooms].index(L[0]['room'])]
F=[o for o in L if o['flicker']];s.frame_end=240;bpy.ops.liminal.flicker()
if F:
    q=set()
    for f in range(1,240,1):s.frame_set(f);q.add(round(F[0].evaluated_get(bpy.context.evaluated_depsgraph_get()).data.energy,2))
    ok('flicker',len(q)>1,len(q),'levels')
else:print('TEST none flicker')
P=[o for o in M if o['part_of']=='object'];a,b=P[3],P[7];ka,kb=a['key'],b['key'];a.location.x+=.5;xa=a.location.x;bpy.data.objects.remove(b);p.keep=True
ok('again',bpy.ops.liminal.generate()=={'FINISHED'});M=volume.members(volume.root_of(v));K={o['key']:o for o in M if 'key' in o};ok('move kept',abs(K[ka].location.x-xa)<1e-3);ok('deletion kept',kb not in K)
p.rooms[2].theme='4';p.rooms[2].age='0';i=p.rooms[2].id;bpy.ops.liminal.generate();q=[r for r in p.rooms if r.id==i];ok('room restyled',q and q[0].name=='The Office',q and q[0].name)
bpy.ops.liminal.extra();x=p.extra[0];x.level=2;x.x=-6;x.y=-6;x.w=9;x.h=9;x.shape='cut';x.theme='3';bpy.ops.liminal.generate();ok('own room',any(r.name=='The Hotel' and r.level==2 for r in p.rooms),[(r.name,r.level) for r in p.rooms])
n0=len(bpy.data.objects);bpy.ops.liminal.generate();ok('no leftovers',abs(len(bpy.data.objects)-n0)<3,n0,len(bpy.data.objects),'collections',len(bpy.data.collections))
v.rotation_euler.z=.5;v.location=(50,0,2);bpy.context.view_layer.update();o=next(o for o in volume.members(volume.root_of(v)) if o['part_of']=='floor');ok('moves with the box',abs(o.matrix_world.translation.x-50)<1e-3 and abs(o.matrix_world.to_euler().z-.5)<1e-3)
bpy.ops.liminal.clear();ok('cleared',not volume.root_of(v) and len(bpy.data.objects)==1,len(bpy.data.objects),len(bpy.data.collections))
bpy.data.objects.remove(v);bpy.ops.mesh.primitive_uv_sphere_add(radius=18,location=(0,0,0));bpy.ops.liminal.use();w=bpy.context.object;t=time.time();ok('sphere',bpy.ops.liminal.generate()=={'FINISHED'},len(w.liminal.floors),'floors',len(w.liminal.rooms),'rooms',round(time.time()-t,1),'s')
liminal.unregister();print('TEST done')
