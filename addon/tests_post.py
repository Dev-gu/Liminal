# blender -b --factory-startup -P addon/tests_post.py : the post-processing in the compositor and the VHS effect on pictures, animations and films
import bpy,sys,os,time,hashlib,tempfile,glob
import numpy as np
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'))
import liminal;from liminal import film,post,volume
liminal.register();liminal.volume.LOOKS=(os.environ.get("LIMINAL_LOOK","CALM"),);s=bpy.context.scene;bad=0;T=time.time();D=tempfile.mkdtemp(prefix='limpost')
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,'(%.0f s)'%(time.time()-T),flush=True)
for o in list(s.objects):bpy.data.objects.remove(o)
c=bpy.data.cameras.new('c');cam=bpy.data.objects.new('c',c);s.collection.objects.link(cam);s.camera=cam
bpy.ops.liminal.volume();v=bpy.context.object;v.liminal.seed=11;v.liminal.place=(310,-77);v.scale=(20,20,3);bpy.ops.liminal.generate();V=volume.root_of(v).matrix_world
cam.location=V@bpy.data.objects.new('x',None).location.__class__((5.2,1,1.5));cam.rotation_euler=(1.6,0,.7)
s.cycles.device='CPU';s.cycles.samples=4;s.cycles.denoising_use_gpu=False;s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage=320,240,100;s.render.image_settings.file_format='PNG'
ok('Generate puts it into the scene',s.compositing_node_group is not None and s.liminal_post.on and not s.liminal_vhs.on)
def shot(n):
    s.render.filepath=os.path.join(D,n);bpy.ops.render.render(write_still=True);im=bpy.data.images.load(s.render.filepath+'.png');a=np.empty(320*240*4,np.float32);im.pixels.foreach_get(a);bpy.data.images.remove(im);return a.reshape(240,320,4)[...,:3]
