"""체형 변형: Anny가 표현하지 못하는 비율(큰 머리, 짧은 다리, 긴 팔 등)을 본 단위 신축으로 맞춘다.

본마다 '축 방향 길이 배율 + 축을 따라 변하는 폭·두께 배율'을 갖고, 스킨 가중치로 섞는다.
compose()는 numpy와 torch 양쪽에서 돌아가서 최적화(s2)와 대시보드의 실시간 미리보기가 같은 식을 쓴다."""
import numpy as np
from common import PARENT
from regions import body_scales
NAMES=list(PARENT); K=4
CHILD={'Hips':'Spine','Spine':'Spine1','Spine1':'Spine2','Spine2':'Neck','Neck':'Head'}
for _s in('Left','Right'): CHILD.update({_s+'Shoulder':_s+'Arm',_s+'Arm':_s+'ForeArm',_s+'ForeArm':_s+'Hand',_s+'UpLeg':_s+'Leg',_s+'Leg':_s+'Foot',_s+'Foot':_s+'ToeBase'})
TERMINAL=('Head','LeftHand','RightHand','LeftToeBase','RightToeBase')

def frames(J,end):
    """본마다 원점, 직교 축 [길이, 폭, 두께], 길이. 두께는 앞뒤(Y), 발은 위아래(Z)."""
    o=np.array([J[n] for n in NAMES]); B=np.zeros((len(NAMES),3,3)); L=np.zeros(len(NAMES))
    for i,n in enumerate(NAMES):
        e=(J[CHILD[n]] if n in CHILD else end[n])-J[n]; L[i]=max(np.linalg.norm(e),1e-4); a=e/L[i]
        ref=np.array([0,0,1.]) if 'Foot' in n or 'Toe' in n else np.array([0,1.,0]); w=ref-a*(a@ref)
        if np.linalg.norm(w)<.15: ref=np.array([0,1.,.3]); w=ref-a*(a@ref)
        w/=np.linalg.norm(w); B[i]=[a,np.cross(w,a),w]
    return o,B,L

def hats(v0,o0,B0,L0):
    """정점의 본 좌표와, 축 위치에 따른 매듭 보간 가중치"""
    q=np.einsum('nci,cki->nck',v0[:,None]-o0[None],B0); t=np.clip(q[...,0]/L0,0,1)*(K-1); k=np.arange(K)
    return q,np.clip(1-np.abs(t[...,None]-k),0,1)

def compose(xp,q,h,W,o1,B1,Ls,logr):
    r=xp.exp(xp.einsum('nck,ckd->ncd',h,logr)); p=xp.stack([q[...,0]*Ls,q[...,1]*r[...,0],q[...,2]*r[...,1]],-1)
    return xp.einsum('nc,nci->ni',W,xp.einsum('nck,cki->nci',p,B1)+o1[None])

def with_user(Ls,logr,body):
    m=body_scales(body,NAMES); lr=logr+np.log(m)[:,None,:]; Ls=Ls.copy()
    for n in TERMINAL: i=NAMES.index(n); Ls[i]*=np.sqrt(m[i].prod())      # 머리·손·발끝은 길이도 함께 바뀐다
    return Ls,lr

def rebuild(fit,body):
    """저장된 자동 맞춤 결과에 수동 배율을 얹어 인체 정점을 다시 만든다"""
    q,h=hats(fit['v0'],fit['o0'],fit['B0'],fit['L0']); Ls,lr=with_user(fit['Ls'],fit['logr'],body)
    return compose(np,q,h,fit['W'],fit['o1'],fit['B1'],Ls,lr)

def apply_user(path,body):
    """body_fit.npz의 V만 수동 배율에 맞게 갱신"""
    f=dict(np.load(path)); f['V']=rebuild(f,body); np.savez(path,**f); return f['V']
