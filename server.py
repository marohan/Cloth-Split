"""대시보드 서버. 표준 라이브러리만 쓰고 이 컴퓨터(127.0.0.1)에서만 접속을 받는다."""
import os, re, json, threading, time, webbrowser, shutil, struct, numpy as np
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, unquote, parse_qs
import params as PR, regions as RG, pipeline as PL, shape
from params import Config, ConfigError
from i18n import tr
WEB=os.path.join(PL.ROOT,'web'); MIME={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json; charset=utf-8'}
NAME=re.compile(r'[\w][\w \-.]{0,79}'); MAXUP=1<<30

def pack(**a):
    """[헤더 길이 u32][JSON 헤더][4바이트 정렬된 배열들]. 문자열·숫자는 헤더에 그대로 넣는다"""
    h,b,o={},[],0
    for k,v in a.items():
        if isinstance(v,np.ndarray):
            v=np.ascontiguousarray(v); d=v.tobytes(); h[k]={'t':v.dtype.name,'s':list(v.shape),'o':o}; d+=b'\0'*(-len(d)%4); b.append(d); o+=len(d)
        else: h[k]={'v':v}
    j=json.dumps(h,ensure_ascii=False).encode(); j+=b' '*(-len(j)%4); return struct.pack('<I',len(j))+j+b''.join(b)

class Job:
    def __init__(self,work,fn): self.log=[]; self.error=None; self.running=True; self.t=time.time(); self.r=PL.Runner(work,self.log.append); threading.Thread(target=self.go,args=(fn,),daemon=True).start()
    def go(self,fn):
        try: fn(self.r)
        except PL.Cancelled: self.error='중단했습니다'
        except Exception as e: self.error=str(e) or type(e).__name__
        self.running=False
    def info(self,since): return dict(running=self.running,error=self.error,stage=self.r.stage,sec=round(time.time()-self.t),n=len(self.log),log=self.log[since:])

class App:
    def __init__(self,root): self.root=os.path.abspath(root); os.makedirs(self.root,exist_ok=True); self.jobs={}; self.lock=threading.Lock()
    def work(self,name):
        if not NAME.fullmatch(name) or '..' in name: raise ConfigError('작업 이름에는 글자, 숫자, 공백, - _ . 만 쓸 수 있습니다')
        return os.path.join(self.root,name)
    def existing(self,name):
        w=self.work(name)
        if not os.path.exists(os.path.join(w,'source.json')): raise FileNotFoundError(name)
        return w
    def start(self,work,fn):
        with self.lock:
            if any(j.running for j in self.jobs.values()): raise ConfigError('다른 작업이 실행 중입니다. 끝난 뒤 다시 시도하세요.')
            self.jobs[work]=Job(work,fn)

def npz(work,f):
    p=os.path.join(work,f)
    if not os.path.exists(p): raise FileNotFoundError(f)
    return np.load(p)
def joints(m): return {str(n):p for n,p in zip(m['jnames'],m['joints'])}
def unit_of(work,m):
    p=os.path.join(work,'body_fit.npz'); return float(np.load(p)['unit']) if os.path.exists(p) else float(np.ptp(m['V'][:,2]))/1.7

def state(app,name,since=0):
    w=app.existing(name); r=dict(name=name,config=None,config_error=None,stages=None,job=None,reports={k:PL.read_json(os.path.join(w,f'report_{k}.json')) for k in('split','sim')})
    try: c=Config.load(w); r['config']=c.data; r['stages']=PL.status(w,c)
    except ConfigError as e: r['config_error']=str(e); r['config']=Config().data; r['stages']={s:'missing' for s in PL.STAGES}
    j=app.jobs.get(w); r['job']=j.info(since) if j else None
    r['versions']={k:os.path.getmtime(os.path.join(w,f)) if os.path.exists(os.path.join(w,f)) else 0 for k,f in(('mesh','mesh.npz'),('body','body_fit.npz'),('split','split.npz'),('sim','sim_view.npz'))}
    e=os.path.join(w,'export'); r['exports']=sorted([f,os.path.getsize(os.path.join(e,f))] for f in os.listdir(e)) if os.path.isdir(e) else []
    return r

def mesh(work):
    m=npz(work,'mesh.npz'); used=set(m['jbones'].tolist()); n=np.bincount(m['fbone'],minlength=len(m['bones'])); from common import SKIP
    if len(m['lack'])==0:                                      # 손가락 등을 뺀, 옷·꼬리·장식일 수 있는 본
        extra=[[str(b),int(n[i])] for i,b in enumerate(m['bones']) if n[i]>20 and str(b) not in used and not SKIP.search(str(b).lower())]
    else: extra=[]
    return pack(V=m['V'].astype(np.float32),F=m['F'].astype(np.uint32),color=m['color'],heads=m['heads'].astype(np.float32),tails=m['tails'].astype(np.float32),bones=m['bones'].tolist(),jnames=m['jnames'].tolist(),jbones=m['jbones'].tolist(),jhow=m['jhow'].tolist(),lack=m['lack'].tolist(),extra=extra)
def region(work,cfg):
    m=npz(work,'mesh.npz')
    if len(m['lack']): raise ConfigError('본 연결을 먼저 마쳐야 영역을 볼 수 있습니다')
    V,F=m['V'].astype(float),m['F']; p=RG.load_paint(work,len(F),cfg.parts()); r=RG.compute(V[F].mean(1),m['part'],joints(m),cfg,unit_of(work,m),m['fbone'],m['bones'].tolist(),m['parents'],p)
    c=np.zeros(len(F),np.uint8); c[r['use']]=1; c[r['force_cloth']]=2; c[r['force_ribbon']]=2; c[r['force_body']]=3; return pack(cls=c)
def paint(work,cfg):
    P=cfg.parts(); return pack(code=RG.load_paint(work,len(npz(work,'mesh.npz')['F']),P)['code'],ids=[q['id'] for q in P])          # 0 없음, 1 영역, 2 신체, 3+i = ids[i]
def body(work,cfg): f=npz(work,'body_fit.npz'); return pack(V=shape.rebuild(f,cfg.data['body']).astype(np.float32),F=f['F'].astype(np.uint32),unit=float(f['unit']),styl=bool(f['styl']))
def split(work):
    s=npz(work,'split.npz'); v=npz(work,'split_view.npz'); k=np.zeros(len(s['cloth']),np.uint8); k[s['kept']]=1; k[s['ribbon']]=3; k[s['cloth']]=2      # 0 삭제, 1 신체, 2 옷감, 3 끈
    pid=s['pid'] if 'pid' in s else np.where(k==2,0,np.where(k==3,1,255)).astype(np.uint8); ids=s['ids'].tolist() if 'ids' in s else ['cloth','ribbon']
    return pack(kind=k,part=pid,ids=ids,dist=(s['ds']/float(s['unit'])*100).astype(np.float32),pin=v['pin'].astype(np.float32),PV=v['BV2'].astype(np.float32),PF=s['BF'][s['proxy']].astype(np.uint32))
def sim(work): s=npz(work,'sim_view.npz'); return pack(q=s['q'],lo=s['lo'].astype(np.float32),hi=s['hi'].astype(np.float32),F=s['F'],color=s['color'],kind=s['kind'],names=s['names'].tolist(),part=s['part'] if 'part' in s else np.array([0,255,255,1],np.uint8)[s['kind']],ids=s['ids'].tolist() if 'ids' in s else ['cloth','ribbon'])
def schema(): return dict(params=PR.PARAMS,part=dict(kinds=PR.KINDS,motions=PR.MOTIONS,params=PR.PART_PARAMS,attach=PR.ATTACH,builtin=PR.BUILTIN),groups=PR.GROUPS,fabrics=PR.FABRICS,regions=RG.REGIONS,parts=[[k,l] for k,l,_ in RG.BODY_PARTS],stages=[[s,PL.LABEL[s]] for s in PL.STAGES],canon=list(shape.PARENT))

def handler(app,port):
    hosts={f'127.0.0.1:{port}',f'localhost:{port}'}
    class H(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def log_message(self,*a): pass
        def out(self,b,ct='application/json; charset=utf-8',code=200,**h):
            if not isinstance(b,(bytes,bytearray)): b=json.dumps(b,ensure_ascii=False).encode()
            self.send_response(code); self.send_header('Content-Type',ct); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'")
            for k,v in h.items(): self.send_header(k.replace('_','-'),v)
            self.end_headers(); self.wfile.write(b)
        def body(self,limit=64<<20):
            n=int(self.headers.get('Content-Length') or 0)
            if n>limit: raise ConfigError('보낸 자료가 너무 큽니다')
            return json.loads(self.rfile.read(n) or b'{}')
        def handle_any(self,m):
            try:
                if self.headers.get('Host') not in hosts: return self.fail('허용되지 않은 주소입니다',403)
                if m!='GET' and self.headers.get('X-ClothSplit')!='1': return self.fail('허용되지 않은 요청입니다',403)       # 다른 웹사이트가 몰래 보내는 요청을 막는다
                u=urlsplit(self.path); q={k:v[0] for k,v in parse_qs(u.query).items()}; self.route(m,[unquote(x) for x in u.path.split('/') if x],q)
            except (ConfigError,PL.StageError) as e: self.fail(str(e),400)
            except FileNotFoundError as e: self.fail('아직 없는 자료입니다: '+str(e),404)
            except (BrokenPipeError,ConnectionResetError): pass
            except (ValueError,KeyError,TypeError) as e: self.fail('잘못된 요청입니다: '+str(e),400)
            except Exception as e: self.fail(f'{type(e).__name__}: {e}',500)
        def fail(self,msg,code): self.close_connection=True; self.out({'error':msg},code=code)
        do_GET=lambda s:s.handle_any('GET'); do_POST=lambda s:s.handle_any('POST'); do_PUT=lambda s:s.handle_any('PUT')
        def route(self,m,p,q):
            if m=='GET' and (not p or p[0]!='api'):
                f=p[0] if len(p)==1 else 'index.html' if not p else ''
                if f not in os.listdir(WEB): return self.fail('없는 페이지입니다',404)
                return self.out(open(os.path.join(WEB,f),'rb').read(),MIME.get(os.path.splitext(f)[1],'application/octet-stream'))
            p=p[1:]
            if p==['schema']: return self.out(schema())
            if p==['projects'] and m=='GET': return self.out(sorted((d for d in os.listdir(app.root) if os.path.exists(os.path.join(app.root,d,'source.json'))),key=lambda d:-os.path.getmtime(os.path.join(app.root,d))))
            if p==['projects'] and m=='POST': return self.upload(q)
            if len(p)<3 or p[0]!='p': return self.fail('없는 주소입니다',404)
            w=app.existing(p[1]); a=p[2]
            if m=='GET':
                if a=='state': return self.out(state(app,p[1],int(q.get('since',0))))
                if a=='file' and len(p)==4:
                    if p[3] not in os.listdir(os.path.join(w,'export')): raise FileNotFoundError(p[3])
                    return self.out(open(os.path.join(w,'export',p[3]),'rb').read(),'application/octet-stream',Content_Disposition=f'attachment; filename="{p[3]}"')
                f={'mesh':lambda:mesh(w),'region':lambda:region(w,Config.load(w)),'paint':lambda:paint(w,Config.load(w)),'body':lambda:body(w,Config.load(w)),'split':lambda:split(w),'sim':lambda:sim(w)}.get(a)
                if f: return self.out(f(),'application/octet-stream')
            elif a=='config' and m=='PUT':
                c=Config.load(w) if q.get('reset')!='1' else Config(work=w); c.data=Config.validate({**Config.EMPTY,**self.body()}); c.save(); return self.out(state(app,p[1],1<<30))
            elif a=='paint' and m=='PUT':
                d=self.body(); nf=len(npz(w,'mesh.npz')['F']); r={'faces':nf}
                for k in('region','cloth','body'):
                    x=np.unique(np.asarray(d.get(k,[]),int))
                    if len(x) and (x[0]<0 or x[-1]>=nf): raise ConfigError('면 번호가 범위를 벗어났습니다')
                    r[k]=x.tolist()
                r['parts']={}
                for q in Config.load(w).parts():
                    x=np.unique(np.asarray((d.get('parts') or {}).get(q['id'],[]),int))
                    if len(x) and (x[0]<0 or x[-1]>=nf): raise ConfigError('면 번호가 범위를 벗어났습니다')
                    if len(x) and q['id']!='cloth': r['parts'][q['id']]=x.tolist()
                PL.write_json(os.path.join(w,'paint.json'),r); return self.out({'ok':True})
            elif a=='run' and m=='POST':
                d=self.body(); u=d.get('until','sim')
                if u not in PL.STAGES: raise ConfigError('없는 단계입니다')
                app.start(w,lambda r:r.run(u,bool(d.get('force')),d.get('only'))); return self.out({'ok':True})
            elif a=='export' and m=='POST': f=[str(x) for x in self.body().get('formats',['glb']) if x in('glb','fbx','abc')]; app.start(w,lambda r:r.export(f or ['glb'])); return self.out({'ok':True})
            elif a=='cancel' and m=='POST':
                j=app.jobs.get(w); j and j.r.cancel(); return self.out({'ok':True})
            self.fail('없는 주소입니다',404)
        def upload(self,q):
            fn=os.path.basename(q.get('file','')); stem,ext=os.path.splitext(fn); ext=ext.lower(); n=int(self.headers.get('Content-Length') or 0)
            if ext not in('.glb','.fbx','.blend'): raise ConfigError('.glb, .fbx, .blend 파일만 올릴 수 있습니다. .gltf는 옆 파일이 필요하므로 명령줄에서 불러오세요.')
            if not 0<n<=MAXUP: raise ConfigError('파일이 비었거나 1GB를 넘습니다')
            stem=re.sub(r'[^\w \-]','_',stem).strip(' _') or '모델'; name=stem[:60]; i=2
            while os.path.exists(app.work(name)): name=f'{stem[:60]} {i}'; i+=1
            w=app.work(name); os.makedirs(w)
            try:
                with open(os.path.join(w,'source'+ext),'wb') as f:
                    while n: b=self.rfile.read(min(n,1<<20)); f.write(b); n-=len(b); assert b,'업로드가 끊겼습니다'
            except BaseException: shutil.rmtree(w); raise
            PL.write_json(os.path.join(w,'source.json'),{'path':'source'+ext,'name':fn}); self.out({'name':name})
    return H

def serve(root,port=8765,open_=True):
    app=App(root)
    try: s=ThreadingHTTPServer(('127.0.0.1',port),handler(app,port))
    except OSError: raise ConfigError(f'포트 {port}를 이미 쓰고 있습니다. --port로 다른 번호를 지정하세요.')
    s.daemon_threads=True; url=f'http://127.0.0.1:{port}/'; print(tr(f'대시보드: {url} (끝내려면 Ctrl+C)'),flush=True)
    if open_: threading.Timer(.4,webbrowser.open,(url,)).start()
    try: s.serve_forever()
    finally:
        for j in app.jobs.values(): j.running and j.r.cancel()
