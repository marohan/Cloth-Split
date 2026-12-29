#!/usr/bin/env python3
"""일체형 의상 자동 분리 + 옷감 물리: 명령줄 도구

  python clothsplit.py ui                                         대시보드 열기
  python clothsplit.py run 모델.glb -o 작업폴더                    전 과정 실행
  python clothsplit.py run 모델.glb --region lower --region cape   하체와 망토만 옷감으로
  python clothsplit.py run 작업폴더 --set split.seed_cm=3          설정을 바꿔 바뀐 단계만 다시 계산
  python clothsplit.py params | regions | bones 작업폴더 | parts 작업폴더 | status 작업폴더 | export 작업폴더 --format glb,fbx"""
import sys, os
ROOT=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,ROOT)
def _env():
    """시스템 파이썬으로 실행해도 프로젝트의 .venv로 넘겨 준다"""
    v=os.path.join(ROOT,'.venv','Scripts','python.exe') if os.name=='nt' else os.path.join(ROOT,'.venv','bin','python')
    if os.path.exists(v) and os.path.abspath(sys.prefix)!=os.path.join(ROOT,'.venv'):
        if os.name=='nt': import subprocess; sys.exit(subprocess.call([v,*sys.argv]))
        os.execv(v,[v,*sys.argv])
if __name__=='__main__': _env()
import argparse, json
from params import Config,ConfigError,PARAMS,GROUPS,FABRICS,BUILTIN,KINDS,MOTIONS,PART_PARAMS,coerce
import regions as RG, pipeline as PL, i18n
from i18n import tr
def runner(w): return PL.Runner(w,lambda s:print(tr(s),flush=True))

DOC_EN="""Cloth Split: separate loose clothing from a one-piece character and simulate it

  python clothsplit.py ui                                         open the dashboard
  python clothsplit.py run model.glb -o folder                    run the whole pipeline
  python clothsplit.py run model.glb --region lower --region cape   only the lower body and cape as cloth
  python clothsplit.py run folder --set split.seed_cm=3           change a setting, recompute only what it affects
  python clothsplit.py params | regions | bones FOLDER | parts FOLDER | status FOLDER | export FOLDER --format glb,fbx"""

def kv(x,what):
    if '=' not in x: raise ConfigError(f'{what}은(는) 이름=값 형식이어야 합니다: {x}')
    return x.split('=',1)

def apply_args(cfg,a):
    d=cfg.data
    if a.config: d.update(json.load(open(a.config,encoding='utf-8')))
    if a.region: d['regions']=[r for x in a.region for r in x.split(',')]
    if a.exclude: d['exclude']=[r for x in a.exclude for r in x.split(',')]
    for x in a.set or []: k,v=kv(x,'--set'); d['params'][k]=coerce(k,v)
    for x in a.box or []:
        n=[float(q) for q in x.split(',')]
        if len(n)!=6: raise ConfigError('--box는 x0,y0,z0,x1,y1,z1 여섯 값이어야 합니다')
        d['boxes'].append({'min':n[:3],'max':n[3:]})
        if not a.region and d['regions']==['all']: d['regions']=[]
    for x in a.body or []:
        k,v=kv(x,'--body'); part,_,ax=k.partition('.')
        try: d['body'].setdefault(part,{}).update({ax:float(v)} if ax else {'width':float(v),'depth':float(v)})
        except ValueError: raise ConfigError(f'--body {k}: 숫자여야 합니다 (받은 값: {v})')
    for x in a.bone or []: k,v=kv(x,'--bone'); d['bone_map'][k]=v
    for x in a.bone_role or []: k,v=x.rsplit('=',1) if '=' in x else (x,'body'); d['bones'][k]=v
    for x in a.part or []:
        n,_,o=x.partition(':'); n=n.strip(); P=d.setdefault('parts',{}); i=next((i for i in[*BUILTIN,*P] if n==i or n=={**BUILTIN.get(i,{}),**P.get(i,{})}.get('name')),None)
        if i is None: i=next(f'p{k}' for k in range(1,1000) if f'p{k}' not in P); P[i]={'name':n,'color':['#5aa9e6','#e6c65a','#e66a8a','#6fd08c','#8c9bf0','#e08fd0'][(int(i[1:])-1)%6]}
        q=P.setdefault(i,{})
        for y in filter(None,o.split(',')):
            k,v=kv(y,'--part'); k=k.strip()
            if k in('kind','motion','preset','color','name'):
                if k=='kind' and v!=q.get('kind','cloth'): q.pop('motion',None)
                q[k]=v
            elif k=='regions': q[k]=[r for r in v.split('+') if r]
            else: q.setdefault('params',{})[k]=v
    gone=[]
    for x in a.remove_part or []:
        i=next((i for i,p in d['parts'].items() if x in(i,p.get('name'))),None)
        if i is None or i in BUILTIN: raise ConfigError('지울 부분이 없습니다: '+x)
        gone.append((i,d['parts'].pop(i).get('kind','cloth')))
    cfg.data=Config.validate(d); cfg.save(); p=os.path.join(cfg.work,'paint.json'); pt=PL.read_json(p) if gone else None
    if pt:                                                  # 지운 부분에 칠해 둔 곳은 같은 종류의 기본 부분으로 합친다
        for i,k in gone:
            f=pt.get('parts',{}).pop(i,[]); b=pt if k=='cloth' else pt.setdefault('parts',{}); b[k]=sorted({*b.get(k,[]),*f})
        PL.write_json(p,pt)

