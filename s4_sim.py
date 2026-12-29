"""4단계: 옷감 물리 + 걷기/회전 동작 시뮬레이션, 프레임별 정점 저장"""
import bpy,time,sys,os,numpy as np; from walk import animate; from common import *
if not os.path.exists('split.blend'): raise SystemExit('split.blend가 없습니다. 옷감 분리를 먼저 실행하세요.')
cfg=load_cfg(); MS,CL_,AN=cfg.group('mesh'),cfg.group('cloth'),cfg.group('anim')
bpy.ops.wm.open_mainfile(filepath='split.blend'); O=bpy.data.objects; sc=bpy.context.scene; rig=O['Rig'] if 'Rig' in O else next(o for o in O if o.type=='ARMATURE')
sp=np.load('split.npz'); U=float(sp['unit']); bmap=rig_info(O['Original'],rig,cfg.data['bone_map'])['map']      # U: 170cm 인체 기준 -> 캐릭터 크기
END=animate(rig,bmap,AN,U); sc.render.fps=30; sc.frame_start=1; sc.frame_end=END; sc.gravity=(0,0,-9.81*CL_['gravity'])
import pymeshlab, scipy.sparse as sps, scipy.sparse.csgraph
from scipy.spatial import cKDTree
from trimesh import Trimesh
hi=O['Cloth']; rb=O.get('Ribbon'); pn=[b.name for b in rig.data.bones]
import bmesh
# 고해상도 옷감(hi)은 텍스처까지 그대로 두고, 시뮬레이션용 사본만 정리한다
HV,HF=get_vf(hi); BKv,_=get_vf(O['Body_kept']); bk=cKDTree(BKv); rk=cKDTree(get_vf(rb)[0]) if rb else None
def border(V,F): e=np.sort(F[:,[0,1,1,2,2,0]].reshape(-1,2),1); u,n=np.unique(e,axis=0,return_counts=True); return u,u[n==1]
V,F=HV.copy(),HF.copy()
u,be=border(V,F); bv=np.unique(be); att=(bk.query(V)[0]<1e-5)|((rk.query(V)[0]<1e-5) if rb else False)
fr=bv[~att[bv]]                                               # 자유 밑단
if len(fr):
    kill=(cKDTree(V[fr]).query(V)[0]<MS['hem_trim_mm']/1000*U)&(bk.query(V)[0]>.01*U); F=F[~kill[F].any(1)]; w,inv=np.unique(F,return_inverse=True); V=V[w]; F=inv.reshape(-1,3)
