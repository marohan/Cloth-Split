"""옷감 후보로 볼 영역을 정한다. numpy만 쓰므로 대시보드 서버에서 바로 미리보기할 수 있다.

영역은 골격을 기준으로 정의해서 체형이 달라도 같은 이름이 같은 부위를 가리킨다."""
import json, os, numpy as np

REGIONS = {'all':'전체','upper':'상체','lower':'하체 (치마·바지)','hem':'밑단 (무릎 아래)','sleeve_l':'왼소매','sleeve_r':'오른소매',
           'cuff_l':'왼소매 끝','cuff_r':'오른소매 끝','cape':'망토·등자락','collar':'목·칼라'}
SHEET = {'cape'}                 # 몸을 두르지 않고 늘어지는 영역: 둘레 완성을 적용하지 않는다
# 수동 체형 조절에 쓰는 부위 -> 표준 본
BODY_PARTS = [('head','머리',['Head']),('neck','목',['Neck']),('chest','가슴',['Spine1','Spine2']),('waist','허리',['Spine']),('hips','골반',['Hips']),
              ('shoulder','어깨',['*Shoulder']),('upperarm','위팔',['*Arm']),('forearm','아래팔',['*ForeArm']),('hand','손',['*Hand']),
              ('thigh','허벅지',['*UpLeg']),('calf','종아리',['*Leg']),('foot','발',['*Foot','*ToeBase'])]
def _expand(c,side=None): return [s+c[1:] for s in((side,) if side else('Left','Right'))] if c[0]=='*' else [c]
BODY_PART_KEYS = {k:sum((_expand(c) for c in cs),[]) for k,_,cs in BODY_PARTS}
for _k,_,_cs in BODY_PARTS:      # 좌우를 따로 조절하고 싶을 때: calf_l, calf_r
    if _cs[0][0]=='*':
        for _s,_n in(('l','Left'),('r','Right')): BODY_PART_KEYS[f'{_k}_{_s}']=sum((_expand(c,_n) for c in _cs),[])

def body_scales(body,names):
    """부위별 배율 -> (본 수, 2) 배열 [폭, 두께]. 좌우 공통값에 한쪽 전용값을 곱한다."""
    m=np.ones((len(names),2)); ix={n:i for i,n in enumerate(names)}
    for part,v in body.items():
        for c in BODY_PART_KEYS[part]:
            if c in ix: m[ix[c]]*=[float(v.get('width',1)),float(v.get('depth',1))]
    return m

def load_paint(work,nf,parts=()):
    """칠한 표시. region/cloth/body/ribbon은 면 마스크, code는 면마다 0 없음, 1 영역, 2 신체, 3+i = parts[i]"""
    p=os.path.join(work,'paint.json'); r={k:np.zeros(nf,bool) for k in('region','cloth','body','ribbon')}; code=r['code']=np.zeros(nf,np.uint8)
    if os.path.exists(p):
        d=json.load(open(p))
        if d.get('faces')==nf:           # 다른 메시에 칠한 표시는 쓰지 않는다
            code[np.asarray(d.get('region',[]),int)]=1; m={'cloth':d.get('cloth',[]),**d.get('parts',{})}
            for i,q in enumerate(parts): x=np.asarray(m.get(q['id'],[]),int); code[x]=3+i; r[q['kind']][x]=1
            code[np.asarray(d.get('body',[]),int)]=2; r['region'],r['body']=code==1,code==2
            for k in('cloth','ribbon'): r[k]&=~r['body']
    return r

def compute(C,part,J,cfg,unit,fbone=None,bone_names=(),bone_parents=(),paint=None):
    """면 중심 C, 면별 표준 부위 part, 관절 J -> 영역 마스크들.
    반환: use(고려할 면), sheet(둘레 완성을 뺄 면), force_cloth, force_ribbon, force_body, each(영역별 마스크)"""
    p=cfg.group('region'); part=np.asarray(part).astype(str); z=C[:,2]; hip=(J['LeftUpLeg']+J['RightUpLeg'])/2; neck=J.get('Neck',(J['LeftArm']+J['RightArm'])/2)
    arm={s:np.isin(part,[s+'Arm',s+'ForeArm',s+'Hand']) for s in('Left','Right')}; anyarm=arm['Left']|arm['Right']; head=part=='Head'
    waist=hip[2]+(neck[2]-hip[2])*p['waist']; leg=np.char.find(part,'Leg')>=0; leg|=np.char.find(part,'Foot')>=0; leg|=np.char.find(part,'Toe')>=0
    m={'all':np.ones(len(C),bool)}
    m['lower']=~anyarm&~head&(leg|(z<waist))&(z<max(waist,hip[2])); m['upper']=~m['lower']&~head
    a,b=p['hem'],(J['LeftLeg']+J['RightLeg'])/2; f=(J['LeftFoot']+J['RightFoot'])/2
    m['hem']=m['lower']&(z<(b[2]+(hip[2]-b[2])*-a if a<0 else b[2]+(f[2]-b[2])*a))
    for s,k in(('Left','l'),('Right','r')):
        e,h=J[s+'ForeArm'],J[s+'Hand']; d=h-e; t=(C-e)@d/max(d@d,1e-9)
        m['sleeve_'+k]=arm[s]; m['cuff_'+k]=arm[s]&(part!=s+'Arm')&(t>p['cuff'])
    d=neck-hip; t=np.clip((z-hip[2])/max(d[2],1e-6),0,1); back=C[:,1]-(hip[1]+d[1]*t)          # 정면은 -Y
    m['cape']=(back>p['cape_cm']*.01*unit)&~anyarm&~head&(z<neck[2]+.06*unit)
    m['collar']=(part=='Neck')|(~anyarm&~head&(z>neck[2]-.05*unit))
    use=np.zeros(len(C),bool); wrap=np.zeros(len(C),bool); sheet=np.zeros(len(C),bool)
    for r in cfg.data['regions']:
        use|=m[r]
        if r in SHEET: sheet|=m[r]
        else: wrap|=m[r]
    H=max(np.ptp(z),1e-6); box=np.zeros(len(C),bool)
    for bx in cfg.data['boxes']:                                 # 키에 대한 비율 좌표: x·y는 중심 0, z는 바닥 0
        q=np.stack([(C[:,0]-hip[0])/H,(C[:,1]-hip[1])/H,(z-z.min())/H],1); box|=((q>=np.array(bx['min']))&(q<=np.array(bx['max']))).all(1)
    fb=np.zeros(len(C),bool); free=box.copy()
    if fbone is not None and cfg.data['bones']:
        idx={n:i for i,n in enumerate(bone_names)}; own={idx[n]:v for n,v in cfg.data['bones'].items() if n in idx}; res=[None]*len(bone_names)
        for i in range(len(bone_names)):                          # 가장 가까운 조상의 지정을 물려받는다
            j=i
            while j>=0 and j not in own: j=int(bone_parents[j])
            res[i]=own.get(j)
        res=np.array([r or '' for r in res]); fb|=res[fbone]=='body'; free|=res[fbone]=='region'
    fc=np.zeros(len(C),bool); fr=fc.copy()
    if paint: fb&=~(paint['cloth']|paint['ribbon']); free|=paint['region']; fc|=paint['cloth']; fr|=paint['ribbon']; fb|=paint['body']      # 직접 칠한 것이 본 지정보다 우선한다
    for r in cfg.data['exclude']: use&=~m[r]; wrap&=~m[r]
    use=(use|free|fc|fr)&~fb; fc&=~fb
    return dict(use=use,sheet=(sheet|free)&~wrap&use,force_cloth=fc,force_ribbon=fr,force_body=fb,each=m)
