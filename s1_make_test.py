"""1단계(테스트용): 긴 치마 + 통 넓은 소매 + 단발머리 캐릭터를 '하나로 붙은 단일 메시'로 만든다.
실제 모델이 있으면 이 단계 대신 s0를 쓴다.
사용: python s1_make_test.py [--style human|chibi|lanky] [--cape] [--tris 90000] [--names mixamo|ue|unknown]
정답 인체(gt_body.npz)와 정답 라벨(gt_labels.npz)도 함께 저장해 분리 정확도를 잴 수 있다."""
import os, argparse, numpy as np, torch, anny, bpy
ap=argparse.ArgumentParser(); ap.add_argument('--style',default='human',choices=['human','chibi','lanky']); ap.add_argument('--cape',action='store_true'); ap.add_argument('--tris',type=int,default=90000); ap.add_argument('--names',default='mixamo',choices=['mixamo','ue','unknown']); AR=ap.parse_args()
from scipy.spatial import cKDTree
from common import *
bpy.ops.wm.read_factory_settings(use_empty=True)
rng=np.random.default_rng(3)
m=anny.Anny(local_changes="default").to(torch.float32); L=m.bone_labels
P=torch.eye(4)[None,None].repeat(1,m.bone_count,1,1)
def rot(b,r): P[0,L.index(b),:3,:3]=aa2mat(torch.tensor([r],dtype=torch.float32))[0]
rot('upperarm01.L',[0,-.22,0]); rot('upperarm01.R',[0,.22,0]); rot('upperleg01.L',[0,.05,0]); rot('upperleg01.R',[0,-.05,0])
ph=dict(gender=.92,age=.66,muscle=.42,weight=.44,height=.55,proportions=.78)
lc={'measure-waist-circ-incr':-.35,'measure-hips-circ-incr':.25,'measure-calf-circ-incr':-.2,'measure-shoulder-dist-incr':-.2}
with torch.no_grad(): o=m(pose_parameters=P,phenotype_kwargs=ph,local_changes_kwargs=lc)
V=o['vertices'][0].numpy().astype(float); F=m.faces.numpy(); B=o['bone_poses'][0,:,:3,3].numpy().astype(float)
z0=V[:,2].min(); V[:,2]-=z0; B[:,2]-=z0; J={c:B[L.index(a)].copy() for c,a in JOINTS.items()}
print('height',V[:,2].max()); print({k:v.round(3).tolist() for k,v in J.items()})
names=list(PARENT); W=np.zeros((len(V),len(names)))
bi,bw=m.vertex_bone_indices.numpy(),m.vertex_bone_weights.numpy()
for k in range(bi.shape[1]):
    c=np.array([names.index(canon_of_anny(L[b])) for b in range(len(L))])[bi[:,k]]; np.add.at(W,(np.arange(len(V)),c),bw[:,k])
dom=np.array(names)[W.argmax(1)]
N=np.array(__import__('trimesh').Trimesh(V,F,process=False).vertex_normals)
sm=lambda x:np.clip(x,0,1)**2*(3-2*np.clip(x,0,1))

parts=[]   # (이름, V, F, 색)
parts.append(('skin',V,F))
# 상의: 몸통/팔을 1.1cm 부풀리고 나머지는 안으로 숨김
zw=J['Hips'][2]+.10; neck=J['Neck'][2]
wt=W[:,[names.index(n) for n in names if n in('Hips','Spine','Spine1','Spine2') or 'Shoulder' in n or n.endswith('Arm')]].sum(1)
cov=sm((V[:,2]-(zw-.12))/.03)*sm((neck+.015-V[:,2])/.02)*sm((wt-.3)/.4)
hand=np.isin(dom,['LeftHand','RightHand']); cov[hand]=0
parts.append(('top',V+N*(-.012+.024*cov)[:,None],F))
def tube(cen,axu,axv,ro,th):   # cen(k,3), ro(k,n): 닫힌 두께 있는 관
    k,n=ro.shape; t=np.linspace(0,2*np.pi,n,endpoint=False)
    d=np.cos(t)[None,:,None]*axu[:,None]+np.sin(t)[None,:,None]*axv[:,None]
    vo=cen[:,None]+d*ro[...,None]; vi=cen[:,None]+d*(ro-th)[...,None]; VV=np.r_[vo.reshape(-1,3),vi.reshape(-1,3)]; f=[]
    I=np.arange(k*n).reshape(k,n); R=np.roll(I,-1,1); off=k*n
    f+=[np.stack([I[:-1],R[:-1],R[1:],I[1:]],-1).reshape(-1,4), off+np.stack([I[:-1],I[1:],R[1:],R[:-1]],-1).reshape(-1,4)]
    f+=[np.stack([I[0],I[0]+off,R[0]+off,R[0]],-1), np.stack([I[-1],R[-1],R[-1]+off,I[-1]+off],-1)]
    return VV,np.concatenate(f)