if not len(F): raise SystemExit('밑단을 잘라 내고 나니 남은 옷감이 없습니다. mesh.hem_trim_mm를 줄이세요.')
cc=[x for x in Trimesh(V,F,process=False).split(only_watertight=False) if x.area>.0045*U*U]; import trimesh as _t
if not cc: raise SystemExit('시뮬레이션할 옷감이 너무 작습니다. 영역을 넓히거나 mesh.hem_trim_mm를 줄이세요.')
q=_t.util.concatenate(cc); V,F=np.array(q.vertices),np.array(q.faces)
u,be=border(V,F); bv=np.unique(be); seam=bk.query(V)[0]<1e-5; ra=(rk.query(V)[0]<1e-5) if rb else np.zeros(len(V),bool)
B=sps.coo_matrix((np.ones(len(be)),(be[:,0],be[:,1])),(len(V),)*2).tocsr(); B=B+B.T; fr=bv[~seam[bv]&~ra[bv]]
for _ in range(MS['hem_smooth']): V[fr]=.5*V[fr]+.5*(B@V)[fr]/np.maximum(np.asarray(B.sum(1)).ravel()[fr],1)[:,None]
A=sps.coo_matrix((np.ones(len(u)),(u[:,0],u[:,1])),(len(V),)*2).tocsr(); A=A+A.T; dg_=np.asarray(A.sum(1)).ravel(); isb=np.zeros(len(V),bool); isb[bv]=1
ins=~isb&~seam
for _ in range(MS['denoise']): V[ins]=.6*V[ins]+.4*(A@V)[ins]/dg_[ins][:,None]     # 잔주름은 고해상도 쪽에만 남긴다
seamP=V[seam]
ms=pymeshlab.MeshSet(); ms.add_mesh(pymeshlab.Mesh(V,F))
ms.meshing_repair_non_manifold_edges(); ms.meshing_repair_non_manifold_vertices()
try: ms.meshing_close_holes(maxholesize=60,newfaceselected=False)   # 끈이 붙어 있던 작은 구멍
except Exception as e_: print('구멍 메움 생략',e_)
ms.meshing_isotropic_explicit_remeshing(iterations=8,targetlen=pymeshlab.PureValue(MS['edge_mm']/1000*U),featuredeg=60)
sv,sf=ms.current_mesh().vertex_matrix(),ms.current_mesh().face_matrix(); cc=Trimesh(sv,sf,process=False).split(only_watertight=False); cc=[x for x in cc if x.area>.0045*U*U]
if not cc: raise SystemExit('시뮬레이션할 옷감이 너무 작습니다. 밑단 잘라내기(mesh.hem_trim_mm)나 삼각형 크기(mesh.edge_mm)를 줄여 보세요.')
import trimesh as _t; q=_t.util.concatenate(cc); sv,sf=np.array(q.vertices),np.array(q.faces); print('시뮬레이션 메시 정점',len(sv),'(원본',len(HV),')')
ES=MS['edge_mm']/1000*U; c=new_mesh('ClothSim',sv,sf); b_=bmesh.new(); b_.from_mesh(c.data)      # 찌그러진 삼각형 정리(없으면 Surface Deform 바인딩 실패)
bmesh.ops.remove_doubles(b_,verts=b_.verts,dist=.12*ES); bmesh.ops.dissolve_degenerate(b_,edges=b_.edges,dist=.18*ES)
bad=[f for f in b_.faces if f.calc_area()<.01*ES*ES or len(f.verts)!=3]; print('불량 면',len(bad)); bmesh.ops.triangulate(b_,faces=[f for f in b_.faces if len(f.verts)>3])
for _ in range(5):
    x=[f for f in b_.faces if max(l.calc_angle() for l in f.loops)>2.9]
    if not x: break
    ed=set(max(f.edges,key=lambda e:e.calc_length()) for f in x); bmesh.ops.rotate_edges(b_,edges=[e for e in ed if len(e.link_faces)==2],use_ccw=False)
x=[f for f in b_.faces if max(l.calc_angle() for l in f.loops)>3.0]; bmesh.ops.delete(b_,geom=x,context='FACES') if x else None
nm=[e for e in b_.edges if len(e.link_faces)>2]; print('비다양체 모서리',len(nm)); bmesh.ops.delete(b_,geom=list({f for e in nm for f in e.link_faces}),context='FACES') if nm else None
bmesh.ops.delete(b_,geom=[v for v in b_.verts if not v.link_faces],context='VERTS'); b_.to_mesh(c.data); b_.free(); sv,sf=get_vf(c)
 
