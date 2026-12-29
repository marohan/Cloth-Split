"""3단계: 가상 인체와의 거리(+얇은 벽 검사)로 옷감 영역을 찾고, 내부 메시를 지운 뒤 가상 인체로 메운다.
고른 영역(config.json의 regions) 안에서만 옷감으로 떼어 내고, 밖은 원본 그대로 둔다.
결과: split.blend 안에 Body_kept / Body_proxy / Cloth / Collider
사용: python s3_split.py [--detect]     (작업 폴더에서 실행)"""
import sys, os, json, numpy as np, bpy, trimesh, scipy.sparse as sp
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from trimesh.ray.ray_pyembree import RayMeshIntersector
from common import *
import regions as RG
cfg=load_cfg(); P_,Q_=cfg.group('split'),cfg.group('trim')
for f_ in('input.blend','body_fit.npz'):
    if not os.path.exists(f_): raise SystemExit(f_+'가 없습니다. 이전 단계를 먼저 실행하세요.')
bpy.ops.wm.open_mainfile(filepath='input.blend')
rig=next(o for o in bpy.data.objects if o.type=='ARMATURE'); ob=max((o for o in bpy.data.objects if o.type=='MESH'),key=lambda o:len(o.data.vertices))
bpy.context.view_layer.objects.active=ob
info=rig_info(ob,rig,cfg.data['bone_map']); need_joints(info); V,F,RJ,rpart=info['V'],info['F'],info['J'],info['part']
b=np.load('body_fit.npz'); BV,BF,BW=b['V'],b['F'],b['W']; names=[str(n) for n in b['names']]; op=b['open']; k=float(b['unit'])
if len(op)!=len(F): raise SystemExit('불러온 모델이 바뀌었습니다. 가상 인체 맞춤을 다시 실행하세요.')
T_HI,T_LO,SHELL,PIN_FREE=(x*.01*k for x in(P_['seed_cm'],P_['grow_cm'],P_['shell_cm'] if P_['use_shell'] else 0,Q_['pin_free_cm']))      # 170cm 인체 기준 -> 캐릭터 크기
tm=trimesh.Trimesh(V,F,process=False); C,N=tm.triangles_center,tm.face_normals; bm=trimesh.Trimesh(BV,BF,process=False); BN=np.array(bm.vertex_normals)
E=tm.face_adjacency; A=sp.coo_matrix((np.ones(len(E)),(E[:,0],E[:,1])),(len(F),)*2).tocsr(); A=A+A.T; deg=np.maximum(np.asarray(A.sum(1)).ravel(),1)
AF=tm.area_faces; CM2=1e-4*k*k                                # 조각 크기는 면 개수가 아니라 넓이로 판단해 폴리곤 밀도에 좌우되지 않게 한다
EL=float(np.sqrt(np.median(AF)*2.31))/k; dens=.0105/EL; dens=1. if .65<dens<1.6 else dens                                   # 기준 모서리(약 1cm)보다 성기거나 촘촘하면 번짐 횟수를 맞춘다
it_=lambda n:0 if n==0 else int(np.clip(round(n*dens**2),1,n*6)); st_=lambda n:0 if n==0 else int(np.clip(round(n*dens),1,n*3))
def smooth(x,n):
    for _ in range(n): x=.5*x+.5*(A@x)/deg
    return x
# --- 단면 분석: 수평 단면마다 닫힌 고리를 구해 '끈'(작은 고리)과 '진짜 다리'를 찾는다 ---
def loops(zs):
    segs,_,fid=trimesh.intersections.mesh_multiplane(tm,[0,0,0],[0,0,1],zs); out=[]
    for z,sg_,fi in zip(zs,segs,fid):
        if len(sg_)<3: continue
        P=sg_.reshape(-1,2); _,inv=np.unique(np.round(P,6),axis=0,return_inverse=True); inv=inv.ravel(); n=inv.max()+1
        nc,l=connected_components(sp.coo_matrix((np.ones(len(sg_)),(inv[::2],inv[1::2])),(n,n)),directed=False); lab=l[inv[::2]]; ln=np.linalg.norm(sg_[:,0]-sg_[:,1],axis=1)
        for c in range(nc):
            m=lab==c; out.append((z,ln[m].sum(),np.average(sg_[m].mean(1),axis=0,weights=ln[m]+1e-9),np.asarray(fi)[m],np.ptp(sg_[m].reshape(-1,2),axis=0)))
    return out