# 치마
hem=.09; nz,nt=70,160; zs=np.linspace(zw,hem,nz); th=np.linspace(0,2*np.pi,nt,endpoint=False)
core=V[(np.abs(V[:,2]-J['Hips'][2])<.95)&~np.isin(dom,[s+x for s in('Left','Right') for x in('Arm','ForeArm','Hand')])]
c0=np.array([0,core[np.abs(core[:,2]-zw)<.03][:,1].mean()])
D=np.stack([np.cos(th),np.sin(th)],1); r=np.zeros((nz,nt))
for i,z in enumerate(zs):
    s=core[np.abs(core[:,2]-z)<.02][:,:2]-c0; r[i]=(s@D.T).max(0)*1.0
r=r+.021; r=np.maximum.accumulate(r,0)
u=(zw-zs)/(zw-hem); r=r+(.17*u**1.15)[:,None]+(.026*sm(u*1.3))[:,None]*np.cos(9*th+.7*np.sin(2*th))[None]
cen=np.stack([np.full(nz,c0[0]),np.full(nz,c0[1]),zs],1)
parts.append(('skirt',)+tube(cen,np.tile([1.,0,0],(nz,1)),np.tile([0,1.,0],(nz,1)),r,.015))
# 통 넓은 소매
for s in('Left','Right'):
    a,b,c=J[s+'Arm'],J[s+'ForeArm'],J[s+'Hand']; t=np.linspace(0,1,46); l1=np.linalg.norm(b-a); l2=np.linalg.norm(c-b); T=(.42*l1+(l1*.58+l2*.86)*t)
    cen=np.where((T<l1)[:,None],a+(b-a)*(T/l1)[:,None],b+(c-b)*((T-l1)/l2)[:,None])
    for _ in range(6): cen[1:-1]=(cen[:-2]+cen[2:]+2*cen[1:-1])/4
    ax=np.gradient(cen,axis=0); ax/=np.linalg.norm(ax,axis=1,keepdims=True)
    au=np.cross(ax,[0,1.,0]); au/=np.linalg.norm(au,axis=1,keepdims=True); av=np.cross(ax,au)
    tt=np.linspace(0,2*np.pi,72,endpoint=False)
    ro=(.052+.05*t**1.2)[:,None]+(.006*t)[:,None]*np.cos(5*tt)[None]
    parts.append(('sleeve',)+tube(cen,au,av,ro,.013))
# 단발머리: 머리를 부풀림 + 뒤로 내려오는 덩어리
hz=J['Head'][2]; face=(V[:,1]<V[dom=='Head'][:,1].min()+.085)&(V[:,2]<V[:,2].max()-.055)
ch=sm((W[:,names.index('Head')]-.4)/.4)*(~face)*sm((V[:,2]-(hz+.0))/.03)
parts.append(('hair',V+N*(-.012+.036*ch)[:,None],F))
if AR.cape:                                                  # 어깨에 붙어 종아리까지 내려오는 망토
    a_=np.linspace(-1,1,60); d_=np.linspace(0,1,70); top_=J['LeftArm'][2]+.035; yb=V[np.isin(dom,['Spine2','Spine1'])][:,1].max(); gx=np.zeros((70,60,3))
    for i,t in enumerate(d_): wd=.17+.17*t; gx[i]=np.c_[wd*a_,yb-.055*(1-sm(t/.12))-.03*a_**2*(1-t)+.012+(.20*t)+.018*sm(t*2)*np.cos(7*a_),np.full(60,top_-t*(top_-.24))]
    I_=np.arange(70*60).reshape(70,60); q_=np.stack([I_[:-1,:-1],I_[:-1,1:],I_[1:,1:],I_[1:,:-1]],-1).reshape(-1,4); n_=70*60
    lp=np.r_[I_[0],I_[1:,-1],I_[-1,-2::-1],I_[-2:0:-1,0]]; l2=np.roll(lp,-1); parts.append(('cape',np.r_[gx.reshape(-1,3),gx.reshape(-1,3)+[0,.014,0]],np.concatenate([q_[:,::-1],q_+n_,np.stack([lp,lp+n_,l2+n_,l2],-1)])))
