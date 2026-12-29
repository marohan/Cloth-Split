"""공용 유틸: Anny <-> 일반 휴머노이드 리그(Mixamo식 이름) 매핑, 메시 입출력"""
import numpy as np, re

def canon_of_anny(n):
    side = 'Left' if n.endswith('.L') else 'Right' if n.endswith('.R') else ''
    b = n.split('.')[0]
    for pre, c in [('root','Hips'),('pelvis','Hips'),('spine05','Spine'),('spine04','Spine'),('spine03','Spine1'),
                   ('spine02','Spine1'),('spine01','Spine2'),('clavicle','Shoulder'),('shoulder01','Shoulder'),
                   ('upperarm','Arm'),('lowerarm','ForeArm'),('wrist','Hand'),('finger','Hand'),('metacarpal','Hand'),
                   ('upperleg','UpLeg'),('lowerleg','Leg'),('foot','Foot'),('toe','ToeBase'),('neck','Neck'),
                   ('head','Head'),('eye','Head')]:
        if b.startswith(pre):
            return (side + c) if c in ('Shoulder','Arm','ForeArm','Hand','UpLeg','Leg','Foot','ToeBase') else c
    raise KeyError(n)

# 표준 본 -> 그 관절 위치를 대표하는 Anny 본
JOINTS = {'Hips':'root','Spine':'spine05','Spine1':'spine03','Spine2':'spine01','Neck':'neck01','Head':'head'}
for s,l in (('Left','L'),('Right','R')):
    JOINTS.update({s+'Shoulder':'clavicle.'+l, s+'Arm':'upperarm01.'+l, s+'ForeArm':'lowerarm01.'+l, s+'Hand':'wrist.'+l,
                   s+'UpLeg':'upperleg01.'+l, s+'Leg':'lowerleg01.'+l, s+'Foot':'foot.'+l, s+'ToeBase':'toe2-1.'+l})
PARENT = {'Hips':None,'Spine':'Hips','Spine1':'Spine','Spine2':'Spine1','Neck':'Spine2','Head':'Neck'}
for s in ('Left','Right'):
    PARENT.update({s+'Shoulder':'Spine2', s+'Arm':s+'Shoulder', s+'ForeArm':s+'Arm', s+'Hand':s+'ForeArm',
                   s+'UpLeg':'Hips', s+'Leg':s+'UpLeg', s+'Foot':s+'Leg', s+'ToeBase':s+'Foot'})

JA = {'左':'left ','右':'right ','肩':'shoulder','腕':'upperarm','ひじ':'forearm','手首':'hand','足首':'foot','つま先':'toe','ひざ':'calf','足':'thigh',
      '下半身':'pelvis','上半身':'spine','首':'neck','頭':'head'}
SKIP = re.compile(r'twist|roll|(^|[^a-z])ik([^a-z]|$)|pole|target|helper|socket|nub|(^|[._ -])end$|_end_|weapon|corrective|捩|ＩＫ|先$|親|finger|thumb|index|middle|ring|pinky|little|metacarpal|carpal')
REQUIRED = [s+x for s in('Left','Right') for x in('UpLeg','Leg','Foot','Arm','ForeArm','Hand')]

def canon_of_rig(name):
    """본 이름 하나 -> 표준 이름. Mixamo / UE / Unity / VRM / Rigify / 3ds Max Biped / Daz·Genesis / MMD 표기를 처리한다."""
    n = re.sub(r'^.*[:|]', '', name).replace('mixamorig','')
    if n in PARENT: return n
    if any(ord(c)>0x3000 for c in n):
        for j,e in JA.items(): n=n.replace(j,e)
    n = re.sub(r'^(Bip\d*|Bone|CC_Base|DEF|ORG|MCH|J_Bip|ValveBiped\.Bip\d*)[_\- .]+','',n)
    n = re.sub(r'^([lr])(?=[A-Z])',r'\1_',n)                              # Daz: lShldrBend
    k = re.sub(r'(?<=[a-z])(?=[A-Z])','_',n).lower()
    if SKIP.search(k): return None
    side = 'Left' if re.search(r'left|(^|[._\- ])l($|[._\- ])',k) else 'Right' if re.search(r'right|(^|[._\- ])r($|[._\- ])',k) else ''
    k = re.sub(r'left|right|(^|(?<=[._\- ]))[lrc]($|(?=[._\- ]))|[._\- ]','',k)
    if side:
        for p,c in [('upperleg|thigh|upleg','UpLeg'),('lowerleg|calf|shin|knee|^leg','Leg'),('toe|^ball','ToeBase'),('foot|ankle','Foot'),
                    ('lowerarm|forearm|elbow','ForeArm'),('upperarm|^arm|shldr','Arm'),('clavicle|shoulder|collar','Shoulder'),('^hand|wrist','Hand')]:
            if re.search(p,k): return side+c
        return None
    for p,c in [('^(hips?|pelvis)$','Hips'),('^(upperchest|spine0*[23]|chestupper)$','Spine2'),('^(chest|spine0*1|chestlower)$','Spine1'),
                ('^(spine|abdomen|abdomenlower|waist|torso)$','Spine'),('^neck','Neck'),('^head$','Head')]:
        if re.search(p,k): return c
    return None

