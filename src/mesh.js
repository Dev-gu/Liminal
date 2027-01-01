// Editable polygon mesh and primitives, plus conversion to the renderer's triangle soup.
import { V, M, noise2 } from './math.js';
export class Mesh {
  constructor(){ this.v=[]; this.f=[]; } // v: [x,y,z]; f: {i:[vertex ids], uv:[[u,v]..], m:slot, s:smooth}
  vert(x,y,z){ this.v.push([x,y,z]); return this.v.length-1; }
  face(i,uv=null,m=0,s=false){ this.f.push({i,uv,m,s}); return this; }
  clone(){ const o=new Mesh(); o.v=this.v.map(a=>a.slice()); o.f=this.f.map(f=>({i:f.i.slice(),uv:f.uv&&f.uv.map(a=>a.slice()),m:f.m,s:f.s})); return o; }
  add(o,mat=null,slot=null){ const b=this.v.length; for(const p of o.v)this.v.push(mat?M.pt(mat,p):p.slice());
    const flip=mat&&M.det3(mat)<0;
    for(const f of o.f){ const g={i:f.i.map(k=>k+b),uv:f.uv&&f.uv.map(a=>a.slice()),m:slot??f.m,s:f.s}; if(flip){g.i.reverse();g.uv&&g.uv.reverse()} this.f.push(g);} return this; }
  normal(f){ let n=[0,0,0]; const k=f.i.length; for(let a=0;a<k;a++){ const p=this.v[f.i[a]],q=this.v[f.i[(a+1)%k]]; n[0]+=(p[1]-q[1])*(p[2]+q[2]);n[1]+=(p[2]-q[2])*(p[0]+q[0]);n[2]+=(p[0]-q[0])*(p[1]+q[1]); } return V.norm(n); }
  // Box with UVs in metres, so tile and wallpaper sizes stay true whatever the box size.
  box(a,b,slot=0,skip=''){ const [x0,y0,z0]=a,[x1,y1,z1]=b,s=this.v.length;
    for(const p of [[x0,y0,z0],[x1,y0,z0],[x1,y1,z0],[x0,y1,z0],[x0,y0,z1],[x1,y0,z1],[x1,y1,z1],[x0,y1,z1]])this.v.push(p);
    const F=(k,i,ax)=>{ if(skip.includes(k))return; const q=i.map(n=>this.v[s+n]); this.face(i.map(n=>n+s),q.map(p=>[p[ax[0]],p[ax[1]]]),slot); };
    F('b',[0,3,2,1],[0,1]);F('t',[4,5,6,7],[0,1]);F('s',[0,1,5,4],[0,2]);F('n',[2,3,7,6],[0,2]);F('w',[3,0,4,7],[1,2]);F('e',[1,2,6,5],[1,2]); return this; }
  toTris(){ return toTris(this); }
}
export function toTris(m){
  let n=0; for(const f of m.f)n+=Math.max(0,f.i.length-2);
  const pos=new Float32Array(n*9),nrm=new Float32Array(n*9),uv=new Float32Array(n*6),mat=new Uint32Array(n),face=new Uint32Array(n);
  const fn=m.f.map(f=>m.normal(f)); let vn=null;
  if(m.f.some(f=>f.s)){ vn=m.v.map(()=>[0,0,0]); const E=[]; m.f.forEach((f,k)=>{ if(!f.s)return; const I=f.i,L=I.length,N=fn[k];
      for(let a=0;a<L;a++){ const p=m.v[I[a]],r=m.v[I[a+1===L?0:a+1]],x=r[0]-p[0],y=r[1]-p[1],z=r[2]-p[2],l=Math.hypot(x,y,z)||1; E[a*3]=x/l;E[a*3+1]=y/l;E[a*3+2]=z/l; } // each edge once: from its other end it only points the other way
      for(let a=0;a<L;a++){ const q=a*3,r=(a?a-1:L-1)*3,w=Math.acos(Math.max(-1,Math.min(1,E[q]*-E[r]+E[q+1]*-E[r+1]+E[q+2]*-E[r+2])))||0,t=vn[I[a]]; t[0]+=N[0]*w;t[1]+=N[1]*w;t[2]+=N[2]*w; } }); vn=vn.map(V.norm); }
  let t=0; for(let k=0;k<m.f.length;k++){ const f=m.f[k]; for(const T of triangulate(m,f,fn[k])){ for(let j=0;j<3;j++){ const q=T[j],p=m.v[f.i[q]],N=f.s&&vn?vn[f.i[q]]:fn[k],w=f.uv?f.uv[q]:p,o=t*9+j*3,u=t*6+j*2;
        pos[o]=p[0];pos[o+1]=p[1];pos[o+2]=p[2];nrm[o]=N[0];nrm[o+1]=N[1];nrm[o+2]=N[2];uv[u]=w[0];uv[u+1]=w[1]; } mat[t]=f.m; face[t]=k; t++; } }
  return {pos,nrm,uv,mat,face,n:t};
}
function bad(a,b,c,n){ const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2],u=c[0]-a[0],v=c[1]-a[1],w=c[2]-a[2]; return (y*w-z*v)*n[0]+(z*u-x*w)*n[1]+(x*v-y*u)*n[2]<=1e-14; }
function triangulate(m,f,n){ const L=f.i.length; if(L<3)return[]; if(L===3)return[[0,1,2]];
  if(L===4){ const p=m.v[f.i[0]],q=m.v[f.i[1]],r=m.v[f.i[2]],s=m.v[f.i[3]]; return bad(p,q,r,n)||bad(p,r,s,n)?[[0,1,3],[1,2,3]]:[[0,1,2],[0,2,3]]; }
  // ear clipping
  const ax=Math.abs(n[0])>Math.abs(n[1])?(Math.abs(n[0])>Math.abs(n[2])?0:2):(Math.abs(n[1])>Math.abs(n[2])?1:2),U=(ax+1)%3,W=(ax+2)%3,sg=n[ax]<0?-1:1;
  const p=f.i.map(i=>[m.v[i][U],m.v[i][W]*1]),cr=(a,b,c)=>((p[b][0]-p[a][0])*(p[c][1]-p[a][1])-(p[b][1]-p[a][1])*(p[c][0]-p[a][0]))*sg;
  const ids=f.i.map((_,i)=>i),out=[]; let guard=0;
  while(ids.length>3&&guard++<5000){ let cut=false; for(let i=0;i<ids.length;i++){ const a=ids[(i+ids.length-1)%ids.length],b=ids[i],c=ids[(i+1)%ids.length]; if(cr(a,b,c)<=1e-14)continue;
      if(ids.some(q=>q!==a&&q!==b&&q!==c&&cr(a,b,q)>=0&&cr(b,c,q)>=0&&cr(c,a,q)>=0))continue; out.push([a,b,c]);ids.splice(i,1);cut=true;break; } if(!cut)break; }
  for(let i=1;i+1<ids.length;i++)out.push([ids[0],ids[i],ids[i+1]]); return out; }