PT=cfg.parts(); paint=RG.load_paint('.',len(F),PT); reg=RG.compute(C,rpart,RJ,cfg,k,info['fbone'],info['bones'],info['parents'],paint); USE=reg['use']      # 고려할 영역
FR=reg['force_ribbon']; forced=reg['force_cloth']|FR|reg['force_body']                    # 사용자가 칠해서 정한 면
DETECT='--detect' in sys.argv                          # 2차 피팅용: 영역과 상관없이 옷감 후보만 찾아 detect.npz로 저장하고 끝낸다
if DETECT: USE=np.ones(len(F),bool)
USE_FREE=reg['force_cloth']|FR
print('고려 영역:',', '.join(RG.REGIONS[r] for r in cfg.data['regions']) or '직접 지정','(면 %d / %d)'%(USE.sum(),len(F)))
if not USE.any(): raise SystemExit('고른 영역에 해당하는 면이 없습니다. 영역을 다시 고르세요.')
part0=np.array(names)[BW[BF[cKDTree(BV[BF].mean(1)).query(C)[1]]].sum(1).argmax(1)]
LO=loops(np.arange(.01*k,V[:,2].max(),.004*k)); cs_=np.zeros(len(F)); ct_=np.zeros(len(F)); realleg=np.zeros(len(F),bool)
limb=np.isin(part0,['LeftHand','RightHand','LeftForeArm','RightForeArm','LeftArm','RightArm','Head','LeftFoot','RightFoot','LeftToeBase','RightToeBase'])|np.isin(rpart,['Head','Neck','LeftHand','RightHand','LeftFoot','RightFoot','LeftToeBase','RightToeBase'])
RIB=P_['ribbon_cm']*.01*k; lg_=[names.index(n) for n in('LeftLeg','RightLeg')]; thick=max(1.,float(np.exp(b['logr'][lg_].mean()))/max(k,1e-6)) if b['styl'] else 1.      # 다리가 굵은 체형
for z,per,cen,fi,ext in LO:
    ct_[fi]+=1; onleg=any(np.linalg.norm(cen-(RJ[s_+'Leg']+(RJ[s_+'Foot']-RJ[s_+'Leg'])*np.clip((RJ[s_+'Leg'][2]-z)/(RJ[s_+'Leg'][2]-RJ[s_+'Foot'][2]),0,1))[:2])<.05*k for s_ in('Left','Right')) and z<RJ['LeftLeg'][2]+.05*k
    if onleg and .12*k<per<.62*k*thick: realleg[fi]=1
    elif per<RIB and not limb[fi].mean()>.5:
        if ((C[fi][:,:2]-cen[:2])*N[fi][:,:2]).sum(1).mean()<=0: continue                     # 면이 안쪽을 보는 고리는 끈이 아니라 겹친 옷 사이의 빈 공간이다
        if any(RJ[s_+'Leg'][2]<z<RJ[s_+'UpLeg'][2] and np.linalg.norm(cen[:2]-(RJ[s_+'UpLeg']+(RJ[s_+'Leg']-RJ[s_+'UpLeg'])*(RJ[s_+'UpLeg'][2]-z)/(RJ[s_+'UpLeg'][2]-RJ[s_+'Leg'][2]))[:2])<.03*k for s_ in('Left','Right')): continue      # 가는 허벅지
        cs_[fi]+=1
ribbon=(smooth((cs_/np.maximum(ct_,1)>.5).astype(float),2)>.5)&USE&~reg['force_cloth']
kr=np.nonzero(ribbon)[0]; n_,l_=connected_components(A[kr][:,kr],directed=False)
for i in range(n_):
    ix=kr[l_==i]
    if np.ptp(C[ix][:,2])<.04*k: ribbon[ix]=0                # 짧은 조각은 끈이 아님
if P_['ribbon_complete'] and ribbon.any():                  # 끈의 일부만 닫힌 고리로 잡힌다: 오목하게 꺾인 경계로 나눈 덩어리의 상당 부분이 끈이면 덩어리 전체가 끈이다
    dc_=C[E[:,1]]-C[E[:,0]]; valley=(((N[E[:,1]]-N[E[:,0]])*dc_).sum(1)<0)&((N[E[:,0]]*N[E[:,1]]).sum(1)<np.cos(np.radians(15))); ok_=~valley&~forced[E].any(1)
    n_,l_=connected_components(sp.coo_matrix((np.ones(ok_.sum()),(E[ok_,0],E[ok_,1])),(len(F),)*2),directed=False); at_=np.bincount(l_,AF,n_); ar_=np.bincount(l_,AF*ribbon,n_); lb_=np.bincount(l_,limb,n_)/np.bincount(l_)
    good=(ar_>.35*at_)&(at_<1500*CM2)&(lb_<.5); add=good[l_]&~ribbon&USE&~forced; ribbon|=add; print('끈 모양 완성으로 더한 면',add.sum())
ribbon=ribbon&~reg['force_body']&~reg['force_cloth']|FR
base=np.nonzero(~ribbon)[0]
if ribbon.any():                                            # 끈을 걷어낸 상태로 '겉면'을 다시 판정(끈 뒤 구멍 방지)
    Rb=RayMeshIntersector(trimesh.Trimesh(V,F[base],process=False)); rg=np.random.default_rng(0); q0=np.zeros(len(base))
    for _ in range(48):
        q=rg.normal(size=(len(base),3)); q/=np.linalg.norm(q,axis=1,keepdims=True); q+=N[base]; q/=np.maximum(np.linalg.norm(q,axis=1,keepdims=True),1e-6); q0+=~Rb.intersects_any(C[base]+N[base]*1e-4,q)
    op=op.copy(); op[base]=q0/48
