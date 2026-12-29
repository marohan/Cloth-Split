'use strict';
const $=s=>document.querySelector(s),el=(t,a={},...c)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a))k.startsWith('on')?e[k]=v:k==='class'?e.className=v:v===true?e.setAttribute(k,''):v!==false&&v!=null&&e.setAttribute(k,k==='title'||k==='aria-label'?tr(v):v);e.append(...c.flat().filter(x=>x!=null).map(tr));return e};       // 문자열은 번역하고, raw()로 감싼 것은 그대로 둔다
const V=new Viewer($('#gl')),COL={body:[79,181,140],cloth:[240,138,60],ribbon:[185,139,224],off:[112,118,123],gone:[60,64,68]};
let S,P=null,st=null,tab='model',view='model',D={},ver={},logN=0,timer=0,brush={mode:'region',part:'ribbon',size:4,tool:'brush',edge:true,angle:15,range:25},cur='ribbon',undo=[],tint=false,play=0,adv={};
const TABS=[['model','모델','import'],['shape','체형','fit'],['region','영역','split'],['part','부분','split'],['cloth','물리','sim'],['out','내보내기',null]];
let said=['',''];const say=(t,c='')=>{said=[t,c];$('#msg').textContent=tr(t);$('#msg').className=c};
const DEMO=window.DEMO_API;       // 웹 데모(build_web.py)에서만 있다
async function api(m,u,b,file){if(DEMO)return DEMO(m,u,b);const r=await fetch('/api/'+u,{method:m,headers:{'X-ClothSplit':'1'},body:b===undefined?undefined:file?b:JSON.stringify(b)});if(!r.ok){let e;try{e=(await r.json()).error}catch{e='서버 오류 '+r.status}const x=Error(e);x.status=r.status;throw x}return r.headers.get('Content-Type').startsWith('application/json')?r.json():unpack(await r.arrayBuffer())}
const T={float32:Float32Array,uint32:Uint32Array,int32:Int32Array,uint8:Uint8Array,uint16:Uint16Array};
function unpack(b){const n=new DataView(b).getUint32(0,true),h=JSON.parse(new TextDecoder().decode(new Uint8Array(b,4,n))),o={};for(const[k,v]of Object.entries(h))o[k]='v'in v?v.v:Object.assign(new T[v.t](b,4+n+v.o,v.s.reduce((a,c)=>a*c,1)),{shape:v.s});return o}
const pu=x=>`p/${encodeURIComponent(P)}/${x}`,guard=f=>async(...a)=>{try{return await f(...a)}catch(e){say(e.message,'bad')}};

// ---------- 작업 ----------
async function projects(sel){const l=await api('GET','projects'),s=$('#project');s.replaceChildren(...l.map(n=>el('option',{value:n},raw(n))));if(!l.length){s.append(el('option',{value:''},'없음'));P=null;$('#empty').hidden=false;panel();return}await open_(sel&&l.includes(sel)?sel:l[0])}
async function open_(n){undo=[];cur=brush.part='ribbon';V.painting=false;P=n;$('#project').value=n;V.clear();D={};ver={};clearLog();st=null;stop();$('#empty').hidden=true;await poll(true);if(D.mesh)V.fit(D.mesh.V);else $('#empty').hidden=!st||st.job?.running;home()}
const home=()=>DEMO?setView('sim').then(()=>{if(view==='sim'&&!play&&V.layers.s)$('#play').onclick()}):setView('model');
async function upload(f){if(!f)return;say(`${f.name} 올리는 중`);const r=await api('POST','projects?file='+encodeURIComponent(f.name),f,true);await projects(r.name);tab='model';await run('import')}
async function poll(first){
  clearTimeout(timer);if(!P)return;const p=P,was=st?.job?.running,s=await api('GET',pu('state?since='+logN));if(p!==P)return;if(st&&!first)s.config=st.config;st=s;   // 패널의 조작 함수들이 붙잡고 있는 설정 객체를 바꾸지 않는다
 
  if(s.job){if(s.job.n<logN){clearLog();return poll(first)}if(s.job.log.length){lines.push(...s.job.log);const e=$('#log');e.textContent+=s.job.log.map(tr).join('\n')+'\n';e.scrollTop=e.scrollHeight}logN=s.job.n}
  let ch=false;for(const k of['mesh','body','split','sim'])if(s.versions[k]!==ver[k]&&!(k!=='mesh'&&s.job?.running&&s.job.stage==={body:'fit',split:'split',sim:'sim'}[k])){ver[k]=s.versions[k];delete D[k];if(k==='mesh'){delete D.region;delete D.paint;undo=[];if(s.versions.mesh){D.mesh=await api('GET',pu('mesh'));V.fit(D.mesh.V)}}ch=true}
  if(s.versions.mesh)$('#empty').hidden=true;
  const run=s.job?.running;if(run){const lb=S.stages.find(x=>x[0]===s.job.stage)?.[1]||'내보내기',L=lines[lines.length-1]||'';say(`${lb} 중, ${s.job.sec}초${/^프레임/.test(L)?' · '+L.split(' ').slice(0,2).join(' '):''}`);timer=setTimeout(guard(poll),700)}
  else if(was)s.job.error?say(s.job.error,'bad'):say('완료');
  if(s.config_error)say(s.config_error,'bad');
  if(first||was!==run||ch){tabs();if(!document.activeElement?.closest?.('#panel')||was!==run)panel();await show()}else{tabs();runbar()}
}
const run=guard(async(until,o={})=>{await flush();clearLog();ver={...ver};await api('POST',pu('run'),{until,...o});say('시작했습니다');await poll();if(!o.stay)view={import:'model',fit:'shape',split:'split',sim:'sim'}[until]});
let lines=[];function clearLog(){logN=0;lines=[];$('#log').textContent=''}
let saveT=0,savers=[];
function save(preview){clearTimeout(saveT);saveT=setTimeout(guard(flush),220);if(preview&&!savers.includes(preview))savers.push(preview)}
async function flush(){if(!saveT)return;clearTimeout(saveT);saveT=0;const s=savers;savers=[];const p=P,cur=st,r=await api('PUT',pu('config'),st.config);if(p!==P)return;r.job=cur.job;r.config=st.config;st=r;tabs();runbar();for(const f of s){delete D[f];}if(s.length)await show()}