def map_bones(names,parents,heads,override=None):
    """리그 전체를 보고 {표준 본: 본 번호}를 정한다. 이름으로 못 찾은 팔다리는 뼈대 구조로 추정한다.
    반환: (매핑, {표준 본: 'name'|'structure'|'manual'})"""
    n=len(names); depth=np.zeros(n,int); path=[]
    for i in range(n):
        p=[i]
        while parents[p[-1]]>=0 and len(p)<=n: p.append(parents[p[-1]])
        path.append(p[::-1]); depth[i]=len(p)
    M,how={},{}
    for i in sorted(range(n),key=lambda i:(depth[i],len(names[i]),i)):
        c=canon_of_rig(names[i])
        if c and c not in M: M[c]=i; how[c]='name'
    lack=[c for c in REQUIRED if c not in M]
    if lack:                                                     # 이름이 제각각인 리그: 좌우로 갈라지는 말단 사슬을 찾는다
        leaf=[i for i in range(n) if i not in set(parents)]; mid=np.median([h[0] for h in heads]); H=max(np.ptp(heads[:,2]),1e-6)
        for s,sg in(('Left',1),('Right',-1)):
            sd=[i for i in leaf if (heads[i][0]-mid)*sg>.02*H]; os_=[i for i in leaf if (heads[i][0]-mid)*sg<-.02*H]
            if not sd or not os_: continue
            for kind,key in(('leg',lambda i:heads[i][2]),('arm',lambda i:-abs(heads[i][0]-mid))):
                a,b=min(sd,key=key),min(os_,key=key); ch=[i for i in path[a] if i not in path[b]]
                ch=[i for q,i in enumerate(ch) if q==0 or np.linalg.norm(heads[i]-heads[ch[q-1]])>.01*H]
                want=['UpLeg','Leg','Foot','ToeBase'] if kind=='leg' else ['Arm','ForeArm','Hand']
                if kind=='arm' and len(ch)>=4 and np.linalg.norm(heads[ch[1]]-heads[ch[0]])<.6*np.linalg.norm(heads[ch[2]]-heads[ch[1]]): want=['Shoulder']+want
                for w,i in zip(want,ch):
                    if s+w not in M and len(ch)>=3: M[s+w]=i; how[s+w]='structure'
    arms=[M[c] for c in('LeftArm','RightArm') if c in M]
    if len(arms)==2:
        com=[i for i in path[arms[0]] if i in path[arms[1]]]; top=max(heads[a][2] for a in arms)
        if 'Head' not in M or 'Neck' not in M:                   # 어깨 위쪽 가운데 사슬 = 목, 머리
            mid=(heads[arms[0]][0]+heads[arms[1]][0])/2; w=abs(heads[arms[0]][0]-heads[arms[1]][0])
            up=[i for i in range(n) if heads[i][2]>top-.1*w and abs(heads[i][0]-mid)<.05*w and i not in M.values() and i not in com and not SKIP.search(names[i].lower())]
            if up:
                up=[i for i in path[max(up,key=lambda i:heads[i][2])] if i in up]
                if 'Head' not in M: M['Head']=up[-1]; how['Head']='structure'
                if 'Neck' not in M and up[0]!=M['Head']: M['Neck']=up[0]; how['Neck']='structure'
        if 'Hips' not in M:
            legs=[M[c] for c in('LeftUpLeg','RightUpLeg') if c in M]
            if len(legs)==2:
                q=[i for i in path[legs[0]] if i in path[legs[1]]]
                if q: M['Hips']=q[-1]; how['Hips']='structure'
        for c in('Spine','Spine1','Spine2'):
            if c in M and M[c]==M.get('Hips'): M.pop(c); how.pop(c)      # Rigify의 첫 spine은 골반이다
        exact=[c for c in('Spine','Spine1','Spine2') if c in M]
        ch=[i for i in com if i!=M.get('Hips') and (M.get('Hips') is None or heads[i][2]>heads[M['Hips']][2]+1e-4)]
        if len(exact)<3 and len(ch)>len(exact):                  # 척추는 이름보다 순서로 나누는 쪽이 정확하다
            for c in exact: M.pop(c); how.pop(c)
            for c,q in zip(('Spine','Spine1','Spine2') if len(ch)>2 else ('Spine','Spine2') if len(ch)==2 else ('Spine1',),np.linspace(0,len(ch)-1,min(3,len(ch))).round().astype(int)): M[c]=ch[q]; how[c]='structure'
    for c,b in (override or {}).items():
        if c not in PARENT: raise SystemExit(f'본 매핑 오류: {c}는 표준 본 이름이 아닙니다 (가능: {", ".join(PARENT)})')
        if not b: M.pop(c,None); how.pop(c,None); continue
        if b not in names: raise SystemExit(f'본 매핑 오류: 리그에 "{b}" 본이 없습니다')
        M[c]=names.index(b); how[c]='manual'
    man={}
    for c in [c for c in M if how[c]=='manual']:
        if M[c] in man: raise SystemExit(f'본 매핑 오류: "{names[M[c]]}" 본이 {man[M[c]]}와 {c}에 함께 지정되었습니다')
        man[M[c]]=c
    for c in [c for c in M if how[c]!='manual' and M[c] in man]: M.pop(c); how.pop(c)      # 직접 지정한 본이 우선이고, 밀려난 자동 추정은 비워 다시 묻는다
    return M,how