print('끈 면',ribbon.sum(),'원본 다리 면',realleg.sum())
outer=(smooth((op>.45).astype(float),6)>.5)&~ribbon
# 신호 1: 가상 인체까지의 부호 있는 거리
cp,dist,tri=trimesh.proximity.closest_point(bm,C); sg=np.sign(((C-cp)*bm.face_normals[tri]).sum(1)); d=dist*sg
part=np.array(names)[BW[BF[tri]].sum(1).argmax(1)]; part[(rpart=='Head')&~USE_FREE]='Head'                 # 어깨로 흘러내린 머리카락은 리그 가중치로 구분한다
# 신호 2: 얇은 벽 - 겉면에서 안쪽으로 쏜 광선이 금방 메시를 빠져나가고 그 뒤에 빈 공간이 있는가
R=RayMeshIntersector(tm); wall=np.zeros(len(F),bool); inner_hit=np.zeros(len(F),bool)
loc,ir,it=R.intersects_location(C-N*2e-4,-N,multiple_hits=False); th=np.full(len(F),9.); th[ir]=np.linalg.norm(loc-C[ir],axis=1); hit=np.full(len(F),-1); hit[ir]=it
bad=~np.isin(part,['Head','Neck','LeftHand','RightHand','LeftFoot','RightFoot','LeftToeBase','RightToeBase'])
wall=outer&(th<SHELL)&bad; wall_s=smooth(wall.astype(float),10)
vv=C-cp; facing=(vv*N).sum(1)/np.maximum(np.linalg.norm(vv,axis=1),1e-6)
lining=smooth(((facing<-.1)&(dist>.012*k)&~ribbon&~realleg&~np.isin(part,['Head','Neck','LeftHand','RightHand','LeftFoot','RightFoot','LeftToeBase','RightToeBase'])).astype(float),3)>.5
outer&=~lining; print('안감 면',lining.sum())       # 옷 안쪽 면은 겉에서 보여도 겉감이 아니다
ds=smooth(np.where(outer,d,0),4)/np.maximum(smooth(outer.astype(float),4),1e-3)
def grow(seed,cand):
    B=A.tolil(copy=False).tocsr(); keep=np.nonzero(cand)[0]; n,l=connected_components(B[keep][:,keep],directed=False); r=np.zeros(len(F),bool)
    for i in range(n):
        ix=keep[l==i]
        if AF[ix][seed[ix]].sum()>=max(13*CM2,.02*AF[ix].sum()) and np.isin(part[ix],['Head','Neck','LeftFoot','RightFoot','LeftToeBase','RightToeBase']).mean()<.5 and AF[ix].sum()>Q_['min_piece_cm2']*CM2: r[ix]=1
    return r
def classify(mode):
    if mode=='dist': c=grow(outer&(ds>T_HI),outer&(ds>T_LO))
    elif mode=='wall': c=grow(outer&(wall_s>.8),outer&(wall_s>.5))
    else: c=grow(outer&((ds>T_HI)|(wall_s>.8))&bad,outer&((ds>T_LO)|(wall_s>.5)))
    x=smooth(c.astype(float),it_(Q_['smooth']))>.5; x&=outer      # 경계 매끈하게
    keep=np.nonzero(~x&outer)[0]; n,l=connected_components(A[keep][:,keep],directed=False)   # 작은 구멍 메움
    for i in range(n):
        ix=keep[l==i]
        if AF[ix].sum()<Q_['fill_hole_cm2']*CM2 and not np.isin(part[ix],['LeftHand','RightHand','LeftFoot','RightFoot']).any(): x[ix]=1
    return x
def rings(c):
    """옷은 신체를 한 바퀴 두른다: 부위 축을 따라 자른 구간마다 과반이면 전체, 아니면 해제"""
    r=np.zeros(len(F),bool); ar=tm.area_faces; armL=np.isin(part,['LeftArm','LeftForeArm']); armR=np.isin(part,['RightArm','RightForeArm']); ex=np.isin(part,['Head','Neck','LeftHand','RightHand','LeftShoulder','RightShoulder'])
    ax=[(~armL&~armR&~ex,-C[:,2])]
    for s_,m in(('Left',armL),('Right',armR)): dr=RJ[s_+'Hand']-RJ[s_+'Arm']; ax.append((m,(C-RJ[s_+'Arm'])@(dr/np.linalg.norm(dr))))
    for m,t in ax:
        m=m&outer&~realleg
        if not m.any(): continue
        b=((t-t[m].min())/(.015*k)).astype(int); nb=b[m].max()+1; f=np.bincount(b[m],(ar*c)[m],nb)/np.maximum(np.bincount(b[m],ar[m],nb),1e-9)
        f=np.convolve(np.pad(f,2,'edge'),np.ones(5)/5,'valid'); on=f>P_['wrap_ratio']; i=0
        while i<nb:                                         # 연속 구간이 9cm보다 짧으면 버림
            j=i
            while j<nb and on[j]==on[i]: j+=1
            if on[i] and (j-i)*.015<min(.09,.4*nb*.015): on[i:j]=0
            i=j
        r|=m&on[np.clip(b,0,nb-1)]
    return r
gt=None
if os.path.exists('gt_labels.npz') and len(np.load('gt_labels.npz')['V'])==len(V):
    lab=np.load('gt_labels.npz')['lab'][F]; gt=np.isin(lab,['skirt','sleeve','cape']).sum(1)>=2; a=tm.area_faces
    for mo in('dist','wall','both'):
        c=classify(mo); tp=a[c&gt&outer].sum(); h=a[c&(lab=='hair').any(1)].sum(); print('%-5s 정밀도 %.3f 재현율 %.3f 머리카락 오검출 %.0fcm2'%(mo,tp/max(a[c].sum(),1e-9),tp/a[gt&outer].sum(),h*1e4))
    raw=outer&(ds>T_LO); print('부위 제외 없이 거리만: 머리카락 오검출 %.0fcm2'%(a[raw&(lab=='hair').any(1)].sum()*1e4))
raw=classify('both' if P_['use_shell'] else 'dist'); ring=rings(raw) if P_['wrap'] else raw
ring=ring&~reg['force_body']|reg['force_cloth']; raw=raw&~reg['force_body']|reg['force_cloth']; ring&=~FR; raw&=~FR; cloth_all=ring|raw&reg['sheet']      # 영역과 무관하게 옷감으로 보이는 곳(2차 피팅용)
if DETECT: np.savez('detect.npz',cloth_all=cloth_all,ribbon=ribbon); print('옷감 후보 면',cloth_all.sum()); sys.exit()
cloth=np.where(reg['sheet'],raw,ring)&USE; keep=np.nonzero(cloth)[0]; n,l=connected_components(A[keep][:,keep],directed=False)
for i in range(n):
    ix=keep[l==i]
    if AF[ix].sum()<Q_['min_piece_cm2']*CM2 and not reg['force_cloth'][ix].any(): cloth[ix]=0
