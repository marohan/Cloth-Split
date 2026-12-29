import bpy,sys,math,numpy as np
from mathutils import Vector
def setup(res=(480,720),spp=12):
    s=bpy.context.scene; s.render.engine='CYCLES'; s.cycles.device='CPU'; s.cycles.samples=spp; s.cycles.use_denoising=True; s.cycles.max_bounces=3
    s.render.resolution_x,s.render.resolution_y=res; s.render.resolution_percentage=100; s.view_settings.view_transform='AgX'
    s.render.use_persistent_data=True
    w=s.world or bpy.data.worlds.new('w'); s.world=w; w.use_nodes=True; bg=w.node_tree.nodes.get('Background') or w.node_tree.nodes.new('ShaderNodeBackground')
    bg.inputs[0].default_value=(.75,.8,.88,1); bg.inputs[1].default_value=.7
    if not bpy.data.objects.get('Sun'):
        l=bpy.data.lights.new('Sun','SUN'); l.energy=3; l.angle=.25; o=bpy.data.objects.new('Sun',l); o.rotation_euler=(.85,.1,-.6); s.collection.objects.link(o)
        c=bpy.data.cameras.new('Cam'); co=bpy.data.objects.new('Cam',c); s.collection.objects.link(co); s.camera=co
        me=bpy.data.meshes.new('Floor'); me.from_pydata([(-9,-9,0),(9,-9,0),(9,9,0),(-9,9,0)],[],[(0,1,2,3)]); f=bpy.data.objects.new('Floor',me); s.collection.objects.link(f)
        m=bpy.data.materials.new('Floor'); m.use_nodes=True; m.node_tree.nodes['Principled BSDF'].inputs[0].default_value=(.55,.56,.58,1); me.materials.append(m)
def cam(az,dist=3.6,h=1.0,tgt=(0,0,.8),lens=50):
    c=bpy.data.objects['Cam']; t=Vector(tgt); a=math.radians(az); c.location=(t.x+dist*math.sin(a),t.y-dist*math.cos(a),h); c.rotation_euler=(t-c.location).to_track_quat('-Z','Y').to_euler(); c.data.lens=lens
def shot(p):
    s=bpy.context.scene; s.render.filepath=p; s.render.image_settings.file_format='JPEG' if p.endswith('jpg') else 'PNG'; bpy.ops.render.render(write_still=True)
