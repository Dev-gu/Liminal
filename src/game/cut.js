// Cuts a real hole into a wall, a floor or a ceiling for an opening, so that you see what the building is made of on the way through:
// torn paper, plasterboard, studs and insulation; carpet, underlay, boards and joists; ceiling tiles, bent rails, wires.
// Frame of an opening: a runs across, b runs along u from its foot, c is the depth behind the surface.
import { rng, V } from '../math.js'; import { MAT } from './worldgen.js'; import { SKINS } from './themes.js';
export const DEPTH={wall:.088,floor:.27,ceil:.27};
export function cutOpening(m,g,ox,oy){ const q=rng(g.h||1),n=g.n,u=g.u,r=V.cross(u,n),P0=[g.x-ox,g.y-oy,g.z],{hw,hh}=g,D=g.D||DEPTH[g.t],wallish=g.t==='wall',ceil=(g.as||g.t)==='ceil';
  const at=(a,b,c)=>[P0[0]+r[0]*a+u[0]*b-n[0]*c,P0[1]+r[1]*a+u[1]*b-n[1]*c,P0[2]+r[2]*a+u[2]*b-n[2]*c], loc=p=>{const d=V.sub(p,P0);return[V.dot(d,r),V.dot(d,u),-V.dot(d,n)]};
  const quad=(p,uv,mt)=>m.face(p.map(x=>m.vert(...x)),uv,mt);
  // ---- which surfaces are in the way ----
  const skin=[],trims=[]; for(const f of m.f){ if(f.i.length!==4)continue; const L=f.i.map(i=>loc(m.v[i])); if(L.some(p=>p[2]<-.07||p[2]>.003))continue; const N=m.normal(f),k=V.dot(N,n); const A=L.map(p=>p[0]),B=L.map(p=>p[1]),e={f,L,a0:Math.min(...A),a1:Math.max(...A),b0:Math.min(...B),b1:Math.max(...B)}; if(k>.999&&Math.abs(L[0][2])<.003)skin.push(e);else trims.push(e) }
  const T=2*hh,more=.45,near=k=>skin.filter(e=>e.a1>-hw-k&&e.a0<hw+k&&e.b1>-k&&e.b0<T+k);
  // the piece next door only takes part if its surface really goes on from the seam, with no wall between
  const touch=g.rest?near(more).filter(e=>[0,1].every(k=>{const s=P0[k]<0?0:P0[k]>g.size?g.size:null;return s===null||e.f.i.some(i=>Math.abs(m.v[i][k]-s)<2e-3)})):near(0); if(!touch.length)return false;
  const lim=[Math.min(...touch.map(e=>e.a0)),Math.max(...touch.map(e=>e.a1)),Math.min(...touch.map(e=>e.b0)),Math.max(...touch.map(e=>e.b1))],same=touch[0].f.m;
  for(let go=true,k=0;go&&k<40;k++){ go=false; // a surface can lie in several pieces: as long as the next one follows without a gap, the torn edge may run on over it
    for(const[i,lo,hi,c0,c1,want]of[[0,'a0','a1','b0','b1',-hw-more],[1,'a0','a1','b0','b1',hw+more],[2,'b0','b1','a0','a1',-more],[3,'b0','b1','a0','a1',T+more]]){ const up=i&1,l=lim[i]; if(up?l>=want:l<=want)continue;
      const j=i<2?2:0,a=Math.max(lim[j],i<2?-more:-hw-more),b=Math.min(lim[j+1],i<2?T+more:hw+more),on=skin.filter(e=>e.f.m===same&&e[lo]<l+2e-3&&e[hi]>l-2e-3&&(up?e[hi]>l+2e-3:e[lo]<l-2e-3)&&e[c1]>a&&e[c0]<b);
      if(on.reduce((v,e)=>v+Math.min(e[c1],b)-Math.max(e[c0],a),0)<(b-a)*.995)continue; lim[i]=up?Math.min(...on.map(e=>e[hi])):Math.max(...on.map(e=>e[lo])); go=true } }
  if(g.open){ const mid=[(lim[0]+lim[1])/2,(lim[2]+lim[3])/2],E=[at(lim[0],mid[1],0),at(lim[1],mid[1],0),at(mid[0],lim[2],0),at(mid[0],lim[3],0)],N=[[r,-1],[r,1],[u,-1],[u,1]]; // where only this piece of the world ends, the wall goes on in the next one, and so does the hole
    E.forEach((p,i)=>{const[v,s]=N[i];if([0,1].some(k=>Math.abs(v[k])>.5&&(v[k]*s>0?Math.abs(p[k]-g.size)<2e-3:Math.abs(p[k])<2e-3)))lim[i]=1e3*s}) }
  const foot=g.foot??(wallish&&u[2]>.9&&lim[2]<.0+.01); // it stands on the floor
  const main=touch.reduce((a,b)=>(b.a1-b.a0)*(b.b1-b.b0)>(a.a1-a.a0)*(a.b1-a.b0)?b:a),mt=main.f.m;
  const affine=e=>{ // the picture on a surface, carried on over the new pieces of it
    const[p,q1,,q3]=e.L,x=[q1[0]-p[0],q1[1]-p[1]],y=[q3[0]-p[0],q3[1]-p[1]],w=x[0]*y[1]-x[1]*y[0],[A,B,,C]=e.f.uv;return(a,b)=>{const da=a-p[0],db=b-p[1],s=(da*y[1]-db*y[0])/w,t=(x[0]*db-x[1]*da)/w;return[A[0]+(B[0]-A[0])*s+(C[0]-A[0])*t,A[1]+(B[1]-A[1])*s+(C[1]-A[1])*t]} };
  const uvs=affine(main);
  // ---- the outline of the hole in the skin ----
  const X={m,g,q,at,quad,skin,trims,lim,foot,mt,uvs,affine};return wallish?torn(X):broken(X,ceil,D); }

