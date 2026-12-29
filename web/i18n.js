'use strict';
// 표시 언어. 코드 안의 문구는 한국어로 쓰고, 영어는 en.json 사전에서 찾는다. 규칙은 i18n.py와 같다.
const I18N={lang:'ko',d:{},p:[],fixed:[]};
const raw=x=>document.createTextNode(x);          // 작업·본·부분 이름처럼 번역하지 않을 글자
function tr(s){
  if(I18N.lang==='ko'||typeof s!=='string'||!/[가-힣]/.test(s))return s;
  if(Object.hasOwn(I18N.d,s))return I18N.d[s];
  if(s.includes('\n'))return s.split('\n').map(tr).join('\n');
  const t=s.trim();if(t!==s){const i=s.indexOf(t);return s.slice(0,i)+tr(t)+s.slice(i+t.length)}
  for(const[re,v]of I18N.p){const m=re.exec(s);if(m)return v.replace(/\{(\d)\}/g,(_,i)=>tr(m[+i+1]))}
  if(s.includes(', '))return s.split(', ').map(tr).join(', ');
  const m=/^(.+?) ([\d.]+)$/.exec(s);return m?tr(m[1])+' '+m[2]:s
}
async function setLang(l,keep=true){
  if(l!=='ko'&&!I18N.p.length)try{I18N.d=await(await fetch('en.json')).json();I18N.p=Object.keys(I18N.d).filter(k=>/\{#?\}/.test(k)).sort((a,b)=>b.length-a.length).map(k=>[new RegExp('^'+k.split(/(\{#?\})/).map(x=>x==='{}'?'(.*?)':x==='{#}'?'([\\d.]+)':x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('')+'$','s'),I18N.d[k]])}catch{l='ko'}
  I18N.lang=l;document.documentElement.lang=l;if(keep)try{localStorage.setItem('lang',l)}catch{}
  if(!I18N.fixed.length){const w=document.createTreeWalker(document.documentElement,NodeFilter.SHOW_TEXT|NodeFilter.SHOW_ELEMENT);for(let n;n=w.nextNode();){if(n.nodeType===3){if(/[가-힣]/.test(n.data)&&!n.parentElement.closest('#lang,script,#play'))I18N.fixed.push([n,'data',n.data])}else if(/[가-힣]/.test(n.getAttribute('aria-label')||''))I18N.fixed.push([n,'ariaLabel',n.getAttribute('aria-label')])}}
  for(const[n,k,v]of I18N.fixed)n[k]=tr(v)
}
// 고른 적이 없으면 브라우저 언어를 따른다
function firstLang(){let l;try{l=localStorage.getItem('lang')}catch{}return['ko','en'].includes(l)?l:(navigator.language||'').startsWith('ko')?'ko':'en'}