if not cloth.any(): raise SystemExit('고른 영역에서 옷감을 찾지 못했습니다. 이격 거리(split.seed_cm)를 낮추거나, 영역을 넓히거나, 옷감으로 직접 칠하세요.')
if gt is not None: print('고리 완성 후 정밀도 %.3f 재현율 %.3f'%(a[cloth&gt].sum()/a[cloth].sum(),a[cloth&gt&outer].sum()/a[gt&outer].sum()))
# 자락이 겹친 여밈·깊은 주름의 좁은 틈: 양쪽이 옷감인 띠 모양 면을 옷감으로 잇는다(닫힘 연산)
def dil(x,n):
    for _ in range(n): x=x|((A@x.astype(float))>0)
    return x
CL=st_(P_['overlap']); clo=~dil(~dil(cloth,CL),CL)&~ribbon&~realleg&~outer&USE; print('여밈 틈 이음 면',(clo&~cloth).sum()); cloth=cloth|clo
# 밑단·소매 끝의 말린 테두리: 바깥을 보지 않는 면을 자유 경계에서부터 벗겨 낸다
for _ in range(st_(Q_['peel'])):
    out_=~cloth&~(outer&~ribbon)&~ribbon&~clo; edge_=cloth&~clo&((A@out_.astype(float))>0)&(facing<.12)&~reg['force_cloth']
    if not edge_.any(): break
    cloth[edge_]=0; outer[edge_]=0; lining[edge_]=1
print('옷감 면',cloth.sum(),'/ 전체',len(F))
# --- 내부 메시 삭제 ---
ct=trimesh.Trimesh(V,F[cloth],process=False); Rc=RayMeshIntersector(ct); rng=np.random.default_rng(0); cov=np.zeros(len(BV)); K=40
for _ in range(K):                                           # 가상 인체 각 점이 옷감에 덮인 정도
    q=rng.normal(size=BV.shape); q[:,2]*=.35; q/=np.linalg.norm(q,axis=1,keepdims=True); q+=BN; q/=np.linalg.norm(q,axis=1,keepdims=True); cov+=Rc.intersects_any(BV+BN*.001*k,q)
cov/=K; Eb=bm.edges_unique; Ab=sp.coo_matrix((np.ones(len(Eb)),(Eb[:,0],Eb[:,1])),(len(BV),)*2).tocsr(); Ab=Ab+Ab.T; db=np.asarray(Ab.sum(1)).ravel()
def bs(x,n):
    for _ in range(n): x=.5*x+.5*(Ab@x)/np.maximum(db,1)
    return x
cov=bs(cov,8); vpart=np.array(names)[BW.argmax(1)]; ext=np.isin(vpart,['Head','Neck','LeftHand','RightHand','LeftFoot','RightFoot','LeftToeBase','RightToeBase'])
hid=(cov>.6)&~ext                                     # 머리·손·발은 원본 유지
hf=hid[BF[tri]].mean(1)>.5                                   # 이 면에 해당하는 신체가 옷감에 덮임
co=cKDTree(C[cloth]); dd,ii=co.query(C); opp=(N*N[cloth][ii]).sum(1)<.35
innerwall=~cloth&~outer&(dd<SHELL*1.3)&(opp|lining); rim=~cloth&(dd<SHELL*1.0)&hf
ext_f=np.isin(part,['LeftHand','RightHand','LeftFoot','RightFoot','LeftToeBase','RightToeBase'])
remove=~cloth&~outer&(innerwall|rim|hf)&~(ext_f&~innerwall)&~realleg&~reg['force_body']|ribbon
kr=np.nonzero(remove&~ribbon)[0]; n_,l_=connected_components(A[kr][:,kr],directed=False)      # 주름 틈의 작은 조각은 내부가 아니므로 남긴다
for i in range(n_):
    ix=kr[l_==i]
    if AF[ix].sum()<.006*k*k: remove[ix]=0
# 허리처럼 옷감과 이어진 겉면은 남긴다: 겉에서 보이면서 가려지지 않은 면
kept=~cloth&~remove; keep=np.nonzero(kept)[0]; n,l=connected_components(A[keep][:,keep],directed=False)
for i in range(n):
    ix=keep[l==i]
    if AF[ix].sum()<112*CM2:
        nbr=np.asarray((A[ix].sum(0)>0)).ravel(); nbr[ix]=0
        if not nbr.any():                                  # 원래부터 따로 떨어진 부품(눈, 단추, 장신구)은 지우지 않는다
            if USE[ix].mean()>.5 and not reg['force_body'][ix].any() and np.median(dd[ix])<.015*k and np.median(ds[ix])>T_LO: ribbon[ix]=1; kept[ix]=0; remove[ix]=1      # 옷 위의 장식은 옷을 따라가게
            continue
        if (nbr&cloth).any() and USE[ix].mean()>.5 and not reg['force_body'][ix].any(): cloth[ix]=1; kept[ix]=0      # 옷감에 둘러싸인 조각은 옷감으로
        elif (nbr&ribbon).any() and not (nbr&kept).any() and USE[ix].mean()>.5 and not reg['force_body'][ix].any(): ribbon[ix]=1; kept[ix]=0      # 끈에 둘러싸인 조각은 끈으로
        elif USE[ix].mean()>.5: kept[ix]=0