import trimesh
hc=np.array([0,V[dom=='Head'][:,1].max()-.055,hz+.02]); ell=trimesh.creation.icosphere(3); parts.append(('hair',ell.vertices*[.085,.055,.135]+hc,ell.faces))

objs=[new_mesh(n,v,f) for n,v,f in parts]
def vis_part(n,o):   # 안으로 숨긴 부분은 색/정답 후보에서 제외
    v,f=get_vf(o); k={'top':cov,'hair':ch}.get(n) if len(v)==len(V) else None
    if k is not None: f=f[(k[f]>.45).all(1)]
    return trimesh.Trimesh(v,f,process=False)
srcs=[(n,cKDTree(trimesh.sample.sample_surface(vis_part(n,o),90000,seed=1)[0])) for (n,_,_),o in zip(parts,objs)]
for x in objs: x.select_set(True)
bpy.context.view_layer.objects.active=objs[0]; bpy.ops.object.join(); ob=bpy.context.object; ob.name='Character'
md=ob.modifiers.new('r','REMESH'); md.mode='VOXEL'; md.voxel_size=.0045; bpy.ops.object.modifier_apply(modifier='r')
md=ob.modifiers.new('s','SMOOTH'); md.factor=.5; md.iterations=2; bpy.ops.object.modifier_apply(modifier='s')
n0=len(ob.data.polygons); md=ob.modifiers.new('d','DECIMATE'); md.ratio=AR.tris/(2*n0); bpy.ops.object.modifier_apply(modifier='d')
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.quads_convert_to_tris(); bpy.ops.object.mode_set(mode='OBJECT')
VV,FF=get_vf(ob)
comp=trimesh.Trimesh(VV,FF,process=False); print('verts',len(VV),'tris',len(FF),'components',comp.body_count,'watertight',comp.is_watertight)
# 정답 라벨 / 색
d=np.stack([t.query(VV)[0] for _,t in srcs],1); lab=np.array([s[0] for s in srcs])[d.argmin(1)]
COL={'skin':(.78,.52,.40),'top':(.83,.80,.74),'skirt':(.13,.22,.42),'sleeve':(.83,.80,.74),'hair':(.045,.03,.025),'cape':(.45,.06,.07)}
at=ob.data.color_attributes.new('Col','FLOAT_COLOR','POINT'); at.data.foreach_set('color',np.c_[np.array([COL[l] for l in lab]),np.ones(len(lab))].ravel())
dd,ii=cKDTree(V).query(VV,k=4); w=1/np.maximum(dd,1e-4); w/=w.sum(1,keepdims=True); WW=(W[ii]*w[...,None]).sum(1)
# 비표준 체형: 본마다 길이와 굵기를 따로 바꾼다 (길이, 굵기)
STY={'human':{},'chibi':{'Head':(2.0,2.0),'Neck':(.6,1.1),'UpLeg':(.5,1.0),'Leg':(.45,1.0),'Foot':(.9,1.1),'Arm':(.6,1.0),'ForeArm':(.6,1.05),'Hand':(.9,.9),'Spine':(.75,1),'Spine1':(.75,1),'Spine2':(.75,1)},
     'lanky':{'Head':(.75,.75),'Neck':(1.5,.8),'UpLeg':(1.35,.8),'Leg':(1.45,.8),'Arm':(1.5,.75),'ForeArm':(1.6,.8),'Hand':(1.5,1.2),'Spine1':(.9,.85),'Spine2':(.9,.9)}}[AR.style]