// ---- tools for both kinds ----
function shape(seed,hw,T,foot){
  const h1=i=>{const v=Math.sin(i*127.1+seed)*43758.5453;return v-Math.floor(v)},no=(s,k)=>{s+=k*37.7;const i=Math.floor(s),f=s-i,u=f*f*f*(f*(f*6-15)+10);return(h1(i)*(1-u)+h1(i+1)*u)*2-1};
  // the way round: up the right side, over the top, down the left side (and along the bottom if it does not stand on the floor). s: metres along it, n: outwards
  const path=(grow,rad,step)=>{ const X=hw+grow,Y=T+grow,B=foot?0:-grow,o=[],line=(a,b,n,k)=>{const l=Math.hypot(b[0]-a[0],b[1]-a[1]),c=Math.max(1,Math.round(l/step));for(let i=0;i<c;i++)o.push({p:[a[0]+(b[0]-a[0])*i/c,a[1]+(b[1]-a[1])*i/c],n,k})},arc=(x,y,a,k)=>{const c=Math.max(3,Math.round(rad*1.571/step));for(let i=0;i<c;i++){const t=a+Math.PI/2*i/c,n=[Math.cos(t),Math.sin(t)];o.push({p:[x+rad*n[0],y+rad*n[1]],n,k:i*2<c?k:(k+1)%4})}};
    if(!foot)arc(X-rad,B+rad,-Math.PI/2,0);line([X,foot?0:B+rad],[X,Y-rad],[1,0],1);arc(X-rad,Y-rad,0,1);line([X-rad,Y],[-X+rad,Y],[0,1],2);arc(-X+rad,Y-rad,Math.PI/2,2);line([-X,Y-rad],[-X,foot?0:B+rad],[-1,0],3);if(foot)o.push({p:[-X,0],n:[-1,0],k:3});else{arc(-X+rad,B+rad,Math.PI,3);line([-X+rad,B],[X-rad,B],[0,-1],0)}
    let s=0;o.forEach((e,i)=>{if(i)s+=Math.hypot(e.p[0]-o[i-1].p[0],e.p[1]-o[i-1].p[1]);e.s=s});const len=foot?s:s+step;o.forEach(e=>{e.end=foot?1:Math.min(1,Math.min(e.s,len-e.s)*6)});return o };
  return{h1,no,path} }
// Takes the rectangle bb out of every surface in the way and puts the rest back. Rails and skirting boards end a little before it, broken off
function takeOut({m,at,quad,affine,skin,trims,h1},bb){
  const gone=new Set(),back=[],capped=new Set(); let wain=null; for(const e of[...skin,...trims]){ const thin=e.b1-e.b0<1e-3,trim=trims.includes(e),c=e.L[0][2],over=trim&&!thin&&e.b1-e.b0>.3,x0=over?bb[0]:bb[0]-(trim?.010+.03*h1(5):0),x1=over?bb[1]:bb[1]+(trim?.010+.03*h1(6):0);
    if(e.a1<=x0+1e-4||e.a0>=x1-1e-4)continue; if(thin?(e.b0<bb[2]-.001||e.b0>bb[3]+.03):(e.b1<=bb[2]+1e-4||e.b0>=bb[3]-1e-4))continue; if(thin&&!trim)continue; gone.add(e.f); if(e.f.foot)continue; if(over&&e.b0<.2)wain={h:e.b1,c,f:affine(e),m:e.f.m};
    const k=thin?2:1,w=e.L.map(p=>[p[0],p[k]]),f2=affine({f:e.f,L:w}),k0=Math.min(...w.map(p=>p[1])),k1=Math.max(...w.map(p=>p[1])),sgn=(w[1][0]-w[0][0])*(w[2][1]-w[1][1])-(w[1][1]-w[0][1])*(w[2][0]-w[1][0])>0;
    const piece=(a,y0,b,y1)=>{if(b-a<1e-4||y1-y0<1e-4)return;const p=[[a,y0],[b,y0],[b,y1],[a,y1]];if(!sgn)p.reverse();back.push([p.map(([x,y])=>thin?at(x,e.b0,y):at(x,y,c)),p.map(([x,y])=>f2(x,y)),e.f.m])};
    piece(e.a0,k0,Math.max(e.a0,x0),k1);piece(Math.min(e.a1,x1),k0,e.a1,k1); if(!trim){const a=Math.max(e.a0,x0),b=Math.min(e.a1,x1);piece(a,e.b0,b,Math.max(e.b0,bb[2]));piece(a,Math.min(e.b1,bb[3]),b,e.b1)}
    if(trim&&!thin&&!over&&Math.abs(e.L[0][2]-e.L[2][2])<1e-4&&c<-.004){const col=e.f.m;if(e.a0<x0)back.push([[at(x0,e.b0,c),at(x0,e.b0,0),at(x0,e.b1,0),at(x0,e.b1,c)],[[0,0],[-c,0],[-c,e.b1-e.b0],[0,e.b1-e.b0]],col]);if(e.a1>x1)back.push([[at(x1,e.b0,0),at(x1,e.b0,c),at(x1,e.b1,c),at(x1,e.b1,0)],[[0,0],[-c,0],[-c,e.b1-e.b0],[0,e.b1-e.b0]],col])} }
  m.f=m.f.filter(f=>!gone.has(f)); for(const b of back)quad(...b); return wain }