PT={p['id']:p for p in cfg.parts()}; ids=[str(x) for x in sp['ids']]; at=np.empty(len(HF),np.int32); hi.data.attributes['part'].data.foreach_get('value',at)      # 면마다 부분 번호
if set(ids)-set(PT): raise SystemExit('부분 구성이 바뀌었습니다. 옷감 분리를 다시 실행하세요.')
PH=[cfg.part_physics(PT[i]) for i in ids]; HM=np.zeros((len(HV),len(ids))); np.add.at(HM,(HF.ravel(),np.repeat(at,3)),1); HM/=np.maximum(HM.sum(1,keepdims=True),1)
W=get_weights(hi,pn); gi=hi.vertex_groups['Pin'].index; P=np.array([next((g.weight for g in v.groups if g.group==gi),0) for v in hi.data.vertices])
sq=lambda P:cKDTree(seamP).query(P)[0] if len(seamP) else np.full(len(P),9.); hk=cKDTree(HV)
def group_(o,name,w): g=o.vertex_groups.new(name=name); [g.add([int(j)],float(w[j]),'REPLACE') for j in np.nonzero(w>.001)[0]]; return g
def near_(X): d,i=hk.query(X,k=4); w=1/np.maximum(d,1e-5); return i,w/w.sum(1,keepdims=True)
# 이어진 옷감은 한 번에 풀고 강성만 정점마다 다르게 준다. 떨어진 옷감끼리 감쇠·공기 저항이 다르면 따로 푼다
i_,w_=near_(sv); SM=(HM[i_]*w_[...,None]).sum(1); u_,_=border(sv,sf); fixed=np.array([PT[i]['motion']=='fixed' for i in ids],float)
import follow as FO
WH,_,cut_,cl_=FO.cloth(HV,HF,sv,sf,ES); PL=(P[i_]*w_).sum(1); PL[sq(sv)<.7*ES]=1; PL=np.maximum(PL,np.clip(SM@fixed*1.5-.25,0,1))
sew,off_=FO.stitch(sv,sf,PL,cut_,cl_,ES); PL[off_]=1; self_d=max(min(CL_['collision_mm']/1000*U,.3*ES),.001); tch_=FO.touching(sv,sf,self_d*1.5,ES); NS=np.zeros(len(sv)); NS[sf[tch_]]=1; NS[sf[(NS[sf]>0).any(1)]]=1; print('처음부터 닿아 있어 옷감끼리 충돌에서 뺀 면 %.1f%%'%(tch_.mean()*100)); print('끊긴 자리를 이은 실',len(sew),'/ 이을 곳이 없어 몸을 따라가게 한 점',off_.sum()); u_=np.r_[u_,sew]
def sew_(o,e):                                             # 면이 없는 모서리는 천 물리에서 길이를 지키는 스프링이 된다
    if len(e): n0=len(o.data.edges); o.data.edges.add(len(e)); o.data.edges.foreach_set('vertices',np.r_[np.array([x.vertices[:] for x in o.data.edges[:n0]]),e].astype(np.int32).ravel()); o.data.update()
nc_,lc=sps.csgraph.connected_components(sps.coo_matrix((np.ones(len(u_)),(u_[:,0],u_[:,1])),(len(sv),)*2),directed=False)
val=lambda M,k:M@np.array([p[k] for p in PH]); key={}
for q in range(nc_):
    t_=tuple(float(val(SM[lc==q],k).mean()) for k in('damping','bend_damping','air')); key.setdefault(next((o for o in key if all(abs(a-b)<=.05*max(a,b) for a,b in zip(o,t_))),t_),[]).append(q)      # 5% 안쪽 차이는 같은 묶음
sims=[]
if len(key)==1: sims=[(c,np.arange(len(sv)))]; sew_(c,sew)
else:
    for j,qs in enumerate(key.values()):
        vi=np.nonzero(np.isin(lc,qs))[0]; mp_=np.full(len(sv),-1); mp_[vi]=np.arange(len(vi)); sims.append((new_mesh('ClothSim'+(f'.{j+1}' if j else '_'),sv[vi],mp_[sf[np.isin(lc[sf[:,0]],qs)]]),vi)); sew_(sims[-1][0],mp_[sew[np.isin(lc[sew[:,0]],qs)]])
    bpy.data.objects.remove(c); sims[0][0].name='ClothSim'
print('옷감 계산 묶음',len(sims),'개')
cd_=CL_['collision_mm']/1000*U; k=O['Collider']; body_=[k]+([O['Collider_legs']] if 'Collider_legs' in O else []); names_=[]; dangling=[i for i,p in enumerate(ids) if PT[p]['kind']=='ribbon' and PT[p]['motion']=='cloth'] if rb else []
def cloth_(o,p,pin,hit,selfc,es):
    """천 물리를 붙인다. p: 물리 값, pin: 정점별 고정, hit: 부딪칠 물체들. 끝나면 보기용으로 꺼 둔다"""
    group_(o,'Pin',pin); m=o.modifiers.new('Cloth','CLOTH'); st=m.settings; st.quality=CL_['quality']; st.mass=p['mass']; st.air_damping=p['air']
    st.tension_stiffness=st.compression_stiffness=p['tension']; st.shear_stiffness=p['shear']; st.bending_stiffness=p['bending']; st.tension_damping=st.compression_damping=p['damping']; st.shear_damping=p['damping']*.625; st.bending_damping=p['bend_damping']
    st.vertex_group_mass='Pin'; st.pin_stiffness=CL_['pin_stiffness']
    cs=m.collision_settings; cs.collision_quality=CL_['collision_quality']; cs.distance_min=max(cd_,.001); cs.use_self_collision=selfc; cs.self_distance_min=max(min(cd_,.3*es),.001); cs.self_friction=3
    co=bpy.data.collections.new('Hit_'+o.name); [co.objects.link(x) for x in hit]; cs.collection=co
    m.point_cache.frame_start=1; m.point_cache.frame_end=END; o.hide_render=True; names_.append(o.name); return m