def rig_info(ob,rig,override=None):
    """매핑·관절 위치·면별 부위를 한 번에 구한다. 표준 본이 아닌 본(손가락, 꼬리, 치마 본 등)은 가장 가까운 표준 조상에 속한다."""
    bs=list(rig.data.bones); names=[b.name for b in bs]; ix={n:i for i,n in enumerate(names)}
    par=np.array([ix[b.parent.name] if b.parent else -1 for b in bs]); M4=np.array(rig.matrix_world); tr=lambda v:np.array(v)@M4[:3,:3].T+M4[:3,3]
    heads=np.array([tr(b.head_local) for b in bs]); tails=np.array([tr(b.tail_local) for b in bs])
    M,how=map_bones(names,par,heads,override); lack=[c for c in REQUIRED if c not in M]
    inv={i:c for c,i in M.items()}; own=[]
    for i in range(len(bs)):
        j=i
        while j>=0 and j not in inv: j=par[j]
        own.append(inv.get(j,'Hips'))
    V,F=get_vf(ob); W=np.zeros((len(V),len(bs))); g2={g.index:ix[g.name] for g in ob.vertex_groups if g.name in ix}
    for v in ob.data.vertices:
        for g in v.groups:
            if g.group in g2: W[v.index,g2[g.group]]=g.weight
    canon=list(PARENT); WC=np.zeros((len(V),len(canon)))
    for i,c in enumerate(own): WC[:,canon.index(c)]+=W[:,i]
    return dict(map={c:names[i] for c,i in M.items()},how=how,lack=lack,J={c:heads[i] for c,i in M.items()},bones=names,parents=par,heads=heads,tails=tails,
                fbone=W[F].sum(1).argmax(1),part=np.array(canon)[WC[F].sum(1).argmax(1)],V=V,F=F)

def need_joints(info):
    if info['lack']: raise SystemExit('본을 찾지 못했습니다: '+', '.join(info['lack'])+'\n대시보드의 "본 연결"에서 지정하거나 --bone LeftArm=본이름 으로 알려 주세요.')

def proxy_groups(W,names,bmap):
    """표준 본 가중치를 실제 리그 본으로 옮긴다. 리그에 없는 표준 본은 부모 쪽으로 합친다."""
    tgt=[]
    for n in names:
        while n is not None and n not in bmap: n=PARENT[n]
        tgt.append(bmap[n] if n else next(iter(bmap.values())))
    u=list(dict.fromkeys(tgt)); R=np.zeros((len(W),len(u)))
    for j,t in enumerate(tgt): R[:,u.index(t)]+=W[:,j]
    return R,u

def load_cfg():
    from params import Config,ConfigError
    try: return Config.load('.')
    except ConfigError as e: raise SystemExit('설정 오류: '+str(e))

def aa2mat(r):
    import torch
    th = (r*r).sum(-1,keepdim=True).add(1e-12).sqrt(); k = r/th; K = torch.zeros(*r.shape[:-1],3,3,dtype=r.dtype)
    K[...,0,1]=-k[...,2];K[...,0,2]=k[...,1];K[...,1,0]=k[...,2];K[...,1,2]=-k[...,0];K[...,2,0]=-k[...,1];K[...,2,1]=k[...,0]
    th=th[...,None]; return torch.eye(3,dtype=r.dtype)+torch.sin(th)*K+(1-torch.cos(th))*K@K

def new_mesh(name, V, F, link=True):
    import bpy
    me = bpy.data.meshes.new(name); me.from_pydata(np.asarray(V).tolist(), [], np.asarray(F).tolist()); me.update()
    o = bpy.data.objects.new(name, me)
    if link: bpy.context.scene.collection.objects.link(o)
    return o

def get_vf(o):
    me=o.data; V=np.empty(len(me.vertices)*3); me.vertices.foreach_get('co',V); V=V.reshape(-1,3)
    me.calc_loop_triangles(); F=np.empty(len(me.loop_triangles)*3,int); me.loop_triangles.foreach_get('vertices',F)
    return V,F.reshape(-1,3)

def set_weights(o, W, names):
    for j,n in enumerate(names):
        g=o.vertex_groups.get(n) or o.vertex_groups.new(name=n)
        for i in np.nonzero(W[:,j]>1e-3)[0]: g.add([int(i)], float(W[i,j]), 'REPLACE')

def get_weights(o, names):
    W=np.zeros((len(o.data.vertices),len(names))); idx={g.index:names.index(g.name) for g in o.vertex_groups if g.name in names}
    for v in o.data.vertices:
        for g in v.groups:
            if g.group in idx: W[v.index,idx[g.group]]=g.weight
    return W/np.maximum(W.sum(1,keepdims=True),1e-9)