function bands({m,at,N0,next,foot,paper,bb,mt,uvs}){ const n=N0.length;
  // ---- a band between two lines round the hole. a: the outer one at depth ca, b: the inner one at depth cb ----
  const band=(a,b,ca,cb,mt,uv,o={})=>{ for(let i=0;i<n;i++){const j=next(i);if(j<0)continue;let P=[[...a[i],ca],[...a[j],ca],[...b[j],cb],[...b[i],cb]];if(o.max!==undefined){P=clip(P,o.max,1);}if(o.min!==undefined)P=clip(P,o.min,-1);P=P.filter((x,k,l)=>{const y=l[(k+l.length-1)%l.length];return Math.hypot(x[0]-y[0],x[1]-y[1],x[2]-y[2])>1e-6});if(P.length<3)continue;const id=P.map(x=>m.vert(...at(...x))),U=P.map((x,k)=>uv?uv(x[0],x[1]):[x[0],x[1]]);if(P.length>4)for(let k=1;k<P.length-1;k++)m.face([id[0],id[k],id[k+1]],[U[0],U[k],U[k+1]],mt);else m.face(id,U,mt)} };
  const clip=(P,h,s)=>{const o=[];for(let i=0;i<P.length;i++){const a=P[i],b=P[(i+1)%P.length],A=(h-a[1])*s>=0,B=(h-b[1])*s>=0;if(A)o.push(a);if(A!==B){const t=(h-a[1])/(b[1]-a[1]);o.push(a.map((v,k)=>v+(b[k]-v)*t))}}return o};
  const edge=N0.map((e,i)=>{const p=paper[i];return e.k===1?[bb[1],p[1]]:e.k===3?[bb[0],p[1]]:e.k===2?[p[0],bb[3]]:[p[0],bb[2]]}); // the rectangle round it
  for(let i=0;i<n;i++){const j=next(i);if(j<0||N0[i].k===N0[j].k)continue;const k=[N0[i].k,N0[j].k],c=[k.includes(1)?bb[1]:bb[0],k.includes(2)?bb[3]:bb[2]],P=[edge[i],c,edge[j],paper[j]];m.face(P.map(p=>m.vert(...at(p[0],p[1],0))),P.map(p=>uvs(...p)),mt)}
  const skinBand=(c,mt,uv,o)=>{for(let i=0;i<n;i++){const j=next(i);if(j<0)continue;const corner=N0[i].k!==N0[j].k;let P=corner?[[...edge[i],c],[...paper[j],c],[...paper[i],c]]:[[...edge[i],c],[...edge[j],c],[...paper[j],c],[...paper[i],c]];if(o?.max!==undefined)P=clip(P,o.max,1);if(o?.min!==undefined)P=clip(P,o.min,-1);P=P.filter((x,k,l)=>{const y=l[(k+l.length-1)%l.length];return Math.hypot(x[0]-y[0],x[1]-y[1])>1e-6});if(P.length<3)continue;const id=P.map(x=>m.vert(...at(...x))),U=P.map(x=>uv(x[0],x[1]));for(let k=1;k<P.length-1;k++)m.face([id[0],id[k],id[k+1]],[U[0],U[k],U[k+1]],mt)}};
  return{band,skinBand,clip} }