def collide_(o,f): o.modifiers.new('Collision','COLLISION'); o.collision.thickness_outer=max(cd_,.001); o.collision.cloth_friction=f; o.collision.damping=.2
collide_(k,CL_['friction']); 'Collider_legs' in O and collide_(O['Collider_legs'],CL_['friction']*.67)
mods=[]; fs=np.clip((sq(HV)-.004*U)/(.03*U),0,1); gv=np.zeros(len(sv),int)
for j,(_,vi) in enumerate(sims): gv[vi]=j
grp_=lambda W:np.stack([np.asarray(W[:,vi].sum(1)).ravel() for _,vi in sims],1).argmax(1)
for j,(c,vi) in enumerate(sims):
    x=sv[vi]; ii,w=i_[vi],w_[vi]; c.parent=rig; set_weights(c,(W[ii]*w[...,None]).sum(1),pn); pl=PL[vi]; ma=c.modifiers.new('Armature','ARMATURE'); ma.object=rig
    M=SM[vi]; p={k_:float(val(M,k_).mean()) for k_ in PH[0]}; own=np.unique(M.argmax(1)); p=dict(PH[own[0]]) if len(own)==1 else p; m=cloth_(c,p,pl,body_+[q[0] for q in sims[:j]],CL_['self_collision'],ES); st=m.settings
    if len(own)>1:                                          # 무게가 다르면 같은 힘에 덜 움직이므로 강성을 무게 비로 환산한다
        for k_,grp,a_ in(('tension','structural_stiffness',('tension_stiffness','compression_stiffness')),('shear','shear_stiffness',('shear_stiffness',)),('bending','bending',('bending_stiffness',))):
            y=M@np.array([q[k_]*p['mass']/q['mass'] for q in PH]); lo,hi_=float(y.min()),float(y.max())
            for n_ in a_: setattr(st,n_,lo); setattr(st,n_+'_max',hi_)
            if hi_-lo>1e-6*max(hi_,1): group_(c,'K_'+k_,(y-lo)/(hi_-lo)); setattr(st,'vertex_group_'+grp,'K_'+k_)
    mods.append((c,m))
    group_(c,'NoSelf',np.maximum(NS[vi],PL[vi]>.95)); m.collision_settings.vertex_group_self_collisions='NoSelf'
    if dangling or len(sims)>1: collide_(c,CL_['friction'])
def follow_(o,w,W_):
    """w: 옷감을 따라가는 정도, W_: 정점마다 따라갈 시뮬레이션 정점"""
    which=grp_(W_)
    for j,(c,vi) in enumerate(sims):
        x=w*(which==j)
        if j and not (x>0).any(): continue
        g=group_(o,'FollowSim'+(f'.{j+1}' if j else ''),x); binds.append((o,c,g.name,W_[:,vi]))
