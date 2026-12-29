"""설정의 단일 원천: 모든 조절값의 기본값·범위·설명. 각 단계 스크립트, CLI, 대시보드가 이 표를 함께 쓴다.

작업 폴더의 config.json에는 기본값과 다른 것만 저장한다.
길이 값은 키 170cm 인체 기준이며, 실행할 때 캐릭터 크기(unit)에 맞게 환산된다."""
import json, os, hashlib

class ConfigError(ValueError): pass

GROUPS = [('import','불러오기','import'),('fit','가상 인체 맞춤','fit'),('region','영역 세부','split'),('split','옷감 구분','split'),
          ('trim','다듬기','split'),('mesh','시뮬레이션 메시','sim'),('cloth','옷감 물리','sim'),('anim','테스트 동작','sim')]
STAGE_OF = {g:s for g,_,s in GROUPS}

def _n(key,label,default,lo,hi,step,unit='',help='',adv=False): return dict(key=key,label=label,default=default,min=lo,max=hi,step=step,unit=unit,help=help,adv=adv,type='int' if isinstance(default,int) and not isinstance(default,bool) else 'float')
def _b(key,label,default,help='',adv=False): return dict(key=key,label=label,default=default,help=help,adv=adv,type='bool')
def _c(key,label,default,choices,help='',adv=False): return dict(key=key,label=label,default=default,choices=choices,help=help,adv=adv,type='choice')