// A hole in a wall. From the room inwards: printed paper torn off in long uneven rips, with the white of its torn edge and a few pieces that still hang and curl;
// bare plasterboard; its broken edge; the dark space with insulation and a stud; and the broken board of the other side, which reaches a little into the hole.
// Nothing straight is left: no rail, no skirting board and no frame crosses it or goes round it.
function torn({m,g,q,at,quad,skin,trims,lim,foot,mt,uvs,affine}){ const{hw,hh}=g,T=2*hh,E=DEPTH.wall+.002,seed=q()*997;
  const{h1,no,path}=shape(seed,hw,T,foot);
  const N0=path(0,.11,.011),n=N0.length,room=[lim[0]+.03,lim[1]-.03,foot?0:lim[2]+.03,lim[3]-.03],keep=p=>[Math.max(room[0],Math.min(room[1],p[0])),Math.max(room[2],Math.min(room[3],p[1]))],move=(e,d)=>keep([e.p[0]+e.n[0]*d,foot&&e.n[1]===0&&e.p[1]===0?0:e.p[1]+e.n[1]*d]);
  // Paper does not tear in zigzags. Every pull takes off a rounded patch, longer on one side than on the other, and where two patches meet a point of paper is left standing
  const total=N0[n-1].s,pulls=[...Array(20+Math.floor(q()*8))].map((_,i)=>{const w=i<4?.45+.5*q():.10+.26*q()*q();return{s:q()*total,w,d:i<4?.07+.13*q():w*(.10+.26*q()),k:.22+.56*q()}}),pull=s=>{let v=0;for(const r of pulls){const t=(s-r.s)/r.w+r.k;if(t<=0||t>=1)continue;const u=t<r.k?1-t/r.k:(t-r.k)/(1-r.k);v=Math.max(v,r.d*(1-u*u)**.62)}return v};
  const inn=(line,w)=>line.map((p,i)=>[p[0]-N0[i].n[0]*w[i],foot&&!N0[i].p[1]?0:p[1]-N0[i].n[1]*w[i]]);
  const bd=N0.map(e=>.010+e.end*(.020*no(e.s/.38,6)+.010*no(e.s/.11,7)+.0055*no(e.s/.034,8)+.003*no(e.s/.015,14))), gap=N0.map(e=>.003+.010*Math.max(0,no(e.s/.3,1)+.4)+pull(e.s)*(1+.10*no(e.s/.05,2))+.0035*no(e.s/.028,3)+.0014*no(e.s/.013,4));
  const board=N0.map((e,i)=>move(e,bd[i])), paper=N0.map((e,i)=>move(e,bd[i]+Math.max(.002,gap[i]))), fibre=inn(paper,N0.map((e,i)=>Math.min(Math.max(.0015,gap[i]*.8),.0018+.022*Math.max(0,no(e.s/.16,5)-.05)**1.5+.002*(no(e.s/.02,15)+1)))), core=inn(board,N0.map(e=>.0025+.016*Math.max(0,no(e.s/.07,9))**1.6)), far=N0.map(e=>move(e,-.024+e.end*(.013*no(e.s/.26,10)+.008*no(e.s/.07,11)+.004*no(e.s/.024,12)))), deep=N0.map(e=>move(e,.085+.012*no(e.s/.1,13)));
  const all=[...paper,...fibre],bb=[Math.min(...all.map(p=>p[0]))-.01,Math.max(...all.map(p=>p[0]))+.01,foot?0:Math.min(...all.map(p=>p[1]))-.01,Math.max(...all.map(p=>p[1]))+.01], next=i=>foot?(i+1<n?i+1:-1):(i+1)%n;
  // ---- take what is in the way out of the wall. Rails and skirting boards end a little before the torn edge, broken off ----
  const wain=takeOut({m,at,quad,affine,skin,trims,h1},bb); if(g.rest)return true; // the piece next door makes the edge
  const{band,skinBand}=bands({m,at,N0,next,foot,paper,bb,mt,uvs});
  skinBand(0,mt,uvs,wain?{min:wain.h}:null);
  if(wain){ skinBand(wain.c,wain.m,wain.f,{max:wain.h}); band(paper,paper,wain.c,.0005,wain.m,(x,y)=>[y,x],{max:wain.h}) } // panelling breaks off along the same line
  // ---- layers ----
  const W=MAT.gypsum,P2=MAT.tornPaper,flat=(x,y)=>[x,y];
  band(paper,fibre,.0002,.0009,W,flat);band(fibre,board,.0009,.0011,P2,flat);band(board,core,.0011,.0045,W,flat);band(core,core.map((p,i)=>[p[0]+N0[i].n[0]*.007,p[1]+(foot&&!N0[i].p[1]?0:N0[i].n[1]*.007)]),.0045,.0135,W,(x,y)=>[x+y,x-y]);
  band(core,deep,.0135,.0136,P2,flat); // the back of the board
  if(!g.open){ band(deep,deep,.0136,.0670,MAT.insul,(x,y)=>[(x+y)*1.3,(x-y)*1.3]); // the space inside
  band(deep,far,.0670,.0672,P2,flat);band(far,far,.0672,.0790,W,(x,y)=>[x+y,x-y]);band(far,deep,.0790,.0791,P2,flat); // the board of the other side: front, edge, back
  band(deep,deep,.0791,E,MAT.dark,flat); } // open: what is behind it is really there (bones.js)
  const box=(x0,y0,z0,x1,y1,z1,mt2)=>{ const F=[[[x0,y0,z0],[x1,y0,z0],[x1,y1,z0],[x0,y1,z0]],[[x0,y0,z0],[x0,y1,z0],[x0,y1,z1],[x0,y0,z1]],[[x1,y0,z0],[x1,y0,z1],[x1,y1,z1],[x1,y1,z0]],[[x0,y0,z0],[x0,y0,z1],[x1,y0,z1],[x1,y0,z0]],[[x0,y1,z0],[x1,y1,z0],[x1,y1,z1],[x0,y1,z1]]];for(const f of F)quad(f.map(v=>at(...v)),f.map(([a,b,c])=>[b,a+c]),mt2) };
  if(!g.open){ const s=h1(3)<.5?-1:1,x=s*(hw+.040),a=foot?0:.02; box(Math.min(x,x+s*.038),a,.016,Math.max(x,x+s*.038),T-.02,.066,MAT.stud); } // one stud, on one side only
  if(foot&&!g.open){const F=.0015;quad([at(-hw-.05,F,-.004),at(-hw-.05,F,E),at(hw+.05,F,E),at(hw+.05,F,-.004)],[[0,0],[0,E],[2*hw,E],[2*hw,0]],MAT.concrete)}
  // ---- pieces of paper that still hang on: they fold back over the wall and curl, white side out ----
  const curls=2+Math.floor(q()*4),used=[]; for(let c=0,tries=0;c<curls&&tries<60;tries++){ const w=8+Math.floor(q()*13),i0=2+Math.floor(q()*(n-w-4)),e=N0[i0+(w>>1)]; if(N0[i0].k!==N0[i0+w].k||N0[i0].k===0||e.n[0]&&e.n[1]||used.some(u=>Math.abs(u-i0)<30)||foot&&Math.min(N0[i0].p[1],N0[i0+w].p[1])<.2||wain&&e.p[1]<wain.h+.2||gap[i0+(w>>1)]<.03)continue; const L=.07+.12*q(),R=.010+.016*q(),turn=2.2+1.2*q(),ny=14; used.push(i0);c++; const lean=(q()-.5)*.9,A=paper[i0],B=paper[i0+w],tx=[-e.n[1],e.n[0]];
    for(const back of[0,1]){ const G=[]; // both sides of the sheet
      for(let j=0;j<=ny;j++)for(let i=0;i<=w;i++){const t=j/ny,l=L*t,r=R*(1+.35*Math.sin(i*.6+c)),a=Math.min(l/r,turn),rest=Math.max(0,l-r*turn),d=r*Math.sin(a)+rest*Math.cos(turn),z=r*(1-Math.cos(a))+rest*Math.sin(turn),b=paper[i0+i],k=(i/w-.5)*(1-t*t*.92)+.5,g=Math.min(1,t*3),p=[b[0]*(1-g)+(A[0]+(B[0]-A[0])*k)*g,b[1]*(1-g)+(A[1]+(B[1]-A[1])*k)*g];G.push(m.vert(...at(p[0]+e.n[0]*d+tx[0]*lean*l,p[1]+e.n[1]*d+tx[1]*lean*l-.3*z*t,-.0010-z-back*.0004)))}
      for(let j=0;j<ny;j++)for(let i=0;i<w;i++){const a=j*(w+1)+i,I=[a,a+1,a+w+2,a+w+1],u=I.map(k=>[(k%(w+1))*.011,Math.floor(k/(w+1))*L/ny]);if(back){I.reverse();u.reverse()}m.face(I.map(k=>G[k]),u,W,true)} } }
  if(!g.open){const c=E-.0005;quad([at(-hw,0,c),at(hw,0,c),at(hw,T,c),at(-hw,T,c)],[[0,0],[2*hw,0],[2*hw,T],[0,T]],MAT.gypsum)} g.o=-DEPTH.wall; g.cut=true; return true; }

// What a surface breaks like: carpet tears, tiles and stone crack in straight facets, boards snap one by one, ceiling tiles crumble, plaster comes off in patches
const CORE={carpet:'soft',hotelCarpet:'soft',officeCarpet:'soft',blankF:'soft',rug:'soft',ceil:'tile',officeCeil:'tile',blankC:'tile',wood:'wood',pine:'wood',paint:'plaster',poolCeil:'plaster'},KIND={}; export const kindOf=m=>KIND[m];
for(const[k,v]of Object.entries(CORE))if(MAT[k]!==undefined)KIND[MAT[k]]=v;
for(const[k,[t]]of Object.entries(SKINS))KIND[MAT[k]]??=/carpet|fabric/.test(t)?'soft':/parquet|deck|oak|walnut|panel/.test(t)?'wood':/ceiltile/.test(t)?'tile':k[0]==='c'&&/plaster|popcorn|concrete/.test(t)?'plaster':/lino/.test(t)?'lino':'hard';

