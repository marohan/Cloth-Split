"""고해상도 메시가 시뮬레이션 메시를 따라가게 묶는다. 가장 가까운 면에 묶으면 겹친 천이나 해진 자락에서 이웃한 점이
서로 다른 겹에 묶여 찢어지므로, 옷감의 연결 관계와 겉면 방향까지 맞는 곳에만 묶고 나머지는 이어진 이웃을 따른다."""
import numpy as np, scipy.sparse as sp
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
K=6

def edges(F): return np.unique(np.sort(F[:,[0,1,1,2,2,0]].reshape(-1,2),1),axis=0)
def graph(e,n,w=None): G=sp.coo_matrix((np.ones(len(e)) if w is None else w,(e[:,0],e[:,1])),(n,n)).tocsr(); return G+G.T
def normals(V,F):
    n=np.cross(V[F[:,1]]-V[F[:,0]],V[F[:,2]]-V[F[:,0]]); r=np.zeros_like(V); [np.add.at(r,F[:,i],n) for i in range(3)]; return r/np.maximum(np.linalg.norm(r,axis=1,keepdims=True),1e-12)
def prune(W,k=K):
    """행마다 큰 값 k개만 남기고 합을 1로"""
    W=W.tocsr(); r=np.repeat(np.arange(W.shape[0]),np.diff(W.indptr)); o=np.lexsort((-W.data,r)); st=W.indptr[:-1]; rank=np.arange(len(o))-np.repeat(st,np.diff(W.indptr)); o=o[rank<k]
    W=sp.csr_matrix((W.data[o],(r[o],W.indices[o])),W.shape); s=np.asarray(W.sum(1)).ravel(); return sp.diags(1/np.maximum(s,1e-12))@W
def diffuse(W,G,n,on=None):
    M=sp.diags(1/np.maximum(np.asarray(G.sum(1)).ravel(),1e-12))@G; h=np.full(W.shape[0],.5) if on is None else .5*on; A,B=sp.diags(1-h),sp.diags(h)
    for _ in range(n): W=prune(A@W+B@(M@W),12)
    return W

def rows(V,s,P,H,cand,d):
    """점마다 대표점 s의 이웃 안에서 가까운 점들로 부드러운 가중치를 만든다"""
    n=len(P); good=np.isin(np.repeat(s,cand.shape[1])*n+cand.ravel(),H).reshape(cand.shape); dd=np.where(good,d,np.inf); o=np.argsort(dd,1)[:,:K+1]; dd=np.take_along_axis(dd,o,1); c=np.take_along_axis(cand,o,1)
    fin=np.isfinite(dd); m=np.where(fin,dd,0).max(1)*1.001+1e-9; w=np.where(fin,(1-np.where(fin,dd,0)/m[:,None])**2,0)[:,:K]; c=c[:,:K]; z=w.sum(1)<1e-9; w[z]=0; w[z,0]=1; c[z,0]=s[z]
    return prune(sp.csr_matrix((w.ravel(),(np.repeat(np.arange(len(V)),K),c.ravel())),(len(V),n)))

