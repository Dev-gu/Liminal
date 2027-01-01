// A lamp in the ceiling as it is really made: a steel tray above the ceiling with tubes in it, and a sheet of ribbed plastic under them.
import { MAT } from './worldgen.js'; import { TUBEMAT } from './lights.js';
let NM=null; const tubeMat=mat=>{NM??=Object.fromEntries(Object.entries(TUBEMAT).map(([a,b])=>[MAT[a],MAT[b]]));return NM[mat]??mat};
export const DEEP=.098, TUBE=.0128, GAP=.19; // depth of the tray, radius of a tube, how far tubes lie apart
// Where the tubes of a lamp of w by d metres lie: which way they run, how long they are, and where each is across. tools and the add-on count on the same rule
export const tubesOf=(w,d)=>{const long=w>=d,L=long?w:d,S=long?d:w,big=S>1&&L-S>.05,n=big?4:Math.max(1,Math.round(S/GAP)),len=big?Math.min(1.2,L-.03):L-.075;return{long,len,r:big?.01905:TUBE,at:Array.from({length:n},(_,i)=>((i+.5)/n-.5)*S*(n>1?.98:1))}};
// m: the mesh. The opening is x0,y0 to x1,y1 in the ceiling at height z, zl is where the plastic lies, mat is the light of the tubes
export function troffer(m,x0,y0,x1,y1,z,zl,mat){ mat=tubeMat(mat);
  const cx=(x0+x1)/2,cy=(y0+y1)/2,w=x1-x0,d=y1-y0,T=tubesOf(w,d),q=T.long?(a,b,h)=>[cx+a,cy+b,h]:(a,b,h)=>[cx-b,cy+a,h],L=(T.long?w:d)/2,S=(T.long?d:w)/2;
  const f=(P,mt,uv,s=false)=>m.face(P.map(p=>m.vert(...q(...p))),uv||P.map(p=>[p[0]+p[2],p[1]+p[2]]),mt,s);
  // the plastic, seen from below. Its picture runs along the tubes
  const uv=[[0,0],[0,1],[1,1],[1,0]]; f([[-L,-S,zl],[-L,S,zl],[L,S,zl],[L,-S,zl]],MAT.lens,uv);
  // the tray: straight ends, sides that lean in, and a folded cover for the wires between the tubes
  const top=z+DEEP,a=Math.min(.055,S*.35),e=.012,Y=S-a; f([[-L,-S,zl],[L,-S,zl],[L-e,-Y,top],[-L+e,-Y,top]].reverse(),MAT.tray);f([[L,S,zl],[-L,S,zl],[-L+e,Y,top],[L-e,Y,top]].reverse(),MAT.tray);
  f([[L,-S,zl],[L,S,zl],[L-e,Y,top],[L-e,-Y,top]].reverse(),MAT.tray);f([[-L,S,zl],[-L,-S,zl],[-L+e,-Y,top],[-L+e,Y,top]].reverse(),MAT.tray);
  f([[-L+e,-Y,top],[-L+e,Y,top],[L-e,Y,top],[L-e,-Y,top]],MAT.tray);
  for(let i=0;i+1<T.at.length;i+=2){const c=(T.at[i]+T.at[i+1])/2,h=top-.034,u=.030,v=.052,l=L-e; f([[-l,c-u,h],[-l,c+u,h],[l,c+u,h],[l,c-u,h]],MAT.tray);f([[-l,c-v,top],[-l,c-u,h],[l,c-u,h],[l,c-v,top]],MAT.tray);f([[-l,c+u,h],[-l,c+v,top],[l,c+v,top],[l,c+u,h]],MAT.tray)}
  // the tubes with their metal ends and the holders they are turned into
  const N=12,h=z+.050,ring=(x0,x1,r,c,mt,s=true)=>{for(let k=0;k<N;k++){const A=k/N*6.2831853,B=(k+1)/N*6.2831853,p=(x,t)=>[x,c+Math.cos(t)*r,h+Math.sin(t)*r];f([p(x0,A),p(x1,A),p(x1,B),p(x0,B)],mt,[[0,k/N],[1,k/N],[1,(k+1)/N],[0,(k+1)/N]],s)}};
  const H=T.len/2; for(const c of T.at){ ring(-H+.016,H-.016,T.r,c,mat); for(const s of[-1,1]){ const o=s*H,i=s*(H-.016);s>0?ring(i,o,T.r*1.04,c,MAT.tubeEnd):ring(o,i,T.r*1.04,c,MAT.tubeEnd);
      const X0=s>0?H:-H-.011,X1=X0+.011,b=.013,zb=h-.021,P=[[X0,c-b,zb],[X1,c-b,zb],[X1,c+b,zb],[X0,c+b,zb]],up=p=>[p[0],p[1],top]; f([...P].reverse(),MAT.tray);for(let k=0;k<4;k++){const A=P[k],B=P[(k+1)%4];f([A,B,up(B),up(A)],MAT.tray)} } }
}
// Takes a rectangle out of every flat face that looks down and lies just above it, so the ceiling is really open where a lamp hangs in it
export function openCeiling(m,holes){ if(!holes.length)return; const out=[];
  for(const f of m.f){ const P=f.i.map(i=>m.v[i]),z=P[0][2]; if(P.some(p=>Math.abs(p[2]-z)>1e-4)||f.lamp){out.push(f);continue} let ar=0;for(let i=0;i<P.length;i++){const a=P[i],b=P[(i+1)%P.length];ar+=a[0]*b[1]-a[1]*b[0]} if(ar>=0){out.push(f);continue}
    const X0=Math.min(...P.map(p=>p[0])),X1=Math.max(...P.map(p=>p[0])),Y0=Math.min(...P.map(p=>p[1])),Y1=Math.max(...P.map(p=>p[1])); const hs=holes.filter(h=>z>=h[4]-.004&&z<=h[4]+.03&&h[0]<X1-1e-5&&h[2]>X0+1e-5&&h[1]<Y1-1e-5&&h[3]>Y0+1e-5); if(!hs.length){out.push(f);continue}
    let L=[P.map((p,i)=>[p[0],p[1],...f.uv[i]])]; const side=(poly,a,k)=>{const lo=[],hi=[];for(let i=0;i<poly.length;i++){const p=poly[i],r=poly[(i+1)%poly.length],d=p[a]-k,e=r[a]-k;if(d<=1e-7)lo.push(p);if(d>=-1e-7)hi.push(p);if(d<-1e-7&&e>1e-7||d>1e-7&&e<-1e-7){const s=d/(d-e),v=p.map((c,j)=>c+(r[j]-c)*s);lo.push(v);hi.push(v)}}return[lo,hi]},wide=p=>{let a=0;for(let i=0;i<p.length;i++){const u=p[i],v=p[(i+1)%p.length];a+=u[0]*v[1]-u[1]*v[0]}return Math.abs(a)>1e-7};
    for(const h of hs){const n=[];for(let p of L){for(const[a,k,s]of[[0,h[0],1],[0,h[2],0],[1,h[1],1],[1,h[3],0]]){if(p.length<3)break;const[lo,hi]=side(p,a,k),keep=s?lo:hi,rest=s?hi:lo;if(keep.length>2&&wide(keep))n.push(keep);p=rest}}L=n}
    for(const p of L)out.push({...f,i:p.map(q=>m.vert(q[0],q[1],z)),uv:p.map(q=>[q[2],q[3]])}) }
  m.f=out; }