export const prim = {
  plane({size=2,cuts=1}={}){ const m=new Mesh(),n=cuts,h=size/2; for(let j=0;j<=n;j++)for(let i=0;i<=n;i++)m.vert(-h+size*i/n,-h+size*j/n,0);
    for(let j=0;j<n;j++)for(let i=0;i<n;i++){const a=j*(n+1)+i;m.face([a,a+1,a+n+2,a+n+1],[[i/n,j/n],[(i+1)/n,j/n],[(i+1)/n,(j+1)/n],[i/n,(j+1)/n]]);} return m; },
  cube({size=2}={}){ const h=size/2,m=new Mesh(); m.box([-h,-h,-h],[h,h,h]); for(const f of m.f)f.uv=[[0,0],[1,0],[1,1],[0,1]]; return m; },
  sphere({radius=1,segments=48,rings=24}={}){ const m=new Mesh(),S=segments,R=rings; const top=m.vert(0,0,radius); for(let j=1;j<R;j++)for(let i=0;i<S;i++){const t=Math.PI*j/R,p=2*Math.PI*i/S;m.vert(radius*Math.sin(t)*Math.cos(p),radius*Math.sin(t)*Math.sin(p),radius*Math.cos(t))} const bot=m.vert(0,0,-radius);
    const id=(j,i)=>1+(j-1)*S+i%S,uv=(j,i)=>[i/S,1-j/R]; for(let i=0;i<S;i++){m.face([top,id(1,i),id(1,i+1)],[[(i+.5)/S,1],uv(1,i),uv(1,i+1)],0,true);for(let j=1;j<R-1;j++)m.face([id(j,i),id(j+1,i),id(j+1,i+1),id(j,i+1)],[uv(j,i),uv(j+1,i),uv(j+1,i+1),uv(j,i+1)],0,true);m.face([id(R-1,i),bot,id(R-1,i+1)],[uv(R-1,i),[(i+.5)/S,0],uv(R-1,i+1)],0,true)} return m; },
  cylinder({radius=1,depth=2,segments=48,top=null,caps=true}={}){ const m=new Mesh(),S=segments,r2=top??radius,h=depth/2; for(let i=0;i<S;i++){const p=2*Math.PI*i/S;m.vert(radius*Math.cos(p),radius*Math.sin(p),-h)}
    if(r2>1e-6)for(let i=0;i<S;i++){const p=2*Math.PI*i/S;m.vert(r2*Math.cos(p),r2*Math.sin(p),h)} else m.vert(0,0,h);
    const c=(i,r)=>[.5+.5*Math.cos(2*Math.PI*i/S)*r,.5+.5*Math.sin(2*Math.PI*i/S)*r];
    for(let i=0;i<S;i++){const j=(i+1)%S; r2>1e-6?m.face([i,j,S+j,S+i],[[i/S,0],[(i+1)/S,0],[(i+1)/S,1],[i/S,1]],0,true):m.face([i,j,S],[[i/S,0],[(i+1)/S,0],[(i+.5)/S,1]],0,true)}
    if(caps){const r=[...Array(S).keys()];m.face(r.slice().reverse(),r.slice().reverse().map(i=>c(i,1)));if(r2>1e-6)m.face(r.map(i=>i+S),r.map(i=>c(i,1)))}
    if(caps){/* split cap verts so the rim shades sharp */const n=m.f.length,caps2=r2>1e-6?2:1;for(let k=n-caps2;k<n;k++){const f=m.f[k];f.i=f.i.map(v=>m.vert(...m.v[v]))}} return m; },
  cone({radius=1,depth=2,segments=48}={}){ return prim.cylinder({radius,depth,segments,top:0}); },
  torus({radius=1,tube=.25,segments=64,sides=20}={}){ const m=new Mesh(),S=segments,T=sides; for(let i=0;i<S;i++)for(let j=0;j<T;j++){const a=2*Math.PI*i/S,b=2*Math.PI*j/T,r=radius+tube*Math.cos(b);m.vert(r*Math.cos(a),r*Math.sin(a),tube*Math.sin(b))}
    const id=(i,j)=>(i%S)*T+j%T; for(let i=0;i<S;i++)for(let j=0;j<T;j++)m.face([id(i,j),id(i+1,j),id(i+1,j+1),id(i,j+1)],[[i/S,j/T],[(i+1)/S,j/T],[(i+1)/S,(j+1)/T],[i/S,(j+1)/T]],0,true); return m; },
};
// Round tube along a path; good for pipes and handrails.
export function tube(path,r=.03,sides=16,slot=0,closed=false){ const m=new Mesh(),n=path.length; let up=null; const rings=[];
  for(let k=0;k<n;k++){ const a=path[Math.max(0,k-1)],b=path[Math.min(n-1,k+1)],t=V.norm(V.sub(b,a)); if(!up){up=Math.abs(t[2])<.9?[0,0,1]:[1,0,0]} let x=V.norm(V.cross(up,t)),y=V.cross(t,x);up=y;
    let s=1; if(k>0&&k<n-1){const d=V.dot(V.norm(V.sub(path[k],path[k-1])),V.norm(V.sub(path[k+1],path[k])));s=Math.min(1.6,1/Math.sqrt(Math.max(.2,(1+d)/2)))}
    rings.push([...Array(sides).keys()].map(i=>{const p=2*Math.PI*i/sides;return m.vert(...V.add(path[k],V.add(V.mul(x,r*Math.cos(p)*s),V.mul(y,r*Math.sin(p)))))})); }
  let L=0; for(let k=0;k+1<n;k++){const l=V.len(V.sub(path[k+1],path[k]));for(let i=0;i<sides;i++){const j=(i+1)%sides;m.face([rings[k][i],rings[k][j],rings[k+1][j],rings[k+1][i]],[[i/sides,L],[(i+1)/sides,L],[(i+1)/sides,L+l],[i/sides,L+l]],slot,true)}L+=l}
  const cap=(ring,rev)=>{const q=ring.map(i=>m.vert(...m.v[i]));if(rev)q.reverse();m.face(q,q.map(()=>[0,0]),slot)}; cap(rings[0],true);cap(rings[n-1],false); return m; }