# 몸과 이어지지 않은 옷감: 작은 조각은 물리에서 혼자 떨어지므로 걷어 내고, 큰 것(옷이 별도 메시인 모델)은 아래에서 따로 고정한다
kv=np.zeros(len(V),bool); kv[F[kept]]=1; keep=np.nonzero(cloth)[0]; n,l=connected_components(A[keep][:,keep],directed=False); tot=AF[cloth].sum(); drop=0
for i in range(n):
    ix=keep[l==i]
    if kv[F[ix]].any() or reg['force_cloth'][ix].any() or AF[ix].sum()>max(.05*tot,2*Q_['min_piece_cm2']*CM2): continue
    nbr=np.asarray((A[ix].sum(0)>0)).ravel(); nbr[ix]=0; cloth[ix]=0; drop+=len(ix)
    if not nbr.any(): ribbon[ix]=1
print('몸과 떨어진 옷감 조각 정리',drop)
# 끈이 옷과 한 겹으로 붙어 있던 자리: 끈을 떼면 옷에 구멍이 나므로, 그 면을 옷에도 남겨 경계에 맞춰 납작하게 편다
patch=np.zeros(len(F),bool); rx=np.nonzero(ribbon&(op>.2))[0]; PV={}
if len(rx) and cloth.any():
    u_=cp[rx]-C[rx]; L_=np.linalg.norm(u_,axis=1); u_/=np.maximum(L_,1e-9)[:,None]; bs_=np.nonzero(cloth|kept)[0]; Rq=RayMeshIntersector(trimesh.Trimesh(V,F[bs_],process=False))
    l2,i2,t2=Rq.intersects_location(C[rx]+u_*1e-4,u_,multiple_hits=False); cover=np.zeros(len(rx),bool); cover[i2]=(np.linalg.norm(l2-C[rx][i2],axis=1)<np.maximum(L_[i2],.05*k))&((N[bs_[t2]]*u_[i2]).sum(1)<.2)
    patch[rx[~cover]]=1; patch=((smooth(patch.astype(float),3)>.35)|patch)&ribbon
    fixv=np.zeros(len(V),bool); fixv[F[cloth|kept]]=1; kr=np.nonzero(patch)[0]; n_,l_=connected_components(A[kr][:,kr],directed=False)
    for i in range(n_):                                       # 양쪽이 옷에 물려 있는 조각만 필요하다
        ix=kr[l_==i]; e_=np.sort(F[ix][:,[0,1,1,2,2,0]].reshape(-1,2),1); q_,c_=np.unique(e_,axis=0,return_counts=True); q_=q_[c_==1]; ln_=np.linalg.norm(V[q_[:,0]]-V[q_[:,1]],axis=1)
        if AF[ix].sum()<2*CM2 or ln_[fixv[q_].all(1)].sum()<.45*ln_.sum(): patch[ix]=0
    if patch.any():
        pv=np.unique(F[patch]); fr_=pv[~fixv[pv]]; e_=np.unique(np.sort(F[patch][:,[0,1,1,2,2,0]].reshape(-1,2),1),axis=0); L2=sp.coo_matrix((np.ones(len(e_)),(e_[:,0],e_[:,1])),(len(V),)*2).tocsr(); L2=L2+L2.T
        from scipy.sparse.linalg import spsolve
        D2=sp.diags(np.asarray(L2.sum(1)).ravel())-L2; fx_=pv[fixv[pv]]
        if len(fr_): X2=spsolve(D2[fr_][:,fr_].tocsc()+1e-9*sp.eye(len(fr_)),-D2[fr_][:,fx_]@V[fx_]).reshape(-1,3); PV=(fr_,X2)
print('끈 자리를 메운 옷감 면',patch.sum())
cm=cloth|patch; src=np.arange(len(F))
if patch.any(): src[patch]=np.nonzero(cloth)[0][cKDTree(C[cloth]).query(C[patch])[1]]; ds=ds.copy(); ds[patch]=ds[src[patch]]      # 색·부분·이격 거리는 가장 가까운 옷감에서 가져온다
# 면마다 어느 부분인지: 부분에 지정한 영역 < 직접 칠한 것
pid=np.full(len(F),255,np.uint8); isc={'cloth':cloth,'ribbon':ribbon}; pid[cloth]=0; pid[ribbon]=1
for i,q in enumerate(PT):
    for r_ in q['regions']: pid[isc[q['kind']]&reg['each'][r_]]=i
for i,q in enumerate(PT): pid[isc[q['kind']]&(paint['code']==3+i)]=i
pid[patch]=1; pc=pid.copy(); pc[patch]=pid[src[patch]]                # pc: Cloth 메시가 쓰는 부분 번호(메운 자리는 이웃 옷감과 같다)
pid=np.where(ribbon&patch&(paint['code']>=3),paint['code']-3,pid).astype(np.uint8)
for i,q in enumerate(PT):
    if q['kind']=='ribbon':
        for r_ in q['regions']: pid[patch&reg['each'][r_]&(paint['code']<3)]=i