PARAMS = [
 _n('import.height_cm','작업 키',0.,0.,400.,1.,'cm','0이면 자동: 키가 120~230cm를 벗어날 때만 160cm로 맞춥니다. 내보낼 때 원래 크기로 되돌립니다.'),
 _n('import.max_edge_cm','저폴리 세분화 기준',2.5,0.,10.,.1,'cm','이보다 긴 모서리를 나눠 경계가 각지지 않게 합니다. 0이면 원본 폴리곤을 유지합니다.'),
 _b('import.auto_orient','정면 자동 정렬',True,'왼팔과 오른팔의 위치로 정면을 찾아 -Y 방향으로 돌립니다.',True),

 _c('fit.proportion','체형 비율 보정','auto',[['auto','자동'],['on','항상'],['off','끄기']],'관절 간 길이와 부위별 굵기를 모델에 맞춥니다. 끄면 실제 사람 비율 안에서만 맞춥니다.'),
 _n('fit.silhouette','실루엣 맞춤 강도',1.,0.,1.,.05,'','부위별 굵기를 모델 표면에 얼마나 맞출지 정합니다. 0이면 관절 길이만 맞춥니다.'),
 _n('fit.ease_mm','옷 두께 여유',10.,0.,40.,1.,'mm','몸에 붙은 옷이 두꺼우면 키웁니다.'),
 _b('fit.refit','2차 피팅',True,'옷감을 찾은 뒤 그 면을 빼고 인체를 다시 맞춥니다.'),
 _n('fit.iterations','최적화 횟수',320,120,1000,20,'회','',True),
 _n('fit.unit','길이 기준 배율',0.,0.,4.,.01,'배','0이면 골격 길이로 자동 계산합니다. 모든 cm·mm 값에 곱해집니다.',True),

 _n('region.waist','하체 시작 높이',.25,-.3,1.,.05,'','0은 골반, 1은 목입니다. 치마가 가슴에서 시작하면 키웁니다.'),
 _n('region.hem','밑단 시작 위치',.0,-.9,.9,.05,'','0은 무릎, 음수는 허벅지 쪽, 양수는 발목 쪽입니다.'),
 _n('region.cuff','소매 끝 시작 위치',.4,0.,.95,.05,'','아래팔에서 0은 팔꿈치, 1은 손목입니다.'),
 _n('region.cape_cm','망토 최소 거리',3.,0.,20.,.5,'cm','등 중심선에서 이만큼 뒤에 있는 면만 망토·등자락으로 봅니다.'),

 _n('split.seed_cm','이격 거리 (씨앗)',4.,.5,20.,.1,'cm','가상 인체에서 이만큼 떨어진 곳을 옷감의 시작점으로 잡습니다. 낮추면 덜 헐렁한 옷도 찾습니다.'),
 _n('split.grow_cm','이격 거리 (확장)',2.4,.2,15.,.1,'cm','씨앗에서 옷감 영역이 번지는 한계입니다. 씨앗 거리보다 작아야 합니다.'),
 _b('split.use_shell','얇은 벽 검사',True,'안쪽이 비어 있는 얇은 벽도 옷감 후보로 봅니다.'),
 _n('split.shell_cm','얇은 벽 두께',3.,.2,10.,.1,'cm','이보다 얇고 뒤가 빈 벽을 옷감 후보로 봅니다.'),
 _b('split.wrap','둘레 완성',True,'옷이 몸을 한 바퀴 두른다고 보고 부위 단면마다 채우거나 버립니다. 망토 영역에는 적용하지 않습니다.'),
 _n('split.wrap_ratio','둘레 완성 기준',.5,.1,.95,.05,'','단면에서 옷감이 이 비율을 넘으면 전체를 옷감으로 봅니다.',True),
 _n('split.ribbon_cm','끈 단면 둘레',26.,0.,60.,1.,'cm','이보다 작은 닫힌 고리는 끈으로 분류합니다. 0이면 끈을 찾지 않습니다.'),
 _b('split.ribbon_complete','끈 모양 완성',True,'끈의 일부만 찾았을 때, 오목하게 꺾인 경계까지 이어서 끈 전체로 봅니다.'),
 _n('split.overlap','여밈 이음 폭',9,0,30,1,'면','겹친 자락 사이의 틈을 옷감으로 잇는 범위입니다.'),

 _n('trim.smooth','경계 매끈하게',12,0,60,1,'회','옷감과 몸의 경계선에서 톱니를 줄입니다.'),
 _n('trim.min_piece_cm2','버릴 조각 크기',90.,0.,1000.,5.,'cm²','이보다 작은 옷감 조각은 몸으로 되돌립니다.'),
 _n('trim.fill_hole_cm2','메울 구멍 크기',180.,0.,2000.,10.,'cm²','옷감 안에 있는 이보다 작은 구멍을 옷감으로 채웁니다.'),
 _n('trim.peel','밑단 테두리 벗기기',5,0,20,1,'겹','밑단과 소매 끝에서 안으로 말린 테두리를 벗겨 냅니다.'),
 _n('trim.clearance_mm','인체 여유',6.,0.,30.,.5,'mm','메운 인체를 옷 겉면보다 이만큼 안쪽에 둡니다.'),
 _n('trim.pin_free_cm','고정 해제 거리',6.,1.,30.,.5,'cm','몸에서 이보다 멀면 완전히 물리에 맡깁니다.'),
 _n('trim.pin_band','고정 띠 폭',7,0,40,1,'면','절단선에서 이만큼 번지며 고정이 풀립니다.'),

 _n('mesh.edge_mm','삼각형 크기',17.,6.,60.,1.,'mm','작을수록 주름이 세밀하지만 느려집니다.'),
 _n('mesh.hem_smooth','밑단 다듬기',25,0,100,1,'회','자유 밑단의 들쭉날쭉함을 줄입니다.'),
 _n('mesh.hem_trim_mm','밑단 잘라내기',8.,0.,40.,1.,'mm','자유 밑단에서 이만큼 잘라 냅니다.'),
 _n('mesh.denoise','잔주름 제거',4,0,40,1,'회','시뮬레이션용 메시에서만 잔주름을 폅니다. 렌더용 옷감은 그대로입니다.'),

 _c('cloth.preset','재질','default',[['default','기본 (겹옷)'],['silk','실크'],['cotton','면'],['denim','데님'],['leather','가죽'],['cape','두꺼운 망토']],'아래 값을 재질에 맞게 채웁니다. 직접 바꾼 값이 우선합니다.'),
 _n('cloth.mass','질량',.35,.01,5.,.01,'kg'),
 _n('cloth.tension','신장 강성',80.,1.,400.,1.,'','클수록 늘어나지 않습니다.'),
 _n('cloth.shear','전단 강성',40.,0.,400.,1.,'','비스듬히 당길 때 버티는 정도입니다.'),
 _n('cloth.bending','굽힘 강성',8.,0.,300.,.05,'','클수록 뻣뻣하고 주름이 큽니다.'),
 _n('cloth.damping','감쇠',8.,0.,50.,.5,'','클수록 출렁임이 빨리 멎습니다.'),
 _n('cloth.bend_damping','굽힘 감쇠',1.5,0.,50.,.1,'','',True),
 _n('cloth.air','공기 저항',1.,0.,10.,.1),
 _n('cloth.gravity','중력 배율',1.,0.,3.,.05,'배'),
 _n('cloth.pin_stiffness','고정 강도',1.,0.,50.,.5,'','',True),
 _n('cloth.quality','계산 품질',14,2,60,1,'단계','클수록 안정적이지만 느려집니다.'),
 _n('cloth.collision_quality','충돌 품질',4,1,20,1,'단계','',True),
 _n('cloth.collision_mm','충돌 거리',4.,.5,30.,.5,'mm','옷감과 인체 사이의 최소 간격입니다. 뚫고 나오면 키웁니다.'),
 _n('cloth.friction','마찰',1.5,0.,30.,.1),
 _b('cloth.self_collision','옷감끼리 충돌',True,'끄면 빨라지지만 겹친 자락이 서로 통과합니다.'),

 _c('anim.mode','동작','walk',[['walk','걷고 돌기'],['idle','제자리 (늘어뜨리기)']]),
 _n('anim.stride','보폭',21.,0.,60.,1.,'°'),
 _n('anim.knee','무릎 굽힘',30.,0.,90.,1.,'°'),
 _n('anim.arm','팔 내리기',24.,-60.,80.,1.,'°','T포즈는 60 안팎이 자연스럽습니다.'),
 _n('anim.cycles','걸음 수',3,0,20,1,'회'),
 _b('anim.spin','마지막에 한 바퀴 돌기',True),
]
SPEC = {p['key']:p for p in PARAMS}
FABRICS = {'default':{},
 'silk':dict(mass=.15,tension=30.,shear=15.,bending=.5,damping=3.,bend_damping=.3),
 'cotton':dict(mass=.3,tension=50.,shear=30.,bending=3.,damping=6.,bend_damping=.8),
 'denim':dict(mass=.8,tension=100.,shear=60.,bending=20.,damping=15.,bend_damping=3.),
 'leather':dict(mass=1.,tension=150.,shear=100.,bending=80.,damping=25.,bend_damping=8.),
 'cape':dict(mass=.6,tension=100.,shear=50.,bending=12.,damping=10.,bend_damping=2.,air=2.)}

