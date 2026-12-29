"""대시보드를 서버 없이 도는 웹 데모로 묶는다. 미리 계산한 작업을 함께 담으며, GitHub Pages 같은 정적 호스팅에 그대로 올릴 수 있다.
사용: python build_web.py projects/이름 [projects/이름 …] [-o docs] [--link 저장소주소]
출력 폴더의 다른 파일(docs/media 등)은 건드리지 않는다. --link가 없으면 github.io 주소에서 저장소 주소를 알아낸다"""
import os, sys, json, gzip, shutil, argparse, numpy as np
import clothsplit
if __name__=='__main__': clothsplit._env()
import server as SV, pipeline as PL
from params import Config
BITS=14

def pack_sim(work):
    """프레임마다 좌표가 매끄럽게 변하므로 두 번 뺀 차이만 남긴다. 되돌리는 쪽은 web/demo.js의 unsim"""
    s=dict(np.load(os.path.join(work,'sim_view.npz'))); q=np.minimum((s['q'].astype(np.int64)+(1<<(15-BITS)))>>(16-BITS),(1<<BITS)-1)
    for _ in range(2): q[1:]=np.diff(q,axis=0)
    d=((q+32768)%65536-32768).astype(np.int32); z=((d<<1)^(d>>31)).astype(np.uint16).transpose(0,2,1)
    return SV.pack(bits=BITS,shape=list(s['q'].shape),lob=(z&255).astype(np.uint8).ravel(),hib=(z>>8).astype(np.uint8).ravel(),lo=s['lo'].astype(np.float32),hi=s['hi'].astype(np.float32),F=s['F'],color=s['color'],kind=s['kind'],names=s['names'].tolist(),part=s['part'],ids=s['ids'].tolist())

def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('work',nargs='+'); a.add_argument('-o','--out',default=os.path.join(PL.ROOT,'docs')); a.add_argument('--link',default=''); a=a.parse_args(); out=os.path.abspath(a.out)
    if os.path.exists(os.path.join(out,'index.html')) and not os.path.exists(os.path.join(out,'demo.js')): sys.exit('이 폴더에 다른 웹페이지가 있어 덮어쓰지 않습니다: '+out)
    data=os.path.join(out,'data'); os.makedirs(data,exist_ok=True); L=[]
    for f in os.listdir(data):                               # 이전 데모의 자료만 지운다
        if f=='index.json' or f.endswith('.bin'): os.remove(os.path.join(data,f))
    for f in('style.css','i18n.js','en.json','viewer.js','app.js','demo.js'): shutil.copy2(os.path.join(SV.WEB,f),out)
    h=open(os.path.join(SV.WEB,'index.html'),encoding='utf-8').read(); k='<script src="app.js">'; assert k in h; open(os.path.join(out,'index.html'),'w',encoding='utf-8').write(h.replace(k,'<script src="demo.js"></script>'+k))
    for i,w in enumerate(a.work):
        w=os.path.abspath(w); n=os.path.basename(w); cfg=Config.load(w); st=SV.state(SV.App(os.path.dirname(w)),n)
        if set(st['stages'].values())!={'done'}: sys.exit(f'{n}: 모든 단계가 최신이어야 합니다 {st["stages"]}')
        st['job']=None; st['exports']=[]; size={}
        for k,b in(('mesh',SV.mesh(w)),('region',SV.region(w,cfg)),('paint',SV.paint(w,cfg)),('body',SV.body(w,cfg)),('split',SV.split(w)),('sim',pack_sim(w))):
            z=gzip.compress(b,9 if k!='sim' else 6,mtime=0); size[k]=len(z); open(os.path.join(out,'data',f'{i}_{k}.bin'),'wb').write(z)       # .gz로 두면 호스팅이 멋대로 풀 수 있어 .bin으로 둔다
        L.append(dict(name=n,state=st,size=size)); print(n,{k:f'{v/1e6:.1f}MB' for k,v in size.items()})
    json.dump(dict(link=a.link,schema=SV.schema(),projects=L),open(os.path.join(out,'data','index.json'),'w',encoding='utf-8'),ensure_ascii=False)
    print(out,f'{sum(os.path.getsize(os.path.join(data,f)) for f in os.listdir(data))/1e6:.1f}MB')
if __name__=='__main__': main()
