"""2단계: 입력 리그의 관절 + 밀착 부위 표면에 맞춰 가상 인체(Anny)를 피팅하고, 체형 비율을 모델에 맞게 늘이고 줄인다.
사용: python s2_fit_body.py [--refit]     (작업 폴더에서 실행. input.blend -> body_fit.npz)"""
import sys, os, time, numpy as np, torch, anny, bpy, trimesh
from scipy.spatial import cKDTree
from common import *
import shape
cfg=load_cfg(); G=cfg.group('fit'); refit='--refit' in sys.argv; src,out='input.blend','body_fit.npz'
if not os.path.exists(src): raise SystemExit('input.blend가 없습니다. 먼저 불러오기 단계를 실행하세요.')
bpy.ops.wm.open_mainfile(filepath=src)
rig=next(o for o in bpy.data.objects if o.type=='ARMATURE'); ob=max((o for o in bpy.data.objects if o.type=='MESH'),key=lambda o:len(o.data.vertices))
info=rig_info(ob,rig,cfg.data['bone_map']); need_joints(info); V,F,RJ,rpart=info['V'],info['F'],info['J'],info['part']
print('매핑된 관절',len(RJ),'/',len(PARENT))

# --- 바깥에서 보이는 면 판정: 법선 주변 원뿔로 광선을 쏴서 빠져나가는 비율 ---
tm=trimesh.Trimesh(V,F,process=False); C,N=tm.triangles_center,tm.face_normals
def openness(C,N,mesh,k=48,seed=0):
    from trimesh.ray.ray_pyembree import RayMeshIntersector
    R=RayMeshIntersector(mesh); rng=np.random.default_rng(seed); s=np.zeros(len(C))
    for _ in range(k):
        d=rng.normal(size=C.shape); d/=np.linalg.norm(d,axis=1,keepdims=True); d=d+N*1.0; d/=np.maximum(np.linalg.norm(d,axis=1,keepdims=True),1e-6)
        s+=~R.intersects_any(C+N*1e-4,d)
    return s/k
t=time.time(); op=openness(C,N,tm); print('개방도 계산 %.1fs'%(time.time()-t))
outer=op>.45
EASE=G['ease_mm']/1000                      # 몸통·팔다리는 옷 두께만큼 안쪽을 목표로 한다
vis=outer.copy()
if refit and os.path.exists('detect.npz'):                    # 고른 영역과 상관없이 옷감으로 보인 면은 모두 뺀다
    q=np.load('detect.npz'); ex=q['cloth_all']|q['ribbon']
    if len(ex)==len(F): outer&=~ex; vis&=~q['ribbon']; print('2차 피팅: 옷감 면 제외',ex.sum())
S=C[outer]; SN=N[outer]; SP=rpart[outer]; sel=np.random.default_rng(0).permutation(len(S))[:14000]; S,SN,SP=S[sel],SN[sel],SP[sel]
I=C[vis]; IN=N[vis]; sel=np.random.default_rng(0).permutation(len(I))[:14000]; I,IN=I[sel],IN[sel]; Skd=cKDTree(I); I_t=torch.tensor(I,dtype=torch.float32); IN_t=torch.tensor(IN,dtype=torch.float32)

m=anny.Anny(local_changes="default").to(torch.float32); L=m.bone_labels
LC=['measure-upperleg-height-incr','measure-lowerleg-height-incr','measure-upperarm-length-incr','measure-lowerarm-length-incr','measure-shoulder-dist-incr',
    'measure-napetowaist-dist-incr','measure-waisttohip-dist-incr','measure-neck-height-incr','measure-waist-circ-incr','measure-hips-circ-incr','measure-bust-circ-incr']