def cloth(V,F,P,Q,ES):
    """V,F: 고해상도 옷감, P,Q: 시뮬레이션 메시. 반환 (가중치 행렬, 정점별 대표점, 끊긴 자리 [(a,b)], 그 사이 길이)"""
    n=len(P); hn,sn=normals(V,F),normals(P,Q); e=edges(F); ln=np.linalg.norm(V[e[:,0]]-V[e[:,1]],axis=1); G=graph(e,len(V),np.maximum(ln,1e-7))
    A=(graph(edges(Q),n)+sp.eye(n)).astype(bool).astype(np.int32).tocsr(); h=(A@A@A).tocoo(); H=np.unique(h.row.astype(np.int64)*n+h.col); isin=lambda a,b:np.isin(a.astype(np.int64)*n+b,H)|((ln>1.5*ES)&(np.linalg.norm(P[a]-P[b],axis=1)<ln+1.5*ES))      # 성긴 메시의 긴 모서리는 거리로 본다
    d,c=cKDTree(P).query(V,k=min(24,n)); dot=(hn[:,None]*sn[c]).sum(2); j=(d+10*ES*(dot<.35)).argmin(1); r=np.arange(len(V)); s=c[r,j]; x=V-P[s]; hh=np.abs((x*sn[s]).sum(1))
    ok=(dot[r,j]>.35)&(hh<.6*ES)&(d[r,j]<1.3*ES)
    for _ in range(6):                                      # 이웃과 다른 겹에 묶인 점은 푼다
        m=ok[e].all(1); g=isin(s[e[:,0]],s[e[:,1]]); t=np.zeros(len(V)); b=np.zeros(len(V)); [(np.add.at(t,e[m,i],1),np.add.at(b,e[m&g,i],1)) for i in(0,1)]; bad=ok&(t>0)&(b<.5*t)
        if not bad.any(): break
        ok[bad]=0
    m=ok[e].all(1)&isin(s[e[:,0]],s[e[:,1]]); k,l=connected_components(graph(e[m],len(V)),directed=False); hk,hl=connected_components(G,directed=False); size=np.bincount(l,ok); big=np.zeros(hk); np.maximum.at(big,hl,size[l]); ok&=(size[l]>=25)|(size[l]>=big[hl])
    if not ok.any(): ok[:]=1
    D,_,src=dijkstra(G,indices=np.nonzero(ok)[0],min_only=True,return_predecessors=True); lost=~np.isfinite(D); src=np.where(lost|(src<0),r,src); D=np.where(lost,0,D); W=rows(V,s,P,H,c,d); W=W[src]; s=s[src]
    U_=graph(e,len(V)); W=diffuse(W,U_,2); W=prune(diffuse(W,U_,10,(D>0).astype(float)))
    qe=edges(Q); GQ=graph(qe,n,np.linalg.norm(P[qe[:,0]]-P[qe[:,1]],axis=1)); cut=np.zeros(len(e),bool); ci=np.nonzero(~np.isin(s[e[:,0]].astype(np.int64)*n+s[e[:,1]],H))[0]; ps=D[e[ci,0]]+D[e[ci,1]]+ln[ci]; ua,ui=np.unique(s[e[ci,0]],return_inverse=True)
    for j in range(0,len(ua),500):                          # 시뮬레이션 메시 위로 돌아가는 길이 원래보다 훨씬 멀면 끊긴 자리다
        x=np.nonzero((ui>=j)&(ui<j+500))[0]; g=dijkstra(GQ,indices=ua[j:j+500],limit=30*ES); cut[ci[x]]=g[ui[x]-j,s[e[ci[x],1]]]>2*ps[x]+4*ES
    a,b=s[e[cut,0]],s[e[cut,1]]; L=D[e[cut,0]]+D[e[cut,1]]+ln[cut]; o=np.argsort(L); q=np.sort(np.c_[a,b],1)[o]; q,i=np.unique(q,axis=0,return_index=True); print('  이웃을 따르는 점 %.1f%%, 끊긴 자리 후보 %d'%((~ok).mean()*100,len(q)))
    return W,s,q,L[o][i]

def stitch(P,Q,pin,cut,L,ES):
    """단순화하면서 끊긴 자리를 잇는 실. 짧은 것은 모두 잇고, 그래도 고정점과 이어지지 않는 조각은 가장 가까운 자리를 잇는다. 반환 (실, 아직 떨어진 정점)"""
    n=len(P); e=edges(Q); o=np.argsort(L); cut,L=cut[o],L[o]; use=[]; deg=np.zeros(n,int); take=np.zeros(len(L),bool)
    def add(i):
        a,b=cut[i]
        if take[i] or deg[a]>=3 or deg[b]>=3: return
        take[i]=1; deg[a]+=1; deg[b]+=1
    for i in np.nonzero(L<4*ES)[0]: add(i)
    for _ in range(50):
        k,l=connected_components(graph(np.r_[e,cut[take]],n),directed=False); held=np.zeros(k); np.maximum.at(held,l,pin); free=held[l]<.9
        if not free.any() or not len(L): break
        x=np.nonzero((l[cut[:,0]]!=l[cut[:,1]])&(free[cut[:,0]]^free[cut[:,1]])&~take)[0]
        if not len(x): break
        n0=take.sum(); [add(i) for i in x[L[x]<=1.5*L[x[0]]][:40]]
        if take.sum()==n0: take[x[0]]=1
    k,l=connected_components(graph(np.r_[e,cut[take]],n),directed=False); held=np.zeros(k); np.maximum.at(held,l,pin); return cut[take],held[l]<.9

