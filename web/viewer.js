// WebGL2 뷰어: 외부 라이브러리 없이 면 단위 색, 반투명 겹쳐 보기, 붓 선택, 프레임 재생을 처리한다
class Viewer{
  constructor(cv){
    this.cv=cv;const gl=this.gl=cv.getContext('webgl2',{antialias:true,alpha:true});this.layers={};this.yaw=.5;this.pitch=.08;this.dist=3;this.target=[0,0,.8];this.onpaint=null;this.painting=false;
    if(!gl)return;
    const sh=(t,s)=>{const o=gl.createShader(t);gl.shaderSource(o,s);gl.compileShader(o);if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(o));return o};
    const p=this.p=gl.createProgram();
    gl.attachShader(p,sh(gl.VERTEX_SHADER,`#version 300 es
layout(location=0) in vec3 a;layout(location=1) in vec4 c;uniform mat4 m;uniform vec3 eye;out vec3 v;out vec4 k;void main(){v=a-eye;k=c;gl_Position=m*vec4(a,1.);gl_PointSize=7.;}`));
    gl.attachShader(p,sh(gl.FRAGMENT_SHADER,`#version 300 es
precision highp float;in vec3 v;in vec4 k;uniform float alpha,lit;out vec4 o;void main(){if(lit<.5){o=k;return;}vec3 n=normalize(cross(dFdx(v),dFdy(v))),e=normalize(-v);float d=abs(dot(n,e)),s=max(dot(n*sign(dot(n,e)),normalize(vec3(-.4,-.5,.8))),0.);o=vec4(k.rgb*mix(1.,.32+.38*d+.42*s,lit)*alpha,alpha);}`));
    gl.linkProgram(p);this.u={};for(const n of['m','eye','alpha','lit'])this.u[n]=gl.getUniformLocation(p,n);
    new ResizeObserver(()=>this.draw()).observe(cv);this.input();
  }
  // V: 정점, F: 면(없으면 선), color: 면마다 rgb(0~255)
  set(name,V,F,color,opt={}){
    const gl=this.gl;if(!gl)return;let L=this.layers[name];if(!L){L=this.layers[name]={vao:gl.createVertexArray(),pb:gl.createBuffer(),cb:gl.createBuffer()};gl.bindVertexArray(L.vao);gl.bindBuffer(gl.ARRAY_BUFFER,L.pb);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);gl.bindBuffer(gl.ARRAY_BUFFER,L.cb);gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,4,gl.UNSIGNED_BYTE,true,0,0)}
    Object.assign(L,{V,F,alpha:1,lit:1,mode:gl.TRIANGLES,show:true,over:false},opt);this.color(name,color);this.pos(name,V)
  }
  pos(name,V){const L=this.layers[name],gl=this.gl,f=L.F,P=L.P&&L.P.length===f.length*3?L.P:(L.P=new Float32Array(f.length*3));for(let i=0,j=0;i<f.length;i++){const a=f[i]*3;P[j++]=V[a];P[j++]=V[a+1];P[j++]=V[a+2]}L.V=V;gl.bindBuffer(gl.ARRAY_BUFFER,L.pb);gl.bufferData(gl.ARRAY_BUFFER,P,gl.DYNAMIC_DRAW);this.draw()}
  // 숨길 면은 null 대신 알파 0으로 준다(hide 배열)
  color(name,c,hide){const L=this.layers[name],gl=this.gl,k=L.mode===gl.TRIANGLES||L.mode===undefined?3:L.mode===gl.LINES?2:1,n=L.F.length/k,C=new Uint8Array(L.F.length*4);for(let i=0,j=0;i<n;i++)for(let q=0;q<k;q++){C[j++]=c[i*3];C[j++]=c[i*3+1];C[j++]=c[i*3+2];C[j++]=255}L.col=c;gl.bindBuffer(gl.ARRAY_BUFFER,L.cb);gl.bufferData(gl.ARRAY_BUFFER,C,gl.DYNAMIC_DRAW);this.draw()}
  remove(...n){for(const k of n){const L=this.layers[k];if(!L)continue;this.gl.deleteBuffer(L.pb);this.gl.deleteBuffer(L.cb);this.gl.deleteVertexArray(L.vao);delete this.layers[k]}this.draw()}
  clear(){this.remove(...Object.keys(this.layers))}
  fit(V){let a=[1e9,1e9,1e9],b=[-1e9,-1e9,-1e9];for(let i=0;i<V.length;i++){const k=i%3;if(V[i]<a[k])a[k]=V[i];if(V[i]>b[k])b[k]=V[i]}this.target=a.map((x,i)=>(x+b[i])/2);this.dist=Math.max(b[2]-a[2],(b[0]-a[0])*.9)*1.75;this.draw()}
  cam(){const c=Math.cos(this.pitch),d=[Math.sin(this.yaw)*c,-Math.cos(this.yaw)*c,Math.sin(this.pitch)],e=this.target.map((t,i)=>t+d[i]*this.dist),r=[Math.cos(this.yaw),Math.sin(this.yaw),0],u=[d[1]*r[2]-d[2]*r[1],d[2]*r[0]-d[0]*r[2],d[0]*r[1]-d[1]*r[0]];return{d,e,r,u,f:1/Math.tan(.35),as:this.cv.clientWidth/Math.max(this.cv.clientHeight,1)}}
  draw(){if(this.q||!this.gl)return;this.q=requestAnimationFrame(()=>{this.q=0;this.render()})}
  render(){
    const gl=this.gl,cv=this.cv,dpr=Math.min(devicePixelRatio||1,2),w=cv.clientWidth*dpr|0,h=cv.clientHeight*dpr|0;if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h}
    const{d,e,r,u,f,as}=this.cam(),n=this.dist*.02,F=this.dist*20,dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],A=(F+n)/(n-F),B=2*F*n/(n-F),t=[-dot(r,e),-dot(u,e),-dot(d,e)],m=new Float32Array(16);
    for(let i=0;i<3;i++){m[i*4]=r[i]*f/as;m[i*4+1]=u[i]*f;m[i*4+2]=d[i]*A;m[i*4+3]=-d[i]}m[12]=t[0]*f/as;m[13]=t[1]*f;m[14]=t[2]*A+B;m[15]=-t[2];
    gl.viewport(0,0,w,h);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.useProgram(this.p);gl.uniformMatrix4fv(this.u.m,false,m);gl.uniform3fv(this.u.eye,e);gl.enable(gl.DEPTH_TEST);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
    const go=L=>{gl.bindVertexArray(L.vao);gl.uniform1f(this.u.alpha,L.alpha);gl.uniform1f(this.u.lit,L.lit);gl.drawArrays(L.mode,0,L.F.length)},all=Object.values(this.layers).filter(L=>L.show&&L.F.length);
    gl.disable(gl.BLEND);gl.depthFunc(gl.LESS);all.filter(L=>L.alpha>=1&&!L.over).forEach(go);
    for(const L of all.filter(L=>L.alpha<1&&!L.over)){gl.colorMask(false,false,false,false);gl.depthFunc(gl.LESS);go(L);gl.colorMask(true,true,true,true);gl.enable(gl.BLEND);gl.depthFunc(gl.EQUAL);go(L);gl.disable(gl.BLEND)}   // 깊이부터 그려 가장 앞 겹만 비친다
    gl.disable(gl.DEPTH_TEST);all.filter(L=>L.over).forEach(go)
  }
  ray(x,y){const b=this.cv.getBoundingClientRect(),{d,e,r,u,f,as}=this.cam(),a=((x-b.left)/b.width*2-1)*as/f,c=(1-(y-b.top)/b.height*2)/f,v=[0,1,2].map(i=>r[i]*a+u[i]*c-d[i]),l=Math.hypot(...v);return[e,v.map(q=>q/l)]}
  pick(name,x,y){
    const L=this.layers[name];if(!L)return null;const[o,d]=this.ray(x,y),P=L.P;let T=1e9,hit=-1;
    for(let i=0;i<P.length;i+=9){const ax=P[i],ay=P[i+1],az=P[i+2],e1=P[i+3]-ax,e2=P[i+4]-ay,e3=P[i+5]-az,g1=P[i+6]-ax,g2=P[i+7]-ay,g3=P[i+8]-az,p1=d[1]*g3-d[2]*g2,p2=d[2]*g1-d[0]*g3,p3=d[0]*g2-d[1]*g1,D=e1*p1+e2*p2+e3*p3;if(Math.abs(D)<1e-14)continue;const s1=o[0]-ax,s2=o[1]-ay,s3=o[2]-az,U=(s1*p1+s2*p2+s3*p3)/D;if(U<0||U>1)continue;const q1=s2*e3-s3*e2,q2=s3*e1-s1*e3,q3=s1*e2-s2*e1,W=(d[0]*q1+d[1]*q2+d[2]*q3)/D;if(W<0||U+W>1)continue;const t=(g1*q1+g2*q2+g3*q3)/D;if(t>1e-6&&t<T){T=t;hit=i/9}}
    return hit<0?null:{face:hit,p:o.map((v,i)=>v+d[i]*T),dir:d}
  }
  // 맞은 점 둘레에서 카메라를 향한 면만 고른다
  near(name,h,R){const P=this.layers[name].P,out=[],[x,y,z]=h.p,d=h.dir;for(let i=0;i<P.length;i+=9){const a=(P[i]+P[i+3]+P[i+6])/3-x,b=(P[i+1]+P[i+4]+P[i+7])/3-y,c=(P[i+2]+P[i+5]+P[i+8])/3-z;if(a*a+b*b+c*c>R*R)continue;const e1=P[i+3]-P[i],e2=P[i+4]-P[i+1],e3=P[i+5]-P[i+2],g1=P[i+6]-P[i],g2=P[i+7]-P[i+1],g3=P[i+8]-P[i+2];if((e2*g3-e3*g2)*d[0]+(e3*g1-e1*g3)*d[1]+(e1*g2-e2*g1)*d[2]<0)out.push(i/9)}if(!out.includes(h.face))out.push(h.face);return out}
  input(){
    const c=this.cv,ps=new Map();let mode=null,gap=0;
    c.oncontextmenu=e=>e.preventDefault();
    c.onpointerdown=e=>{c.setPointerCapture(e.pointerId);ps.set(e.pointerId,[e.clientX,e.clientY]);mode=ps.size>1||e.button===2||e.shiftKey?'pan':this.painting&&e.button===0&&!e.altKey?'paint':'orbit';if(mode==='paint'&&!this.onpaint?.(e))mode='orbit';gap=0};
    c.onpointermove=e=>{const o=ps.get(e.pointerId);if(!o)return;const dx=e.clientX-o[0],dy=e.clientY-o[1];ps.set(e.pointerId,[e.clientX,e.clientY]);
      if(ps.size===2){const[a,b]=[...ps.values()],g=Math.hypot(a[0]-b[0],a[1]-b[1]);if(gap)this.dist*=gap/g;gap=g}
      if(mode==='paint'){const n=Math.max(1,Math.ceil(Math.hypot(dx,dy)/10));for(let i=1;i<=n;i++)this.onpaint?.({clientX:o[0]+dx*i/n,clientY:o[1]+dy*i/n});return}   // 빠르게 끌어도 끊기지 않게 사이를 채운다
      if(mode==='orbit'){this.yaw-=dx*.008;this.pitch=Math.max(-1.5,Math.min(1.5,this.pitch+dy*.008))}else{const{r,u}=this.cam(),k=this.dist*.72/c.clientHeight;this.target=this.target.map((t,i)=>t-r[i]*dx*k+u[i]*dy*k)}this.draw()};
    c.onpointerup=c.onpointercancel=e=>{ps.delete(e.pointerId);if(mode==='paint')this.onpaintend?.();mode=null};
    c.addEventListener('wheel',e=>{e.preventDefault();this.dist*=Math.exp(e.deltaY*.0012);this.draw()},{passive:false})
  }
}