// A hole in a floor or a ceiling: something heavy went through here. Every layer is broken in its own way, and the straight lines of the opening itself stay hidden behind them.
// Floor: covering, underlay or mortar, snapped floorboards, splintered joists with insulation between them, and the ceiling of the room below.
// Ceiling: tiles or plaster, bent rails, hanging insulation and cables, joists, and the boards of the floor above.
function broken({m,g,q,at,quad,skin,trims,lim,mt,uvs,affine},ceil,D){ const{hw,hh}=g,T=2*hh,seed=q()*997,{h1,no,path}=shape(seed,hw,T,false),N0=path(0,.10,.0165),n=N0.length,next=i=>(i+1)%n,kind=KIND[mt]||(ceil?'plaster':'hard'),R=(a,b)=>a+(b-a)*q();
  const room=[lim[0]+.03,lim[1]-.03,lim[2]+.03,lim[3]-.03],out=(e,d)=>[e.p[0]+e.n[0]*d,e.p[1]+e.n[1]*d],line=w=>N0.map((e,i)=>{const p=out(e,w[i]);return[Math.max(room[0],Math.min(room[1],p[0])),Math.max(room[2],Math.min(room[3],p[1]))]}),free=w=>N0.map((e,i)=>out(e,w[i]));
  const crack=(s,k)=>{s+=k*37.7;const i=Math.floor(s),f=s-i;return(h1(i)*(1-f)+h1(i+1)*f)*2-1}; // straight from one break to the next
  const total=N0[n-1].s,pulls=[...Array(30)].map((_,i)=>{const w=i<5?R(.45,1.1):R(.10,.42);return{s:q()*total,w,d:i<5?R(.05,.17):w*R(.10,.32),k:R(.22,.78)}}),pull=s=>{let v=0;for(const r of pulls){const t=(s-r.s)/r.w+r.k;if(t<=0||t>=1)continue;const u=t<r.k?1-t/r.k:(t-r.k)/(1-r.k);v=Math.max(v,r.d*(1-u*u)**.62)}return v};
  const facet=(s,k)=>Math.max(0,.030+.050*crack(s/.23,k)+.026*crack(s/.085,k+1))+.007*(1+crack(s/.031,k+2))+.0016*(1+no(s/.014,k+3));
  // boards run along the hole: at its two ends each one snapped somewhere else, with splinters; at its sides one is split along the grain
  const snap=(e,k)=>{const x=e.p[0]+h1(k)*.1,i=Math.floor(x/.137),f=x/.137-i,side=e.k&1;if(side){const j=Math.floor(e.s/.52+h1(k+1));return .014+.075*h1(j+k*50)**2+.0025*(1+no(e.s/.09,k))}return .012+.10*h1(i*3+k*70+(e.k?500:0))+Math.max(0,crack(e.p[0]/.017,k+2))*.030*h1(i*5+k)+.010*(1+crack(e.p[0]/.006,k+3))*.5+(f<.04||f>.96?.012:0)};
  const flat=(x,y)=>[x,y],F=(P,uv,mt2,dir)=>{const v=(i,j)=>[P[j][0]-P[i][0],P[j][1]-P[i][1],P[i][2]-P[j][2]],a=v(0,1),b=v(0,P.length-1),k=V.dot(V.cross(a,b),dir);if(k<0){P=[...P].reverse();uv=[...uv].reverse()}const id=P.map(p=>m.vert(...at(...p)));for(let i=1;i<P.length-1;i++)m.face([id[0],id[i],id[i+1]],[uv[0],uv[i],uv[i+1]],mt2)};
  // a loose lump: an uneven flat piece, turned any way. dir of its flat side: x,y axes
  const lump=(c,r,th,X,Y,top,rim,o={})=>{ const k=o.k||4+Math.floor(q()*4),Z=V.cross(X,Y),a0=q()*6.28,pt=[...Array(k)].map((_,i)=>{const a=a0+(i+R(-.28,.28))/k*6.283,l=r*R(.62,1);return[Math.cos(a)*l*(o.long||1),Math.sin(a)*l]}),w=(p,h)=>{const v=V.add(c,V.add(V.add(V.mul(X,p[0]),V.mul(Y,p[1])),V.mul(Z,h)));return[v[0],v[1],-v[2]]};
    F(pt.map(p=>w(p,th/2)),pt.map(p=>o.uv?uvs(c[0]+p[0],c[1]+p[1]):p),top,Z);F(pt.map(p=>w(p,-th/2)),pt.map(p=>p),o.under||rim,V.mul(Z,-1));for(let i=0;i<k;i++){const a=pt[i],b=pt[(i+1)%k];F([w(a,-th/2),w(b,-th/2),w(b,th/2),w(a,th/2)],[[0,0],[.05,0],[.05,th],[0,th]],rim,V.add(V.mul(X,a[0]+b[0]),V.mul(Y,a[1]+b[1])))} };
  const spin=(t,a=0,b=0)=>{const X=[Math.cos(t)*Math.cos(a),Math.sin(t)*Math.cos(a),Math.sin(a)],y=[-Math.sin(t)*Math.cos(b),Math.cos(t)*Math.cos(b),Math.sin(b)],k=V.dot(X,y);return[X,V.norm(V.sub(y,V.mul(X,k)))]};
  // ---- where each layer ends ----
  const E=D+.002,deep=free(N0.map(()=>.16)),bd=N0.map(e=>snap(e,11)); let top,sub,ct,cu; // ct: thickness of the covering, cu: underside of the bed below it
  if(ceil){ const f=N0.map(e=>kind==='wood'?snap(e,31):kind==='tile'?facet(e.s,3)+.004:.012+.012*(1+no(e.s/.2,4))+.012*Math.abs(crack(e.s/.07,5))); sub=line(f);ct=kind==='tile'?.018:kind==='wood'?.016:.0125;cu=ct;
    top=kind==='plaster'?line(N0.map((e,i)=>f[i]+.004+pull(e.s)*.8+.003*(1+no(e.s/.03,6)))):sub }
  else { const bed=N0.map((e,i)=>bd[i]+(kind==='wood'?.010+.055*h1(Math.floor(e.p[0]/.09+.3)*7+(e.k?90:0))**2:.006+.045*Math.max(0,no(e.s/.22,7)+.3)+.004*(1+no(e.s/.03,8)))); sub=line(bed);ct=kind==='soft'?.007:kind==='lino'?.003:kind==='wood'?.016:.010;cu=kind==='wood'?ct:kind==='hard'?.022:.0155;
    top=line(N0.map((e,i)=>bed[i]+(kind==='wood'?0:kind==='hard'?facet(e.s,9):.004+pull(e.s)+.003*(1+no(e.s/.04,10))))) }
  const board=line(bd),bb=[Math.min(...top.map(p=>p[0]))-.01,Math.max(...top.map(p=>p[0]))+.01,Math.min(...top.map(p=>p[1]))-.01,Math.max(...top.map(p=>p[1]))+.01];
  takeOut({m,at,quad,affine,skin,trims,h1},bb); if(g.rest)return true; const{band,skinBand}=bands({m,at,N0,next,foot:false,paper:top,bb,mt,uvs}); skinBand(0,mt,uvs);
  const inn=(l,w)=>l.map((p,i)=>[p[0]-N0[i].n[0]*w[i],p[1]-N0[i].n[1]*w[i]]),edge=(x,y)=>[x+y,x-y],G=MAT.gypsum,W=MAT.plywood;
  let c0; // where the space inside begins
  if(ceil){ if(kind==='plaster'){const w=N0.map(e=>.0015+.012*Math.max(0,no(e.s/.12,12))),fib=inn(top,w);band(top,fib,.0002,.0008,G,flat);band(fib,sub,.0008,.0010,MAT.tornPaper,flat);band(sub,sub,.0010,ct,G,edge)}
    else if(kind==='tile'){const w=N0.map(e=>.0015+.007*Math.max(0,no(e.s/.05,13))),low=inn(sub,w);band(sub,low,0,.007,MAT.tileCore,edge);band(low,sub,.007,ct,MAT.tileCore,edge)} else band(sub,sub,0,ct,mt,(x,y)=>uvs(x,y));
    c0=ct;band(sub,deep,c0,c0+.0002,kind==='tile'?MAT.tileCore:kind==='wood'?W:MAT.tornPaper,flat) }
  else { if(kind==='wood')band(top,top,0,ct,mt,uvs); else{ band(top,top,0,ct,kind==='hard'?G:mt,kind==='hard'?edge:uvs);const bed=kind==='hard'?MAT.concrete:MAT.underlay;band(top,sub,ct,ct+.0004,bed,flat);band(sub,sub,ct+.0004,cu,bed,edge) }
    band(sub,board,cu,cu+.0003,W,flat);band(board,board,cu+.0003,cu+.022,W,flat);c0=cu+.022;band(board,deep,c0,c0+.0002,W,flat) }
  // ---- the space inside ----
  const last=g.D?D:D-.024; if(!g.open)band(deep,deep,c0+.0002,last,MAT.dark,flat);
  const joists=[];for(let b=.19+R(-.04,.04);b<T-.05;b+=.41)joists.push(b);
  const joist=(b,s,c1,c2,mt2)=>{ const end=hw+(q()<.3?R(.03,.07):R(-.10,.03)),K=9,x=[...Array(K+1)].map((_,i)=>end+(i&1?1:-1)*R(.002,.016)+(q()<.3?-R(.01,.05):0)),z=i=>c1+(c2-c1)*i/K,b1=b+.044,back=hw+.17; for(let i=0;i<K;i++){const a=x[i],e=x[i+1],p=z(i),r=z(i+1); for(const[y,d]of[[b,-1],[b1,1]])F([[s*back,y,p],[s*back,y,r],[s*e,y,r],[s*a,y,p]],[[back,p],[back,r],[e,r],[a,p]],mt2,[0,d,0]); F([[s*a,b,p],[s*a,b1,p],[s*e,b1,r],[s*e,b,r]],[[0,p],[.044,p],[.044,r],[0,r]],mt2,[-s,0,0])} F([[s*back,b,c1],[s*back,b1,c1],[s*x[0],b1,c1],[s*x[0],b,c1]],[[back,0],[back,.044],[x[0],.044],[x[0],0]],mt2,[0,0,1]);F([[s*back,b,c2],[s*back,b1,c2],[s*x[K],b1,c2],[s*x[K],b,c2]],[[back,0],[back,.044],[x[K],.044],[x[K],0]],mt2,[0,0,-1]) };
  // a length of insulation: P is the line through its middle in (outwards, depth), it lies across the width w
  const wool=(o,t,P,w,th)=>{ const K=12,ids=[],sm=h1(Math.floor(q()*900)); P.forEach(([d,c],j)=>{const A=P[Math.max(0,j-1)],B=P[Math.min(P.length-1,j+1)],l=Math.hypot(B[0]-A[0],B[1]-A[1])||1,nx=-(B[1]-A[1])/l,nz=(B[0]-A[0])/l,f=j===0||j===P.length-1?.55:1;for(let k=0;k<K;k++){const a=k/K*6.283,ca=Math.cos(a),sa=Math.sin(a),x=Math.sign(ca)*Math.abs(ca)**.45*w/2*f*(1+.10*no(j*.7+sm*50,k%5)),y=Math.sign(sa)*Math.abs(sa)**.7*th/2*f*(1+.45*no(j*.9+k*1.7+sm*90,15));ids.push(m.vert(...at(o[0]+t[0]*x+(d+nx*y)*t[2],o[1]+t[1]*x+(d+nx*y)*t[3],c+nz*y)))}});
    const mid=k=>{const c=[0,0,0];for(let i=0;i<K;i++)for(let h=0;h<3;h++)c[h]+=m.v[ids[k*K+i]][h]/K;return c},v=k=>m.v[ids[k]],inw=V.dot(V.cross(V.sub(v(K+1),v(K)),V.sub(v(2*K),v(K))),V.sub(v(K),mid(1)))<0,face=(id,uv)=>{if(inw){id.reverse();uv.reverse()}m.face(id,uv,MAT.insul,true)};
    for(let j=0;j<P.length-1;j++)for(let k=0;k<K;k++){const l=(k+1)%K;face([ids[j*K+k],ids[j*K+l],ids[j*K+K+l],ids[j*K+K+k]],[[k*.03,j*.04],[(k+1)*.03,j*.04],[(k+1)*.03,j*.04+.04],[k*.03,j*.04+.04]])}for(const j of[0,P.length-1]){const id=ids.slice(j*K,j*K+K);if(!j)id.reverse();for(let k=1;k<K-1;k++)face([id[0],id[k],id[k+1]],[[0,0],[k*.03,0],[k*.03,.03]])} };
  const wire=(P,rad,mt2)=>{ const pts=[];for(let i=0;i<P.length-1;i++){const a=P[Math.max(0,i-1)],b=P[i],c=P[i+1],d=P[Math.min(P.length-1,i+2)];for(let k=0;k<6;k++){const t=k/6;pts.push([0,1,2].map(h=>.5*(2*b[h]+(c[h]-a[h])*t+(2*a[h]-5*b[h]+4*c[h]-d[h])*t*t+(3*b[h]-a[h]-3*c[h]+d[h])*t**3)))}}pts.push(P[P.length-1]);const Q=pts.map(p=>at(...p)),K=7;let prev=null,s=0;Q.forEach((p,i)=>{const t=V.norm(V.sub(Q[Math.min(Q.length-1,i+1)],Q[Math.max(0,i-1)])),x=V.norm(V.cross(t,Math.abs(t[2])<.8?[0,0,1]:[1,0,0])),y=V.cross(t,x),ring=[];for(let k=0;k<K;k++){const a=k/K*6.2832;ring.push(m.vert(...p.map((v,h)=>v+rad*(Math.cos(a)*x[h]+Math.sin(a)*y[h]))))}if(prev)for(let k=0;k<K;k++){const l=(k+1)%K;m.face([prev[k],prev[l],ring[l],ring[k]],[[k/K*.05,s],[(k+1)/K*.05,s],[(k+1)/K*.05,s+.03],[k/K*.05,s+.03]],mt2,true)}prev=ring;s+=.03}) };
  if((!ceil||!g.D)&&!g.open){ const c1=ceil?D-.19:c0+.001,c2=ceil?D-.048:Math.min(last-.004,c0+.150); for(const b of joists)for(const s of[-1,1])joist(b,s,c1,c2,MAT.stud);
    for(let i=-1;i<joists.length;i++)for(const s of[-1,1]){if(q()<.35)continue;const a=(joists[i]??-.17)+.05,b=(joists[i+1]??T+.05)-.006;if(b-a<.12)continue;const e=R(-.01,.06),c=(c1+c2)/2+.012;wool([0,(a+b)/2],[0,1,s,0],[[hw+.21,c],[hw+.12,c+.004],[hw+e+.03,c+.008],[hw+e,c+R(.01,.03)]],b-a,.085)} }
  // ---- what still hangs ----
  if(ceil){ const drop=kind==='tile'||kind==='plaster'?2+Math.floor(q()*3):0; for(let k=0;k<drop;k++){const i=Math.floor(q()*n),e=N0[i];if(e.n[0]&&e.n[1])continue;const w=R(.14,.34),L=R(.07,.30),x=e.k&1?(sub[i][0]-N0[i].p[0])*e.n[0]:(sub[i][1]-N0[i].p[1])*e.n[1];if(e.k&1?e.p[1]<w||e.p[1]>T-w:Math.abs(e.p[0])>hw-w*.6)continue;const o=[e.n[0]?0:e.p[0],e.n[0]?e.p[1]:0],base=e.n[0]?hw:e.k===2?T:0,P=[[.12,.050],[.05+x,.048],[x-.004,.040],[x-.036,.012],[x-.048,-L*.45],[x-.05,-L]].map(([d,c])=>[base+(e.k===0?-d:d),c]);wool(o,e.n[0]?[0,1,e.n[0],0]:[1,0,0,1],P,w,.045)}
    for(let k=0;k<2+Math.floor(q()*2);k++){const s=q()<.5?-1:1,b=R(.3,T-.5),x=hw+.07,L=R(.15,.55);wire([[s*x,b,.10],[s*(hw+.02),b+.05,.055],[s*(hw-.05),b+.08,-.01],[s*(hw-.05-R(0,.05)),b+R(.06,.14),-L*.6],[s*(hw-R(.03,.12)),b+R(.04,.2),-L]],R(.003,.005),[MAT.pK,MAT.pY,MAT.pW][k%3])} }
  else if(!g.open){ for(let k=0;k<2;k++){const s=k?1:-1,b=R(.35,T-.9),y=Math.min(g.D?D+.22:last-.02,D+.22);wire([[s*(hw+.07),b,.075],[s*(hw+.005),b+.10,.085],[s*(hw-.035),b+.22,.10],[s*(hw-.03),b+R(.24,.34),(y+.1)/2],[s*(hw-R(.02,.07)),b+R(.2,.4),y]],R(.0035,.0055),k?MAT.pY:MAT.pK)} wire([[-hw-.08,T+.052,.115],[0,T+.05,.115],[hw+.08,T+.052,.115]],.011,MAT.copper) }
  if(ceil&&kind==='tile'){ // the metal rails the tiles lay in, torn off and bent down
    const rail=(e,i)=>{ const g0=(top[i][0]-e.p[0])*e.n[0]+(top[i][1]-e.p[1])*e.n[1],L=R(.07,.36),bend=R(.25,1.7),K=9,t=[-e.n[1],e.n[0]],P=[];let d=g0+.012,c=-.0012,a=0;for(let j=0;j<=K;j++){P.push([d,c,a]);a=bend*(j/K)**1.6;d-=Math.cos(a)*L/K;c-=Math.sin(a)*L/K} const S=[[-.012,0],[.012,0]],pt=([d,c,a],x,h)=>[e.p[0]+e.n[0]*(d-Math.sin(a)*h*1)+t[0]*x,e.p[1]+e.n[1]*(d-Math.sin(a)*h*1)+t[1]*x,c+Math.cos(a)*h*1];
      for(let j=0;j<K;j++){const A=P[j],B=P[j+1],u=j*L/K,v=u+L/K;for(const o of[0,.0012])F([pt(A,-.012,o),pt(B,-.012,o),pt(B,.012,o),pt(A,.012,o)],[[0,u],[0,v],[.024,v],[.024,u]],MAT.frame,o?[0,0,-1]:[0,0,1]);for(const x of[-.0006,.0006])F([pt(A,x,0),pt(B,x,0),pt(B,x,.026),pt(A,x,.026)],[[0,u],[0,v],[.024,v],[.024,u]],MAT.frame,[t[0]*x,t[1]*x,0])} };
    for(let k=0;k<n;k++){const e=N0[k],f=N0[next(k)],ax=e.k&1?1:0;if(e.k!==f.k||e.n[0]&&e.n[1])continue;const a=e.p[ax],b=f.p[ax],w=Math.round((a+b)/2/.61)*.61;if((a-w)*(b-w)<=0&&(ax?w>.2&&w<T-.2:Math.abs(w)<.3)&&q()<.8)rail(e,k)}
    for(let k=0;k<2;k++){const i=Math.floor(q()*n),e=N0[i];if(e.n[0]&&e.n[1])continue;const t=[-e.n[1],e.n[0],0],a=R(.7,1.35),r=R(.09,.17),v=[-e.n[0]*Math.cos(a),-e.n[1]*Math.cos(a),Math.sin(a)],p=top[i];lump([p[0]+v[0]*r*.72,p[1]+v[1]*r*.72,-.006+v[2]*r*.72],r,.017,t,v,mt,MAT.tileCore,{k:6,uv:1,under:MAT.tileCore})} }
  if(kind==='soft'||kind==='lino'||kind==='plaster'){ // pieces that stayed on: carpet lies folded back on itself, paint and paper hang down
    const used=[],count=1+Math.floor(q()*3);for(let c=0,tries=0;c<count&&tries<80;tries++){const w=8+Math.floor(q()*14),i0=Math.floor(q()*(n-w-1)),mid=i0+(w>>1),e=N0[mid];if(N0[i0].k!==N0[i0+w].k||N0[i0].n[0]&&N0[i0].n[1]||N0[i0+w].n[0]&&N0[i0+w].n[1]||used.some(u=>Math.abs(u-i0)<34)||pull(e.s)<.03)continue;used.push(i0);c++;
      const L=ceil?R(.06,.18):R(.10,.26),r=ceil?R(.02,.05):kind==='lino'?R(.03,.05):R(.014,.024),turn=ceil?R(1.1,1.9):R(2.75,3.05),ny=14,t=[-e.n[1],e.n[0]],lean=R(-.35,.35),A=top[i0],B=top[i0+w],th=ceil?.0008:kind==='lino'?.0025:.0055,sides=[];
      for(const back of[0,1]){const V0=sides[back]=[];for(let j=0;j<=ny;j++)for(let i=0;i<=w;i++){const u=j/ny,l=L*u*(1+.12*no(i*.31,c+20)),rr=r,a=Math.min(l/rr,turn),rest=Math.max(0,l-rr*turn),d=rr*Math.sin(a)+rest*Math.cos(turn),z=rr*(1-Math.cos(a))+rest*Math.sin(turn),b=top[i0+i],k=(i/w-.5)*(1-u*u*.72)+.5,f=Math.min(1,u*3),p=[b[0]*(1-f)+(A[0]+(B[0]-A[0])*k)*f,b[1]*(1-f)+(A[1]+(B[1]-A[1])*k)*f],o=back?0:th;V0.push(m.vert(...at(p[0]+e.n[0]*(d+Math.sin(a)*o)+t[0]*lean*l,p[1]+e.n[1]*(d+Math.sin(a)*o)+t[1]*lean*l,-.0010-z+Math.cos(a)*o)))}
        for(let j=0;j<ny;j++)for(let i=0;i<w;i++){const a=j*(w+1)+i,I=[a,a+1,a+w+2,a+w+1],u=I.map(k=>[(k%(w+1))*.0165,Math.floor(k/(w+1))*L/ny]);if(back){I.reverse();u.reverse()}m.face(I.map(k=>V0[k]),u,back?mt:ceil?G:MAT.tornPaper,true)}}
      const rim=[];for(let j=0;j<ny;j++)rim.push([j*(w+1),(j+1)*(w+1)],[(j+2)*(w+1)-1,(j+1)*(w+1)-1]);for(let i=0;i<w;i++)rim.push([ny*(w+1)+i,ny*(w+1)+i+1]);for(const[a,b]of rim){const P=[sides[1][a],sides[1][b],sides[0][b],sides[0][a]].map(k=>m.v[k]);quad(P,[[0,0],[.02,0],[.02,th],[0,th]],ceil?G:mt)} } }
  // ---- crumbs: round a hole in the floor, or on the floor under a hole in the ceiling ----
  const sg=ceil?-1:1,bits=(c,r,h)=>{const[X,Y]=spin(q()*6.28,R(-.25,.25),R(-.25,.25)),u=q();if(!ceil&&kind==='soft'||kind==='wood'||u<.25)u<.55?lump([c[0],c[1],h+sg*.004],r*.55,.004+r*.1,X,Y,W,W,{k:4,long:R(2,6)}):lump([c[0],c[1],h+sg*r*.25],r*.5,r*.4,X,Y,G,G);else if(kind==='hard')u<.6?lump([c[0],c[1],h+sg*.006],r,.009,X,Y,mt,G):lump([c[0],c[1],h+sg*r*.3],r*.6,r*.6,X,Y,MAT.concrete,MAT.concrete);else lump([c[0],c[1],h+sg*(kind==='tile'?.009:.007)],r,kind==='tile'?.016:.0125,X,Y,q()<.5?mt:kind==='tile'?MAT.tileCore:G,kind==='tile'?MAT.tileCore:G)};
  if(!ceil)for(let k=0;k<26;k++){const i=Math.floor(q()*n),e=N0[i],p=top[i],d=.02+.34*q()*q();bits([p[0]+e.n[0]*d,p[1]+e.n[1]*d],.005+.024*q()**2.5,0)}
  else if(g.fz!==undefined){const h=g.z-g.fz;for(let k=0;k<46;k++){const big=k<9;bits([(q()+q()-1)*(hw+.35),hh+(q()+q()-1)*(hh+.35)],big?R(.05,.17):.006+.035*q()**2,h)}}
  // ---- the other side of an opening that leads elsewhere: broken too, a little further into the hole than its straight edge ----
  if(!g.D){ const far=free(N0.map(e=>ceil?-.012-.055*h1(Math.floor(e.p[0]/.137)*9+(e.k?40:0)+(e.k&1?Math.floor(e.s/.5)*13:0))-.010*Math.max(0,crack(e.p[0]/.012+e.s/.05,21)):-.012-Math.max(0,.6*facet(e.s,22)))),f=ceil?W:MAT.tileCore; band(deep,far,last,last+.0002,f,flat);band(far,far,last+.0002,D-.001,f,edge);const c=E-.0005;quad([at(-hw,0,c),at(hw,0,c),at(hw,T,c),at(-hw,T,c)],[[0,0],[2*hw,0],[2*hw,T],[0,T]],MAT.dark);g.o=-D }
  g.cut=true;return true; }
