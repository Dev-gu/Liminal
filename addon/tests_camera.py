# somebody clicks Blender's own camera in the list: the film still goes through the clip's
import bpy,sys,os
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'out'));import liminal;liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),)
from liminal import film as F,flashlight as L
ok=lambda n,c,*x:print('TEST','ok  ' if c else 'FAIL',n,*x,flush=True)
s=bpy.context.scene;f=s.liminal_film;d=s.camera;f.tall='720';f.rate='24';ran=[]
F.ai_ready=lambda:True;F.begin=lambda *a,**k:ran.append(a);F.exposure.expose=lambda s:ran.append(('expose',s.camera.name));F.shoot_=F.shoot
bpy.ops.liminal.all(filepath=sys.argv[-1]);c=f.camera
m=os.path.getmtime(f.video);from liminal import camtrack;camtrack.find(sys.argv[-1],os.path.dirname(f.video));ok('not unpacked twice',os.path.getmtime(f.video)==m)
ok('import sets the camera',s.camera==c and c.name=='Clip camera',s.camera.name);ok('and selects it',bpy.context.view_layer.objects.active==c);ok("Blender's own one is hidden",d.hide_viewport and d.hide_render)
s.camera=d;ok('flashlight stays with the clip',L.seen(s)==c);bpy.ops.liminal.flashlight(how='ADD');ok('and hangs on it',L.of(s).parent==c)
s.camera=d;F.bake(s);ok('sound',s.camera==c);s.camera=d;bpy.ops.liminal.expose();ok('brightness',ran[-1]==('expose','Clip camera'))
s.camera=d;s.frame_set(0);bpy.ops.liminal.look();ok('look button',s.camera==c and bpy.context.view_layer.objects.active==c and s.frame_current==1)
R=bpy.app.handlers;s.frame_end=1;s.cycles.samples=1;f.samples=1;s.render.resolution_percentage=5;F.volume.use_card=lambda s:setattr(s.cycles,'device','CPU');F.join=lambda s:"x";s.camera=d;F.shoot(bpy.context);ok('render',s.camera==c)
e=bpy.data.objects.new('mine',bpy.data.cameras.new('mine'));s.collection.objects.link(e);s.camera=e;F.through(s);ok('a camera of your own is kept',s.camera==e);F.through(s,True);ok('the one button uses the clip',s.camera==c)
print('TEST done')