# 분리된 부분: 'cloth'(옷감)와 'ribbon'(끈·장식)은 항상 있고, 사용자가 p1, p2… 를 더한다
KINDS = [['cloth','옷감 (몸을 감싸는 천)'],['ribbon','끈·장식 (옷 위에 달린 것)']]
MOTIONS = {'cloth':[['cloth','물리로 움직임'],['fixed','몸에 고정']],'ribbon':[['follow','옷을 따라감'],['cloth','따로 흔들림 (물리)'],['fixed','몸에 고정']]}
PART_PARAMS = ['mass','tension','shear','bending','damping','bend_damping','air']      # 부분마다 다르게 줄 수 있는 cloth.* 값
ATTACH = _n('attach_cm','매다는 길이',4.,.5,40.,.5,'cm','끈의 윗부분을 이만큼 옷이나 몸에 붙여 두고 그 아래를 흔듭니다.')
BUILTIN = {'cloth':dict(name='옷감',color='#f08a3c',kind='cloth',motion='cloth'),'ribbon':dict(name='끈·장식',color='#b98be0',kind='ribbon',motion='follow')}

def check_part(i,p):
    import re, regions as R
    if i not in BUILTIN and not re.fullmatch(r'p[1-9]\d{0,2}',i): raise ConfigError(f'부분 번호는 p1, p2 같은 형식이어야 합니다: {i}')
    if not isinstance(p,dict) or set(p)-{'name','color','kind','motion','preset','params','regions'}: raise ConfigError(f'parts.{i}: 쓸 수 있는 항목은 name, color, kind, motion, preset, params, regions입니다')
    q={**BUILTIN.get(i,dict(name=i,color='#5aa9e6',kind='cloth')),**p}; q.setdefault('motion',MOTIONS.get(q['kind'],[['cloth']])[0][0]); n=q['name']=str(q['name']).strip()
    if not n or len(n)>40: raise ConfigError(f'parts.{i}: 이름은 1~40자여야 합니다')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}',str(q['color'])): raise ConfigError(f'{n}: 색은 #rrggbb 형식이어야 합니다')
    if q['kind'] not in MOTIONS: raise ConfigError(f'{n}: 종류(kind)는 cloth 또는 ribbon이어야 합니다')
    if i in BUILTIN and q['kind']!=BUILTIN[i]['kind']: raise ConfigError(f'{n}: 기본 부분의 종류는 바꿀 수 없습니다')
    ok=[m[0] for m in MOTIONS[q['kind']]]
    if q['motion'] not in ok: raise ConfigError(f'{n}: 움직임(motion)은 {", ".join(ok)} 중 하나여야 합니다')
    if i=='cloth' and (q['motion']!='cloth' or q.get('preset','inherit')!='inherit' or q.get('params') or q.get('regions')): raise ConfigError('기본 옷감의 물리는 cloth.* 조절값으로 바꾸세요')
    q['preset']=q.get('preset','inherit')
    if q['preset']!='inherit' and q['preset'] not in FABRICS: raise ConfigError(f'{n}: 재질(preset)은 inherit, {", ".join(FABRICS)} 중 하나여야 합니다')
    r={}
    for k,v in (q.get('params') or {}).items():
        if k=='attach_cm':
            try: v=float(v)
            except (TypeError,ValueError): raise ConfigError(f'{n}: attach_cm은 숫자여야 합니다')
            if not ATTACH['min']<=v<=ATTACH['max']: raise ConfigError(f'{n}: attach_cm은 {ATTACH["min"]:g}~{ATTACH["max"]:g} 범위여야 합니다 (받은 값: {v:g})')
            r[k]=v
        elif k in PART_PARAMS: r[k]=coerce('cloth.'+k,v)
        else: raise ConfigError(f'{n}: 부분마다 바꿀 수 있는 값은 {", ".join(PART_PARAMS+["attach_cm"])}입니다 (받은 값: {k})')
    q['params']=r; q['regions']=list(q.get('regions') or [])
    for x in q['regions']:
        if x not in R.REGIONS: raise ConfigError(f'{n}: 없는 영역입니다: {x}')
    return q

