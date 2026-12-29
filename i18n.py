"""표시 언어. 코드 안의 문구는 한국어로 쓰고, 영어는 web/en.json 사전에서 찾는다. 대시보드(web/i18n.js)와 명령줄이 같은 사전을 쓴다.

사전의 {}는 아무 글자나, {#}은 숫자만 받는 자리이고, 번역문의 {0}, {1}은 받은 순서다. 받은 글자도 다시 번역한다. 사전에 없으면 원문 그대로 둔다."""
import json, os, re, subprocess, sys
_K=re.compile('[가-힣]'); LANG='ko'; _D={}; _P=[]

def detect():
    v=os.environ.get('CLOTHSPLIT_LANG') or next((os.environ[k] for k in('LC_ALL','LC_MESSAGES','LANG') if os.environ.get(k) and os.environ[k].split('.')[0] not in('C','POSIX')),'')
    if not v:
        try:
            if sys.platform=='darwin': v=subprocess.run(['defaults','read','-g','AppleLocale'],capture_output=True,text=True,timeout=3).stdout
            else: import locale; v=locale.getlocale()[0] or ''
        except (OSError,ValueError,subprocess.SubprocessError): pass
    return 'ko' if v.strip().lower().startswith('ko') else 'en'

def set_lang(l):
    global LANG
    LANG=l
    if l!='ko' and not _D:
        _D.update(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'web',l+'.json'),encoding='utf-8')))
        for k in sorted((k for k in _D if '{}' in k or '{#}' in k),key=lambda k:-len(k)): _P.append((re.compile(''.join({'{}':'(.*?)','{#}':r'([\d.]+)'}.get(x) or re.escape(x) for x in re.split(r'(\{#?\})',k)),re.S),_D[k]))

def tr(s):
    if LANG=='ko' or not isinstance(s,str) or not _K.search(s): return s
    if s in _D: return _D[s]
    if '\n' in s: return '\n'.join(tr(x) for x in s.split('\n'))
    a=len(s)-len(s.lstrip()); b=len(s.rstrip())
    if a or b<len(s): return s[:a]+tr(s[a:b])+s[b:]
    for p,t in _P:
        m=p.fullmatch(s)
        if m: return re.sub(r'\{(\d)\}',lambda q:tr(m[int(q[1])+1]),t)
    if ', ' in s: return ', '.join(tr(x) for x in s.split(', '))
    m=re.fullmatch(r'(.+?) ([\d.]+)',s)
    return tr(m[1])+' '+m[2] if m else s