// ---------- 왼쪽 패널 ----------
function tabs(){$('#tabs').replaceChildren(...TABS.map(([k,l,s])=>el('button',{role:'tab','aria-selected':String(k===tab),onclick:()=>{tab=k;tabs();panel();setView({model:'model',shape:ver.body?'shape':'model',region:'region',part:ver.split?'split':'model',cloth:ver.sim?'sim':ver.split?'split':'model',out:ver.split?'split':'model'}[k])}},l,s?el('i',{class:st?.stages?.[s]||'',title:{done:'완료',stale:'다시 계산 필요',missing:'아직 안 함'}[st?.stages?.[s]]||''}):null)))}
const fabric=(k,preset)=>{const x=(S.fabrics[preset]||{})[k];return x!==undefined?x:S.params.find(p=>p.key==='cloth.'+k)?.default};
function param(p,own){       // own: 부분마다 따로 둔 값 {c: 저장할 곳, def: 기본값}
  const c=own?own.c:st.config.params,def=own?own.def:p.key.startsWith('cloth.')&&p.key!=='cloth.preset'?fabric(p.key.slice(6),c['cloth.preset']||'default')??p.default:p.default,v=p.key in c?c[p.key]:def,id='p-'+p.key,row=el('div',{class:'row'+(p.key in c?' chg':'')});
  const set=x=>{if(x===def)delete c[p.key];else c[p.key]=x;row.classList.toggle('chg',p.key in c);rst.hidden=!(p.key in c);save(p.key.startsWith('region.')?'region':null)};
  const rst=el('button',{class:'rst',title:'기본값으로',hidden:!(p.key in c),onclick:()=>{delete c[p.key];save(p.key.startsWith('region.')?'region':null);panel()}},'↺');
  row.append(el('label',{for:id},p.help?el('span',{class:'tip',title:`${tr(p.help)}\n(${p.key})`},p.label):p.label,rst));
  if(p.type==='bool')row.append(el('input',{id,type:'checkbox',class:'chk',checked:v,onchange:e=>set(e.target.checked)}));
  else if(p.type==='choice')row.append(el('select',{id,onchange:e=>{if(p.key==='cloth.preset')for(const k in c)if(k.startsWith('cloth.')&&k!=='cloth.preset'&&Object.values(S.fabrics).some(f=>k.slice(6)in f))delete c[k];set(e.target.value);if(p.key==='cloth.preset')panel()}},p.choices.map(([k,l])=>el('option',{value:k,selected:k===v},l))));
  else{const n=el('input',{id,type:'number',min:p.min,max:p.max,step:p.step,value:+(+v).toFixed(3),title:p.unit?tr('단위:'+p.unit).replace('단위:',''):null}),r=el('input',{type:'range',min:p.min,max:p.max,step:p.step,value:v,'aria-label':p.label,oninput:e=>{n.value=e.target.value;set(+e.target.value)}});n.onchange=()=>{if(n.value===''||isNaN(+n.value))return void(n.value=r.value);const x=Math.min(p.max,Math.max(p.min,+n.value));n.value=x;r.value=x;set(x)};row.append(r,n)}
  return row}