print('부분별 면:',', '.join(f"{q['name']} {(pid==i).sum()}" for i,q in enumerate(PT)))
# 원본 다리가 남는 높이까지는 가상 인체를 겹치지 않게(발목 쪽 3cm만 겹침)
ztop={s_:max([C[realleg&kept&(np.sign(C[:,0]-RJ['Hips'][0])==sg_)][:,2].max()] if (realleg&kept&(np.sign(C[:,0]-RJ['Hips'][0])==sg_)).any() else [-1]) for s_,sg_ in(('Left',np.sign(RJ['LeftLeg'][0]-RJ['Hips'][0])),('Right',np.sign(RJ['RightLeg'][0]-RJ['Hips'][0])))}; print('원본 다리 유지 높이',{a_:round(float(b_),3) for a_,b_ in ztop.items()})
for s_ in('Left','Right'): hid&=~(np.isin(vpart,[s_+'Leg',s_+'Foot'])&(BV[:,2]<ztop[s_]-.03*k))
print('남긴 신체 면',kept.sum(),'삭제한 내부 면',len(F)-kept.sum()-cloth.sum())
# --- 가상 인체 조각: 덮인 부분 + 겹침 여유 ---
need=hid.copy()
for _ in range(4): need=(Ab@need.astype(float)>0)|need
Rk=cKDTree(C[kept]); pf=need[BF].all(1)
# 옷감 겉면 안쪽으로 최소 6mm
oo=cKDTree(C[outer]); fd,fi=oo.query(BV); CLR=Q_['clearance_mm']/1000*k; s=((BV-C[outer][fi])*N[outer][fi]).sum(1); push=np.where((fd<.05*k)&(s>-CLR),np.minimum(s+CLR,.05*k),0); push=bs(push,3); BV2=BV-BN*np.maximum(push,0)[:,None]
BV2=BV2-BN*((.002+.004*(~hid))*k)[:,None]
np.savez('split.npz',pid=pid,ids=np.array([q['id'] for q in PT]),cloth_mesh=cm,src=src,cloth=cloth,cloth_all=cloth_all,region=USE,F=F,BF=BF,unit=k,proxy=pf,kept=kept,outer=outer,ribbon=ribbon,realleg=realleg,d=d,ds=ds,cov=cov,BV2=BV2)

def sub(name,fm):
    o=ob.copy(); o.data=ob.data.copy(); o.name=name; bpy.context.scene.collection.objects.link(o)
    import bmesh; bmx=bmesh.new(); bmx.from_mesh(o.data); bmx.faces.ensure_lookup_table(); bmesh.ops.delete(bmx,geom=[bmx.faces[i] for i in np.nonzero(~fm)[0]],context='FACES'); bmx.to_mesh(o.data); bmx.free(); return o
assert len(ob.data.polygons)==len(F)
# 핀 가중치(정점): 인체에 가까우면 1(스키닝 추종), 멀면 0(자유)
vt=np.zeros(len(V)); cnt=np.zeros(len(V)); np.add.at(vt,F[cm].ravel(),np.repeat(ds[cm],3)); np.add.at(cnt,F[cm].ravel(),1); vd=vt/np.maximum(cnt,1)
x=np.clip((vd-T_LO*.8)/(PIN_FREE-T_LO*.8),0,1); pin=1-x*x*(3-2*x)
bd=np.zeros(len(V),bool); bd[np.intersect1d(F[cm],F[kept])]=1
ue=tm.edges_unique; Av=sp.coo_matrix((np.ones(len(ue)),(ue[:,0],ue[:,1])),(len(V),)*2).tocsr(); Av=Av+Av.T
near=bd.astype(float)                                        # 절단선에서 번져나가는 고정 띠
for _ in range(st_(Q_['pin_band'])): near=np.maximum(near,(Av@near)/np.maximum(np.asarray(Av.sum(1)).ravel(),1)*1.15).clip(0,1)
pin=np.maximum(pin*(vd<PIN_FREE),near); pin[bd]=1
# 고정은 '절단선과 이어진' 근접부만: 떨어진 곳의 우연한 접촉은 고정하지 않음
near0=pin.copy(); cand=np.nonzero((pin>.02)&(cnt>0))[0]; n,l=connected_components(Av[cand][:,cand],directed=False); good=set(l[bd[cand]]); pin[cand[~np.isin(l,list(good))]]=0
cv_=np.nonzero(cnt>0)[0]; be_=ue[bd[ue].all(1)]; bl_=np.zeros(len(V)); np.add.at(bl_,be_[:,0],np.linalg.norm(V[be_[:,0]]-V[be_[:,1]],axis=1)); va_=np.zeros(len(V)); np.add.at(va_,F[cm].ravel(),np.repeat(AF[cm]/3,3)); fe=np.sort(F[cm][:,[0,1,1,2,2,0]].reshape(-1,2),1); n,l=connected_components(sp.coo_matrix((np.ones(len(fe)),(fe[:,0],fe[:,1])),(len(V),)*2),directed=False); loose=0
for i in np.unique(l[cv_]):                                   # 별도 메시라 몸과 거의 이어지지 않은 옷: 몸에 붙은 곳, 없으면 맨 위 띠를 고정한다
    ix=cv_[l[cv_]==i]
    ar=va_[ix].sum()
    if ar<2*Q_['min_piece_cm2']*CM2 or bl_[ix].sum()>.25*np.sqrt(ar): continue        # 이음 길이가 옷 크기에 비해 충분하면 그대로 둔다
    loose+=1; z_=V[ix,2]; pin[ix]=np.maximum(pin[ix],near0[ix] if (near0[ix]>.9).mean()>.05 else np.clip((z_-(z_.max()-.08*k))/(.05*k),0,1))
