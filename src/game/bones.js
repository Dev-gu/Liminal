// What the building is made of behind everything you see: studs, plates and cross pieces in the walls, with the backs of the boards, insulation, cables and pipes;
// underlay, plywood sheets, joists and girders under the floors; the backs of the tiles, their rails and hanging wires, insulation, ducts, pipes and cables above the ceilings; beams and a deck over the top floor.
// None of it is ever seen while the place is whole, so whoever draws it may leave it out (each piece says where it belongs) until a wall, a floor or a ceiling is opened.
import { Mesh, toTris } from '../mesh.js'; import { MAT, TH } from './worldgen.js'; import { FH, Q, U, hash } from './plan.js'; import { kindOf } from './cut.js';
export const INWALL=5, INFLOOR=6, INCEIL=7; // the classes these pieces are told apart by
const BOARD=.013, T2=TH/2, STEP16=.4064, JOIST=.61, GIRD=2.44, PLY=.012, UNDER=.030, DEEP=.170, FOIL=.0135, LIFT=.60; // LIFT: how much more room there is over the ceilings where no storey follows
// Between which joists a duct runs. The storey above asks as well: it leaves out the short pieces there
const bay=k=>U(7301,k,51)<.22;
const clip=(P,a,k,s)=>{const o=[];for(let i=0;i<P.length;i++){const p=P[i],q=P[(i+1)%P.length],d=(p[a]-k)*s,e=(q[a]-k)*s;if(d>=0)o.push(p);if(d>0&&e<0||d<0&&e>0){const t=d/(d-e);o.push([p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t])}}return o};
const inRect=(P,x0,y0,x1,y1)=>{let r=clip(P,0,x0,1);if(r.length>2)r=clip(r,0,x1,-1);if(r.length>2)r=clip(r,1,y0,1);if(r.length>2)r=clip(r,1,y1,-1);return r}, size=P=>{let a=0;for(let i=0;i<P.length;i++){const p=P[i],q=P[(i+1)%P.length];a+=p[0]*q[1]-p[1]*q[0]}return a/2};
const ends=P=>[Math.min(...P.map(p=>p[0])),Math.min(...P.map(p=>p[1])),Math.max(...P.map(p=>p[0])),Math.max(...P.map(p=>p[1]))];
const inside=(P,x,y)=>{let c=false;for(let i=0,j=P.length-1;i<P.length;j=i++){const a=P[i],b=P[j];if((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])c=!c}return c};
// Where a line (a: 0 for x = v, 1 for y = v) lies inside some shapes: pieces from, to
const runs=(L,a,v,min=.02)=>{const o=[],b=1-a;for(const P of L){if(v<=P.box[a]||v>=P.box[a+2])continue;let lo=1e9,hi=-1e9;for(let i=0;i<P.length;i++){const p=P[i],q=P[(i+1)%P.length];if((p[a]>v)!==(q[a]>v)){const t=p[b]+(q[b]-p[b])*(v-p[a])/(q[a]-p[a]);lo=Math.min(lo,t);hi=Math.max(hi,t)}}if(hi-lo>1e-4)o.push([lo,hi])}o.sort((x,y)=>x[0]-y[0]);const r=[];for(const s of o){const l=r[r.length-1];if(l&&s[0]<=l[1]+.004)l[1]=Math.max(l[1],s[1]);else r.push([...s])}return r.filter(s=>s[1]-s[0]>min)};
const without=(R,cuts)=>{for(const[a,b]of cuts)R=R.flatMap(([x,y])=>b<=x||a>=y?[[x,y]]:[[x,a],[b,y]].filter(s=>s[1]-s[0]>.08));return R};