binds=[]; dangle_=[]; follow_(hi,fs,WH)
if rb:                                                      # 끈: 치마 위에 걸친 부분은 치마를, 저고리 쪽은 몸을 따라간다
    RV,RF=get_vf(rb); dc,rn=hk.query(RV); db_=bk.query(RV)[0]; fw=np.clip((db_-dc)/(.04*U)+.5,0,1); ra_=np.empty(len(RF),np.int32); rb.data.attributes['part'].data.foreach_get('value',ra_)
    u_,_=border(RV,RF); A_=sps.coo_matrix((np.ones(len(u_)),(u_[:,0],u_[:,1])),(len(RV),)*2).tocsr(); A_=A_+A_.T; g_=np.maximum(np.asarray(A_.sum(1)).ravel(),1)
    for _ in range(12): fw=.5*fw+.5*(A_@fw)/g_
    fw[db_<1e-5]=0; WR,rl,hard,far_=FO.ribbon(RV,RF,HV,WH,U,dc<1e-5); fw=np.where(hard[rl],(np.bincount(rl,fw)/np.bincount(rl))[rl],fw); print('모양을 지키는 단단한 장식',hard.sum(),'개')
    rp=np.zeros((len(RV),len(ids))); np.add.at(rp,(RF.ravel(),np.repeat(ra_,3)),1); rp/=np.maximum(rp.sum(1,keepdims=True),1)
    fw=fw*(1-rp@fixed); follow_(rb,fw,WR); at_=RV[(dc<1e-5)|(db_<1e-5)]; ks=np.clip(cKDTree(at_).query(RV)[0]/(.035*U),0,1) if len(at_) else np.ones(len(RV))   # 붙은 자리는 벌어지지 않게
    RW=get_weights(rb,pn) if dangling else None; loose_=np.zeros(len(RV)); import strips
    tail=np.zeros(len(RV),bool); wide=tail.copy()                              # 옷을 따라가는 끈이라도 옷에 닿지 않고 길게 늘어진 끝은 따로 흔들린다. 그대로 따라가면 옷자락 끝의 작은 회전이 크게 증폭된다
    foll=np.isin(ra_,[i for i,p in enumerate(ids) if PT[p]['kind']=='ribbon' and PT[p]['motion']=='follow']); t0=np.zeros(len(RV),bool); t0[np.unique(RF[foll])]=1; t0&=(far_>0)&~hard[rl]&(fw>.3)
    a_=np.nonzero(t0)[0]; tn,tl=sps.csgraph.connected_components(A_[a_][:,a_],directed=False)
    for q in range(tn):
        ix=a_[tl==q]
        if far_[ix].max()<=.10*U or np.ptp(RV[ix],axis=0).max()<=.08*U: continue
        x_=RV[ix]-RV[ix].mean(0); (wide if np.sort(np.ptp(x_@np.linalg.svd(x_.T@x_)[0],axis=0))[1]>.07*U else tail)[ix]=1      # 넓거나 술이 달린 천은 면 그대로, 좁은 끈은 띠로 계산한다
    jobs=[(i,None) for i in dangling]+[(n_,m_) for n_,m_ in(('tail',tail),('wide',wide)) if m_.any()]
    if (tail|wide).any(): RW=get_weights(rb,pn)
    if (tail|wide).any() and not dangling and len(sims)==1: collide_(sims[0][0],CL_['friction'])
    for i,tl_ in jobs:
        if tl_ is not None:
            ring=(A_@tl_.astype(float)>0)&~tl_; use=tl_|ring; f_=RF[use[RF].all(1)&tl_[RF].any(1)]; vi=np.unique(f_); mp_=np.full(len(RV),-1); mp_[vi]=np.arange(len(vi)); ph=dict(cfg.part_physics(PT['ribbon']),attach_cm=2.); r_=strips.sheet(RV[vi],mp_[f_],ring[vi],U) if i=='wide' else strips.build(RV[vi],mp_[f_],ring[vi],U,.02*U,top=False); nm_,key_,sel=('늘어진 천' if i=='wide' else '늘어진 끝',i,None) if r_ is not None else (0,0,0)
            if r_ is None: continue
        else:
            fsel=ra_==i; vi=np.unique(RF[fsel])
            if not len(vi): continue
            other=np.zeros(len(RV),bool); other[RF[~fsel]]=1; touch=((dc<1e-5)|(db_<1e-5)|other)[vi]; mp_=np.full(len(RV),-1); mp_[vi]=np.arange(len(vi)); ph=PH[i]; r_=strips.build(RV[vi],mp_[RF[fsel]],touch,U,ph['attach_cm']*.01*U)
            if r_ is None: print('  너무 짧아 옷을 따라가게 둠:',PT[ids[i]]['name']); continue
            nm_,key_,sel=PT[ids[i]]['name'],ids[i],rp[:,i]
        X,Q,pn_,D_,se_,lo_,ls_=r_; own_=np.full(len(RV),-1); own_[vi]=np.where(np.isin(lo_,ls_),lo_,-1); import trimesh as _t; base=_t.util.concatenate([_t.Trimesh(*get_vf(o_),process=False) for o_,_ in sims]+[_t.Trimesh(*get_vf(O['Collider']),process=False)]); X=strips.push_out(X,pn_<.5,base,cd_*2.2)
        s_=new_mesh('StripSim_'+key_,X,Q.tolist()); sew_(s_,se_); d,ii=cKDTree(RV[vi]).query(X,k=min(4,len(vi))); d,ii=d.reshape(len(X),-1),ii.reshape(len(X),-1); w=1/np.maximum(d,1e-5); w/=w.sum(1,keepdims=True); s_.parent=rig; set_weights(s_,(RW[vi][ii]*w[...,None]).sum(1),pn)
        ma=s_.modifiers.new('Armature','ARMATURE'); ma.object=rig; follow_(s_,(fw[vi][ii]*w).sum(1),WR[vi[ii[:,0]]]); at_c=ph['attach_cm']*.01*U
        ws=np.zeros(len(RV)); ws[vi]=np.clip(D_/max(at_c,1e-6),0,1); ws=ws*(own_>=0)*(sel if sel is not None else tl_); group_(rb,'Dangle_'+key_,ws); loose_=np.maximum(loose_,ws); dangle_.append((s_,ph,pn_,'Dangle_'+key_,FO.strip(RV,RF,X,np.asarray(Q),own_,ls_))); print('흔들리는 끈:',nm_,'띠 정점',len(X))
    group_(rb,'KeepShape',ks*np.minimum(1,fw*2)*(1-loose_)*~hard[rl])
