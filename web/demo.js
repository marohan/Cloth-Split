'use strict';
// 웹 데모: 서버 대신 미리 계산해 둔 파일(data/)을 읽는다. 바꾼 것은 이 화면에만 남고 저장되지 않는다. build_web.py가 만든 묶음에만 들어간다
{
  let index;const mem={};
  async function get(u,total){
    const r=await fetch(u);if(!r.ok)throw Error('샘플 파일을 읽지 못했습니다. 파일을 직접 열지 말고 웹 서버에서 여세요.');
    let n=0,p=0;const s=r.body.pipeThrough(new TransformStream({transform(c,o){n+=c.length;const q=Math.min(99,n/total*100|0);if(total>3e6&&q>p){p=q;say(`샘플을 불러오는 중 ${q}%`)}o.enqueue(c)}}));
    let b=await new Response(s).arrayBuffer();const h=new Uint8Array(b,0,2);
    if(h[0]===31&&h[1]===139)b=await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();        // 호스팅이 gzip으로 알아보고 헤더를 붙이면 브라우저가 이미 풀어 준다
    if(p)say('');return unpack(b)}
  // 두 번 뺀 차이를 되돌려 {q: 프레임 x 정점 x 3}으로 만든다
  function unsim(s){
    const[f,v]=s.shape,n=v*3,q=new Uint16Array(f*n),k=(65535/((1<<s.bits)-1)),a=new Int32Array(n),d=new Int32Array(n);
    for(let i=0;i<f;i++){for(let c=0,j=i*n;c<3;c++)for(let x=c;x<n;x+=3,j++){const z=s.lob[j]|s.hib[j]<<8,e=z>>>1^-(z&1);d[x]+=e;a[x]+=d[x];q[i*n+x]=(a[x]&65535)*k}}
    q.shape=[f,v,3];delete s.lob;delete s.hib;return Object.assign(s,{q})}
  window.DEMO_API=async(m,u,b)=>{
    if(location.protocol==='file:')throw Error('샘플 파일을 읽지 못했습니다. 파일을 직접 열지 말고 웹 서버에서 여세요. / Open this page from a web server, not directly from disk.');
    index??=await(await fetch('data/index.json')).json();window.DEMO_LINK=index.link||(/^[\w-]+\.github\.io$/.test(location.hostname)?`https://github.com/${location.hostname.split('.')[0]}/${location.pathname.split('/')[1]}`:'');
    if(u==='schema')return index.schema;if(u==='projects'&&m==='GET')return index.projects.map(p=>p.name);
    const[,name,what]=u.split('?')[0].split('/').map(decodeURIComponent),i=index.projects.findIndex(p=>p.name===name),p=index.projects[i];if(!p||m==='POST')throw Error('웹 데모에서는 계산할 수 없습니다');
    if(what==='state')return structuredClone(p.state);
    if(m==='PUT'){if(what==='config')p.state.config=structuredClone(b);return what==='config'?structuredClone(p.state):{ok:true}}
    const k=i+'_'+what;if(what!=='paint')for(const o in mem)if(!o.startsWith(i+'_'))delete mem[o];        // 다른 샘플은 메모리에서 내린다
    return mem[k]??=await get(`data/${k}.bin`,p.size[what]).then(o=>what==='sim'?unsim(o):o)}
}