// m: the finished mesh of the rooms. walls: every length of wall that was built {p,q,d,z0,z1,A,B,a0,a1 (does it end free there)}. holes: openings for lamps. above(x,y,n): the room n storeys further up (or down) that brings its own floor and ceiling, or nothing
// t.mark says for every triangle which other room it belongs to and whether it is part of a covering, which goes when that is taken away
export function bones({m,walls,holes,ox,oy,base,fl,cx,cy,roomAt,roomNo,above,want=()=>true,pipes=1,board=()=>null}){
  const g=new Mesh(),seed=hash(base,fl,7301); let tag=0; const on=(cls,A)=>{tag=(cls<<11|roomNo(A)<<14)>>>0};
  const marks=[];let mark=0;{const add=g.face.bind(g);g.face=(...a)=>{marks.push(mark);return add(...a)}} // (the other room + 1) * 4, + 1 for coverings, + 2 for insulation in walls
  const wood=new Set([MAT.stud,MAT.plywood,MAT.deck]),f=(P,mt,uv,s=false)=>g.face(P.map(p=>g.vert(...p)),wood.has(mt)?uv.map(q=>[q[1],q[0]]):uv,(tag|mt)>>>0,s);
  // a straight timber from a to b (points in the plan), w wide, between two heights. Its grain runs along it
  const beam=(a,b,w,z0,z1,mt,o={})=>{const dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy);if(l<.01)return;const n=[-dy/l*w/2,dx/l*w/2],A=[a[0]+n[0],a[1]+n[1]],B=[b[0]+n[0],b[1]+n[1]],C=[b[0]-n[0],b[1]-n[1]],D=[a[0]-n[0],a[1]-n[1]],u=o.u??U(seed,Math.round(a[0]*50),Math.round(a[1]*50),3)*4,h=z1-z0;
    f([[...D,z0],[...C,z0],[...C,z1],[...D,z1]],mt,[[0,u],[0,u+l],[h,u+l],[h,u]]);f([[...B,z0],[...A,z0],[...A,z1],[...B,z1]],mt,[[.3,u+l],[.3,u],[.3+h,u],[.3+h,u+l]]);
    if(!o.nob)f([[...A,z0],[...B,z0],[...C,z0],[...D,z0]],mt,[[.6,u],[.6,u+l],[.6+w,u+l],[.6+w,u]]);if(!o.not)f([[...D,z1],[...C,z1],[...B,z1],[...A,z1]],mt,[[.8,u],[.8,u+l],[.8+w,u+l],[.8+w,u]]);
    if(!o.noe){f([[...A,z0],[...D,z0],[...D,z1],[...A,z1]],mt,[[0,0],[w,0],[w,h],[0,h]]);f([[...C,z0],[...B,z0],[...B,z1],[...C,z1]],mt,[[0,0],[w,0],[w,h],[0,h]])}};
  // a round pipe, duct or cable along points, open at its ends
  const tube=(P,r,mt,k=10)=>{let was=null,s=0;const rr=typeof r==='function'?r(1):r;P.forEach((p,i)=>{const a=P[Math.max(0,i-1)],b=P[Math.min(P.length-1,i+1)],t=[b[0]-a[0],b[1]-a[1],b[2]-a[2]],l=Math.hypot(...t)||1;for(let c=0;c<3;c++)t[c]/=l;let x=Math.abs(t[2])<.9?[-t[1],t[0],0]:[1,0,0];const xl=Math.hypot(...x);x=x.map(v=>v/xl);const y=[t[1]*x[2]-t[2]*x[1],t[2]*x[0]-t[0]*x[2],t[0]*x[1]-t[1]*x[0]];if(i)s+=Math.hypot(p[0]-P[i-1][0],p[1]-P[i-1][1],p[2]-P[i-1][2]);
      const ring=[];for(let j=0;j<k;j++){const w=j/k*6.2831853,q=typeof r==='function'?r(i):r,c=Math.cos(w)*q,d=Math.sin(w)*q;ring.push(g.vert(p[0]+x[0]*c+y[0]*d,p[1]+x[1]*c+y[1]*d,p[2]+x[2]*c+y[2]*d))}
      if(was)for(let j=0;j<k;j++){const n=(j+1)%k,u0=j/k*6.283*rr,u1=(j+1)/k*6.283*rr;g.face([was.ring[j],was.ring[n],ring[n],ring[j]],[[u0,was.s],[u1,was.s],[u1,s],[u0,s]],(tag|mt)>>>0,true)} was={ring,s}})};
  // a length of insulation: glass wool, pressed in between the timbers. It bulges between creases, is lumpy, and its rims are tucked in. at(u,v,h): u 0 to 1 across, v 0 to 1 along, h how far it stands out (0 to 1)
  const soft=(x,y,k)=>{const i=Math.floor(x),j=Math.floor(y),a=x-i,b=y-j,u=a*a*(3-2*a),v=b*b*(3-2*b),q=(m,n)=>U(k,i+m,j+n,21);return(q(0,0)*(1-u)+q(1,0)*u)*(1-v)+(q(0,1)*(1-u)+q(1,1)*u)*v};
  const wool=(at,w,l,mt,id,turn=false)=>{const nu=Math.max(5,Math.round(w/.027)),nv=Math.max(5,Math.round(l/.027)),I=[],H=[];
    for(let j=0;j<=nv;j++)for(let i=0;i<=nu;i++){const u=i/nu,v=j/nv,x=u*w,y=v*l,wavy=y+.05*(soft(x*5,y*2,id+1)-.5),rim=Math.min(1,Math.min(x,w-x)/(.022+.020*soft(y*9,7,id+2)))**.5*Math.min(1,Math.min(y,l-y)/.03)**.5;
      const n=wavy/.36,crease=Math.min(1,Math.abs(n-Math.round(n))*.36/.045)**.6, tuft=Math.abs(soft(x*15,y*11,id+4)-.5)*2,h=.22+.34*soft(x*6,y*4,id+3)+.30*(1-tuft**.7)+.14*soft(x*36,y*30,id+5);
      const a=u+(soft(y*24,i*.9,id+6)-.5)*.35/nu*(i&&i<nu?1:0);I.push(g.vert(...at(a,v,rim*h*(.62+.38*crease))))}
    for(let j=0;j<nv;j++)for(let i=0;i<nu;i++){const a=j*(nu+1)+i;g.face([I[a],I[a+1],I[a+nu+2],I[a+nu+1]],[[i/nu*w,j/nv*l],[(i+1)/nu*w,j/nv*l],[(i+1)/nu*w,(j+1)/nv*l],[i/nu*w,(j+1)/nv*l]],(tag|mt)>>>0,true)}};

  // ---- in the walls ----
  for(const w of walls){ const{p,q,d,A,B}=w,z0=w.z0+(w.under?.014:0),z1=w.z1-(w.over?.014:0),len=Math.hypot(q[0]-p[0],q[1]-p[1]),h=z1-z0; // (over a passage and on a low wall there is a board under or on top of the timber)
   if(len<.05||h<.03)continue; const a=A.type?B:A,b=A.type||B.type?null:B;if(a.type||!want(INWALL,a)&&!(b&&want(INWALL,b)))continue; on(INWALL,a);const mine=b?(roomNo(b)+1)*4:0;mark=mine;
    const n=[-d[1],d[0]],at=(s,c)=>[p[0]+d[0]*s+n[0]*c,p[1]+d[1]*s+n[1]*c],s0=(p[0]+ox)*d[0]+(p[1]+oy)*d[1],lo=w.a0?.014:0,hi=len-(w.a1?.014:0),inn=T2-BOARD,id=hash(seed,Math.round((p[0]+ox)*100),Math.round((p[1]+oy)*100),w.k|0);
    // the backs of the boards, and on a side where nothing was built the whole board, seen from outside with its taped joints
    for(const[R,s]of[[A,1],[B,-1]]){const c=s*inn; if(!R.type&&b){on(INWALL,R);mark=(roomNo(R===A?B:A)+1)*4+1}else mark=mine+1;
      {const V=[[lo,z0],[hi,z0],[hi,z1],[lo,z1]];const P=V.map(v=>[...at(v[0],c),v[1]]),uv=V.map(v=>[s0+v[0],v[1]]);if(s<0!==!!R.type){P.reverse();uv.reverse()}f(P,MAT.boardBack,uv)} // (a board nobody lives behind looks outwards with both faces, so it goes together with the wall)
      if(R.type){const e=s*T2,X=at(-T2*.9,e),Y=at(len+T2*.9,e),uv=[[s0,z0],[s0+len,z0],[s0+len,z1],[s0,z1]],V=[[...X,z0],[...Y,z0],[...Y,z1],[...X,z1]];f(s>0?[V[1],V[0],V[3],V[2]]:V,MAT.gypsum,s>0?[uv[1],uv[0],uv[3],uv[2]]:uv);
        const tape=(sa,sb,za,zb)=>{const X=at(sa,e+s*.0008),Y=at(sb,e+s*.0008),V=[[...X,za],[...Y,za],[...Y,zb],[...X,zb]],W=[[s0+sa,za],[s0+sb,za],[s0+sb,zb],[s0+sa,zb]];f(s>0?[V[1],V[0],V[3],V[2]]:V,MAT.joint,s>0?[W[1],W[0],W[3],W[2]]:W)};
        for(let k=Math.ceil(s0/1.22);k*1.22<s0+len;k++){const c=k*1.22-s0;tape(Math.max(0,c-.045),Math.min(len,c+.045),z0,z1)} if(h>1.6)tape(0,len,z0+1.19,z0+1.27)} on(INWALL,a);mark=mine }
    const over=z0>1.4,low=h<.5&&!over, W0=2*inn-.003, foot=over?Math.min(.14,h*.4):Math.min(.038,h*.4), head=Math.min(.076,h*.4);
    beam(at(lo,0),at(hi,0),W0,z0,z0+foot,MAT.stud,{u:s0}); if(!low){beam(at(lo,0),at(hi,0),W0,z1-head,z1-head/2-.0008,MAT.stud,{u:s0+1.3});beam(at(lo,0),at(hi,0),W0,z1-head/2+.0008,z1,MAT.stud,{u:s0+2.9})}
    if(low||h-foot-head<.06)continue;
    const S=[lo+.020];for(let k=Math.ceil((s0+lo+.09)/STEP16);k*STEP16<s0+hi-.09;k++)S.push(k*STEP16-s0);if(hi-lo>.1)S.push(hi-.020); const za=z0+foot,zb=z1-head;
        // a stud stands, so its grain runs upwards
    const post=s=>{const c=inn-.0015,P=[at(s-.019,-c),at(s+.019,-c),at(s+.019,c),at(s-.019,c)],u=U(id,Math.round(s*100),5)*3;for(let i=0;i<4;i++){const X=P[i],Y=P[(i+1)%4],e=Math.hypot(X[0]-Y[0],X[1]-Y[1]),o=i*.21+u;f([[...X,za],[...Y,za],[...Y,zb],[...X,zb]],MAT.stud,[[o,u+za],[o+e,u+za],[o+e,u+zb],[o,u+zb]])}}; S.forEach(post);
    // a whole line of wall is built the same way: either filled with one kind of glass wool, or empty, and then braced half way up. Only a few empty ones carry the water, and that in one place
    const line=hash(seed,Math.abs(d[0])>.5?1:2,Math.round(((p[0]+ox)*n[0]+(p[1]+oy)*n[1])*20)),full=U(line,1)<.5,kind=U(line,2)<.5?MAT.insul:MAT.insulY,wet=!full&&U(line,3)<.45,braced=!full&&U(line,4)<.6;
    if(!over&&zb-za>1.5){for(let i=1;i<S.length;i++){const s=S[i-1]+.019,e=S[i]-.019;if(e-s<.06)continue;const j=Math.round((s0+s)/STEP16);
      if(full){mark=mine+2;const y0=za+.004,L=zb-za-.008;for(const c of[-1,1])wool((u,v,t)=>[...at(c>0?e-.001-(e-s-.002)*u:s+.001+(e-s-.002)*u,c*(inn-.052+.050*t)),y0+L*v],e-s,L,kind,hash(id,j,c));mark=mine;continue}
      const zm=z0+1.18+(j&1?.045:-.045); if(braced)beam(at(s,0),at(e,0),W0,zm,zm+.038,MAT.stud); if(!pipes||e-s<.25)continue; const nth=((j%17)+17)%17,put=Math.floor(U(line,5)*17);
      if(wet&&nth===put){for(const c of[s+.075,s+.130])tube([[...at(c,.012),z0+.002],[...at(c,.012),z1-.002]],.011,MAT.copper,14);const c=e-.105;tube([[...at(c,0),z0+.002],[...at(c,0),z1-.002]],.027,MAT.pW,20);for(const z of[z0+.62,z1-.55])tube([[...at(c,0),z-.030],[...at(c,0),z+.030]],.031,MAT.pW,20)}
      else if(nth===(put+6)%17){const c=s+.012,P=[];for(let k=0;k<=14;k++){const t=k/14;P.push([...at(c+.004*Math.sin(k*1.7),.004*Math.cos(k*2.3)),z0+.62+(z1-.01-z0-.62)*t])}tube(P,.0052,MAT.pY,8);for(let z=z0+.9;z<zb-.1;z+=.75)beam(at(s+.0005,-.012),at(s+.0005,.012),.016,z,z+.008,MAT.steelW)}}
      // one cable runs from room to room through holes in the timbers and hangs a little between them
      if(pipes&&!full&&S.length>2&&U(line,6)<.8){const P=[],z=z0+.62;for(let i=1;i<S.length;i++){const a=S[i-1],b=S[i];for(let k=0;k<4;k++){const t=k/4,x=a+(b-a)*t;P.push([...at(x,.006*Math.sin((s0+x)*9)),z-(.018+.03*U(line,7,Math.round((s0+a)*3)))*4*t*(1-t)])}}P.push([...at(S[S.length-1],0),z]);tube(P,.0052,MAT.pY,8)}}
  } mark=0;

  // ---- what lies flat: found in the finished rooms, so stairs, pits and holes are left open by themselves ----
  const floors=new Map(),ceils=new Map(); for(const F of m.f){ if(F.lamp||F.i.length<3)continue;const V=F.i.map(i=>m.v[i]),z=V[0][2];if(V.some(p=>Math.abs(p[2]-z)>1e-3))continue;let P=V.map(p=>[p[0],p[1]]),ar=size(P);if(Math.abs(ar)<.004)continue;const c=P.reduce((s,p)=>[s[0]+p[0]/P.length,s[1]+p[1]/P.length],[0,0]),R=roomAt(...c);if(!R||R.type||R.z)continue;
      const up=ar>0;if(up?Math.abs(z-R.fz)>.002:Math.abs(z-R.H)>.031||z<R.H-.002)continue;if(!up)P.reverse();P.box=ends(P);const by=up?floors:ceils,l=by.get(R)||by.set(R,[]).get(R);l.push(P);l.mt=F.m}
  const sheets=(L,w,l,gap,go,turn=0)=>{for(const P of L){const[x0,y0,x1,y1]=P.box;for(let j=Math.floor((y0+oy)/w);j*w<y1+oy;j++)for(let i=Math.floor((x0+ox)/l-(j&1?.5:0));(i+(j&1?.5:0))*l<x1+ox;i++){const X=(i+(j&1?.5:0))*l-ox,Y=j*w-oy,r=inRect(P,X+gap,Y+gap,X+l-gap,Y+w-gap);if(r.length>2&&Math.abs(size(r))>1e-4)go(r,i,j)}}};
  const lay=(P,z,mt,up,du=0,dv=0,turn=false)=>{const V=up?P:[...P].reverse();f(V.map(p=>[p[0],p[1],z]),mt,V.map(p=>turn?[p[1]+oy+dv,p[0]+ox+du]:[p[0]+ox+du,p[1]+oy+dv]))};
  // the backs of ceiling tiles: one for every square of the grid that is seen from below
  const squares=(L,gap,go,[w,d,sx,sy]=[.61,.61,.305,.305])=>{for(const P of L){const[x0,y0,x1,y1]=P.box;for(let j=Math.floor((y0+oy-sy)/d);j*d+sy<y1+oy;j++)for(let i=Math.floor((x0+ox-sx)/w);i*w+sx<x1+ox;i++){const X=i*w+sx-ox,Y=j*d+sy-oy,r=inRect(P,X+gap,Y+gap,X+w-gap,Y+d-gap);if(r.length>2&&Math.abs(size(r))>1e-4)go(r,i,j)}}};
  const lines=(L,a,step,o,go,shift=0)=>{const b=ends(L.flat()),k0=Math.ceil((b[a]+(a?oy:ox)-shift)/step);for(let k=k0;k*step+shift-(a?oy:ox)<b[a+2];k++){const v=k*step+shift-(a?oy:ox);for(const r of runs(L,a,v,o))go(v,r[0],r[1],k)}};

  const box=h=>{const P=[[h[0],h[1]],[h[2],h[1]],[h[2],h[3]],[h[0],h[3]]];P.box=ends(P);return P};
  // ---- under the floors ----
  const four=P=>{const b=P.box,c=[(b[0]+b[2])/2,(b[1]+b[3])/2];return[c,...P.map(p=>[p[0]+(c[0]-p[0])*.1,p[1]+(c[1]-p[1])*.1])]}; // the middle and the corners of a piece
  for(const[R,L]of floors){ if(!want(INFLOOR,R))continue; on(INFLOOR,R);const z=R.fz;
    mark=1;for(const P of L)lay(P,z-.007,MAT.underlay,true);mark=0;
    sheets(L,1.22,2.44,.0016,(S,i,j)=>{const u=U(seed,i,j,21)*3,v=U(seed,i,j,22)*3;lay(S,z-PLY,MAT.plywood,true,u,v,true);lay(S,z-UNDER,MAT.plywood,false,v,u,true)});
    const low=L.flatMap(P=>four(P).map(p=>above(p[0],p[1],-1))).filter(Boolean),deep=Math.min(DEEP,...low.map(q=>z-(q.H-FH)-FOIL-.012)),bot=z-deep; // not as deep where the ceiling below leaves less room
    if(deep>UNDER+.03){
      lines(L,0,JOIST,.05,(x,a,b,k)=>beam([x,a],[x,b],.044,bot,z-UNDER-.0006,MAT.stud,{u:k*1.7}));
      // rows of short pieces between the joists, so they cannot tip
      lines(L,1,1.22,.05,(y,a,b,j)=>{for(let k=Math.ceil((a+ox)/JOIST);(k+1)*JOIST-ox<=b+.01;k++){if(low.length&&bay(k))continue;const x=k*JOIST-ox,s=(k&1?.024:-.024);beam([x+.022,y+s],[x+JOIST-.022,y+s],.040,bot+.012,z-UNDER-.0006,MAT.stud,{noe:1})}});
      // a steel beam the joists are hung on. It is no deeper than they are, so it never reaches the ceiling below
      lines(L,1,GIRD,.3,(y,a,b,k)=>beam([a,y],[b,y],.090,bot-.003,z-UNDER-.001,MAT.beamD),GIRD/2) }
    // on the lowest floor a slab lies under it all
    for(const P of L){const b=P.box;if(!above((b[0]+b[2])/2,(b[1]+b[3])/2,-1))lay(P,bot-.13,MAT.concrete,true)}
  }

  // ---- above the ceilings ----
  for(const[R,L]of ceils){ if(!want(INCEIL,R))continue; on(INCEIL,R);const z=R.H,tile=kindOf(L.mt)==='tile',up=(R.lv||0)+1,mid=L.flatMap(P=>four(P).map(p=>above(p[0],p[1],up))),roof=!mid.some(Boolean),top=up*FH+(roof?LIFT:Math.min(0,...mid.map(q=>q?q.fz:0))),free=top-DEEP; if(free-z<.05)continue;
    const hs=holes.filter(h=>Math.abs(h[4]-z)<.05&&L.some(P=>inside(P,(h[0]+h[2])/2-.3,(h[1]+h[3])/2-.02)||inside(P,h[0]-.02,(h[1]+h[3])/2)||inside(P,(h[0]+h[2])/2,h[1]-.02))),inHole=(x,y,p)=>hs.some(h=>x>h[0]-p&&x<h[2]+p&&y>h[1]-p&&y<h[3]+p);
    const B=[...L,...hs.map(box)];
    const bd=tile&&board(R); if(bd){ // larger tiles: a main rail along every long side, a thin one across, and a wire at every crossing
    const[w,d,sx,sy]=bd,long=w>=d?0:1,rail=(ax,v,a,b,main)=>{const A=ax?[a,v]:[v,a],E=ax?[b,v]:[v,b];beam(A,E,.0016,z+.002,z+(main?.034:.028),MAT.steelW,{nob:1});if(main)beam(A,E,.007,z+.030,z+.038,MAT.steelW)};
    mark=1;squares(L,.0015,(P,i,j)=>lay(P,z+FOIL,MAT.tileCore,true,U(seed,i,j,31)*2,U(seed,i,j,32)*2),bd);mark=0;
    lines(L,1,d,.1,(y,a,b)=>rail(1,y,a,b,long===0),sy);lines(L,0,w,.1,(x,a,b)=>rail(0,x,a,b,long===1),sx);
    lines(B,1,d,.1,(y,a,b,j)=>{for(let k=Math.ceil((a+ox-sx)/w);k*w+sx-ox<b;k++){const x=k*w+sx-ox;if(inHole(x,y,.01)||(j&1)!==0&&d<.9)continue;const s=.012*(U(seed,k,j,33)-.5);tube([[x,y,z+.030],[x+s*.2,y,z+.075],[x+s,y+s,free+.05]],.0014,MAT.steelW,4);tube([[x+.003,y,z+.034],[x-.003,y+.002,z+.075]],.0024,MAT.steelW,5)}},sy) }
    else if(tile){ mark=1;squares(L,.0015,(P,i,j)=>lay(P,z+FOIL,MAT.tileCore,true,U(seed,i,j,31)*2,U(seed,i,j,32)*2));mark=0;
    lines(L,1,1.22,.1,(y,a,b)=>{beam([a,y],[b,y],.0016,z+.002,z+.034,MAT.steelW,{nob:1});beam([a,y],[b,y],.007,z+.030,z+.038,MAT.steelW)},.305);lines(L,1,1.22,.1,(y,a,b)=>beam([a,y],[b,y],.0016,z+.002,z+.028,MAT.steelW,{nob:1}),.915);
    lines(L,0,.61,.1,(x,a,b)=>beam([x,a],[x,b],.0016,z+.002,z+.028,MAT.steelW,{nob:1}),.305);
    // a wire at every crossing of the main rails, twisted round itself at its foot
    lines(B,1,1.22,.1,(y,a,b,j)=>{for(let k=Math.ceil((a+ox-.305)/1.22);k*1.22+.305-ox<b;k++){const x=k*1.22+.305-ox;if(inHole(x,y,.01))continue;const s=.012*(U(seed,k,j,33)-.5);tube([[x,y,z+.030],[x+s*.2,y,z+.075],[x+s,y+s,free+.05]],.0014,MAT.steelW,4);tube([[x+.003,y,z+.034],[x-.003,y+.002,z+.075]],.0024,MAT.steelW,5)}},.305) }
    else { mark=1;sheets(L,1.22,2.44,.0016,(P,i,j)=>lay(P,z+FOIL,MAT.boardBack,true,U(seed,i,j,31)*2,U(seed,i,j,32)*2));mark=0; lines(L,0,STEP16,.05,(x,a,b,k)=>{for(const[s,e]of without([[a,b]],hs.filter(h=>h[0]-.03<x&&h[2]+.03>x).map(h=>[h[1]-.04,h[3]+.04])))beam([x,s],[x,e],.038,z+FOIL,Math.min(z+FOIL+.07,free-.004),MAT.stud,{u:k*1.3})}) }
    // the lamps hang on threaded rods, one near each corner, with a nut under the plate; a cable goes from lamp to lamp
    hs.forEach((h,i)=>{const e=.045,t=z+.105;for(const x of[h[0]+e,h[2]-e])for(const y of[h[1]+e,h[3]-e]){tube([[x,y,t-.004],[x,y,free+.06]],.0042,MAT.steelW,6);tube([[x,y,t],[x,y,t+.008]],.0085,MAT.steelW,6)}
      const c=[(h[0]+h[2])/2,(h[1]+h[3])/2],N=hs.map((q,k)=>[k,(q[0]+q[2])/2,(q[1]+q[3])/2]).filter(q=>q[0]>i).map(q=>[Math.hypot(q[1]-c[0],q[2]-c[1]),...q]).sort((a,b)=>a[0]-b[0])[0];if(N&&N[0]<6.5){const P=[],e=[N[2],N[3]];for(let k=0;k<=14;k++){const u=k/14,l=Math.min(1,Math.min(u,1-u)*7);P.push([c[0]+(e[0]-c[0])*u+.05*Math.sin(u*9+i),c[1]+(e[1]-c[1])*u+.05*Math.cos(u*7+i),t+(free+.05-t)*l*(1-.18*Math.sin(u*Math.PI*3)**2)])}tube(P,.0065,MAT.cableB,7)}});
    // a piece of insulation left lying on the tiles, seldom
    mark=1;sheets(L,.61,1.22,.02,(P,i,j)=>{const b=ends(P),r=U(seed,i,j,35);if(P.length!==4||r>.05||free-z<.12||b[2]-b[0]<.4||b[3]-b[1]<.4||Math.abs(P.reduce((s,q,k)=>{const o=P[(k+1)%4];return s+q[0]*o[1]-o[0]*q[1]},0))/2<.985*(b[2]-b[0])*(b[3]-b[1])||hs.some(h=>h[0]<b[2]+.02&&h[2]>b[0]-.02&&h[1]<b[3]+.02&&h[3]>b[1]-.02))return;const w=b[2]-b[0],l=b[3]-b[1],id=hash(seed,i,j,36),y=U(id,1);if(w>l)wool((u,v,h)=>[b[0]+w*v,b[3]-l*u,z+FOIL+.004+.075*h],l,w,y<.7?MAT.insulY:MAT.insul,id);else wool((u,v,h)=>[b[0]+w*u,b[1]+l*v,z+FOIL+.004+.075*h],w,l,y<.7?MAT.insulY:MAT.insul,id)});
    mark=0;
    // round metal ducts of folded steel band with their seams, joints and straps; pipes on hangers; thin tubes with the cables for the lamps
    if(pipes){ const at=(ax,o,h)=>ax?(s=>[o,s,h]):(s=>[s,o,h]), ring=(p,s,w,rad,mt,k)=>tube([p(s-w/2),p(s-w/2+.001),p(s+w/2-.001),p(s+w/2)],i=>i%3?rad:rad-.004,mt,k), hang=(ax,o,s,h,w)=>{for(const e of[-w,w]){const q=ax?[o+e,s]:[s,o+e];if(free+.03-h>.02)tube([[...q,h],[...q,free+.03]],.0035,MAT.steelW,5)}};
      const duct=(ax,o,h,rad,s,e,every=2.44)=>{const p=at(ax,o,h),P=[],q=[],n=Math.max(1,Math.round((e-s)/(rad>.1?.18:rad>.07?.24:.36))),d=(e-s)/n;for(let i=0;i<n;i++)for(const[x,y]of[[.002,0],[.010,0],[d-.021,0],[d-.012,0],[d-.008,.0035],[d-.003,.0035]]){P.push(p(s+i*d+x));q.push(rad+y)}P.push(p(e));q.push(rad);tube(P,i=>q[i],MAT.duct,rad>.1?20:rad>.07?16:12);
        for(let i=1,m=Math.floor((e-s)/every);i<=m;i++){const x=s+(e-s)*i/(m+1);ring(p,x,.07,rad+.007,MAT.duct,24);ring(p,x+.22,.028,rad+.0055,MAT.steelW,24);hang(ax,o,x+.22,h,rad+.006)}};
      const pipe=(ax,o,h,rad,mt,s,e,joint=0,k=12)=>{const p=at(ax,o,h);tube([p(s),p((s+e)/2),p(e)],rad,mt,k);if(joint)for(let x=s+.4+joint*U(seed,Math.round(o*40),Math.round(s*9),52);x<e-.1;x+=joint)ring(p,x,rad*2.6,rad*1.16,mt,k);for(let x=s+.35;x<e-.05;x+=1.83){ring(p,x,.016,rad+.003,MAT.steelW,k);tube([[...p(x).slice(0,2),h+rad],[...p(x).slice(0,2),free+.03]],.003,MAT.steelW,5)}};
      const row=(y,p,h,go)=>{const L=h>z+.125?[]:hs.filter(q=>q[1]-p<y&&q[3]+p>y).map(q=>[q[0]-.06,q[2]+.06]);return r=>{for(const[s,e]of without([r],L))if(e-s>.5)go(s,e)}}; // stops at the lamps, unless it is high enough to go over them
      const second=k=>roof&&U(seed,k,54)<.88; // a smaller round duct under the steel beam
      lines(B,1,GIRD,.6,(y,a,b,k)=>{ const under=roof?free-.225:free-.006, R1=Math.min(roof?.150:.095,(under-z-(roof?.135:FOIL+.008))/2), past=roof?0:[0,.3,-.3,.6,-.6,.85,-.85].find(o=>!hs.some(h=>h[1]-R1-.02<y+o&&h[3]+R1+.02>y+o&&h[2]>a&&h[0]<b))??0;
        if(R1>.05&&U(seed,k,41)<(roof?.85:.66)){ const h=under-R1;row(y+past,R1,h-R1,(s,e)=>duct(0,y+past,h,R1,s,e))([a,b]);
          // from the big duct a soft one goes down to a box on the ceiling
          if(roof)for(let i=Math.ceil((a+ox+.6)/1.83);i*1.83-ox<b-.6;i++){const x=i*1.83-ox+.3*U(seed,k,i,45),s=U(seed,k,i,46)<.5?-1:1;if(U(seed,k,i,44)>.5)continue;const l=.60+.25*U(seed,k,i,47),ye=y+s*l,r=.066;if(!B.some(P=>inside(P,x,ye+s*.2)&&inside(P,x-.2,ye)&&inside(P,x+.2,ye))||inHole(x,ye,.24))continue;
            const A=[x,y+s*R1*.9,h],P=[],n=Math.round((l+.45)/.0085),zb=z+FOIL+.10,B0=A,B1=[x+.05,y+s*(l*.75),h+.03],B2=[x-.03,ye,h-.02],B3=[x,ye,zb];for(let i=0;i<=n;i++){const u=i/n,v=1-u;P.push([0,1,2].map(c=>v*v*v*B0[c]+3*v*v*u*B1[c]+3*v*u*u*B2[c]+u*u*u*B3[c]))}tube(P,i=>i&1?r:r*.945,MAT.duct,11);
            ring(q=>[x,y+s*(R1*.9+.05)+q*s,h],0,.05,r+.004,MAT.steelW,16);beam([x-.15,ye],[x+.15,ye],.30,z+FOIL+.002,zb,MAT.steelW)} }
        if(second(k)){const h=under-.09;row(y+1.22,.09,h-.09,(s,e)=>duct(0,y+1.22,h,.088,s,e))([a,b])}
        const g=U(seed,k,42),h1=roof?free-.10:free-.022,c=!roof&&past>.2&&past<.7?-.72:0;
        if(g<.72){const o=y+.40+c;row(o,.03,h1-.02,(s,e)=>{pipe(0,o,h1,.0142,MAT.copper,s,e,2.6);pipe(0,o+.065,h1,.0111,MAT.copper,s,e,2.6)})([a,b])}
        const w=Math.min(.048,(free-.01-z-FOIL-.01)/2);if(U(seed,k,43)<.45&&w>.02){const o=y+(past<-.2&&past>-.7?.95:-.50),h=roof?free-.17:free-.008-w;row(o,w,h-w,(s,e)=>pipe(0,o,h,w,MAT.pW,s,e,1.9,18))([a,b])}
        const v=Math.min(.030,w);if(U(seed,k,48)<.6&&v>.02){const o=y-.86,h=roof?free-.13:free-.008-v;row(o,v,h-v,(s,e)=>pipe(0,o,h,v,MAT.steelW,s,e,2.7,16))([a,b])}
        if(U(seed,k,49)<.7){const o=y+(roof?.86:.95),h=roof?free-.03:free-.012;row(o,.03,h-.01,(s,e)=>{for(const q of[0,.032,.064])tube([[s,o+q,h],[e,o+q,h]],.0095,MAT.steelW,8)})([a,b])} });
      // smaller ones run the other way: over a ceiling with nothing above under the beams, else up between the joists of the next storey, through the steel beams
      if(roof)lines(B,0,2.44,.6,(x,a,b,k)=>{if(U(seed,k,53)<.55)for(const q of[0,.03])tube([[x+q,a,free-.215],[x+q,b,free-.215]],.0095,MAT.steelW,8)},.87);
      else if(top>=up*FH-.001)lines(B,0,JOIST,.6,(x,a,b,k)=>{if(!bay(k))return;const h=free+.068;duct(1,x,h,.056,a,b,9);for(let j=Math.ceil((a+oy)/GIRD-.5);(j+.5)*GIRD-oy<b;j++)for(const s of[-.052,.052])ring(at(1,x,h),(j+.5)*GIRD-oy+s,.014,.070,MAT.duct,24)},JOIST/2) }
    // nothing above: heavy beams both ways, and a deck on them
    const O=[];for(const P of B){const[x0,y0,x1,y1]=P.box,C=[];let all=true,none=true;for(let j=Math.floor(y0/Q+1e-3);j*Q<y1-1e-3;j++)for(let i=Math.floor(x0/Q+1e-3);i*Q<x1-1e-3;i++){const c=above((i+.5)*Q,(j+.5)*Q,up);if(c)none=false;else{all=false;C.push([i,j])}}if(all)continue;if(none)O.push(P);else for(const[i,j]of C){const r=inRect(P,i*Q,j*Q,(i+1)*Q,(j+1)*Q);if(r.length>2&&Math.abs(size(r))>1e-3){r.box=ends(r);O.push(r)}}}
    if(O.length){lines(O,1,GIRD,.3,(y,a,b)=>{if(roof){beam([a,y],[b,y],.110,free-.200,free-.188,MAT.beamD);beam([a,y],[b,y],.008,free-.188,free-.012,MAT.beamD,{not:1,nob:1});beam([a,y],[b,y],.110,free-.012,free,MAT.beamD,{not:1})}else beam([a,y],[b,y],.090,free-.003,top-.001,MAT.beamD,{not:1})},GIRD/2);lines(O,0,JOIST*2,.05,(x,a,b,k)=>beam([x,a],[x,b],.070,free,top,MAT.beamD,{not:1,u:k}));sheets(O,1.22,2.44,.0016,(P,i,j)=>{lay(P,top,MAT.deck,false,i*1.3+j*.7,j*.37,true);lay(P,top+.03,MAT.deck,true,i*1.1+j*.5,j*.31,true)})} }
  const t=toTris(g);t.mark=Int32Array.from(t.face,k=>marks[k]);return t; }