LC=[l for l in LC if l in m.local_change_labels]
PB=['root','spine03','spine01','neck01','head']+[b+s for b in('clavicle','upperarm01','lowerarm01','wrist','upperleg01','lowerleg01','foot') for s in('.L','.R')]
pi=[L.index(b) for b in PB]; jn=[c for c in JOINTS if c in RJ and c not in('Spine','Spine1','Spine2','Hips')]   # 척추 관절 위치는 리그마다 정의가 달라 제외
ji=[L.index(JOINTS[c]) for c in jn]; Jt=torch.tensor(np.stack([RJ[c] for c in jn]),dtype=torch.float32)
jw=torch.tensor([.3 if 'Shoulder' in c or c in('Head','Neck') or 'Toe' in c else 1. for c in jn])
Ph=['gender','muscle','weight','height','proportions']; xp_=torch.zeros(len(Ph),requires_grad=True); lc=torch.zeros(len(LC),requires_grad=True)
rv=torch.zeros(len(PB),3,requires_grad=True); tr=torch.zeros(3,requires_grad=True); ls=torch.zeros(1,requires_grad=True)
def body():
    P=torch.eye(4).repeat(m.bone_count,1,1); P=P.index_put((torch.tensor(pi),),torch.cat([torch.cat([aa2mat(rv),torch.zeros(len(PB),3,1)],-1),torch.tensor([[[0,0,0,1.]]]).repeat(len(PB),1,1)],1))
    ph={k:torch.sigmoid(xp_[i:i+1])*.96+.02 for i,k in enumerate(Ph)}; ph['age']=torch.tensor([.667])
    o=m(pose_parameters=P[None],phenotype_kwargs=ph,local_changes_kwargs={k:torch.tanh(lc[i:i+1]) for i,k in enumerate(LC)})
    s=torch.exp(ls); return o['vertices'][0]*s+tr,o['bone_poses'][0,:,:3,3]*s+tr
BF=torch.as_tensor(m.faces).long(); Fnp=BF.numpy()
def vnorm(v): return np.array(trimesh.Trimesh(v,Fnp,process=False).vertex_normals)
with torch.no_grad(): v,b=body(); HA=float(np.ptp(v.numpy()[:,2])); b=b.numpy().astype(float)
J0d={c:b[L.index(a)] for c,a in JOINTS.items()}; J0d['Hips']=(J0d['LeftUpLeg']+J0d['RightUpLeg'])/2; J1d=dict(RJ); J1d['Hips']=(RJ['LeftUpLeg']+RJ['RightUpLeg'])/2
CH={'Neck':'Hips','Head':'Neck'}                              # 팔다리 비율을 잴 사슬 (척추 관절은 리그마다 달라 골반-목으로 잰다)
for s_ in('Left','Right'): CH.update({s_+'Shoulder':'Neck',s_+'Arm':'Neck',s_+'ForeArm':s_+'Arm',s_+'Hand':s_+'ForeArm',s_+'UpLeg':'Hips',s_+'Leg':s_+'UpLeg',s_+'Foot':s_+'Leg',s_+'ToeBase':s_+'Foot'})
if 'Neck' not in J1d: J1d['Neck']=(RJ['LeftArm']+RJ['RightArm'])/2
ln=lambda J,c:np.linalg.norm(J[c]-J[CH[c]]); core=[c for c in CH if c.endswith(('Neck','ForeArm','Hand','Leg','Foot')) and 'UpLeg' not in c]
g0=float(np.median([ln(J1d,c)/ln(J0d,c) for c in core])); ratio={c:ln(J1d,c)/ln(J0d,c)/g0 for c in CH if c in J1d}
dev=max(max(ratio[c],1/ratio[c]) for c in core); styl={'auto':dev>1.3,'on':True,'off':False}[G['proportion']]
print('체형 비율: 사람과의 최대 차이 %.2f배 -> %s'%(dev,'비표준 체형으로 맞춤' if styl else '사람 비율로 맞춤'))
if styl:                                                      # Anny가 낼 수 있는 길이로 줄인 '가상 골격'으로 자세부터 맞추고, 나머지는 아래 체형 변형이 맡는다
    vJ={'Hips':J1d['Hips']}
    for c in CH:
        if c in J1d: vJ[c]=vJ[CH[c]]+(J1d[c]-J1d[CH[c]])/ln(J1d,c)*ln(J0d,c)*float(np.clip(ratio[c],.88,1.14))
    Jt=torch.tensor(np.stack([vJ[c] for c in jn]),dtype=torch.float32)