// Rounds the corners of a polyline
export function roundPath(p,r=.1,steps=6){ const o=[p[0]]; for(let i=1;i+1<p.length;i++){const a=V.sub(p[i-1],p[i]),b=V.sub(p[i+1],p[i]),l=Math.min(r,V.len(a)*.49,V.len(b)*.49),A=V.mad(p[i],V.norm(a),l),B=V.mad(p[i],V.norm(b),l);for(let k=0;k<=steps;k++){const t=k/steps;o.push(V.lerp(V.lerp(A,p[i],t),V.lerp(p[i],B,t),t))}} o.push(p[p.length-1]); return o; }
export function heightfield(x0,y0,x1,y1,nx,ny,h,slot=0){ const m=new Mesh(); for(let j=0;j<=ny;j++)for(let i=0;i<=nx;i++){const x=x0+(x1-x0)*i/nx,y=y0+(y1-y0)*j/ny;m.vert(x,y,h(x,y))}
  for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const a=j*(nx+1)+i,q=[a,a+1,a+nx+2,a+nx+1];m.face(q,q.map(k=>[m.v[k][0],m.v[k][1]]),slot,true)} return m; }
export function lathe(profile,segments=64,slot=0){ const m=new Mesh(),S=segments,n=profile.length; for(const[r,z]of profile)for(let i=0;i<S;i++){const a=2*Math.PI*i/S;m.vert(r*Math.cos(a),r*Math.sin(a),z)}
  for(let k=0;k+1<n;k++)for(let i=0;i<S;i++){const j=(i+1)%S;m.face([k*S+i,k*S+j,k*S+S+j,k*S+S+i],[[i/S,k/(n-1)],[(i+1)/S,k/(n-1)],[(i+1)/S,(k+1)/(n-1)],[i/S,(k+1)/(n-1)]],slot,true)} return m; }

