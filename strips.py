"""따로 흔들리는 끈·장식용 시뮬레이션 띠. 두께가 있는 끈은 그대로 천 물리에 넣기 어려워서,
매단 곳에서 끝까지 끈을 따라가는 얇은 띠를 만들어 계산하고 원래 메시는 그 띠에 묶는다. 갈래마다 띠가 하나씩 생긴다."""
import numpy as np, scipy.sparse as sp
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

def build(V,F,touch,U,attach,step=.02,top=True):
    """V,F: 끈 메시, touch: 옷이나 몸과 맞닿은 정점, attach: 매다는 길이(m). 반환 (정점, 삼각면, 고정 정도, 원래 끈 정점의 매단 곳까지 거리, 갈래를 꿰매는 실, 끈 정점과 띠 정점이 속한 덩어리 번호)"""
    h=step*U; e=np.unique(np.sort(F[:,[0,1,1,2,2,0]].reshape(-1,2),1),axis=0); ln=np.maximum(np.linalg.norm(V[e[:,0]]-V[e[:,1]],axis=1),1e-7)
    G=sp.coo_matrix((ln,(e[:,0],e[:,1])),(len(V),)*2).tocsr(); G=G+G.T; n,l=connected_components(G,directed=False); D=np.zeros(len(V)); SV,SQ,SP,SE,SL=[],[],[],[],[]; off=0
    ar=np.zeros(len(V)); np.add.at(ar,F.ravel(),np.repeat(np.linalg.norm(np.cross(V[F[:,1]]-V[F[:,0]],V[F[:,2]]-V[F[:,0]]),axis=1)/6,3)); ar+=1e-12
    for c in range(n):
        ix=np.nonzero(l==c)[0]
        if len(ix)<4: continue
        z=V[ix,2]; hang=ix[z>z.max()-max(attach,.012*U)]; a=hang[touch[hang]] if top else ix[touch[ix]]; a=a if len(a) else ix[z>z.max()-.012*U]      # top=False면 맞닿은 곳 전부에 매단다. 옆선이 옷에 붙어 있던 끈도 위쪽만 매단다
        d=dijkstra(G[ix][:,ix],indices=np.searchsorted(ix,a),min_only=True); D[ix]=d; L=d.max()
        if L<1.5*h: continue
        b=np.minimum((d/h).astype(int),int(L/h)); g=G[ix][:,ix].tocoo(); same=b[g.row]==b[g.col]; m,q=connected_components(sp.coo_matrix((np.ones(same.sum()),(g.row[same],g.col[same])),(len(ix),)*2),directed=False)
        nb=np.zeros(m,int); nb[q]=b; par=np.full(m,-1); size=np.bincount(q,ar[ix],m)                       # 거리 구간별 덩어리를 이은 나무(갈래를 구분)
        up=b[g.row]==b[g.col]+1; best={}
        for x,y in zip(q[g.row[up]],q[g.col[up]]): best[(x,y)]=best.get((x,y),0)+1
        for (x,y),w in sorted(best.items(),key=lambda t:t[1]): par[x]=y
        hasch=np.zeros(m,bool); hasch[par[par>=0]]=1; used=np.zeros(m,bool); paths=[]
        for t in sorted(np.nonzero(~hasch)[0],key=lambda t:-nb[t]):
            p=[t]
            while par[p[-1]]>=0: p.append(par[p[-1]])
            new=[i for i in p if not used[i]]
            if paths and len(new)*h<.04*U: continue                                    # 잔가지는 버린다
            used[p]=1; paths.append((p if not paths else p[:len(new)+2])[::-1])      # 곁갈래는 갈라지는 곳부터만 만들어 본줄기에 꿰맨다
        c0=off
        for ip,p in enumerate(paths):
            on=np.isin(q,p); P,dd,w0=V[ix][on],d[on],ar[ix][on]; lo=0 if ip==0 or nb[p[0]]==0 else dd.min(); k=max(int(np.ceil((dd.max()-lo)/h)),2); s=np.linspace(lo,dd.max(),k+1); W=np.exp(-.5*((dd[None]-s[:,None])/(.6*h))**2)*w0+1e-300; W/=W.sum(1,keepdims=True); cen=W@P
            T=np.gradient(cen,axis=0); T/=np.maximum(np.linalg.norm(T,axis=1,keepdims=True),1e-9)
            tip=P[dd>dd.max()-.5*h].mean(0); cen[-1]=cen[-1]+T[-1]*max((tip-cen[-1])@T[-1],0); X=np.zeros((k+1,3)); wd=np.zeros(k+1)
            for i in range(k+1):
                r=P-cen[i]; r=r-np.outer(r@T[i],T[i]); C=(r*W[i][:,None]).T@r; ev,vec=np.linalg.eigh(C); x=vec[:,2]
                if i and x@X[i-1]<0: x=-x
                X[i]=x; wd[i]=1.6*np.sqrt(max(ev[2],1e-12))
            for _ in range(2): X=np.vstack([X[:1],(X[:-2]+2*X[1:-1]+X[2:])/4,X[-1:]]); wd=np.r_[wd[0],(wd[:-2]+2*wd[1:-1]+wd[2:])/4,wd[-1]]
            X-=T*(X*T).sum(1,keepdims=True); X/=np.maximum(np.linalg.norm(X,axis=1,keepdims=True),1e-9); wd=np.maximum(wd,.004*U); nc=int(np.clip(round(2*np.median(wd)/(.02*U))+1,3,9)); t=np.linspace(-1,1,nc)
            SV.append((cen[:,None]+X[:,None]*wd[:,None,None]*t[None,:,None]).reshape(-1,3)); r_=np.arange(k)[:,None]*nc+np.arange(nc-1)[None]; r_=r_.ravel()+off; SQ.append(np.concatenate([np.stack([r_,r_+1,r_+nc+1],1),np.stack([r_,r_+nc+1,r_+nc],1)])); SP.append(np.repeat(np.clip(1-(s-attach)/h,0,1),nc)); SP[-1][:nc]=np.maximum(SP[-1][:nc],lo==0)
            SL.append(np.full(len(SV[-1]),c))
            if lo>0:
                B_=np.concatenate(SV)[c0:off]; r2=SV[-1][:2*nc]; j=cKDTree(B_).query(r2,k=2)[1]; SE+=[(off+a,c0+b) for a in range(2*nc) for b in j[a]]
            off+=(k+1)*nc
    if not SV: return None
    return np.concatenate(SV),np.concatenate(SQ),np.concatenate(SP),D,np.array(SE,int).reshape(-1,2),l,np.concatenate(SL)