O['Original'].hide_viewport=False
sc.frame_set(1)
for _,m in mods: m.show_viewport=False
for i,(o_,c,vg,w) in enumerate(binds): FO.bind(o_,c,w,vg,f'Follow{i}')
for s_,ph,pn_,vg,w in dangle_:                                # 띠: 매단 곳은 옷이나 몸을 따라가고 나머지는 흔들린다. 옷감과도 부딪친다
    m=cloth_(s_,ph,pn_,body_+[c for c,_ in sims],False,.02*U); m.show_viewport=False; mods.append((s_,m)); FO.bind(rb,s_,w,vg,vg)
FO.outside(hi,O['Collider'],U)
if rb:                                                      # 옷을 따라가는 끈은 구겨지지 않게 원래 형태를 유지한다
    q_=rb.modifiers.new('KeepShape','CORRECTIVE_SMOOTH'); q_.factor=.5; q_.iterations=60; q_.rest_source='ORCO'; q_.vertex_group='KeepShape'
for _,m in mods: m.show_viewport=True
def ev(o):
    e=o.evaluated_get(dg); me=e.data; v=np.empty(len(me.vertices)*3,np.float32); me.vertices.foreach_get('co',v); v=v.reshape(-1,3); M=np.array(o.matrix_world); return v@M[:3,:3].T+M[:3,3]
def save_view(R):
    """대시보드 재생용: 보이는 메시만 16비트로 줄여 저장"""
    ks=[n for n in('Cloth','Body_kept','Body_proxy','Ribbon') if n in R]; A_=np.concatenate([R[n] for n in ks],1); lo,hi=A_.min((0,1)),A_.max((0,1)); q=np.round((A_-lo)/np.maximum(hi-lo,1e-9)*65535).astype(np.uint16)
    fc=np.load('mesh.npz')['color']; sv_=np.load('split_view.npz'); sk=(np.array(O['Body_proxy'].data.materials[0].node_tree.nodes['Principled BSDF'].inputs[0].default_value[:3])); sk=np.where(sk<=.0031308,sk*12.92,1.055*sk**(1/2.4)-.055); src={'Cloth':sv_['srcC'],'Body_kept':sv_['srcB'],'Ribbon':sp['ribbon']}
    fs,cs_,kd,pt_,o_=[],[],[],[],0
    for i,n in enumerate(ks): f=get_vf(O[n])[1]; fs.append(f+o_); o_+=R[n].shape[1]; cs_.append(fc[src[n]] if n in src else np.tile((sk*255).clip(0,255).astype(np.uint8),(len(f),1))); kd.append(np.full(len(f),i,np.uint8)); pt_.append(at if n=='Cloth' else ra_ if n=='Ribbon' else np.full(len(f),255))
    np.savez('sim_view.npz',q=q,lo=lo,hi=hi,F=np.concatenate(fs).astype(np.uint32),color=np.concatenate(cs_),kind=np.concatenate(kd),part=np.concatenate(pt_).astype(np.uint8),ids=sp['ids'],names=np.array(ks))