if loose: print('몸과 거의 이어지지 않은 옷',loose,'벌: 몸에 닿은 곳이나 윗단을 고정')
if not (pin[cnt>0]>.9).any(): print('경고: 옷감이 몸과 이어진 곳이 없어 고정점이 없습니다. 시뮬레이션하면 떨어질 수 있습니다.')
vg=ob.vertex_groups.new(name='Pin')
for i in np.nonzero(pin>.001)[0]: vg.add([int(i)],float(pin[i]),'REPLACE')
at=ob.data.attributes.new('part','INT','FACE'); at.data.foreach_set('value',pc.astype(np.int32)); Cl=sub('Cloth',cm)
if patch.any():                                              # 메운 자리: 정점을 펴고, 면마다 가까운 옷감의 한 점 색을 쓴다
    cvx=np.unique(F[cm]); inv_=np.full(len(V),-1); inv_[cvx]=np.arange(len(cvx)); near_=cKDTree(V[np.unique(F[cloth])])
    if len(PV): co_=np.empty(len(cvx)*3); Cl.data.vertices.foreach_get('co',co_); co_=co_.reshape(-1,3); co_[inv_[PV[0]]]=PV[1]; Cl.data.vertices.foreach_set('co',co_.ravel()); Cl.data.update()
    ff=np.nonzero(cm)[0]; row=np.nonzero(patch[ff])[0]
    for uv_ in Cl.data.uv_layers: a0=np.empty(len(ob.data.loops)*2,np.float32); ob.data.uv_layers[uv_.name].data.foreach_get('uv',a0); a0=a0.reshape(-1,3,2); a1=np.empty(len(Cl.data.loops)*2,np.float32); uv_.data.foreach_get('uv',a1); a1=a1.reshape(-1,3,2); a1[row]=a0[src[ff[row]]].mean(1)[:,None]; uv_.data.foreach_set('uv',a1.ravel())
    mi=np.empty(len(F),np.int32); ob.data.polygons.foreach_get('material_index',mi); Cl.data.polygons.foreach_set('material_index',mi[src[ff]])
    if len(PV):
        for ca_ in Cl.data.color_attributes:
            if ca_.domain!='POINT': continue
            c0=np.empty(len(V)*4,np.float32); ob.data.color_attributes[ca_.name].data.foreach_get('color',c0); c0=c0.reshape(-1,4); cv0=np.unique(F[cloth]); c1=c0[cvx]; c1[inv_[PV[0]]]=c0[cv0[near_.query(V[PV[0]])[1]]]; ca_.data.foreach_set('color',c1.ravel())
Bk=sub('Body_kept',kept)
def cap(o,fm,srcs):
    """끈이 붙어 있던 작은 구멍을 막는다. 새 면은 뒤에 붙고, 색은 구멍 옆 면에서 가져온다. 반환: 면마다 색을 가져온 원본 면 번호"""
    if not ribbon.any(): return srcs
    import bmesh; from mathutils.geometry import tessellate_polygon
    f=F[fm]; ff=np.nonzero(fm)[0]; vx=np.unique(f); de={}; rset={tuple(e) for e in np.sort(F[ribbon&~fm][:,[0,1,1,2,2,0]].reshape(-1,2),1).tolist()}
    for i,t in enumerate(f.tolist()):
        for a_,b_ in((t[0],t[1]),(t[1],t[2]),(t[2],t[0])): de[(a_,b_)]=i
    bd_={e:i for e,i in de.items() if (e[1],e[0]) not in de}; nx={}; mult=set()
    for (a_,b_) in bd_: (mult.add(b_) if b_ in nx else None); nx[b_]=a_                  # 구멍 쪽에서 본 방향
    seen=set(); new=[]
    for s0 in list(nx):
        if s0 in seen: continue
        lp=[s0]; seen.add(s0); c_=nx[s0]
        while c_ not in seen and c_ in nx: lp.append(c_); seen.add(c_); c_=nx[c_]
        if c_!=s0 or len(lp)<3 or mult&set(lp): continue
        e_=[tuple(sorted((lp[i],lp[(i+1)%len(lp)]))) for i in range(len(lp))]; ln_=np.array([np.linalg.norm(V[x]-V[y]) for x,y in e_]); sh=np.array([e in rset for e in e_])
        if ln_.sum()>.6*k or ln_[sh].sum()<.7*ln_.sum(): continue
        T=[[lp[i] for i in t] for t in tessellate_polygon([[tuple(map(float,V[x])) for x in lp]])]; D_={(lp[i],lp[(i+1)%len(lp)]) for i in range(len(lp))}
        if sum((t[i],t[(i+1)%3]) in D_ for t in T for i in range(3))<sum((t[(i+1)%3],t[i]) in D_ for t in T for i in range(3)): T=[t[::-1] for t in T]
        i0=bd_[(lp[1],lp[0])]; new+=[(t,ff[i0]) for t in T]
    if not new: return srcs
    b=bmesh.new(); b.from_mesh(o.data); VB,FB=list(b.verts),list(b.faces); at_=b.faces.layers.int['part']; uvl=b.loops.layers.uv.values(); ad=[]; pos={int(x):i for i,x in enumerate(ff)}
    for t,s_ in new:
        try: q=b.faces.new([VB[int(np.searchsorted(vx,x))] for x in t])
        except ValueError: continue                          # 이미 있는 면
        g=FB[pos[int(s_)]]; q.smooth=True; q.material_index=g.material_index; q[at_]=g[at_]; ad.append(srcs[pos[int(s_)]])
        for u_ in uvl:
            m_=sum((l[u_].uv for l in g.loops),g.loops[0][u_].uv*0)/3
            for l in q.loops: l[u_].uv=m_
    b.to_mesh(o.data); b.free(); print(o.name,'끈 자리 구멍을 막은 면',len(ad)); return np.r_[srcs,np.array(ad,int)]
srcC=cap(Cl,cm,src[cm]); srcB=cap(Bk,kept,np.nonzero(kept)[0])
if realleg.any():                                           # 신발·행전까지 충돌에 포함
    fl=kept&(realleg|np.isin(part,['LeftFoot','RightFoot','LeftToeBase','RightToeBase']))
    cl_=sub('Collider_legs',fl); cl_.hide_render=True