def sheet(V,F,hold,U,step=.016):
    """옷에 닿지 않고 늘어진 끝(술 달린 천 포함): 앞뒷면을 합치며 성기게 줄인 얇은 천. hold: 옷에 붙어 있는 정점. 반환은 build와 같다"""
    h=step*U; e=np.unique(np.sort(F[:,[0,1,1,2,2,0]].reshape(-1,2),1),axis=0); ln=np.maximum(np.linalg.norm(V[e[:,0]]-V[e[:,1]],axis=1),1e-7); G=sp.coo_matrix((ln,(e[:,0],e[:,1])),(len(V),)*2).tocsr(); G=G+G.T
    n,l=connected_components(G,directed=False); D=dijkstra(G,indices=np.nonzero(hold)[0],min_only=True); D=np.where(np.isfinite(D),D,0); W=np.c_[V,l*100.*U]; t=cKDTree(W); left=np.ones(len(V),bool); cen=[]
    for i in np.argsort(D,kind='stable'):
        if left[i]: cen.append(i); left[t.query_ball_point(W[i],h)]=0
    c=cKDTree(W[cen]).query(W)[1]; m=len(cen); k=np.bincount(c,minlength=m); X=np.stack([np.bincount(c,V[:,j],m) for j in range(3)],1)/k[:,None]; pin=np.bincount(c,hold,m)>0; lab=l[cen]
    T=c[F]; T=T[(T[:,0]!=T[:,1])&(T[:,1]!=T[:,2])&(T[:,2]!=T[:,0])]; _,u=np.unique(np.sort(T,1),axis=0,return_index=True); T=T[np.sort(u)]
    if not len(T): return None
    ar=np.linalg.norm(np.cross(X[T[:,1]]-X[T[:,0]],X[T[:,2]]-X[T[:,0]]),axis=1)/2; T=T[ar>.06*h*h]; ar=ar[ar>.06*h*h]; use={}; Q=[]
    for f in T[np.argsort(-ar)]:                             # 모서리 하나에 면은 둘까지만, 감긴 방향이 이어지게
        q=[tuple(sorted((f[j],f[(j+1)%3]))) for j in range(3)]
        if all(use.get(x,0)<2 for x in q): Q.append(f); [use.__setitem__(x,use.get(x,0)+1) for x in q]
    if not Q: return None
    from trimesh import Trimesh, repair
    tm=Trimesh(X,np.array(Q),process=False); repair.fix_winding(tm); Q=np.asarray(tm.faces); g=np.sort(c[e],1); g=np.unique(g[g[:,0]!=g[:,1]],axis=0); se=np.array([x for x in g.tolist() if tuple(x) not in use],int).reshape(-1,2)
    return X,Q,pin.astype(float),D,se,l,lab

def push_out(P,free,tm,gap):
    """띠가 옷이나 몸 안쪽에서 시작하면 물리가 튀므로, 겉면에서 gap만큼 떨어뜨린다"""
    import trimesh
    cp,d,t=trimesh.proximity.closest_point(tm,P); N=tm.face_normals[t]; s=((P-cp)*N).sum(1); m=free&(d<.06)&(s<gap); P=P.copy(); P[m]+=N[m]*(gap-s[m])[:,None]; return P