with torch.no_grad(): tr+= (Jt-torch.tensor(b[ji],dtype=torch.float32)).mean(0)
opt=torch.optim.Adam([{'params':[xp_],'lr':.05},{'params':[lc],'lr':.03},{'params':[rv],'lr':.02},{'params':[tr],'lr':.01},{'params':[ls],'lr':.003}])
bw=m.vertex_bone_weights; dom=m.vertex_bone_indices[torch.arange(len(bw)),bw.argmax(1)].numpy(); skiph=np.array([canon_of_anny(L[d]) in('LeftHand','RightHand') for d in dom]); keep=torch.tensor(np.nonzero(~skiph)[0])
ease=torch.tensor([0. if canon_of_anny(L[d]).endswith(('Head','Neck','Hand','Foot','ToeBase')) else EASE for d in dom])
t=time.time(); IT=160 if styl else G['iterations']; S_t=torch.tensor(S,dtype=torch.float32); SN_t=torch.tensor(SN,dtype=torch.float32)
for it in range(IT):
    v,b=body(); lj=(jw*((b[ji]-Jt)**2).sum(1)).sum()*60
    loss=lj+.02*(xp_**2).sum()+.03*(xp_[1:3]**2).sum()+.03*(lc**2).sum()/3+.05*(rv[[0,1,2]]**2).sum()+.004*(rv**2).sum()
    if it>=80 and not styl:
        if it%8==0:
            vn=v.detach().numpy(); nn=vnorm(vn); _,i1=Skd.query(vn[keep]); d2,i2=cKDTree(vn).query(S); ok=(nn[i2]*SN).sum(1)>.5; nt=torch.tensor(nn[i2],dtype=torch.float32); okt=torch.tensor(ok,dtype=torch.float32)
        sd=((v[keep]-I_t[i1])*IN_t[i1]).sum(1); near=((v[keep]-I_t[i1]).detach().norm(dim=1)<.06).float()
        lin=(torch.relu(sd+.003)**2*near).mean()*4000                      # 인체는 옷 겉면 안쪽에
        r=((S_t-v[i2])*nt).sum(1)-ease[i2]; q=r*r; sg=.02 if it<200 else .012
        lfit=(okt*q/(q+sg*sg)).mean()*3                                    # 밀착 부위만 끌어당기는 강건 손실
        loss=loss+lin+lfit
    opt.zero_grad(); loss.backward(); opt.step()
    if it%40==0 or it==IT-1: print(it,'loss %.4f'%loss.item(),'joint err mm %.1f'%((b[ji]-Jt).norm(dim=1).mean().item()*1000),'%.0fs'%(time.time()-t),flush=True)
with torch.no_grad(): v,b=body()
v=v.numpy().astype(float); b=b.numpy().astype(float); names=list(PARENT); W=np.zeros((len(v),len(names))); col=np.array([names.index(canon_of_anny(l)) for l in L])
bi,bwn=m.vertex_bone_indices.numpy(),m.vertex_bone_weights.numpy()
for k in range(bi.shape[1]): np.add.at(W,(np.arange(len(v)),col[bi[:,k]]),bwn[:,k])
W/=W.sum(1,keepdims=True); vdom=np.array(names)[W.argmax(1)]

# --- 체형 변형: 본마다 길이는 관절에, 굵기는 실루엣에 맞춘다 ---
J0={c:b[L.index(a)] for c,a in JOINTS.items()}; J0['Hips']=(J0['LeftUpLeg']+J0['RightUpLeg'])/2; sm=lambda x:np.clip(x,0,1)**2*(3-2*np.clip(x,0,1)); H=np.ptp(V[:,2])
up0,up1=J0['Neck']-J0['Hips'],J1d['Neck']-J1d['Hips']; s_t=np.linalg.norm(up1)/np.linalg.norm(up0); a0,a1=up0/np.linalg.norm(up0),up1/np.linalg.norm(up1)
ax_=np.cross(a0,a1); K_=np.array([[0,-ax_[2],ax_[1]],[ax_[2],0,-ax_[0]],[-ax_[1],ax_[0],0]]); Rt=np.eye(3)+K_+K_@K_/(1+a0@a1)
torso=lambda p:J1d['Hips']+Rt@(p-J0['Hips'])*s_t
J1={}
for c in names:
    if c in('Spine','Spine1','Spine2'): t_=torso(J0[c])
    elif c in J1d: t_=J1d[c]
    elif c.endswith('ToeBase'): p_=c.replace('ToeBase',''); t_=J1[p_+'Foot']+(J0[c]-J0[p_+'Foot'])*np.linalg.norm(J1[p_+'Foot']-J1[p_+'Leg'])/np.linalg.norm(J0[p_+'Foot']-J0[p_+'Leg'])
    else: t_=torso(J0[c])
    w_=1. if styl else 0. if G['proportion']=='off' else sm((np.linalg.norm(t_-J0[c])/H-.012)/.02)      # 리그 관절의 작은 오차까지 따라가지는 않는다
    J1[c]=J0[c]+(t_-J0[c])*w_
top=lambda P,c,d:np.percentile((P-c)@d,99) if len(P)>5 else 0
def ends(J,P,pt,fall=None):
    e={}
    for n in shape.TERMINAL:
        p_=PARENT[n]; d=np.array([0,0,1.]) if n=='Head' else J[n]-J[p_]; d=d/np.linalg.norm(d); e[n]=J[n]+d*max(top(P[pt==n],J[n],d),1e-3)
        if fall is not None and np.linalg.norm(e[n]-J[n])<.25*fall[n]: e[n]=J[n]+d*fall[n]
    return e
