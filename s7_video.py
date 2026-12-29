"""선택: 원본 스키닝 / 옷감 물리 / 부분별 구조를 나란히 담은 MP4와 미리보기(움직이는 WebP)를 만든다. sim.blend와 sim.npz가 있는 작업 폴더에서 실행한다.
사용: python ../../s7_video.py 출력.mp4 [--size 1920x1080] [--samples 32] [--frames 1:180] [--still 프레임,프레임]"""
import bpy, os, sys, math, time, argparse, tempfile, numpy as np
from mathutils import Vector
from params import Config
from shot import setup
LABELS=('Original skinning','Split + cloth physics','Layers')

def gpu(s):
    p=bpy.context.preferences.addons['cycles'].preferences
    for t in('METAL','OPTIX','CUDA','HIP','ONEAPI'):
        try: p.compute_device_type=t; p.get_devices()
        except TypeError: continue
        g=[d for d in p.devices if d.type==t]
        if g:
            for d in p.devices: d.use=d.type==t
            s.cycles.device='GPU'; return t
    return 'CPU'
def srgb(h): c=[int(h[i:i+2],16)/255 for i in(1,3,5)]; return[x/12.92 if x<=.04045 else((x+.055)/1.055)**2.4 for x in c]
def mat(n,c,rough=.75):
    m=bpy.data.materials.new(n); m.use_nodes=True; b=m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value=(*c,1); b.inputs['Roughness'].default_value=rough; return m

def main():
    a=argparse.ArgumentParser(); a.add_argument('out'); a.add_argument('--size',default='1920x1080'); a.add_argument('--samples',type=int,default=32); a.add_argument('--frames',default='1:9999'); a.add_argument('--still'); a=a.parse_args()
    out=os.path.abspath(a.out); W,H=map(int,a.size.split('x')); cfg=Config.load('.'); D=dict(np.load('sim.npz')); bpy.ops.wm.open_mainfile(filepath='sim.blend'); setup((W,H),a.samples); s=bpy.context.scene; O=bpy.data.objects; print('장치',gpu(s),flush=True)
    for o in O:
        if o.type in('MESH','ARMATURE') and o.name!='Floor': o.hide_render=o.hide_viewport=True
    HT=float(np.ptp(D['Original'][0][:,2])); X=HT*1.0; col={p['id']:p['color'] for p in cfg.parts()}; T=[]
    def add(src,dx,m=None,thick=0):
        if src not in O or src not in D: return
        o=O[src].copy(); o.data=O[src].data.copy(); o.modifiers.clear(); o.parent=None; o.matrix_world.identity(); o.location.x=dx; s.collection.objects.link(o); o.hide_render=o.hide_viewport=False
        if m: o.data.materials.clear(); o.data.materials.append(m); o.data.polygons.foreach_set('material_index',np.zeros(len(o.data.polygons),np.int32))
        if thick: q=o.modifiers.new('so','SOLIDIFY'); q.thickness=thick; q.offset=-1
        T.append((o,src))
    add('Original',-X); [add(n,0,None,.004 if n=='Cloth' else 0) for n in('Cloth','Body_kept','Body_proxy','Ribbon')]
    for n,c in(('Cloth',col['cloth']),('Body_kept','#b9bec2'),('Body_proxy','#4fb58c'),('Ribbon',col['ribbon'])): add(n,X,mat(n+'_c',srgb(c)),.004 if n=='Cloth' else 0)
    f=O['Floor']; f.scale=(8,8,1); c=O['Cam']; c.data.lens=70; asp=W/H; need=max(HT*1.34,HT*3.06/asp); d=need/(36/asp/70); t=Vector((0,0,HT*.46)); c.location=(0,-d,HT*.86); c.rotation_euler=(t-c.location).to_track_quat('-Z','Y').to_euler()
    lo,hi=map(int,a.frames.split(':')); hi=min(hi,len(D['Cloth'])); F=[int(x) for x in a.still.split(',')] if a.still else range(lo,hi+1); tmp=tempfile.mkdtemp(prefix='video_'); t0=time.time(); r=s.render; r.image_settings.file_format='PNG'
    from PIL import Image, ImageDraw, ImageFont
    font=ImageFont.load_default(size=H*.026); pos=[W/2+k*X/(d*36/70)*W for k in(-1,0,1)]; P=[]
    for k,i in enumerate(F):
        for o,src in T: o.data.vertices.foreach_set('co',D[src][i-1].ravel()); o.data.update()
        p=f'{tmp}/{i:04d}.png'; r.filepath=p; bpy.ops.render.render(write_still=True); im=Image.open(p).convert('RGB'); g=ImageDraw.Draw(im)
        for x,l in zip(pos,LABELS): g.text((x,H*.945),l,(38,42,46),font=font,anchor='mm')
        im.save(p); P.append(p)
        if k%10==0: print(f'프레임 {k+1}/{len(F)} {time.time()-t0:.0f}s',flush=True)
    if a.still: [os.replace(p,f'{os.path.splitext(out)[0]}_{i:04d}.png') for p,i in zip(P,F)]; os.rmdir(tmp); return
    encode(P,out,W,H); webp(P,os.path.splitext(out)[0]+'.webp'); [os.remove(p) for p in P]; os.rmdir(tmp); print('저장',out)

def encode(P,out,W,H,fps=30):
    s=bpy.data.scenes.new('encode'); s.sequence_editor_create(); q=s.sequence_editor; e=q.strips if hasattr(q,'strips') else q.sequences; st=e.new_image('v',P[0],1,1)
    for p in P[1:]: st.elements.append(os.path.basename(p))
    st.frame_final_duration=len(P); r=s.render; r.resolution_x,r.resolution_y,r.fps=W,H,fps; s.frame_start,s.frame_end=1,len(P); s.view_settings.view_transform='Standard'
    i=r.image_settings
    if hasattr(i,'media_type'): i.media_type='VIDEO'
    i.file_format='FFMPEG'; g=r.ffmpeg; g.format='MPEG4'; g.codec='H264'; g.constant_rate_factor='HIGH'; g.ffmpeg_preset='GOOD'; g.gopsize=30; r.filepath=out; r.use_file_extension=False
    with bpy.context.temp_override(scene=s): bpy.ops.render.render(animation=True,scene=s.name)
def webp(P,out,w=960,step=2):
    from PIL import Image
    I=[Image.open(p).convert('RGB') for p in P[::step]]; I=[i.resize((w,round(i.height*w/i.width)),Image.LANCZOS) for i in I]; I[0].save(out,save_all=True,append_images=I[1:],duration=1000*step/30,loop=0,quality=78,method=4)
if __name__=='__main__': main()