a=shot('on');s.liminal_post.on=False;ok('switched off it is gone',s.compositing_node_group is None);b=shot('off')
edge=lambda x:x[:12,:12].mean()/x[110:130,150:170].mean();ok('dark corners',edge(a)<edge(b)*.9,round(float(edge(a)),3),round(float(edge(b)),3));ok('the middle keeps its brightness',abs(a[90:150,120:200].mean()-b[90:150,120:200].mean())<.03)
s.liminal_post.on=True;p=s.liminal_post;want={'bloom_strength':('Glow','Strength'),'bloom_size':('Glow','Size'),'distortion':('Lens','Distortion'),'dispersion':('Lens','Dispersion'),'soften':('Soften','Factor'),'outline':('Outlines','Factor'),'vignette_strength':('Dark corners','Factor'),'vignette_feather':('Dark corners','Feather')}
L=lambda:post.look_of(s).nodes;std={'bloom_strength':.058,'bloom_size':.5,'distortion':.015,'dispersion':.008,'soften':.108,'outline':.05,'vignette_strength':.375,'vignette_feather':.508}
ok('the values from the video',all(abs(L()[n].inputs[i].default_value-std[k])<1e-5 for k,(n,i) in want.items()));
for k in want:setattr(p,k,.21)
ok('every slider arrives',all(abs(L()[n].inputs[i].default_value-.21)<1e-5 for n,i in want.values()));p.bloom=False;ok('a part can be off',L()['Glow'].mute and not L()['Lens'].mute);bpy.ops.liminal.look_values(what='post');ok('and back to the values',abs(p.soften-.108)<1e-6 and not L()['Glow'].mute)
p.on=False;t=bpy.data.node_groups.new('mine','CompositorNodeTree');t.interface.new_socket('Image',in_out='OUTPUT',socket_type='NodeSocketColor');r,i,o=t.nodes.new('CompositorNodeRLayers'),t.nodes.new('CompositorNodeInvert'),t.nodes.new('NodeGroupOutput');t.links.new(r.outputs[0],i.inputs['Color'] if 'Color' in i.inputs else i.inputs[-1]);t.links.new(i.outputs[0],o.inputs[0]);s.compositing_node_group=t
p.on=True;g=[n for n in t.nodes if n.type=='GROUP'];ok('own nodes stay, ours goes behind them',s.compositing_node_group==t and len(g)==1 and g[0].inputs[0].links[0].from_node==i and o.inputs[0].links[0].from_node==g[0]);post.fit(s);ok('only once',sum(n.type=='GROUP' for n in t.nodes)==1)
p.on=False;ok('and they are as before afterwards',s.compositing_node_group==t and o.inputs[0].links[0].from_node==i and len(t.nodes)==3);s.compositing_node_group=None
g=post.plain_corners();n=len(g.nodes);t=bpy.data.node_groups.new('t','CompositorNodeTree');t.interface.new_socket('Image',in_out='OUTPUT',socket_type='NodeSocketColor');r,q,o=t.nodes.new('CompositorNodeRLayers'),t.nodes.new('CompositorNodeGroup'),t.nodes.new('NodeGroupOutput');q.node_tree=g;q.inputs['Factor'].default_value=.375;q.inputs['Feather'].default_value=.508;t.links.new(r.outputs[0],q.inputs[0]);t.links.new(q.outputs[0],o.inputs[0]);s.compositing_node_group=t;e=shot('plain');ok('older Blender: dark corners made by hand',n==8 and .3<edge(e)/edge(b)<.95 and abs(e[90:150,120:200].mean()-b[90:150,120:200].mean())<.02,round(float(edge(e)),3));s.compositing_node_group=None;p.on=True
# contrast and highlights
p.on=True;N=L();chain=[];n=N['Glow']
while n.outputs and n.outputs[0].is_linked:chain.append(n.name);n=n.outputs[0].links[0].to_node
ok('all steps in order',chain==['Glow','Tones','Lens','Soften','Outlines','Dark corners'],chain);ok('on in a new scene',p.tones and not N['Tones'].mute)
x=lambda v:(v*N['Tones'].inputs['Slope'].default_value/1.05)**N['Tones'].inputs['Power'].default_value;m=.18*2**-s.view_settings.exposure;ok('medium gray stays',abs(x(m)/m-1)<1e-3 and x(m/8)<m/8 and x(m*8)>m*8)
g=post.look_of(s);g.nodes.remove(g.nodes['Tones']);g.links.new(g.nodes['Glow'].outputs[0],g.nodes['Lens'].inputs['Image']);p['tones']=False;post.look_of(s);N=L();ok('an older scene keeps its look',N['Tones'].mute and not p.tones and N['Lens'].inputs['Image'].links[0].from_node.name=='Tones')
q=shot('old');p.tones=True;z=shot('new');ok('a little more contrast',z.std()>q.std() and abs(float(z.mean()-q.mean()))<.05,round(float(q.std()),4),round(float(z.std()),4))
# VHS
w=s.liminal_vhs;q={x['id']:x for x in post.SETTINGS};ok('all settings are there',len(w.bl_rna.properties)>=58,len(w.bl_rna.properties));ok('with the values from the video',all(abs(post.told(s)['settings'][k]-x['value'])<1e-4 for k,x in q.items() if 'value' in x))
w.on=True;shot('single');im=bpy.data.images.get('With VHS');ok('a single picture is shown with VHS',im is not None and tuple(im.size)==(320,240));z=np.empty(320*240*4,np.float32);im.pixels.foreach_get(z);z=z.reshape(240,320,4)[...,:3];z=np.where(z<.0031308,z*12.92,1.055*np.maximum(z,1e-9)**(1/2.4)-.055);d=float(abs(z-a).mean());ok('light, but there',.004<d<.09,round(d,4))
w.n27=4.;w.n5=.9;im=post.still(s);y=np.empty(320*240*4,np.float32);im.pixels.foreach_get(y);y=np.where(y<.0031308,y*12.92,1.055*np.maximum(y,1e-9)**(1/2.4)-.055);ok('its sliders do something',float(abs(y.reshape(240,320,4)[...,:3]-z).mean())>.01);bpy.ops.liminal.look_values(what='vhs');ok('and reset',abs(w.n27-1.35)<1e-5)
s.frame_start,s.frame_end=1,3;s.render.filepath=os.path.join(D,'anim','');bpy.ops.render.render(animation=True);ok('an animation gets copies beside it',len(glob.glob(D+'/anim/*.png'))==3 and len(glob.glob(D+'/anim with VHS/*.png'))==3,os.listdir(D))
# a film from finished pictures
s.frame_end=30;F=os.path.join(film.out_folder(s),'pictures');os.makedirs(F,exist_ok=True);src=open(D+'/on.png','rb').read()
for k in range(1,31):open(F+'/%04d.png'%k,'wb').write(src)
h=lambda:hashlib.md5(b''.join(open(F+'/%04d.png'%k,'rb').read() for k in range(1,31))).hexdigest();was=h();film.together(s);one=s['liminal_result'];X=F+' with VHS';ok('film with VHS',os.path.exists(one) and len(glob.glob(X+'/*.png'))==30,film.JOB_LAST);ok('the plain pictures are untouched',h()==was);ok('made from now on',film.joined(s))
ok('the noise moves',open(X+'/0001.png','rb').read()!=open(X+'/0002.png','rb').read());t0=os.path.getmtime(X+'/0005.png');film.join(s);ok('copies are used again',os.path.getmtime(X+'/0005.png')==t0)
w.lines=240;ok('other settings: made again',not film.joined(s));film.together(s);ok('and they are',os.path.getmtime(X+'/0005.png')>t0 and film.joined(s));w.on=False;ok('off: the film is made again without',not film.joined(s));film.together(s);ok('with the plain pictures',film.joined(s))
bpy.ops.wm.save_as_mainfile(filepath=D+'/f.blend');s.compositing_node_group=None;bpy.ops.wm.save_as_mainfile(filepath=D+'/g.blend');bpy.ops.wm.open_mainfile(filepath=D+'/g.blend');s=bpy.context.scene;ok('a file from before gets it when it is opened',s.compositing_node_group is not None)
import shutil;shutil.rmtree(D,ignore_errors=True);liminal.unregister();print('TEST done,',bad,'bad')