def cmd_run(a):
    p=os.path.abspath(a.model); model=None
    if os.path.isdir(p): work=p
    else:
        if not os.path.exists(p): raise ConfigError('파일이 없습니다: '+p)
        model=p; work=os.path.abspath(a.out or os.path.join('projects',os.path.splitext(os.path.basename(p))[0].strip()))
    os.makedirs(work,exist_ok=True)
    if model: PL.set_source(work,model)
    elif not PL.source_of(work): raise ConfigError('작업 폴더에 불러온 모델이 없습니다: '+work)
    apply_args(Config.load(work),a); r=runner(work); r.run(a.until,a.force)
    if a.export: r.export(a.export.split(','))
    print(tr('작업 폴더: '+work))

def cmd_params(a):
    for g,l,s in GROUPS:
        print('\n'+tr(f'[{l}]  바꾸면 "{PL.LABEL[s]}"부터 다시 계산'))
        for p in PARAMS:
            if p['key'].startswith(g+'.'):
                rng='/'.join(c[0] for c in p['choices']) if p['type']=='choice' else 'true/false' if p['type']=='bool' else f"{p['min']:g}~{p['max']:g}{tr('단위:'+p['unit']).replace('단위:','') if p['unit'] else ''}"
                d=p['default']; print(f"  {p['key']:<26}{str(d).lower() if isinstance(d,bool) else d if isinstance(d,str) else f'{d:g}':<9}{rng:<16}{tr(p['label'])}. {tr(p['help'])}")

def cmd_bones(a):
    import numpy as np
    p=os.path.join(a.dir,'mesh.npz')
    if not os.path.exists(p): raise ConfigError('먼저 모델을 불러오세요: run --until import')
    m=np.load(p); mp=dict(zip(m['jnames'],zip(m['jbones'],m['jhow']))); from common import PARENT
    for c in PARENT: b,h=mp.get(c,(tr('(없음)'),'')); print(f"  {c:<14}{b:<34}{tr({'name':'이름','structure':'구조로 추정','manual':'직접 지정'}.get(str(h),''))}")
    n=np.bincount(m['fbone'],minlength=len(m['bones'])); used=set(m['jbones']); print(tr('\n표준 부위가 아닌 본 (면 수): --bone-role 이름=body 로 신체로 고정할 수 있습니다'))
    for i in np.argsort(-n):
        if n[i]>20 and m['bones'][i] not in used: print(f"  {m['bones'][i]:<34}{n[i]}")

def cmd_parts(a):
    c=Config.load(a.dir); n={}; p=os.path.join(a.dir,'split.npz')
    if os.path.exists(p):
        import numpy as np
        z=np.load(p)
        if 'pid' in z: n={str(i):int((z['pid']==k).sum()) for k,i in enumerate(z['ids'])}
    for q in c.parts():
        m=dict(MOTIONS[q['kind']])[q['motion']]; print(f"  {q['id']:<8}{tr(q['name']) if q['name']==BUILTIN.get(q['id'],{}).get('name') else q['name']}  [{q['kind']}] {tr(m)}"+(', '+tr(f"{n[q['id']]}면") if q['id'] in n else '')+(', '+tr('영역')+' '+'+'.join(q['regions']) if q['regions'] else ''))
        if q['motion']=='cloth': print('          '+' '.join(f'{k}={v:g}' for k,v in c.part_physics(q).items() if k!='attach_cm' or q['kind']=='ribbon'))