def touching(P,Q,dist,ES):
    """처음부터 맞닿았거나 서로 파고든 면(이웃한 면 제외). 자기 충돌에 넣으면 정지 자세에서도 계속 밀어내 옷이 튄다"""
    from mathutils.bvhtree import BVHTree; from trimesh.triangles import closest_point
    T=P[Q]; C=T.mean(1); r=np.linalg.norm(T-C[:,None],axis=2).max(1); pr=cKDTree(C).query_pairs(2*np.percentile(r,99)+dist,output_type='ndarray'); pr=pr[np.linalg.norm(C[pr[:,0]]-C[pr[:,1]],axis=1)<r[pr[:,0]]+r[pr[:,1]]+dist]
    pr=pr[~(Q[pr[:,0]][:,:,None]==Q[pr[:,1]][:,None,:]).any((1,2))]; bad=np.zeros(len(Q),bool)
    for a,b in(pr.T,pr.T[::-1]):
        for x in(T[a][:,0],T[a][:,1],T[a][:,2],(T[a][:,0]+T[a][:,1])/2,(T[a][:,1]+T[a][:,2])/2,(T[a][:,2]+T[a][:,0])/2,C[a]): m=np.linalg.norm(closest_point(T[b],x)-x,axis=1)<dist; bad[a[m]]=1; bad[b[m]]=1
    t=BVHTree.FromPolygons(P.tolist(),Q.tolist()); ov=np.array([(i,j) for i,j in t.overlap(t) if i<j],int).reshape(-1,2); ov=ov[~(Q[ov[:,0]][:,:,None]==Q[ov[:,1]][:,None,:]).any((1,2))]; bad[ov.ravel()]=1; return bad