def coerce(key,v):
    s=SPEC.get(key)
    if s is None:
        import difflib
        near=difflib.get_close_matches(key,SPEC,1)
        raise ConfigError(f'없는 설정입니다: {key}'+(f' (혹시 {near[0]}?)' if near else ''))
    t=s['type']
    if t=='bool':
        if isinstance(v,str):
            if v.lower() in('1','true','on','yes'): return True
            if v.lower() in('0','false','off','no'): return False
            raise ConfigError(f'{key}: true 또는 false여야 합니다 (받은 값: {v})')
        return bool(v)
    if t=='choice':
        c=[x[0] for x in s['choices']]
        if v not in c: raise ConfigError(f'{key}: {", ".join(c)} 중 하나여야 합니다 (받은 값: {v})')
        return v
    try: x=float(v)
    except (TypeError,ValueError): raise ConfigError(f'{key}: 숫자여야 합니다 (받은 값: {v})')
    if not s['min']<=x<=s['max']: raise ConfigError(f'{key}: {s["min"]:g}~{s["max"]:g} 범위여야 합니다 (받은 값: {x:g})')      # NaN도 여기서 걸린다
    return int(round(x)) if t=='int' else x

class Config:
    """params: 바꾼 값만 / regions: 고려할 영역 / body: 부위별 수동 배율 / bone_map: 표준 본 -> 리그 본 / bones: 리그 본 -> 'body'|'region'
    parts: 분리된 부분의 이름·색·종류·움직임·물리. 어느 면이 어느 부분인지는 paint.json과 parts.*.regions가 정한다"""
    EMPTY=dict(params={},regions=['all'],exclude=[],boxes=[],body={},bone_map={},bones={},parts={})
    def __init__(self,data=None,work='.'):
        self.work=work; d=dict(json.loads(json.dumps(self.EMPTY))); d.update(data or {}); self.data=self.validate(d)
    @staticmethod
    def validate(d):
        import regions as R
        bad=set(d)-set(Config.EMPTY)
        if bad: raise ConfigError('config.json에 모르는 항목이 있습니다: '+', '.join(sorted(bad)))
        d['params']={k:coerce(k,v) for k,v in d['params'].items()}
        for f in('regions','exclude'):
            for r in d[f]:
                if r not in R.REGIONS: raise ConfigError(f'없는 영역입니다: {r} (가능: {", ".join(R.REGIONS)})')
        for part,m in d['body'].items():
            if part not in R.BODY_PART_KEYS: raise ConfigError(f'없는 신체 부위입니다: {part} (가능: {", ".join(R.BODY_PART_KEYS)})')
            for a,v in m.items():
                if a not in('width','depth'): raise ConfigError(f'{part}: width 또는 depth만 조절할 수 있습니다')
                if not .3<=float(v)<=3: raise ConfigError(f'{part}.{a}: 0.3~3 범위여야 합니다 (받은 값: {v})')
        for b in d['boxes']:
            if len(b.get('min',()))!=3 or len(b.get('max',()))!=3: raise ConfigError('boxes 항목에는 min과 max가 각각 [x,y,z]로 있어야 합니다')
        for b,v in d['bones'].items():
            if v not in('body','region'): raise ConfigError(f'bones.{b}: body 또는 region이어야 합니다')
        d['parts']={i:check_part(i,p) for i,p in d['parts'].items()}; seen={}
        for i,p in {**BUILTIN,**d['parts']}.items():
            if p['name'] in seen: raise ConfigError(f'같은 이름의 부분이 있습니다: {p["name"]}')
            seen[p['name']]=i
        c=Config.resolve(d['params'])
        if c['split.grow_cm']>=c['split.seed_cm']: raise ConfigError('split.grow_cm(확장)은 split.seed_cm(씨앗)보다 작아야 합니다')
        return d
    @staticmethod
    def resolve(over):
        r={k:s['default'] for k,s in SPEC.items()}
        r.update({'cloth.'+k:v for k,v in FABRICS[over.get('cloth.preset','default')].items()}); r.update(over); return r
    def __getitem__(self,k): return self.resolve(self.data['params'])[k]
    def group(self,g): return {k.split('.',1)[1]:v for k,v in self.resolve(self.data['params']).items() if k.startswith(g+'.')}
    def parts(self):
        """기본 부분까지 채운 전체 목록 [{id,name,color,kind,motion,preset,params,regions}]"""
        p=self.data['parts']; return [{'id':i,**(p.get(i) or check_part(i,{}))} for i in [*BUILTIN,*(k for k in p if k not in BUILTIN)]]
    def part_physics(self,p):
        """부분 하나의 최종 물리 값. preset이 inherit이면 cloth.* 전체 설정에서 출발한다"""
        b=self.group('cloth') if p['preset']=='inherit' else {k:v for k,v in ((k[6:],v) for k,v in self.resolve({'cloth.preset':p['preset']}).items() if k.startswith('cloth.'))}
        return {**{k:b[k] for k in PART_PARAMS},'attach_cm':ATTACH['default'],**p['params']}
    @classmethod
    def load(cls,work='.'):
        p=os.path.join(work,'config.json')
        if not os.path.exists(p): return cls(work=work)
        try: d=json.load(open(p,encoding='utf-8'))
        except json.JSONDecodeError as e: raise ConfigError(f'config.json 형식 오류: {e}')
        return cls(d,work)
    def save(self):
        p=os.path.join(self.work,'config.json'); t=p+'.tmp'
        with open(t,'w',encoding='utf-8') as f: json.dump(self.data,f,ensure_ascii=False,indent=2)
        os.replace(t,p)
    def signature(self,stage):
        """이 단계 결과에 영향을 주는 설정의 지문. 저장된 지문과 다르면 다시 계산해야 한다."""
        d=self.data; r=self.resolve(d['params']); g=[k for k,s in STAGE_OF.items() if s==stage]
        x={k:v for k,v in r.items() if k.split('.')[0] in g}
        if stage=='fit': x['bone_map']=d['bone_map']
        if stage=='import' and d['bone_map']: x['bone_map']=d['bone_map']        # 정면 정렬과 부위 구분이 본 연결에 달려 있다
        if stage=='split':
            x['code']=2                                     # 분리 계산식이 바뀌면 올린다. 이전 결과가 '다시 계산 필요'로 표시된다
            x.update({k:d[k] for k in('regions','exclude','boxes','body','bones')}); p=os.path.join(self.work,'paint.json')
            if any(v['kind']!='cloth' or k!='cloth' for k,v in d['parts'].items()): x['parts']=[[k,v['kind'],v['regions']] for k,v in d['parts'].items() if k!='ribbon' or v['regions']]
            if os.path.exists(p): x['paint']=hashlib.sha1(open(p,'rb').read()).hexdigest()
        if stage=='sim': x['code']=2                        # 물리 계산식이 바뀌면 올린다
        if stage=='sim': x['parts']=[[p['id'],p['motion'],self.part_physics(p) if p['motion']=='cloth' else 0] for p in self.parts() if p['id']!='cloth' and (p['id']!='ribbon' or p['motion']!='follow')]
        return hashlib.sha1(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