// ---- modifiers ----
export const modifiers = {
  array:{label:'Array',def:{count:3,x:2.2,y:0,z:0},run(m,p){const o=new Mesh();for(let i=0;i<Math.max(1,p.count|0);i++)o.add(m,M.trans([p.x*i,p.y*i,p.z*i]));return o}},
  mirror:{label:'Mirror',def:{x:true,y:false,z:false},run(m,p){let o=m.clone();[['x',0],['y',1],['z',2]].forEach(([k,a])=>{if(p[k]){const s=[1,1,1];s[a]=-1;const c=o.clone();o.add(c,M.scale(s))}});return weld(o,1e-5)}},
  subsurf:{label:'Subdivision Surface',def:{levels:2},run(m,p){let o=m;for(let i=0;i<Math.min(5,p.levels|0);i++)o=catmullClark(o);return o}},
  solidify:{label:'Solidify',def:{thickness:.05},run(m,p){const o=m.clone(),n=m.v.length,N=m.v.map(()=>[0,0,0]);m.f.forEach(f=>{const k=m.normal(f);f.i.forEach(i=>N[i]=V.add(N[i],k))});m.v.forEach((q,i)=>o.v.push(V.mad(q,V.norm(N[i]),-p.thickness)));const E=edges(m);
      m.f.forEach(f=>o.f.push({i:f.i.map(i=>i+n).reverse(),uv:f.uv&&f.uv.slice().reverse(),m:f.m,s:f.s}));for(const e of E.values())if(e.f.length===1){const[a,b]=e.dir;o.face([b,a,a+n,b+n],null,m.f[e.f[0]].m)}return o}},
  displace:{label:'Displace',def:{strength:.2,scale:1,seed:0},run(m,p){const o=m.clone(),N=m.v.map(()=>[0,0,0]);m.f.forEach(f=>{const k=m.normal(f);f.i.forEach(i=>N[i]=V.add(N[i],k))});o.v=m.v.map((q,i)=>V.mad(q,V.norm(N[i]),p.strength*(noise2(q[0]*p.scale+p.seed,q[1]*p.scale+q[2]*p.scale*1.7)*.7+noise2(q[0]*p.scale*2.1+q[2],q[1]*p.scale*2.1+p.seed)*.3)));return o}},
};
export function edges(m){ const E=new Map(); m.f.forEach((f,k)=>{const L=f.i.length;for(let a=0;a<L;a++){const p=f.i[a],q=f.i[(a+1)%L],key=p<q?p+'_'+q:q+'_'+p;let e=E.get(key);if(!e)E.set(key,e={v:[Math.min(p,q),Math.max(p,q)],dir:[p,q],f:[]});e.f.push(k)}}); return E; }
export function weld(m,eps=1e-5){ const map=new Map(),o=new Mesh(),r=m.v.map(p=>{const k=p.map(x=>Math.round(x/eps)).join();let i=map.get(k);if(i===undefined){i=o.v.length;o.v.push(p.slice());map.set(k,i)}return i});
  for(const f of m.f){const i=[],uv=[];f.i.forEach((v,k)=>{const w=r[v];if(i[i.length-1]!==w&&!(k===f.i.length-1&&i[0]===w)){i.push(w);f.uv&&uv.push(f.uv[k])}});if(i.length>2)o.f.push({i,uv:f.uv?uv:null,m:f.m,s:f.s})} return o; }