function group(g){const a=S.params.filter(p=>p.key.startsWith(g+'.')),h=a.filter(p=>p.adv),t=S.groups.find(x=>x[0]===g)[1];return[el('h2',{},t),...a.filter(p=>!p.adv).map(p=>param(p)),h.length?el('details',{open:!!adv[g],ontoggle:e=>adv[g]=e.target.open},el('summary',{},'고급'),...h.map(p=>param(p))):null]}
const toggle=(a,x)=>a.includes(x)?a.filter(y=>y!==x):[...a,x];
const PANEL={
  model(){const m=D.mesh,o=[];
    if(m){o.push(el('h2',{},'본 연결'));const map=Object.fromEntries(m.jnames.map((n,i)=>[n,[m.jbones[i],m.jhow[i]]])),req=m.lack.length,g=Object.values(map).some(x=>x[1]==='structure');
      o.push(el('p',{class:'small '+(req?'bad':g?'warn':'dim')},req?`찾지 못한 본이 ${req}개 있습니다. 붉은 칸을 지정하세요.`:g?'이름으로 알 수 없는 본은 뼈대 구조로 추정했습니다. 노란 칸을 확인하세요.':'모든 본을 이름으로 찾았습니다.'));
      const bones=S.canon.map(c=>{const[b,h]=map[c]||['',''],cur=st.config.bone_map[c]??b;return el('div',{class:'bone '+(m.lack.includes(c)&&!st.config.bone_map[c]?'none':h==='structure'?'guess':'')},el('label',{for:'b-'+c,class:'small'},BONE[c]||c),el('select',{id:'b-'+c,onfocus:e=>mark(e.target.value),onchange:e=>{const v=e.target.value;if(v===b&&h!=='manual')delete st.config.bone_map[c];else st.config.bone_map[c]=v;mark(v);save();if(v)say('본 연결을 바꿨습니다. "본 연결 적용"을 누르세요.','warn')}},el('option',{value:''},'(없음)'),m.bones.map(n=>el('option',{value:n,selected:n===cur},raw(n)))))});
      o.push(el('details',{open:!!(req||g||adv.bones),ontoggle:e=>adv.bones=e.target.open},el('summary',{},`본 ${m.jnames.length}개 보기`),...bones,el('p',{},el('button',{onclick:()=>run('import',{force:true,only:'import'})},'본 연결 적용'))))}
    return[...o,...group('import')]},
  shape(){const o=[el('p',{class:'small dim'},'가상 인체를 관절 위치와 옷이 붙은 부위의 실루엣에 맞춥니다. 어긋난 부위는 아래에서 바로 고칠 수 있습니다.'),el('h2',{},'부위별 굵기')];
    if(!ver.body)o.push(el('p',{class:'small dim'},'먼저 가상 인체를 맞추면 조절할 수 있습니다.'));
    else{o.push(el('div',{class:'part head'},el('span'),el('span',{},'폭'),el('span'),el('span',{},'앞뒤 두께'),el('span')));for(const[k,l]of S.parts){const b=st.config.body,mk=a=>{const o=el('output',{},(+(b[k]?.[a]??1)).toFixed(2));return[el('input',{type:'range',min:.5,max:2,step:.02,value:b[k]?.[a]??1,'aria-label':`${l} ${a==='width'?'폭':'두께'}`,title:'두 번 누르면 원래대로',oninput:e=>{o.textContent=(+e.target.value).toFixed(2);(b[k]??={})[a]=+e.target.value;if((b[k].width??1)===1&&(b[k].depth??1)===1)delete b[k];save('body')},ondblclick:e=>{e.target.value=1;e.target.oninput(e)}}),o]};o.push(el('div',{class:'part'},el('span',{},l),mk('width'),mk('depth')))}
      o.push(el('p',{},el('button',{onclick:()=>{st.config.body={};save('body');panel()}},'굵기 되돌리기')))}
    return[...o,...group('fit')]},
  region(){const c=st.config,chip=(k,l,f,x)=>el('button',{'aria-pressed':String(c[f].includes(k)),class:x,onclick:()=>{if(f==='regions')c.regions=k==='all'?['all']:toggle(c.regions.filter(r=>r!=='all'),k);else c.exclude=toggle(c.exclude,k);save('region');panel();setView('region')}},l),R=Object.entries(S.regions);
    const o=[el('h2',{},'옷감으로 고려할 영역'),el('p',{class:'small dim'},'여러 곳을 고를 수 있습니다. 고르지 않은 곳은 원본 그대로 둡니다.'),el('div',{class:'chips'},R.map(([k,l])=>chip(k,l,'regions',''))),el('h2',{},'그중 뺄 영역'),el('div',{class:'chips'},R.filter(([k])=>k!=='all').map(([k,l])=>chip(k,l,'exclude','ex'))),el('h2',{},'직접 칠하기'),el('p',{class:'small dim'},'모델 위에 붓으로 칠해 영역을 더하거나, 옷감 또는 신체로 못 박습니다.'),el('button',{onclick:()=>paintMode('region')},V.painting&&view==='region'?'칠하기 끝내기':'칠하기 시작')];
    if(D.mesh?.extra.length)o.push(el('details',{open:!!(adv.extra||Object.keys(c.bones).length),ontoggle:e=>adv.extra=e.target.open},el('summary',{},'본으로 지정 (꼬리, 날개, 치마 본 등)'),...D.mesh.extra.map(([b,n])=>el('div',{class:'bone'},el('span',{class:'small',title:b+' · 면 '+n+'개',style:'overflow:hidden;text-overflow:ellipsis'},raw(b)),el('select',{'aria-label':b,onfocus:()=>mark(b),onchange:e=>{e.target.value?c.bones[b]=e.target.value:delete c.bones[b];save('region')}},[['','자동'],['body','신체로 고정'],['region','고려 영역에 추가']].map(([v,l])=>el('option',{value:v,selected:(c.bones[b]||'')===v},l)))))));
    return[...o,...group('region'),...group('split'),...group('trim')]},
  part(){
    if(!ver.split)return[el('p',{class:'dim'},'먼저 영역 탭에서 옷감을 분리하면, 나뉜 부분을 여기서 고치고 부분마다 다른 물리를 줄 수 있습니다.')];
    const L=parts(),q=L.find(x=>x.id===cur)||L[1],n=D.split?tally():{},own=q.id!=='cloth',mine=!S.part.builtin[q.id],c=st.config.parts,E=()=>c[q.id]??={},lb=(l,x,t)=>el('div',{class:'row'},el('label',{for:x.id},t?el('span',{class:'tip',title:t},l):l),x);
    const edit=(k,v,redraw)=>{E()[k]=v;save();panel();if(redraw){brushUI();show()}};
    const o=[el('p',{class:'small dim'},'잘못 나뉜 곳은 칠해서 고치고, 부분마다 움직임과 재질을 따로 정합니다.'),el('div',{class:'plist'},L.map(p=>el('button',{'aria-pressed':String(p.id===q.id),onclick:()=>{cur=brush.part=p.id;panel();brushUI()}},el('b',{style:`background:${p.color}`}),el('span',{},pname(p)),el('small',{},n[p.id]?n[p.id].toLocaleString()+'면':D.split?'없음':'')))),
      el('div',{class:'chips',style:'margin-top:8px'},el('button',{onclick:addPart},'부분 추가'),el('button',{onclick:()=>paintMode('split')},V.painting&&view==='split'?'칠하기 끝내기':'칠해서 고치기')),el('h2',{},tr('{} 속성').split(/\{0?\}/).flatMap((x,i)=>i?[pname(q),raw(x)]:[raw(x)]))];
    if(mine)o.push(lb('이름',el('input',{id:'q-name',type:'text',maxlength:40,value:q.name,onchange:e=>{const v=e.target.value.trim();if(!v||L.some(p=>p.id!==q.id&&p.name===v)){e.target.value=q.name;return say(v?'같은 이름의 부분이 있습니다':'이름을 입력하세요','bad')}edit('name',v,true)}})));
    o.push(lb('색',el('input',{id:'q-color',type:'color',value:q.color,onchange:e=>edit('color',e.target.value,true)})));
    if(mine)o.push(lb('종류',el('select',{id:'q-kind',onchange:e=>{delete E().motion;edit('kind',e.target.value)}},S.part.kinds.map(([k,l])=>el('option',{value:k,selected:k===q.kind},l))),'옷감은 몸을 감싸는 천으로 보고 안쪽 몸을 메웁니다. 끈·장식은 옷 위에 달린 것으로 보고 떼어 낸 자리의 옷을 메웁니다.'));
    if(!own){o.push(el('p',{class:'small dim'},'기본 옷감은 물리 탭의 값을 그대로 씁니다.'));return o}
    o.push(lb('움직임',el('select',{id:'q-motion',onchange:e=>edit('motion',e.target.value)},S.part.motions[q.kind].map(([k,l])=>el('option',{value:k,selected:k===q.motion},l)))));
    if(q.motion==='cloth'){const g=st.config.params,base=k=>q.preset==='inherit'?g['cloth.'+k]??fabric(k,g['cloth.preset']||'default'):fabric(k,q.preset),ps=E().params??={};
      o.push(lb('재질',el('select',{id:'q-preset',onchange:e=>{E().params={};edit('preset',e.target.value)}},[['inherit','물리 탭과 같음'],...S.params.find(p=>p.key==='cloth.preset').choices].map(([k,l])=>el('option',{value:k,selected:k===q.preset},l)))));
      for(const k of S.part.params)o.push(param({...S.params.find(p=>p.key==='cloth.'+k),key:k},{c:ps,def:base(k)}));if(q.kind==='ribbon')o.push(param(S.part.attach,{c:ps,def:S.part.attach.default}));
      if(q.kind==='cloth')o.push(el('p',{class:'small dim'},'한 벌로 이어진 옷감끼리는 감쇠와 공기 저항이 평균으로 섞이고, 나머지 값은 부분마다 그대로 적용됩니다.'))}
    if(mine)o.push(el('h2',{},'영역으로 지정'),el('p',{class:'small dim'},`고른 영역에서 찾은 ${q.kind==='cloth'?'옷감':'끈·장식'}은 칠하지 않아도 이 부분이 됩니다.`),el('div',{class:'chips'},Object.entries(S.regions).filter(([k])=>k!=='all').map(([k,l])=>el('button',{'aria-pressed':String(q.regions.includes(k)),onclick:()=>edit('regions',toggle(q.regions,k))},l))),el('p',{},el('button',{onclick:guard(()=>dropPart(q))},'이 부분 지우기')));
    return o},
  cloth(){return[report('sim'),...group('cloth'),...group('mesh'),...group('anim')]},
  out(){const f=st.exports;return[el('h2',{},'파일 만들기'),el('p',{class:'small dim'},'원래 크기와 방향으로 되돌려 내보냅니다. 옷감의 고정 정도는 FBX에서는 정점 색 Pin(흰색이 고정), GLB에서는 정점 속성 _PIN(1이 고정)에 들어 있습니다.'),el('div',{class:'chips'},[['glb','GLB (리깅된 분리 모델)'],['fbx','FBX (Unity, Unreal, Maya)'],['abc','Alembic (구운 옷감)']].map(([k,l])=>el('button',{disabled:st.job?.running||(k==='abc'?!ver.sim:!ver.split),onclick:guard(async()=>{clearLog();await api('POST',pu('export'),{formats:[k]});await poll()})},l))),f.length?el('h2',{},'만든 파일'):null,f.length?el('table',{},f.map(([n,s])=>el('tr',{},el('td',{},el('a',{href:'/api/'+pu('file/'+encodeURIComponent(n)),style:'color:inherit'},raw(n))),el('td',{},(s/1e6).toFixed(1)+' MB')))):null,report('split'),report('sim')]}
};
const BONE={Hips:'골반',Spine:'척추 아래',Spine1:'척추 가운데',Spine2:'가슴',Neck:'목',Head:'머리'};for(const[s,k]of[['Left','왼'],['Right','오른']])for(const[b,l]of Object.entries({Shoulder:'어깨',Arm:'위팔',ForeArm:'아래팔',Hand:'손',UpLeg:'허벅지',Leg:'종아리',Foot:'발',ToeBase:'발끝'}))BONE[s+b]=k+(k==='왼'||k==='오른'?' ':'')+l;
function report(k){const r=st.reports[k];return r?[el('h2',{},k==='sim'?'시뮬레이션 결과':'분리 결과'),el('table',{},Object.entries(r).map(([a,b])=>el('tr',{},el('td',{},a),el('td',{},typeof b==='boolean'?(b?'있음':'없음'):b.toLocaleString()))))]:null}
function panel(){const p=$('#panel'),y=p.scrollTop;if(DEMO)setTimeout(()=>p.querySelectorAll(tab==='part'?'select,input[type=number],input[type=range],input[type=checkbox]':'input,select,button').forEach(e=>e.disabled=true));p.replaceChildren(...(st?PANEL[tab]().flat(3).filter(Boolean):[el('p',{class:'dim'},'모델을 불러오면 여기에 조절값이 나옵니다.')]));p.scrollTop=y;runbar()}
function runbar(){const f=$('#run');if(!st)return f.replaceChildren();if(DEMO)return f.replaceChildren(el('p',{class:'small dim',style:'margin:0'},'웹 데모입니다. 미리 계산한 샘플을 돌려 보고, 부분 탭에서 칠해 볼 수 있습니다. 새 모델 계산과 값 변경은 컴퓨터에 설치한 버전에서 됩니다.',window.DEMO_LINK?el('a',{href:window.DEMO_LINK,target:'_blank',rel:'noopener',style:'color:var(--accent);display:block'},raw(window.DEMO_LINK.replace(/^https?:\/\//,''))):null));const s=tab==='part'&&st.stages.split==='done'?'sim':TABS.find(t=>t[0]===tab)[2]||'sim',on=st.job?.running,l={import:'모델 불러오기',fit:'가상 인체 맞추기',split:'옷감 분리하기',sim:'물리 계산하기'}[s],d=st.stages[s]==='done';
  f.replaceChildren(on?el('button',{class:'main',onclick:guard(()=>api('POST',pu('cancel')))},'중단'):el('button',{class:'main',disabled:d,onclick:()=>run(s)},d?'최신 상태입니다':l));if(!on&&d)f.append(el('button',{onclick:()=>run(s,{force:true,only:s})},'다시 계산'))}

// ---------- 보기 ----------
const VIEWS=[['model','원본','mesh'],['shape','인체 겹쳐 보기','body'],['region','영역','mesh'],['split','분리 결과','split'],['dist','이격 거리','split'],['pin','고정 정도','split'],['sim','시뮬레이션','sim']];
const setView=guard(async v=>{view=v;await show()});
const need=async k=>D[k]??=await api('GET',pu(k));
const fill=(n,f)=>{const c=new Uint8Array(n*3);for(let i=0;i<n;i++){const k=f(i);c[i*3]=k[0];c[i*3+1]=k[1];c[i*3+2]=k[2]}return c};
const RAMP=[[48,74,140],[70,150,170],[235,220,130],[225,90,50]],ramp=t=>{t=Math.max(0,Math.min(1,t))*3;const i=Math.min(2,t|0),f=t-i;return RAMP[i].map((a,k)=>a+(RAMP[i+1][k]-a)*f)};
let showing=0;
async function show(){
  const me=++showing,m=D.mesh;$('#views').replaceChildren(...(m?VIEWS.map(([k,l,n])=>el('button',{'aria-pressed':String(k===view),disabled:!ver[n],onclick:()=>setView(k)},l)):[]));if(!m)return;
  if(!ver[VIEWS.find(v=>v[0]===view)[2]])view='model';
  let lg=[],n=m.F.length/3;const keep=(...a)=>V.remove(...Object.keys(V.layers).filter(k=>!a.includes(k)));$('#player').hidden=view!=='sim';brushUI();if(view!=='sim')stop();
  if(view==='model'){keep();V.set('m',m.V,m.F,m.color);skeleton()}
  else if(view==='shape'){const b=await need('body');if(me!==showing)return;keep('b','m');if(V.layers.b?.F===b.F)V.pos('b',b.V);else{V.set('b',b.V,b.F,fill(b.F.length/3,()=>COL.body))}V.set('m',m.V,m.F,m.color,{alpha:.38});lg=[['body','가상 인체']];D.keepF=b.F}
  else if(view==='region'){let r;try{r=await need('region');await need('paint')}catch(e){view='model';say(e.message,'bad');return show()}if(me!==showing)return;const c=fill(n,i=>{const k=r.cls[i],o=[m.color[i*3],m.color[i*3+1],m.color[i*3+2]],g=(o[0]+o[1]+o[2])/3,mix=(a,t)=>a.map((x,q)=>x*t+g*(1-t));return k===0?mix(COL.off,.75):k===1?mix([235,190,90],.6):k===2?D.paint.code[i]>2?mix(rgb(pcol(D.paint.code[i]-3)),.85):mix(COL.cloth,.85):mix(COL.body,.85)});if(V.layers.m&&V.layers.m.F===m.F&&V.layers.m.alpha===1){keep('m');V.color('m',c)}else{keep();V.set('m',m.V,m.F,c)}lg=[['#ebbe5a','고려 영역'],['off','제외'],['cloth','옷감으로 지정'],['body','신체로 고정']]}
  else if(view==='sim'){const s=await need('sim');if(me!==showing)return;keep('s');s.X??=new Float32Array(s.q.shape[1]*3);$('#frame').max=s.q.shape[0]-1;const F=s.F;V.set('s',s.X,F,tint?simTint(s):s.color);frame(+$('#frame').value);return void legend([])}
  else{const s=await need('split');await need('paint');if(me!==showing)return;if(tab==='part'&&!D.counted){D.counted=s;panel()}else if(tab==='part'&&D.counted!==s){D.counted=s;if(!document.activeElement?.closest?.('#panel'))panel()}keep();const pick=[];for(let i=0;i<n;i++)if(s.kind[i])pick.push(i);const F=new Uint32Array(pick.length*3);pick.forEach((i,j)=>{F[j*3]=m.F[i*3];F[j*3+1]=m.F[i*3+1];F[j*3+2]=m.F[i*3+2]});
    D.pick=pick;D.inv=new Int32Array(n).fill(-1);pick.forEach((i,j)=>D.inv[i]=j);const f=view==='split'?j=>splitCol(pick[j]):view==='dist'?j=>ramp(s.dist[pick[j]]/12):j=>{const i=pick[j];return s.kind[i]===2?ramp(1-(s.pin[m.F[i*3]]+s.pin[m.F[i*3+1]]+s.pin[m.F[i*3+2]])/3):COL.off};
    V.set('m',m.V,F,fill(pick.length,f));V.set('x',s.PV,s.PF,fill(s.PF.length/3,()=>COL.body));lg=view==='split'?[...parts().filter(p=>tally()[p.id]).map(p=>[p.color,pname(p)]),['#c4c8cb','남긴 원본'],['body','메운 인체']]:view==='dist'?['몸에서 0cm','12cm 이상']:['고정','자유']}
  legend(lg)
}
function legend(l){$('#legend').replaceChildren(...(typeof l[0]==='string'?[el('div',{class:'ramp',style:`background:linear-gradient(90deg,${RAMP.map(c=>`rgb(${c})`)})`}),el('div',{style:'display:flex;justify-content:space-between'},el('span',{},l[0]),el('span',{},l[1]))]:l.map(([c,t])=>el('div',{},t,el('b',{style:`background:${COL[c]?`rgb(${COL[c]})`:c}`})))))}
function skeleton(hi){const m=D.mesh;if(!m)return;const n=m.bones.length,A=new Float32Array(n*6),F=new Uint32Array(n*2).map((_,i)=>i),on=new Set(m.jbones);for(let i=0;i<n;i++)for(let k=0;k<3;k++){A[i*6+k]=m.heads[i*3+k];A[i*6+3+k]=m.tails[i*3+k]}V.set('sk',A,F,fill(n,i=>m.bones[i]===hi?[255,90,70]:on.has(m.bones[i])?[255,214,120]:[150,160,168]),{mode:V.gl.LINES,lit:0,over:true});if(hi){const i=m.bones.indexOf(hi);if(i>=0)V.set('pt',m.heads.slice(i*3,i*3+3),new Uint32Array(1),[255,90,70],{mode:V.gl.POINTS,lit:0,over:true})}else V.remove('pt')}
const mark=b=>{if(view!=='model')return void setView('model').then(()=>skeleton(b));skeleton(b)};
function frame(f){const s=D.sim;if(!s||!V.layers.s)return;const n=s.X.length,o=f*n,k=[0,1,2].map(i=>(s.hi[i]-s.lo[i])/65535);for(let i=0;i<n;i+=3){s.X[i]=s.q[o+i]*k[0]+s.lo[0];s.X[i+1]=s.q[o+i+1]*k[1]+s.lo[1];s.X[i+2]=s.q[o+i+2]*k[2]+s.lo[2]}V.pos('s',s.X);$('#frame').value=f;$('#fno').textContent=`${f+1} / ${s.q.shape[0]}`}
function stop(){cancelAnimationFrame(play);play=0;$('#play').textContent=tr('재생')}
$('#play').onclick=()=>{if(play)return stop();$('#play').textContent=tr('멈춤');let f=+$('#frame').value,t0=performance.now()-f*1000/30;const n=D.sim.q.shape[0],go=t=>{const x=Math.floor((t-t0)*30/1000)%n;if(x!==f&&x>=0)frame(f=x);play=requestAnimationFrame(go)};play=requestAnimationFrame(go)};
$('#frame').oninput=e=>{stop();frame(+e.target.value)};

// ---------- 분리된 부분 ----------
const rgb=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16));
const pname=p=>{const b=S.part.builtin[p.id];return b&&b.name===p.name?p.name:raw(p.name)};       // 기본 부분의 원래 이름만 번역한다
function parts(){const c=st.config.parts,B=S.part.builtin;return[...Object.keys(B),...Object.keys(c).filter(k=>!B[k])].map(id=>{const q={id,name:id,color:'#5aa9e6',kind:'cloth',preset:'inherit',regions:[],...B[id],...c[id]};q.motion??=S.part.motions[q.kind][0][0];return q})}
const pcol=i=>parts.cache?.[i]||(parts.cache=D.paint.ids.map(k=>parts().find(p=>p.id===k)?.color||'#5aa9e6'))[i];
// 지금 화면에 보일 부분: 칠한 것이 마지막 분리 결과보다 앞선다. 반환: 부분 id | 'body' | null(지워진 안쪽 면)
function label(i){const c=D.paint.code[i],s=D.split;return c>2?D.paint.ids[c-3]:c===2?'body':s.kind[i]>1?known(s.ids[s.part[i]])||(s.kind[i]===3?'ribbon':'cloth'):s.kind[i]===1?'body':null}
let colOf={};const known=k=>S.part.builtin[k]||st.config.parts[k]?k:null;
function splitCol(i){const k=label(i);return k==='body'||k===null?[196,200,203]:colOf[k]??=rgb(parts().find(p=>p.id===k)?.color||'#f08a3c')}
function tally(){const n={},s=D.split;if(!D.paint)return n;for(let i=0;i<s.kind.length;i++)if(s.kind[i]||D.paint.code[i]>2){const k=label(i);if(k)n[k]=(n[k]||0)+1}return n}
function simTint(s){const C=s.ids.map(k=>rgb(parts().find(p=>p.id===k)?.color||'#999999')),g=[176,181,185];return fill(s.F.length/3,i=>C[s.part[i]]||g)}
function addPart(){const c=st.config.parts,L=parts();let k=1;while(c['p'+k])k++;let n=k,name;do name=tr('부분 '+n++);while(L.some(p=>p.name===name));c['p'+k]={name,color:['#5aa9e6','#e6c65a','#e66a8a','#6fd08c','#8c9bf0','#e08fd0'][(k-1)%6],kind:'cloth'};D.paint?.ids.push('p'+k);cur=brush.part='p'+k;save();panel();brushUI();$('#q-name')?.select()}
async function dropPart(q){if(!confirm(tr(`'${q.name}' 부분을 지울까요? 칠한 곳은 기본 '${S.part.builtin[q.kind].name}' 부분으로 합쳐집니다.`)))return;await need('paint');const p=D.paint,k=p.ids.indexOf(q.id);if(k>=0){for(let i=0;i<p.code.length;i++)if(p.code[i]===k+3)p.code[i]=3+p.ids.indexOf(q.kind);else if(p.code[i]>k+3)p.code[i]--;p.ids.splice(k,1)}undo=[];delete st.config.parts[q.id];cur=brush.part='ribbon';await savePaint();save();await flush();panel();await show()}

// ---------- 붓 ----------
const BV={region:[['region','영역 추가'],['cloth','옷감으로'],['body','신체로'],['erase','지우개']]};
function paintMode(v){const on=!(V.painting&&view===v);V.painting=on;if(on)setView(v).then(()=>panel());else{brushUI();panel()}}
function brushUI(){colOf={};delete parts.cache;const b=$('#brush'),sp=view==='split',on=V.painting&&(sp||view==='region');b.hidden=!on;$('#gl').style.cursor=on?'crosshair':'';if(!on)return;const slider=(l,k,min,max,step,u)=>el('label',{class:'small'},raw(`${tr(l)} ${brush[k]}${u}`),el('input',{type:'range',min,max,step,value:brush[k],style:'width:100%',oninput:e=>{brush[k]=+e.target.value;e.target.previousSibling.textContent=`${tr(l)} ${brush[k]}${u}`}}));
  const chip=(on,l,f,c)=>el('button',{'aria-pressed':String(on),onclick:f,style:c?`border-color:${c}`+(on?`;background:${c}`:''):null},l),t=sp?brush.tool:'brush';
  b.replaceChildren(...[el('div',{class:'chips'},sp?[...parts().map(p=>chip(brush.part===p.id,pname(p),()=>{cur=brush.part=p.id;brushUI();panel()},p.color)),chip(brush.part==='body','신체',()=>{brush.part='body';brushUI()},'#c4c8cb'),chip(brush.part==='erase','자동으로 되돌리기',()=>{brush.part='erase';brushUI()})]:BV.region.map(([k,l])=>chip(brush.mode===k,l,()=>{brush.mode=k;brushUI()}))),
    sp?el('div',{class:'seg'},[['brush','붓'],['fill','채우기'],['piece','조각 전체']].map(([k,l])=>el('button',{'aria-pressed':String(t===k),onclick:()=>{brush.tool=k;brushUI()}},l))):null,
    t==='brush'?slider('붓 크기','size',1,20,.5,'cm'):null,
    sp&&t==='brush'?el('label',{class:'small'},el('input',{type:'checkbox',checked:brush.edge,onchange:e=>{brush.edge=e.target.checked}}),' 접힌 경계를 넘지 않기'):null,
    t==='fill'?slider('채울 범위','range',3,200,1,'cm'):null,t==='fill'?slider('경계로 볼 각도','angle',5,45,1,'°'):null,
    sp?el('span',{class:'small dim'},{brush:'문지른 곳만 칠합니다.',fill:'누른 곳에서 접힌 경계를 만날 때까지 채웁니다. 끈 하나를 한 번에 고를 때 씁니다. 옆 천으로 번지면 실행 취소하고 범위를 줄이세요.',piece:'누른 곳과 같은 색으로 이어진 조각 전체를 바꿉니다.'}[t]):null,
    el('div',{class:'chips'},el('button',{disabled:!undo.length,onclick:guard(undoPaint),title:'Ctrl+Z 또는 ⌘Z'},'실행 취소'),el('button',{onclick:guard(async()=>{await need('paint');snap();D.paint.code.fill(0);await savePaint();await show()})},'칠한 것 모두 지우기')),el('span',{class:'small dim'},'빈 곳을 끌거나 Alt를 누르면 회전합니다')].filter(Boolean))}
const snap=()=>{undo.push(D.paint.code.slice());if(undo.length>30)undo.shift()};
async function undoPaint(){if(!undo.length)return;D.paint.code.set(undo.pop());await savePaint();await show()}
let putting=Promise.resolve();
function savePaint(){const p=D.paint,o={region:[],cloth:[],body:[],parts:{}},w=P;for(let i=0;i<p.code.length;i++){const c=p.code[i];if(!c)continue;const k=c===1?o.region:c===2?o.body:p.ids[c-3]==='cloth'?o.cloth:o.parts[p.ids[c-3]]??=[];k.push(i)}
  return putting=putting.catch(()=>{}).then(async()=>{await flush();if(w!==P)return;await api('PUT',pu('paint'),o);delete D.region;await poll()})}
// 면의 이웃과, 이웃과 만나는 모서리가 오목하게 꺾인 각도(볼록하면 0)
function topo(){const m=D.mesh;if(m.nb)return m;const F=m.F,X=m.V,n=F.length/3,nv=X.length/3,nb=m.nb=new Int32Array(n*3).fill(-1),va=m.va=new Float32Array(n*3),N=m.N=new Float32Array(n*3),C=m.C=new Float32Array(n*3),E=new Map();
  for(let i=0;i<n;i++){const a=F[i*3]*3,b=F[i*3+1]*3,c=F[i*3+2]*3,u=[0,1,2].map(k=>X[b+k]-X[a+k]),v=[0,1,2].map(k=>X[c+k]-X[a+k]),q=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]],l=Math.hypot(...q)||1;for(let k=0;k<3;k++){N[i*3+k]=q[k]/l;C[i*3+k]=(X[a+k]+X[b+k]+X[c+k])/3}}
  for(let i=0;i<n;i++)for(let k=0;k<3;k++){const a=F[i*3+k],b=F[i*3+(k+1)%3],h=a<b?a*nv+b:b*nv+a,o=E.get(h);if(o===undefined){E.set(h,i*3+k);continue}const j=o/3|0;if(nb[o]>=0||j===i)continue;nb[o]=i;nb[i*3+k]=j;let s=0,d=0;for(let q=0;q<3;q++){const e=N[i*3+q]-N[j*3+q];s+=e*(C[i*3+q]-C[j*3+q]);d+=N[i*3+q]*N[j*3+q]}va[o]=va[i*3+k]=s<0?Math.acos(Math.max(-1,Math.min(1,d)))*57.29578:0}
  return m}
function flood(f,ok,ang=1e9){const{nb,va}=topo(),seen=new Uint8Array(nb.length/3),q=[f];seen[f]=1;for(let h=0;h<q.length;h++)for(let k=q[h]*3,e=k+3;k<e;k++){const j=nb[k];if(j<0||seen[j]||va[k]>ang||!ok(j))continue;seen[j]=1;q.push(j)}return q}
// 누른 곳에서 면을 따라 잰 거리 순으로, 접힌 경계를 넘지 않고 R(m)까지 채운다
function fillFrom(f,ok,ang,R){const{nb,va,C}=topo(),n=nb.length/3,D=new Float32Array(n).fill(1e9),done=new Uint8Array(n),B=[[f]],out=[],st=.005;D[f]=0;
  for(let b=0;b<B.length;b++)for(let h=0,S=B[b]||[];h<S.length;h++){const i=S[h];if(done[i])continue;done[i]=1;out.push(i);for(let k=i*3;k<i*3+3;k++){const j=nb[k];if(j<0||done[j]||va[k]>ang||!ok(j))continue;const d=D[i]+Math.hypot(C[j*3]-C[i*3],C[j*3+1]-C[i*3+1],C[j*3+2]-C[i*3+2]);if(d<D[j]&&d<=R){D[j]=d;(B[Math.max(b,d/st|0)]??=[]).push(j)}}}
  return out}
V.onpaint=e=>{
  const first=e.type==='pointerdown',sp=view==='split';if(!D.paint||!(view==='region'||sp&&D.split))return false;if(sp&&brush.tool!=='brush'&&!first)return true;
  const h=V.pick('m',e.clientX,e.clientY);if(!h)return false;const m=topo(),f=sp?D.pick[h.face]:h.face,t=sp?brush.part:brush.mode,k=t==='erase'?0:t==='region'?1:t==='body'?2:3+D.paint.ids.indexOf(t);if(k===2&&t!=="body")return false;
  const near=R=>j=>{let d=0;for(let q=0;q<3;q++)d+=(m.C[j*3+q]-h.p[q])**2;return d<R*R},sheet=k>2&&parts().find(p=>p.id===t).kind==='cloth',shown=j=>!sheet||D.split.kind[j]>0;       // 옷감을 칠할 때는 보이지 않는 안쪽 면을 건드리지 않는다
  let L;if(!sp)L=V.near('m',h,brush.size/100);
  else if(brush.tool==='piece'){const s=label(f);if(s==='body'&&first)return say('옷감이나 끈 조각을 눌러 주세요. 남긴 원본은 붓이나 채우기로 칠합니다.','warn'),true;L=flood(f,j=>label(j)===s)}
  else if(brush.tool==='fill')L=fillFrom(f,shown,brush.angle,brush.range/100);
  else if(brush.edge){const n=near(brush.size/100);L=flood(f,j=>n(j)&&shown(j)&&(!sheet||m.N[j*3]*h.dir[0]+m.N[j*3+1]*h.dir[1]+m.N[j*3+2]*h.dir[2]<.2),brush.angle)}
  else L=V.near('m',h,brush.size/100).map(j=>D.pick[j]);
  if(first)snap();const code=D.paint.code,c=V.layers.m.col;for(const i of L)code[i]=k;
  for(const i of L){const j=sp?D.inv[i]:i;if(j<0)continue;const C=sp?splitCol(i):k===0?COL.off:k===1?[235,190,90]:k===2?COL.body:COL.cloth;c[j*3]=C[0];c[j*3+1]=C[1];c[j*3+2]=C[2]}
  V.color('m',c);return true};
V.onpaintend=guard(async()=>{const u=undo[undo.length-1];if(!u||u.every((x,i)=>x===D.paint.code[i])){if(u)undo.pop();return}brushUI();await savePaint();await show();if(view==='split'){panel();if(st.stages.split!=='done')say('칠한 내용은 "옷감 분리하기"를 누르면 반영됩니다','warn')}});

// ---------- 시작 ----------
$('#project').onchange=guard(e=>open_(e.target.value));$('#file').onchange=guard(e=>{const f=e.target.files[0];e.target.value='';return upload(f)});
const sg=$('#stage');for(const t of['dragover','dragleave','drop'])sg.addEventListener(t,e=>{e.preventDefault();sg.classList.toggle('drop',t==='dragover')});sg.addEventListener('drop',guard(e=>DEMO?say('웹 데모에서는 계산할 수 없습니다','warn'):upload(e.dataTransfer.files[0])));
$('#tint').onchange=e=>{tint=e.target.checked;const s=D.sim;if(s&&V.layers.s)V.color('s',tint?simTint(s):s.color)};
addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&e.key.toLowerCase()==='z'&&V.painting&&!/INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName)||(e.ctrlKey||e.metaKey)&&e.key==='z'&&V.painting&&document.activeElement?.type==='range'){e.preventDefault();undoPaint()}});
$('#lang').onchange=guard(async e=>{await setLang(e.target.value);say(...said);$('#log').textContent=lines.length?lines.map(tr).join('\n')+'\n':'';$('#play').textContent=tr(play?'멈춤':'재생');if(!S)return;tabs();panel();if(P)await show()});
guard(async()=>{const l=firstLang();$('#lang').value=l;await setLang(l,false);if(DEMO){tab='cloth';$('.btn').hidden=true}S=await api('GET','schema');if(!S.part)return say('프로그램이 바뀌었습니다. 터미널에서 Ctrl+C로 끄고 다시 실행하세요.','bad');if(!V.gl)say('이 브라우저에서는 3D 보기(WebGL2)를 쓸 수 없습니다','bad');tabs();await projects()})();