def ribbon(V,F,HV,W,U,touch):
    """끈·장식: 옷과 맞닿은 곳의 가중치를 이어받는다. 단단한 장식(주머니, 병, 칼)은 한 덩어리로 움직인다. 반환 (가중치, 덩어리 번호, 단단한지, 옷과 닿은 곳까지의 거리)"""
    e=edges(F); G=graph(e,len(V),np.maximum(np.linalg.norm(V[e[:,0]]-V[e[:,1]],axis=1),1e-7)); k,l=connected_components(G,directed=False); d,i=cKDTree(HV).query(V); seat=d<.012*U; seat|=touch; rigid=np.zeros(k,bool)
    for q in range(k):
        ix=np.nonzero(l==q)[0]
        if not seat[ix].any(): seat[ix[np.argsort(d[ix])[:max(1,len(ix)//10)]]]=1
        x=V[ix]-V[ix].mean(0); ax=np.linalg.svd(x.T@x)[0]; ex=np.sort(np.ptp(x@ax,axis=0)); rigid[q]=ex[2]<.35*U and (ex[0]>.018*U or ex[2]<.05*U)
    D,_,src=dijkstra(G,indices=np.nonzero(seat)[0],min_only=True,return_predecessors=True); R=diffuse(W[i[np.where(src<0,np.arange(len(V)),src)]],graph(e,len(V)),12)
    for q in np.nonzero(rigid)[0]:
        ix=np.nonzero(l==q)[0]; a=ix[touch[ix]]; a=a if len(a) else ix[np.argsort(d[ix])[:max(3,len(ix)//20)]]; m=prune(sp.csr_matrix(W[i[a]].mean(0))); R=sp.diags((l!=q).astype(float))@R+sp.csr_matrix(((l==q).astype(float),(np.arange(len(V)),np.zeros(len(V),int))),(len(V),1))@m
    return prune(R),l,rigid,np.where(np.isfinite(D),D,0)

def strip(V,F,P,Q,own,lab):
    """흔들리는 끈: 자기 띠 가운데 가장 가까운 갈래에 묶는다. own: 끈 정점의 덩어리 번호(-1이면 띠가 없음), lab: 띠 정점의 덩어리 번호"""
    n=len(P); far=10*np.ptp(np.r_[V,P],axis=0).max(); V=np.c_[V,own*far]; P=np.c_[P,lab*far]; P[~np.isin(np.arange(n),Q)]=1e6      # 면이 없는 점은 방향을 정할 수 없어 뺀다
    _,l=connected_components(graph(edges(Q),n),directed=False); d,c=cKDTree(P).query(V,k=min(16,n)); d,c=d.reshape(len(V),-1),c.reshape(len(V),-1); w=(1-d/(d.max(1,keepdims=True)*1.001+1e-9))**2*(l[c]==l[c[:,:1]])
    return prune(diffuse(prune(sp.csr_matrix((w.ravel(),(np.repeat(np.arange(len(V)),c.shape[1]),c.ravel())),(len(V),n))),graph(edges(F),len(V)),3))

# --- Blender ---
def frames(o):
    """시뮬레이션 정점마다 방향: 법선과 기준 이웃. 노드에서 계산하는 것과 같은 식이어야 한다"""
    n=len(o.data.vertices); P=np.empty(n*3); o.data.vertices.foreach_get('co',P); P=P.reshape(-1,3); N=np.empty(n*3,np.float32); o.data.vertex_normals.foreach_get('vector',N); N=N.reshape(-1,3).astype(float)
    f=np.empty(len(o.data.polygons)*3,int); o.data.polygons.foreach_get('vertices',f); e=edges(f.reshape(-1,3)); e=np.r_[e,e[:,::-1]]; v=P[e[:,1]]-P[e[:,0]]; t=v-N[e[:,0]]*(v*N[e[:,0]]).sum(1,keepdims=True); q=np.linalg.norm(t,axis=1)
    od=np.lexsort((-q,e[:,0])); u,i=np.unique(e[od,0],return_index=True); nb=np.arange(n); nb[u]=e[od[i],1]; T=P[nb]-P; T-=N*(T*N).sum(1,keepdims=True); T/=np.maximum(np.linalg.norm(T,axis=1,keepdims=True),1e-12); return P,nb,np.stack([T,np.cross(N,T),N],1)

def tree(name,target,mix):
    import bpy
    g=bpy.data.node_groups.new(name,'GeometryNodeTree'); it=g.interface; it.new_socket('Geometry',in_out='INPUT',socket_type='NodeSocketGeometry'); it.new_socket('Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
    N=lambda t,**k:(lambda n:([setattr(n,a,b) for a,b in k.items()],n)[1])(g.nodes.new(t)); L=g.links.new; I,O=N('NodeGroupInput'),N('NodeGroupOutput'); ob=N('GeometryNodeObjectInfo',transform_space='RELATIVE'); ob.inputs['Object'].default_value=target; pos,nor=N('GeometryNodeInputPosition'),N('GeometryNodeInputNormal')
    def at(name,ty):
        a=N('GeometryNodeInputNamedAttribute',data_type=ty); a.inputs['Name'].default_value=name; return a.outputs['Attribute']
    def vm(op,a,b=None,s=None): n=N('ShaderNodeVectorMath',operation=op); L(a,n.inputs[0]); b is not None and L(b,n.inputs[1]); s is not None and L(s,n.inputs['Scale']); return n.outputs['Value' if op=='DOT_PRODUCT' else 'Vector']
    def smp(f,i): n=N('GeometryNodeSampleIndex',data_type='FLOAT_VECTOR',domain='POINT'); L(ob.outputs['Geometry'],n.inputs['Geometry']); L(f,n.inputs['Value']); L(i,n.inputs['Index']); return n.outputs['Value']
    tot=None; pre=name+'_'
    for k in range(K):
        i,nb,of,w=at(f'{pre}i{k}','INT'),at(f'{pre}n{k}','INT'),at(f'{pre}o{k}','FLOAT_VECTOR'),at(f'{pre}w{k}','FLOAT'); p,nn=smp(pos.outputs[0],i),smp(nor.outputs['Normal'],i); t=vm('SUBTRACT',smp(pos.outputs[0],nb),p); t=vm('NORMALIZE',vm('SUBTRACT',t,vm('SCALE',nn,s=vm('DOT_PRODUCT',t,nn)))); b=vm('CROSS_PRODUCT',nn,t)
        x=N('ShaderNodeSeparateXYZ'); L(of,x.inputs[0]); r=vm('ADD',vm('ADD',vm('SCALE',t,s=x.outputs[0]),vm('SCALE',b,s=x.outputs[1])),vm('ADD',vm('SCALE',nn,s=x.outputs[2]),p)); r=vm('SCALE',r,s=w); tot=r if tot is None else vm('ADD',tot,r)
    a=N('GeometryNodeInputNamedAttribute',data_type='FLOAT'); a.inputs['Name'].default_value=mix; mx=N('ShaderNodeMix',data_type='VECTOR'); L(a.outputs['Attribute'],mx.inputs[0]); L(pos.outputs[0],mx.inputs[4]); L(tot,mx.inputs[5]); sp_=N('GeometryNodeSetPosition'); L(I.outputs['Geometry'],sp_.inputs['Geometry']); L(mx.outputs[1],sp_.inputs['Position']); L(sp_.outputs[0],O.inputs[0]); return g

def bind(o,target,W,mix,name):
    """o의 정점이 target을 따라가게 한다. mix: 따라가는 정도가 담긴 정점 그룹"""
    P,nb,R=frames(target); W=prune(W); n=W.shape[0]; V=np.empty(n*3); o.data.vertices.foreach_get('co',V); V=V.reshape(-1,3); cnt=np.diff(W.indptr); r=np.repeat(np.arange(n),cnt); c=np.arange(W.nnz)-np.repeat(W.indptr[:-1],cnt); ii=np.zeros((n,K),np.int32); ww=np.zeros((n,K),np.float32); ii[r,c]=W.indices; ww[r,c]=W.data
    pre=name+'_'
    for k in range(K):
        i=ii[:,k]; off=np.einsum('nij,nj->ni',R[i],V-P[i]).astype(np.float32)
        for a,ty,key,v in((f'i{k}','INT','value',i),(f'n{k}','INT','value',nb[i].astype(np.int32)),(f'w{k}','FLOAT','value',ww[:,k]),(f'o{k}','FLOAT_VECTOR','vector',off)):
            at=o.data.attributes.new(pre+a,ty,'POINT'); o.data.attributes[at.name].data.foreach_set(key,np.ascontiguousarray(v).ravel())
    m=o.modifiers.new(name,'NODES'); m.node_group=tree(name,target,mix); return m

def outside(o,body,U):
    """물리 메시에 없는 밑단·소매 끝이 몸에 얕게(1.5cm 안팎) 파고들면 겉으로 올린다. 깊은 곳은 잘못된 쪽으로 튀지 않게 그대로 둔다"""
    import bpy
    g=bpy.data.node_groups.new('Outside','GeometryNodeTree'); it=g.interface; it.new_socket('Geometry',in_out='INPUT',socket_type='NodeSocketGeometry'); it.new_socket('Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry'); L=g.links.new; N=g.nodes.new
    I,O,ob,px,sn,no,po,sp_=[N(t) for t in('NodeGroupInput','NodeGroupOutput','GeometryNodeObjectInfo','GeometryNodeProximity','GeometryNodeSampleNearestSurface','GeometryNodeInputNormal','GeometryNodeInputPosition','GeometryNodeSetPosition')]
    ob.transform_space='RELATIVE'; ob.inputs['Object'].default_value=body; px.target_element='FACES'; sn.data_type='FLOAT_VECTOR'; tg=ob.outputs['Geometry']; L(tg,px.inputs[0]); L(tg,sn.inputs[0]); L(no.outputs['Normal'],sn.inputs['Value'])
    def vm(op,a,b=None,s=None):
        n=N('ShaderNodeVectorMath'); n.operation=op; L(a,n.inputs[0]); b is not None and L(b,n.inputs[1])
        if s is not None: (setattr(n.inputs['Scale'],'default_value',s) if isinstance(s,float) else L(s,n.inputs['Scale']))
        return n.outputs['Value' if op=='DOT_PRODUCT' else 'Vector']
    nv=vm('NORMALIZE',sn.outputs['Value']); d=vm('DOT_PRODUCT',vm('SUBTRACT',po.outputs[0],px.outputs['Position']),nv); mr=N('ShaderNodeMapRange'); L(px.outputs['Distance'],mr.inputs['Value'])
    for k,v in(('From Min',.012*U),('From Max',.03*U),('To Min',1.),('To Max',0.)): mr.inputs[k].default_value=v
    c=N('FunctionNodeCompare'); c.data_type='FLOAT'; c.operation='LESS_THAN'; L(d,c.inputs[0]); c.inputs[1].default_value=.001*U; mx=N('ShaderNodeMix'); mx.data_type='VECTOR'; L(mr.outputs[0],mx.inputs[0]); L(po.outputs[0],mx.inputs[4]); L(vm('ADD',px.outputs['Position'],vm('SCALE',nv,s=float(.001*U))),mx.inputs[5])
    L(I.outputs[0],sp_.inputs['Geometry']); L(c.outputs[0],sp_.inputs['Selection']); L(mx.outputs[1],sp_.inputs['Position']); L(sp_.outputs[0],O.inputs[0]); m=o.modifiers.new('Outside','NODES'); m.node_group=g; return m