export function catmullClark(src){ const m=weld(src),E=edges(m),o=new Mesh(),n=m.v.length,avg=a=>a.reduce((s,p)=>V.add(s,p),[0,0,0]).map(x=>x/a.length);
  const fp=m.f.map(f=>avg(f.i.map(i=>m.v[i]))),vf=m.v.map(()=>[]),ve=m.v.map(()=>[]); m.f.forEach((f,k)=>f.i.forEach(i=>vf[i].push(k))); for(const e of E.values()){ve[e.v[0]].push(e);ve[e.v[1]].push(e)}
  m.v.forEach((p,i)=>{const b=ve[i].filter(e=>e.f.length===1); if(b.length){const q=b.map(e=>m.v[e.v[0]===i?e.v[1]:e.v[0]]);o.v.push(b.length===2?V.add(V.mul(p,.75),V.mul(V.add(q[0],q[1]),.125)):p.slice());return}
    const k=vf[i].length;if(!k){o.v.push(p.slice());return}const F=avg(vf[i].map(f=>fp[f])),R=avg(ve[i].map(e=>V.mul(V.add(m.v[e.v[0]],m.v[e.v[1]]),.5)));o.v.push(V.mul(V.add(V.add(F,V.mul(R,2)),V.mul(p,k-3)),1/k))});
  fp.forEach(p=>o.v.push(p)); for(const e of E.values()){e.id=o.v.length;const a=m.v[e.v[0]],b=m.v[e.v[1]];o.v.push(e.f.length===2?avg([a,b,fp[e.f[0]],fp[e.f[1]]]):V.mul(V.add(a,b),.5))}
  m.f.forEach((f,k)=>{const L=f.i.length,u=f.uv,um=u&&u.reduce((s,a)=>[s[0]+a[0]/L,s[1]+a[1]/L],[0,0]),h=(a,b)=>[(a[0]+b[0])/2,(a[1]+b[1])/2],id=(p,q)=>E.get(p<q?p+'_'+q:q+'_'+p).id;
    for(let a=0;a<L;a++){const nx=(a+1)%L,pv=(a+L-1)%L;o.face([f.i[a],id(f.i[a],f.i[nx]),n+k,id(f.i[pv],f.i[a])],u&&[u[a],h(u[a],u[nx]),um,h(u[pv],u[a])],f.m,true)}}); return o; }