if ribbon.any(): ob.data.attributes['part'].data.foreach_set('value',pid.astype(np.int32)); sub('Ribbon',ribbon)
PW,pn=proxy_groups(BW,names,info['map'])
def hug(PW,pn):
    """몸에 붙어 고정된 옷·남긴 겉면 바로 안쪽의 가상 인체는 그 겉면과 같은 뼈 가중치로 움직인다. 서로 다르면 자세가 바뀔 때 엇갈려 뚫고 나온다"""
    allb=[b.name for b in rig.data.bones]; w0=np.zeros((len(PW),len(allb))); w0[:,[allb.index(x) for x in pn]]=PW; hold=np.where(cnt>0,pin,0); hold[np.unique(F[kept])]=1
    hf_=np.nonzero(outer&~ribbon&(cm|kept)&(hold[F].min(1)>.02))[0]
    if not len(hf_): return PW,pn
    WV=get_weights(ob,allb); sm_=trimesh.Trimesh(V,F[hf_],process=False); q_,dq,tq=trimesh.proximity.closest_point(sm_,BV2); fq=hf_[tq]
    bc=np.clip(np.nan_to_num(trimesh.triangles.points_to_barycentric(V[F[fq]],q_),nan=1/3),0,1); bc/=np.maximum(bc.sum(1,keepdims=True),1e-9); wt=(WV[F[fq]]*bc[...,None]).sum(1); wt/=np.maximum(wt.sum(1,keepdims=True),1e-9)
    a_=np.clip(1.6-dq/(.05*k),0,1)*np.clip(((N[fq]*BN).sum(1)-.1)/.4,0,1)*(hold[F[fq]]*bc).sum(1); a_[ext]=0          # 3cm 안쪽은 그대로, 8cm까지 서서히. GLB·게임 엔진에 맞춰 정점당 뼈는 4개까지
    a_=bs(np.maximum(a_,bs(a_,2)),4); wt=np.where((a_>0)[:,None],wt,w0)
    for _ in range(4): wt=.5*wt+.5*(Ab@wt)/np.maximum(db,1)[:,None]
    a_=a_[:,None]; w=w0*(1-a_)+wt*a_; w[w<np.sort(w,1)[:,-min(4,w.shape[1])][:,None]]=0; u=w.max(0)>1e-4; print('겉면을 따라 움직이게 한 가상 인체 점 %.0f%%'%((a_>.5).mean()*100)); return w[:,u]/w[:,u].sum(1,keepdims=True),[b for b,y in zip(allb,u) if y]
PW,pn=hug(PW,pn)
def mkbody(name,fm):
    f=BF[fm]; u,inv=np.unique(f,return_inverse=True); o=new_mesh(name,BV2[u],inv.reshape(-1,3)); set_weights(o,PW[u],pn); o.parent=rig; m=o.modifiers.new('Armature','ARMATURE'); m.object=rig; o.data.shade_smooth(); return o
Bp=mkbody('Body_proxy',pf); Cd=mkbody('Collider',np.ones(len(BF),bool)); Cd.hide_render=True
if 'Col' in ob.data.color_attributes:                        # 피부색: 남긴 손/발의 중앙값
    c=np.empty(len(V)*4); ob.data.color_attributes['Col'].data.foreach_get('color',c); c=c.reshape(-1,4); vk=np.unique(F[kept&np.isin(part,['LeftFoot','RightFoot','LeftHand','RightHand'])]); sk=np.median(c[vk],0)
else:
    sk=np.array([.75,.55,.45,1]); tx=None                      # 텍스처 모델: 보이는 원본 다리(바지) 색의 중앙값
    for m_ in ob.data.materials:
        for nd in (m_.node_tree.nodes if m_ else []):
            if nd.type=='BSDF_PRINCIPLED' and nd.inputs[0].links:
                g_=nd.inputs[0].links[0].from_node
                if g_.type=='TEX_IMAGE': tx=g_.image
    if tx and ob.data.uv_layers.active:
        w_,h_=tx.size; px=np.empty(w_*h_*4,np.float32); tx.pixels.foreach_get(px); px=px.reshape(h_,w_,4); uv=np.empty(len(ob.data.loops)*2,np.float32); ob.data.uv_layers.active.data.foreach_get('uv',uv); uv=uv.reshape(-1,3,2).mean(1)
        s_=np.nonzero(kept&realleg)[0]; s_=s_ if len(s_)>50 else np.nonzero(kept)[0]; c=px[(uv[s_,1]%1*(h_-1)).astype(int),(uv[s_,0]%1*(w_-1)).astype(int)]; sk=np.median(c,0); sk=np.r_[np.where(sk[:3]<=.04045,sk[:3]/12.92,((sk[:3]+.055)/1.055)**2.4),1]; print('메운 다리 색',sk.round(2))
mt=bpy.data.materials.new('ProxySkin'); mt.use_nodes=True; mt.node_tree.nodes['Principled BSDF'].inputs[0].default_value=sk; mt.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value=.75; Bp.data.materials.append(mt)
ob.name='Original'; ob.hide_render=True
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('split.blend'))
np.savez('split_view.npz',srcC=srcC,srcB=srcB,BV2=BV2,pin=np.where(cnt>0,pin,0)); print('Cloth 정점',len(Cl.data.vertices),'고정비율(>.99) %.2f'%np.mean(pin[np.unique(F[cm])]>.99),'자유(<.01) %.2f'%np.mean(pin[np.unique(F[cm])]<.01))
json.dump({'옷감 면':int(cloth.sum()),'끈 면':int(ribbon.sum()),'남긴 신체 면':int(kept.sum()),'지운 안쪽 면':int(len(F)-kept.sum()-cloth.sum()-ribbon.sum()),'고정점':bool((pin[cnt>0]>.9).any())},open('report_split.json','w',encoding='utf-8'),ensure_ascii=False)
