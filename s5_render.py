"""5단계(선택): 원본 스키닝 / 옷감 물리 / 구조 비교를 나란히 렌더링한다.
사용: python s5_render.py 시작:끝[:간격] 출력폴더 [샘플 수] [확대 각도]"""
import bpy,sys,time,numpy as np
if len(sys.argv)<3: raise SystemExit(__doc__)
bpy.ops.wm.open_mainfile(filepath='sim.blend'); from shot import *
O=bpy.data.objects; D={k:v for k,v in np.load('sim.npz').items()}; setup((1200,640),int(sys.argv[3]) if len(sys.argv)>3 else 10); s=bpy.context.scene
s.cycles.transparent_max_bounces=6
def st(name,src,dx,mat=None,thick=0):
    o=O[src].copy(); o.data=O[src].data.copy(); o.name=name; o.modifiers.clear(); o.parent=None; o.matrix_world.identity(); s.collection.objects.link(o); o.hide_render=False; o.location.x=dx; o['src']=src
    if mat: o.data.materials.clear(); o.data.materials.append(mat)
    if thick: m=o.modifiers.new('so','SOLIDIFY'); m.thickness=thick; m.offset=-1
    return o
def mat(n,c,a=1):
    m=bpy.data.materials.new(n); m.use_nodes=True; b=m.node_tree.nodes['Principled BSDF']; b.inputs[0].default_value=(*c,1); b.inputs['Alpha'].default_value=a; b.inputs['Roughness'].default_value=.7; return m
HT=float(np.ptp(D['Original'][0][:,2])); Z_=HT/1.6; X=1.42*Z_; T=[]
T+=[st('A','Original',-X)]
T+=[st('B1','Cloth',0,None,.004),st('B2','Body_kept',0),st('B3','Body_proxy',0)]+([st('B4','Ribbon',0)] if 'Ribbon' in O else [])
T+=[st('C1','Cloth',X,mat('cl',(.95,.35,.05),.38)),st('C2','Body_kept',X,mat('bk',(.5,.5,.5))),st('C3','Body_proxy',X,mat('bp',(.03,.5,.33)))]+([st('C4','Ribbon',X,mat('rb',(.5,.08,.6)))] if 'Ribbon' in O else [])
for n in('Original','Cloth','Body_kept','Body_proxy','Collider','ClothSim','Rig','Ribbon','Collider_legs'):
    if n in O: O[n].hide_render=True; O[n].hide_viewport=True
for o in O:
    if o.name.startswith(('ClothSim','StripSim')): o.hide_render=True; o.hide_viewport=True
c=O['Cam']; c.location=(1.2*Z_,-7.6*Z_,1.35*Z_); from mathutils import Vector; c.rotation_euler=(Vector((0,0,.80*Z_))-c.location).to_track_quat('-Z','Y').to_euler(); c.data.lens=60
if len(sys.argv)>4:                                  # 확대: 가운데 캐릭터만
    s.render.resolution_x,s.render.resolution_y=640,720; az=float(sys.argv[4]); import math; c.location=(2.6*Z_*math.sin(math.radians(az)),-2.6*Z_*math.cos(math.radians(az)),.85*Z_); c.rotation_euler=(Vector((0,0,.6*Z_))-c.location).to_track_quat('-Z','Y').to_euler(); c.data.lens=62
    for o in T: o.hide_render=o.name[0]!='B'
a,b,step=(sys.argv[1].split(':')+['1'])[:3]; b=min(int(b),len(D['Cloth'])); out=__import__('os').path.abspath(sys.argv[2])+'/'; t=time.time()
for f in range(int(a),int(b)+1,int(step)):
    for o in T: o.data.vertices.foreach_set('co',D[o['src']][f-1].ravel()); o.data.update()
    s.render.image_settings.file_format='JPEG'; s.render.image_settings.quality=92; s.render.filepath=f'{out}{f:04d}.jpg'; bpy.ops.render.render(write_still=True)
print('TIME',time.time()-t)
