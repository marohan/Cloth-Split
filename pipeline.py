"""단계 실행 관리: CLI와 대시보드가 함께 쓴다. 단계마다 설정 지문을 남겨, 바뀐 단계부터만 다시 계산한다."""
import os, sys, json, time, subprocess, hashlib, re, shutil
from params import Config
ROOT=os.path.dirname(os.path.abspath(__file__)); STAGES=['import','fit','split','sim']
LABEL={'import':'불러오기','fit':'가상 인체 맞춤','split':'옷감 분리','sim':'옷감 물리'}
OUT={'import':'input.blend','fit':'body_fit.npz','split':'split.blend','sim':'sim.npz'}
NOISE=re.compile(r'INFO|Warp|CUDA|Devices:|"cpu"|Kernel cache|Caches/warp|Module anny|Read blend|Info: |Warning|warn|^\s*$|^\s+\w+=|use_nodes')

def read_json(p,d=None):
    try: return json.load(open(p,encoding='utf-8'))
    except (OSError,ValueError): return d
def write_json(p,x):
    with open(p+'.tmp','w',encoding='utf-8') as f: json.dump(x,f,ensure_ascii=False,indent=1)
    os.replace(p+'.tmp',p)

def source_of(work):
    s=read_json(os.path.join(work,'source.json'),{}).get('path'); return os.path.join(work,s) if s and not os.path.isabs(s) else s
def set_source(work,path):
    """원본은 읽기만 하고 작업 폴더에 복사본을 둔다. .gltf는 옆 파일(.bin, 텍스처)을 참조하므로 원래 위치를 가리킨다"""
    ext=os.path.splitext(path)[1].lower()
    if ext!='.gltf':
        dst=os.path.join(work,'source'+ext)
        if not (os.path.exists(dst) and os.path.samefile(path,dst)): shutil.copy2(path,dst)
        path='source'+ext
    write_json(os.path.join(work,'source.json'),{'path':path})

def signature(work,cfg,stage):
    s=cfg.signature(stage)
    if stage=='import':
        p=source_of(work); st=os.stat(p) if p and os.path.exists(p) else None; s+=hashlib.sha1(repr((p and os.path.basename(p),st and (st.st_size,int(st.st_mtime)))).encode()).hexdigest()[:8]
    return s

def status(work,cfg=None):
    """{단계: done|stale|missing}. 앞 단계가 다시 계산됐거나 설정이 바뀌면 stale"""
    cfg=cfg or Config.load(work); st=read_json(os.path.join(work,'state.json'),{}); r={}; up=None; fresh=True
    for s in STAGES:
        e=st.get(s)
        if not e or not os.path.exists(os.path.join(work,OUT[s])): r[s]='missing'; fresh=False
        else:
            fresh=fresh and e['sig']==signature(work,cfg,s) and e.get('up')==up; r[s]='done' if fresh else 'stale'
        up=e['run'] if e else None
    return r

class Cancelled(Exception): pass
class StageError(Exception): pass

class Runner:
    def __init__(self,work,log=print): self.work=os.path.abspath(work); self.log=log; self.proc=None; self.stop=False; self.stage=None
    def cancel(self):
        self.stop=True
        if self.proc and self.proc.poll() is None: self.proc.terminate()
    def _script(self,*a):
        if self.stop: raise Cancelled()
        env=dict(os.environ,PYTHONUNBUFFERED='1',PYTHONIOENCODING='utf-8',PYTHONWARNINGS='ignore',PYTHONDONTWRITEBYTECODE='1')
        self.proc=subprocess.Popen([sys.executable,os.path.join(ROOT,a[0]),*a[1:]],cwd=self.work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace'); last=[]
        with open(os.path.join(self.work,'log.txt'),'a',encoding='utf-8') as lf:
            for ln in self.proc.stdout:
                lf.write(ln); ln=ln.rstrip()
                if not NOISE.search(ln): self.log(ln); last=(last+[ln])[-3:]
        code=self.proc.wait()
        if self.stop: raise Cancelled()
        if code: raise StageError(last[-1] if last else f'{a[0]} 실패 (코드 {code})')
    def run_stage(self,s):
        cfg=Config.load(self.work); sig=signature(self.work,cfg,s); self.stage=s; t=time.time(); self.log(f'▶ {LABEL[s]}')
        p=os.path.join(self.work,'state.json'); st=read_json(p,{}); st.pop(s,None); write_json(p,st)      # 도중에 실패하면 '완료'로 남지 않게
        if s=='import':
            src=source_of(self.work)
            if not src or not os.path.exists(src): raise StageError('불러올 모델 파일이 없습니다')
            self._script('s0_import.py',src)
        elif s=='fit':
            self._script('s2_fit_body.py')
            if cfg['fit.refit']: self._script('s3_split.py','--detect'); self._script('s2_fit_body.py','--refit')
        elif s=='split':
            import shape; shape.apply_user(os.path.join(self.work,'body_fit.npz'),cfg.data['body']); self._script('s3_split.py')
        else: self._script('s4_sim.py')
        st=read_json(p,{}); i=STAGES.index(s); st[s]=dict(sig=sig,run=f'{time.time():.3f}',up=st[STAGES[i-1]]['run'] if i else None,sec=round(time.time()-t,1)); write_json(p,st); self.log(f'✓ {LABEL[s]} {time.time()-t:.0f}초')
    def run(self,until='sim',force=False,only=None):
        todo=STAGES[:STAGES.index(until)+1]
        for s in todo:
            if (force and (only is None or s==only)) or status(self.work)[s]!='done': self.run_stage(s)
            else: self.log(f'- {LABEL[s]}: 바뀐 것이 없어 건너뜀')
        self.stage=None
    def export(self,formats): self.stage='export'; self._script('s6_export.py',*formats); self.stage=None
