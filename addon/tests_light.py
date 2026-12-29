import bpy,math,numpy as np
def go(kind):
    bpy.ops.wm.read_factory_settings(use_empty=True);s=bpy.context.scene;s.render.engine='CYCLES';s.cycles.samples=256;s.cycles.max_bounces=0;s.render.resolution_x=s.render.resolution_y=16;s.view_settings.view_transform='Raw';s.render.image_settings.file_format='OPEN_EXR'
    s.world=None
    bpy.ops.mesh.primitive_plane_add(size=.4);c=bpy.data.cameras.new('c');c.type='ORTHO';c.ortho_scale=.1;o=bpy.data.objects.new('c',c);s.collection.objects.link(o);s.camera=o;o.location=(0,0,.5)
    if kind=='mesh':
        bpy.ops.mesh.primitive_plane_add(size=1,location=(0,0,2));m=bpy.data.materials.new('e');m.use_nodes=True;t=m.node_tree;t.nodes.clear();e=t.nodes.new('ShaderNodeEmission');u=t.nodes.new('ShaderNodeOutputMaterial');t.links.new(e.outputs[0],u.inputs[0]);bpy.context.object.data.materials.append(m)
    else:
        d=bpy.data.lights.new('l',kind);d.energy=1
        if kind=='AREA':d.size=1
        else:d.shadow_soft_size=.1
        o=bpy.data.objects.new('l',d);o.location=(0,0,2);s.collection.objects.link(o)
    f=bpy.app.tempdir+kind+'.exr';s.render.filepath=f;bpy.ops.render.render(write_still=True);i=bpy.data.images.load(f);a=np.array(i.pixels[:]).reshape(-1,4)[:,0].mean();print('LIGHT',kind,a);return a
z=go('NONE') if 0 else 0
m,a,p=go('mesh'),go('AREA'),go('POINT');print('LIGHT watts for an area of radiance 1:',m/a,'pi is',math.pi)
R=.1;want=.8/math.pi*math.pi*(R/2)**2 ;print('LIGHT point watts for radiance 1 radius .1:',want/p,'mine',4*math.pi*math.pi*R*R)