def main():
    v=[a for i,a in enumerate(sys.argv) if sys.argv[i-1]=='--lang' or a.startswith('--lang=')]; i18n.set_lang('en' if v and v[-1].endswith('en') else 'ko' if v else i18n.detect())
    ap=argparse.ArgumentParser(description=__doc__ if i18n.LANG=='ko' else DOC_EN,formatter_class=argparse.RawDescriptionHelpFormatter); sb=ap.add_subparsers(dest='cmd',required=True)
    r=sb.add_parser('run',help='모델 또는 작업 폴더로 파이프라인 실행'); r.add_argument('model',help='모델 파일(.glb .gltf .fbx .blend) 또는 기존 작업 폴더'); r.add_argument('-o','--out',help='작업 폴더 (기본: projects/모델이름)')
    r.add_argument('--region',action='append',metavar='이름',help='옷감으로 고려할 영역. 여러 번 쓰거나 쉼표로 구분: '+', '.join(RG.REGIONS)); r.add_argument('--exclude',action='append',metavar='이름',help='고려 영역에서 뺄 영역')
    r.add_argument('--box',action='append',metavar='x0,y0,z0,x1,y1,z1',help='고려할 상자 영역. 키에 대한 비율이며 x·y는 골반 중심이 0, z는 바닥이 0'); r.add_argument('--set',action='append',metavar='이름=값',help='조절값 (목록: params)')
    r.add_argument('--body',action='append',metavar='부위=배율',help='가상 인체 부위 굵기. 예: thigh=1.2, chest.depth=0.9, calf_l=1.1 (부위: '+', '.join(k for k,_,_ in RG.BODY_PARTS)+')')
    r.add_argument('--bone',action='append',metavar='표준본=리그본',help='본 연결 직접 지정. 예: LeftArm=arm_L_01'); r.add_argument('--bone-role',action='append',metavar='본=body|region',help='본과 그 아래를 신체로 고정하거나 고려 영역에 추가. 예: tail_01=body')
    r.add_argument('--part',action='append',metavar='이름:항목=값,…',help='분리된 부분을 만들거나 고친다. 항목: kind=cloth|ribbon, motion=cloth|follow|fixed, preset='+'|'.join(FABRICS)+', regions=영역+영역, '+', '.join(PART_PARAMS)+', attach_cm. 예: --part "소매:preset=silk,regions=sleeve_l+sleeve_r" --part "ribbon:motion=cloth"'); r.add_argument('--remove-part',action='append',metavar='이름',help='만든 부분을 지운다. 칠한 곳은 기본 부분으로 합쳐진다')
    r.add_argument('--config',help='설정 JSON 파일을 먼저 적용'); r.add_argument('--until',choices=PL.STAGES,default='sim',help='이 단계까지만 실행'); r.add_argument('--force',action='store_true',help='바뀌지 않은 단계도 다시 계산'); r.add_argument('--export',metavar='glb,fbx,abc',help='끝난 뒤 내보내기'); r.set_defaults(f=cmd_run)
    x=sb.add_parser('export',help='결과 내보내기'); x.add_argument('dir'); x.add_argument('--format',default='glb',help='glb,fbx,abc'); x.set_defaults(f=lambda a:runner(a.dir).export(a.format.split(',')))
    x=sb.add_parser('status',help='단계별 상태'); x.add_argument('dir'); x.set_defaults(f=lambda a:[print(f"  {tr(PL.LABEL[k]):<14}{tr({'done':'완료','stale':'다시 계산 필요','missing':'아직 안 함'}[v])}") for k,v in PL.status(a.dir).items()])
    sb.add_parser('params',help='모든 조절값과 기본값').set_defaults(f=cmd_params)
    sb.add_parser('regions',help='영역 이름').set_defaults(f=lambda a:[print(f'  {k:<10}{tr(v)}') for k,v in RG.REGIONS.items()])
    x=sb.add_parser('parts',help='분리된 부분과 물리 값'); x.add_argument('dir'); x.set_defaults(f=cmd_parts)
    x=sb.add_parser('bones',help='본 연결 상태'); x.add_argument('dir'); x.set_defaults(f=cmd_bones)
    u=sb.add_parser('ui',help='대시보드 실행'); u.add_argument('--port',type=int,default=8765); u.add_argument('--projects',default=os.path.join(ROOT,'projects'),help='작업 폴더를 모아 둘 위치'); u.add_argument('--no-open',action='store_true',help='브라우저를 자동으로 열지 않음'); u.set_defaults(f=lambda a:__import__('server').serve(a.projects,a.port,not a.no_open))
    for p in(ap,*sb.choices.values()):
        p.add_argument('--lang',choices=['ko','en'],help='표시 언어 / display language')
        for x in(*p._actions,*sb._choices_actions): x.help=tr(x.help) if x.help!='표시 언어 / display language' else x.help
    a=ap.parse_args()
    try: a.f(a)
    except (ConfigError,PL.StageError) as e: sys.exit(tr('오류: '+str(e)))
    except KeyboardInterrupt: sys.exit(tr('중단했습니다'))
if __name__=='__main__': main()