e0=ends(J0,v,vdom); len0={n:np.linalg.norm(e0[n]-J0[n]) for n in e0}; gs=float(np.median([np.linalg.norm(J1[c]-J1[CH[c]])/np.linalg.norm(J0[c]-J0[CH[c]]) for c in core]))
o0,B0,L0=shape.frames(J0,e0); o1,B1,L1=shape.frames(J1,ends(J1,S,SP,{n:len0[n]*gs for n in len0}) if styl else {n:J1[n]+(e0[n]-J0[n]) for n in e0})
Ls=L1/L0; qv,hv=shape.hats(v,o0,B0,L0)
# 길이 기준 배율: 머리 크기에 좌우되지 않도록 비표준 체형은 골격 길이로 잰다
sk1=sum(np.linalg.norm(J1d[c]-J1d[CH[c]]) for c in core); sk0=sum(ln(J0d,c) for c in core)/HA*1.7
unit=G['unit'] or (sk1/sk0 if styl else np.ptp(v[:,2])/1.7)
logr=np.zeros((len(names),shape.K,2)); segi={n:i for i,n in enumerate(names)}
if styl or G['proportion']!='off':
    # 관측된 굵기 / 인체 굵기를 본 구간별로 잰다. 다른 부위보다 유난히 굵은 구간은 헐렁한 옷으로 보고 굵기 추정에 쓰지 않는다
    mu=np.zeros_like(logr); have=np.zeros(logr.shape[:2],bool); kn=np.linspace(0,1,shape.K)
    for n,i in segi.items():
        qs=(S[SP==n]-o1[i])@B1[i].T; qb=qv[vdom==n][:,i]; ts,tb=qs[:,0]/L1[i],qb[:,0]/L0[i]
        for k_,t_ in enumerate(kn):
            x_=np.abs(ts-t_)<.2; y_=np.abs(tb-t_)<.2
            if x_.sum()>25 and y_.sum()>8:
                f_=lambda q:np.percentile(np.hypot(q[:,1],q[:,2]),50 if n in shape.TERMINAL else 30); mu[i,k_]=np.log(np.clip(max(f_(qs[x_])-EASE*unit*(n!='Head'),1e-3)/f_(qb[y_]),.35,3.5)); have[i,k_]=1
    tight=[i for n,i in segi.items() if n!='Head' and have[i].any()]; lo,hi=(np.log(gs)-.6,np.log(gs)+.6) if styl else (-.15,.15); sty=float(np.clip(np.median([mu[i][have[i]].min() for i in tight]) if tight else np.log(gs),lo,hi))
    for n,i in segi.items():
        if n!='Head': have[i]&=mu[i,:,0]<sty+.35
    q_=[mu[i][have[i]].mean() for n,i in segi.items() if n.endswith(('Arm','ForeArm','Leg')) and have[i].any()]; limb=float(np.clip(np.mean(q_),lo,hi)) if q_ else sty
    for n,i in segi.items():
        f_=mu[i][have[i]]; mu[i][~have[i]]=min(f_.mean(),limb+.2) if len(f_) else limb
    if styl: print('부위 굵기 기준 %.2f배 (팔다리 %.2f배), 길이 기준 %.2f배'%(np.exp(sty),np.exp(limb),gs))
    else: mu[:]=0
    si=np.array([segi[n] for n in SP]); st_=np.clip(np.einsum('ni,ni->n',S-o1[si],B1[si][:,0])/L1[si],0,1); sw=torch.tensor(have[si,np.rint(st_*(shape.K-1)).astype(int)],dtype=torch.float32)
    print('굵기를 표면에서 잰 구간 %d/%d'%(have.sum(),have.size))
    rig_=[segi[n] for n in names if n in shape.TERMINAL or n.endswith('Foot')]      # 머리·손·발은 모양을 유지한 채 크기만 바꾼다
    mu[rig_]=mu[rig_].mean((1,2),keepdims=True)
    if styl:                                                  # 머리카락이나 신발 끝까지 길이가 늘어나지 않게 굵기에 맞춰 제한한다
        for n in shape.TERMINAL: i=segi[n]; lo_,hi_=(.8,1.15) if n=='Head' else (.6,1.7); Ls[i]=np.clip(Ls[i],lo_*np.exp(mu[i].mean()),hi_*np.exp(mu[i].mean()))
    rm_=torch.zeros(len(names),1,1); rm_[rig_]=1; stiff=lambda l:l*(1-rm_)+l.mean((1,2),keepdim=True)*rm_*.7+l.mean(1,keepdim=True)*rm_*.3
    lr_=torch.tensor(mu,dtype=torch.float32,requires_grad=True); mu_t=torch.tensor(mu,dtype=torch.float32); hv_t=torch.tensor(have,dtype=torch.float32)
    T_=lambda x:torch.tensor(np.asarray(x),dtype=torch.float32)
    q_t,h_t,W_t,o1_t,B1_t,Ls_t=map(T_,(qv,hv,W,o1,B1,Ls)); u=float(unit); lsym=[segi[n] for n in names if n.startswith('Left')]; rsym=[segi[n.replace('Left','Right')] for n in names if n.startswith('Left')]
    par_=[(segi[p_],segi[c]) for p_,c in shape.CHILD.items() if p_!='Neck' and 'Foot' not in p_ and 'Shoulder' not in p_]; opt=torch.optim.Adam([lr_],lr=.02); IT2=240 if styl else 120; lam=.15 if styl else .6; ease_t=ease*u
    for it in range(IT2 if G['silhouette']>0 else 0):
        x=shape.compose(torch,q_t,h_t,W_t,o1_t,B1_t,Ls_t,stiff(lr_))
        if it%8==0:
            vn=x.detach().numpy(); nn=vnorm(vn); _,i1=Skd.query(vn[keep]); _,i2=cKDTree(vn).query(S); ok=T_((nn[i2]*SN).sum(1)>.5)*sw; nt=T_(nn[i2])
        sd=((x[keep]-I_t[i1])*IN_t[i1]).sum(1)/u; near=((x[keep]-I_t[i1]).detach().norm(dim=1)<.06*u).float(); lin=(torch.relu(sd+.003)**2*near).mean()*4000
        r=(((S_t-x[i2])*nt).sum(1)-ease_t[i2])/u; q=r*r; sg=(.035 if it<IT2//2 else .018 if it<IT2*3//4 else .012) if styl else .012; lfit=(ok*q/(q+sg*sg)).mean()*3
        reg=lam*(((lr_-mu_t)**2)*(1+14*(1-hv_t[...,None]))).mean()*(4 if styl else 40)+.6*((lr_[:,1:]-lr_[:,:-1]-(0 if not styl else mu_t[:,1:]-mu_t[:,:-1])*.5)**2).mean()+.6*((lr_[lsym]-lr_[rsym])**2).mean()+.2*((lr_[...,0]-lr_[...,1])**2).mean()
        reg=reg+.3*torch.stack([((lr_[a_,-1]-lr_[c_,0])**2).mean() for a_,c_ in par_]).mean(); loss=lin+lfit+reg; opt.zero_grad(); loss.backward(); opt.step()
        if it%60==0 or it==IT2-1: print('체형',it,'loss %.4f (표면 %.4f, 안쪽 %.4f)'%(loss.item(),lfit.item(),lin.item()),flush=True)
    logr=np.clip(stiff(lr_).detach().numpy().astype(float),np.log(.3),np.log(4)); logr=np.log(gs if styl else 1.)*(1-G['silhouette'])+logr*G['silhouette']
fit=dict(v0=v,o0=o0,B0=B0,L0=L0,o1=o1,B1=B1,Ls=Ls,logr=logr,F=Fnp,W=W,names=names,open=op,unit=unit,styl=styl); v=shape.rebuild(fit,cfg.data['body']); np.savez(out,V=v,**fit)
print('길이 기준 배율 %.3f, 부위별 굵기(폭/두께):'%unit,{k:'%.2f/%.2f'%tuple(np.exp(logr[[segi[c] for c in cs]].mean((0,1)))) for k,cs in __import__('regions').BODY_PART_KEYS.items() if k[-2:] not in('_l','_r')})

if os.path.exists('gt_body.npz'):
    g=np.load('gt_body.npz')['V']; e=np.linalg.norm(v-g,axis=1)*1000; c=np.array(names)[W.argmax(1)]
    sdist=trimesh.proximity.closest_point(trimesh.Trimesh(g,Fnp,process=False),v[::4])[1]*1000
    leg=np.isin(c,['LeftUpLeg','RightUpLeg','LeftLeg','RightLeg'])[::4]
    print('정답 인체와의 표면 거리(mm): 전체 평균 %.1f / 치마 속 다리 평균 %.1f, 95%% %.1f'%(sdist.mean(),sdist[leg].mean(),np.percentile(sdist[leg],95)))