R={n:[] for n in(*names_,'Cloth','Body_kept','Body_proxy','Collider','Original')+(('Ribbon',) if rb else ())}; t=time.time()
for f in range(1,END+1):
    sc.frame_set(f); dg=bpy.context.evaluated_depsgraph_get()
    for n in R: R[n].append(ev(O[n]))
    if f%10==0 or f==END: print('프레임 %d/%d'%(f,END),'%.0fs'%(time.time()-t),'cloth z %.2f~%.2f'%(R['Cloth'][-1][:,2].min(),R['Cloth'][-1][:,2].max()),flush=True)
R={n:np.array(x) for n,x in R.items()}; np.savez('sim.npz',**R); save_view(R); sc.frame_set(1); bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('sim.blend'))
# --- 수치 검증 ---
import trimesh,json; rep={}
V,F=get_vf(O['Original']); CV,CF=get_vf(O['Cloth'])
def edges(f): e=np.sort(f[:,[0,1,1,2,2,0]].reshape(-1,2),1); return np.unique(e,axis=0)
def stretch(X,E): r=np.linalg.norm(V0:=X[0][E[:,0]]-X[0][E[:,1]],axis=1); return np.stack([np.linalg.norm(x[E[:,0]]-x[E[:,1]],axis=1)/np.maximum(r,1e-5) for x in X[::6]])
L=lambda f,X:np.linalg.norm(X[0][f[:,0]]-X[0][f[:,1]],axis=1)>.003*U
Eo=edges(F[sp['cloth']]); Ec=edges(CF); Eo=Eo[L(Eo,R['Original'])]; Ec=Ec[L(Ec,R['Cloth'])]
for n,X,E in(('기존 스키닝',R['Original'],Eo),('옷감 물리',R['Cloth'],Ec)):
    q=stretch(X,E); rep['늘어난 모서리 % ('+n+')']=round(float((q>1.5).mean()*100),2); print(n,'모서리 신장률 99%%=%.2f배 99.9%%=%.2f배 최대=%.1f배 / 1.5배 이상 늘어난 비율 %.2f%%'%(np.percentile(q,99),np.percentile(q,99.9),q.max(),(q>1.5).mean()*100))
# 관통: 옷감 정점이 충돌체 안에 들어간 비율과 깊이
Bf=np.load('body_fit.npz')['F']; ps=[];dp=[]
for i in range(0,END,8):
    b=trimesh.Trimesh(R['Collider'][i],Bf,process=False); cp,d,t=trimesh.proximity.closest_point(b,R['Cloth'][i]); s=((R['Cloth'][i]-cp)*b.face_normals[t]).sum(1); ins=(s<-.001*U)&(d<.08*U); ps.append(ins.mean()); dp.append(np.percentile(d[ins],90) if ins.any() else 0)
print('관통 정점 비율 평균 %.2f%% 최대 %.2f%%, 관통 깊이(90%%) 최대 %.1fmm'%(np.mean(ps)*100,np.max(ps)*100,max(dp)*1000))
rep.update({'몸을 뚫은 정점 % (평균)':round(float(np.mean(ps)*100),2),'몸을 뚫은 정점 % (최대)':round(float(np.max(ps)*100),2),'시뮬레이션 정점':len(sv),'프레임':END}); json.dump(rep,open('report_sim.json','w',encoding='utf-8'),ensure_ascii=False)