def warp(P,wt):
    N0={}; out=np.zeros_like(P); f=lambda n:STY.get(n.replace('Left','').replace('Right',''),(1,1))
    for n in names: p_=PARENT[n]; N0[n]=J[n].copy() if p_ is None else N0[p_]+(lambda d:d*f(p_)[0] if not n.endswith(('UpLeg','Shoulder')) else d)(J[n]-J[p_])
    for j,n in enumerate(names):
        c=[x for x in names if PARENT[x]==n and not x.endswith(('Shoulder','UpLeg'))]; d=(J[c[0]]-J[n]) if c else (np.array([0,0,1.]) if n=='Head' else J[n]-J[PARENT[n]]); a=d/max(np.linalg.norm(d),1e-9) if np.linalg.norm(d)>1e-6 else np.array([0,0,1.])
        l,g=f(n); q=P-J[n]; t=q@a; out+=wt[:,j:j+1]*(N0[n]+np.outer(t*l,a)+(q-np.outer(t,a))*g)
    return out,N0
VV,J2=warp(VV,WW); V,_=warp(V,W); J=J2; z0=VV[:,2].min(); VV[:,2]-=z0; V[:,2]-=z0; J={k:v-[0,0,z0] for k,v in J.items()}
ob.data.vertices.foreach_set('co',VV.ravel()); ob.data.update(); np.savez('gt_body.npz',V=V,F=F); np.savez('gt_labels.npz',lab=lab,V=VV); print('체형',AR.style,'키 %.2f'%VV[:,2].max())
# 리그(관절 위치에 ±7mm 오차) + 흔한 자동 스키닝(가장 가까운 신체 가중치)
arm=bpy.data.armatures.new('Rig'); ro=bpy.data.objects.new('Rig',arm); bpy.context.scene.collection.objects.link(ro)
bpy.context.view_layer.objects.active=ro; bpy.ops.object.mode_set(mode='EDIT')
JJ={k:v+rng.uniform(-.007,.007,3)*(np.array([0,1,1]) if not k.startswith(('L','R')) else 1) for k,v in J.items()}
for n in names:
    e=arm.edit_bones.new('mixamorig:'+n); ch=[c for c in names if PARENT[c]==n]; e.head=JJ[n]
    e.tail=JJ[ch[0]] if ch else JJ[n]+(np.array([0,0,.17]) if n=='Head' else np.array([0,-.06,0]) if 'Toe' in n else (JJ[n]-JJ[PARENT[n]])*.35)
    if PARENT[n]: e.parent=arm.edit_bones['mixamorig:'+PARENT[n]]
bpy.ops.object.mode_set(mode='OBJECT')
set_weights(ob,WW,names)
for g in ob.vertex_groups: g.name='mixamorig:'+g.name
ob.parent=ro; md=ob.modifiers.new('Armature','ARMATURE'); md.object=ro
mat=bpy.data.materials.new('Body'); mat.use_nodes=True; nt=mat.node_tree; a=nt.nodes.new('ShaderNodeVertexColor'); a.layer_name='Col'
nt.links.new(a.outputs[0],nt.nodes['Principled BSDF'].inputs['Base Color']); nt.nodes['Principled BSDF'].inputs['Roughness'].default_value=.75
ob.data.materials.clear(); ob.data.materials.append(mat); ob.data.shade_smooth()
if AR.names!='mixamo':                                       # 이름 규칙이 다른 리그 흉내
    ue={'Hips':'pelvis','Spine':'spine_01','Spine1':'spine_02','Spine2':'spine_03','Neck':'neck_01','Head':'head','Shoulder':'clavicle','Arm':'upperarm','ForeArm':'lowerarm','Hand':'hand','UpLeg':'thigh','Leg':'calf','Foot':'foot','ToeBase':'ball'}
    for i,n in enumerate(names):
        b=ue[n.replace('Left','').replace('Right','')]+('_l' if n.startswith('Left') else '_r' if n.startswith('Right') else '') if AR.names=='ue' else 'Bone.%03d'%i
        arm.bones['mixamorig:'+n].name=b; g=ob.vertex_groups.get('mixamorig:'+n)
        if g: g.name=b
from s0_import import save_mesh; import json
save_mesh(ob,ro,load_cfg()); json.dump({'source':'synthetic','to_work':np.eye(4).tolist()},open('import.json','w'))
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('input.blend'))
for n in COL: print(n,(lab==n).sum())
