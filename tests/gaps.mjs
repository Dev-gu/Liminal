// Looks for open gaps and for surfaces fighting over the same spot (z-fighting), without a graphics card: from thousands of places inside the rooms it looks
// in every direction. Seeing the back of a surface, or nothing at all, means there is a gap. Two different surfaces in one plane means flicker.
// node tests/gaps.mjs [places] [seed]
import{floorSeed}from'../src/game/plan.js';import{genChunk}from'../src/game/build.js';import{buildBVH}from'../src/bvh.js';import{MAT}from'../src/game/worldgen.js';import{special}from'../src/game/plan.js';
const N=+process.argv[2]||30,S0=+process.argv[3]||5,name=Object.fromEntries(Object.entries(MAT).map(([k,v])=>[v,k])),SIZE=14.64,see=new Set([MAT.gate,MAT.water]);
const R=(()=>{let s=S0*7919+1;return()=>{s=(s*1103515245+12345)&0x7fffffff;return s/0x7fffffff}})(),gaps=new Map(),fights=new Map();let rays=0,ng=0,nf=0;
const add=(m,k,at)=>{const e=m.get(k)||{n:0,at};e.n++;m.set(k,e)};
const kinds=['down','up','pits','loop','show','land','twist'];
for(let w=0;w<N;w++){ const base=1+Math.floor(R()*1e6),fl=[0,1,-1,2,0,-3,12,5][w%8]; let cx=Math.floor(R()*40)-20,cy=Math.floor(R()*40)-20;
  if(process.argv[5]){find:for(let r=0;r<30;r++)for(let j=-r;j<=r;j++)for(let i=-r;i<=r;i++)if(special(base,fl,i,j)==='twist'){cx=i;cy=j+(w&1);break find}}else if(w%3===0){const want=kinds[(w/3|0)%7];find:for(let r=0;r<30;r++)for(let j=-r;j<=r;j++)for(let i=-r;i<=r;i++)if(special(base,fl,i,j)===want){cx=i;cy=j;break find}}
  const cs=[];for(let j=-2;j<=2;j++)for(let i=-2;i<=2;i++)for(const v of[0,1,-1]){const c=genChunk(floorSeed(base,fl+v),cx+i,cy+j,{base,fl:fl+v,n:0,ox:cx,oy:cy});c.oz=-3*v;cs.push(c)}
  let n=0;for(const c of cs)n+=c.geo.n;const P=new Float32Array(n*9),M=new Uint32Array(n),B=new Float32Array(n*6);let o=0;for(const c of cs){for(let q=0;q<c.geo.n*9;q++)P[o*9+q]=c.geo.pos[q]+(q%3===0?c.x0:q%3===1?c.y0:c.oz);M.set(c.geo.mat.subarray(0,c.geo.n),o);o+=c.geo.n}
  for(let i=0;i<n;i++)for(let k=0;k<3;k++){const a=P[i*9+k],b=P[i*9+3+k],c=P[i*9+6+k];B[i*6+k]=Math.min(a,b,c)-1e-4;B[i*6+3+k]=Math.max(a,b,c)+1e-4}
  const{nodes,idx}=buildBVH(B,n),u=new Uint32Array(nodes.buffer);
  const cast=(O,D)=>{let best=1e9,hits=[];const st=[0];while(st.length){const q=st.pop()*8;let t0=0,t1=best+.02;for(let k=0;k<3;k++){const a=(nodes[q+k]-O[k])/D[k],b=(nodes[q+4+k]-O[k])/D[k];t0=Math.max(t0,Math.min(a,b));t1=Math.min(t1,Math.max(a,b))}if(t0>t1)continue;const c=u[q+7],f=u[q+3];if(!c){st.push(f,f+1);continue}
      for(let i=f;i<f+c;i++){const T=idx[i],p=T*9;if(see.has(M[T]))continue;const e1=[P[p+3]-P[p],P[p+4]-P[p+1],P[p+5]-P[p+2]],e2=[P[p+6]-P[p],P[p+7]-P[p+1],P[p+8]-P[p+2]],N=[e1[1]*e2[2]-e1[2]*e2[1],e1[2]*e2[0]-e1[0]*e2[2],e1[0]*e2[1]-e1[1]*e2[0]],l=Math.hypot(...N);if(l<1e-9)continue;const dn=(N[0]*D[0]+N[1]*D[1]+N[2]*D[2])/l;if(Math.abs(dn)<1e-4)continue;const s=[P[p]-O[0],P[p+1]-O[1],P[p+2]-O[2]],t=(s[0]*N[0]+s[1]*N[1]+s[2]*N[2])/l/dn;if(t<1e-4||t>best+.02)continue;
        const X=[O[0]+D[0]*t-P[p],O[1]+D[1]*t-P[p+1],O[2]+D[2]*t-P[p+2]],d11=e1[0]*e1[0]+e1[1]*e1[1]+e1[2]*e1[2],d12=e1[0]*e2[0]+e1[1]*e2[1]+e1[2]*e2[2],d22=e2[0]*e2[0]+e2[1]*e2[1]+e2[2]*e2[2],a=X[0]*e1[0]+X[1]*e1[1]+X[2]*e1[2],b=X[0]*e2[0]+X[1]*e2[1]+X[2]*e2[2],q2=d11*d22-d12*d12,v=(d22*a-d12*b)/q2,w2=(d11*b-d12*a)/q2;if(v<-1e-6||w2<-1e-6||v+w2>1+1e-6)continue;
        hits.push({t,dn,m:M[T],n:N.map(v=>v/l)});if(t<best)best=t}}return hits.filter(h=>(h.t-best)*Math.abs(h.dn)<.0012&&h.t-best<.02).sort((a,b)=>a.t-b.t)};
  const mid=cs[36],bx=cs.filter(c=>!c.oz).flatMap(c=>c.boxes);for(let k=0;k<1200;k++){ const x=R()*SIZE,y=R()*SIZE;const inB=bx.some(b=>b.length<6&&x>b[0]-.05&&x<b[2]+.05&&y>b[1]-.05&&y<b[3]+.05||b.length>5&&Math.abs((x-b[7])*-b[6]+(y-b[8])*b[5])<.2&&Math.abs((x-b[7])*b[5]+(y-b[8])*b[6])<b[9]+.2);if(inB)continue; if(mid.sp==='up'||mid.sp==='down'){if(x>4.8&&x<9.85&&y>3.6&&y<11.05)continue}
    const fx=x/1.22,fy=y/1.22,i=Math.floor(fx),j=Math.floor(fy),a=fx-i,b=fy-j,rm=mid.rooms[mid.tri[(j*12+i)*4+(b<a?(b<1-a?0:1):(b<1-a?3:2))]];if(!rm||rm.type&&!mid.turn)continue; if(process.argv[5]&&!rm.type)continue;if(mid.sp==='pits'&&mid.pits?.some(q=>x>q[0]-.35&&x<q[2]+.35&&y>q[1]-.35&&y<q[3]+.35))continue;
    const z=rm.fz+.15+R()*(rm.H-rm.fz-.3),O=[x,y,z];if(rm.type){if(y<8.5?x<2.7||x>10.7||y<1.5:Math.abs(x-6.71)>1)continue} if([[1,.01,.02],[-1,.02,.01],[.01,1,.02],[.02,-1,.01],[.01,.02,1],[.02,.01,-1]].filter(D=>cast(O,D)[0]?.dn>0).length>2)continue; // inside something
    for(let r=0;r<12;r++){const A=R()*6.2832,s=R()*1.9-.75>1?1:R()*1.6-.6,cz=Math.max(-.98,Math.min(.98,s)),c=Math.sqrt(1-cz*cz),D=[Math.cos(A)*c+1e-7,Math.sin(A)*c+1e-7,cz+1e-7],h=cast(O,D);rays++;const f=h[0],t=f?.t??0,at=[base,fl,cx,cy,mid.sp||'-',...[x,y,z].map(v=>+v.toFixed(2)),'to',...D.map((d,q)=>+(O[q]+d*t).toFixed(2))].join(' ');
      if(!f){const lim=k=>D[k]>0?(43.9-O[k])/D[k]:(-29.2-O[k])/D[k],e=Math.min(lim(0),lim(1)),ze=O[2]+D[2]*e;if(ze>8||ze<-3.6){ng++;add(gaps,'nothing '+(mid.sp||''),at+' dir '+D.map(d=>d.toFixed(5)))}continue}
      if(f.t>22)continue; const F=h.filter(q=>q.dn<0);if(!F.length||f.dn>0&&!F.length){ng++;add(gaps,'back of '+name[f.m]+' '+(mid.sp||''),at);continue}
      const o2=F.find(q=>q.m!==F[0].m&&q.n[0]*F[0].n[0]+q.n[1]*F[0].n[1]+q.n[2]*F[0].n[2]>.95);if(o2){nf++;add(fights,[name[F[0].m],name[o2.m]].sort().join(' & '),at)} } }
}
const show=m=>[...m].sort((a,b)=>b[1].n-a[1].n).slice(0,+process.argv[4]||14).map(([k,e])=>`  ${e.n} × ${k}   first: ${e.at}`).join('\n');
console.log(`${rays} looks, ${ng} into gaps, ${nf} at fighting surfaces\ngaps\n${show(gaps)}\nfights\n${show(fights)}`);
