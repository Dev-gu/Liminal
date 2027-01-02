// The floor plan. Rooms of every size and shape are laid over each other without end: each square of the plan proposes a few,
// the more important one wins where they overlap, and walls stand where two different rooms meet. Everything lies on a lattice of
// 1.22 m (two ceiling boards) whose cells are cut into four triangles, so walls run straight or at 45 degrees.
// All of it is a pure function of the seed, so any piece can be worked out by itself.
import { rng } from '../math.js'; import { pickTheme, themeOf } from './themes.js';
// The Blender add-on builds pieces of the same place inside a volume of its own. What it wants to be different it hangs in here (addon/engine/gen.mjs); in the game this stays empty
export const hook={};
export const Q=1.22, K=12, SIZE=Q*K, H=2.6, FH=3;
export function hash(...a){ let h=0x9e3779b9; for(const x of a){h=Math.imul(h^(x|0),0x85ebca6b);h^=h>>>13;h=Math.imul(h,0xc2b2ae35);h^=h>>>16} return h>>>0; }
export const U=(...a)=>hash(...a)/4294967296;
export const chunkOf=x=>Math.floor(x/SIZE);
// ---- the echo: every floor is the floor above it, remembered once more ----
// Rooms, walls, furniture and lamps of a floor come out of the same memory as those of the floor above, so the same room lies under the same room. Each time a little more
// of it is gone: things lean, bend, grow into each other and vanish, walls borrow the wrong paper, and here and there a stretch has been swapped for another memory altogether.
// A flooded level breaks the chain: what lies below it is the echo of something else. Going up works the same way
export const floorSeed=(base,f)=>{ if(!f)return base; const s=hash(base,f,9001); if(!floors.has(s)){let p=0;for(let g=f;g>0;g--)if(poolLevel(base,g)){p=g;break} floors.set(s,{fl:f,wet:poolLevel(base,f),mem:poolLevel(base,f)?s:p?hash(base,p,9002):base,n:p===f?0:Math.abs(f)-(p?p*.45:0),at:p})} return s; };
const floors=new Map(), FIRST={fl:0,wet:false,n:0,at:0}, aboutFloor=seed=>floors.get(seed)||{...FIRST,mem:seed};
export const memoryOf=seed=>aboutFloor(seed).mem;      // the memory a floor is made of
export const echo=(base,f)=>aboutFloor(floorSeed(base,f)).n; // how often it has been remembered again since
// Has this stretch of the plan been swapped for another memory? The floor where that last happened, or 0
const swapped=(mem,n,i,j,from=2)=>{ for(let g=Math.floor(n);g>from;g--)if(U(mem,i>>1,j>>1,g,61)<Math.min(.24,.034*(g-from)))return g; return 0; };

// ---- what kind of place each chunk belongs to ----
export const WETS=9;
const SITE=8; const siteMemo=new Map();
function site(seed,i,j){ const k=seed+','+i+','+j; let s=siteMemo.get(k); if(s)return s; const F=aboutFloor(seed),r=rng(hash(F.mem,i,j,11)); const x=(i+.15+.7*r())*SITE,y=(j+.15+.7*r())*SITE,q=r(); s={x,y,cx:Math.floor(x),cy:Math.floor(y),wet:q,pat:pickTheme(r(),r(),F.at)}; { const g=swapped(hash(F.mem,5),F.n,2*i,2*j,0);if(g)s.pat=pickTheme(U(F.mem,i,j,g,12),U(F.mem,i,j,g,13),F.at+g) } if(siteMemo.size>4000)siteMemo.clear(); siteMemo.set(k,s); return s; }
// The middle of the nearest stretch of one kind (theme) around chunk (cx,cy) of a floor
export function nearestSite(base,fl,cx,cy,pat,min=0){ const seed=floorSeed(base,fl),I=Math.floor(cx/SITE),J=Math.floor(cy/SITE); for(let r=0;r<40;r++){let b=null,bd=1e9;for(let j=-r;j<=r;j++)for(let i=-r;i<=r;i++){if(Math.max(Math.abs(i),Math.abs(j))!==r)continue;const s=site(seed,I+i,J+j);if(!pat(s.pat))continue;const d=Math.hypot(s.x-cx,s.y-cy);if(d>=min&&d<bd&&Math.max(Math.abs(s.cx),Math.abs(s.cy))>2){bd=d;b=s}}if(b)return b} return null; }
// The pool levels lie far below and are rare. The first one is nine to twelve floors down, and after that about one floor in fourteen is flooded
const wetMemo=new Map();
export function poolLevel(base,fl){ if(fl<9)return false; const k=base+','+fl; let v=wetMemo.get(k); if(v===undefined){if(wetMemo.size>2000)wetMemo.clear();wetMemo.set(k,v=fl===9+hash(base,907)%4||(fl>14&&U(base,fl,908)<.07))} return v; }
// z: 0 rooms, 1 pools. pat: which paper and carpet, or which kind of pool. seed is the floor's own seed
export function zoneAt(seed,cx,cy){ if(Math.max(Math.abs(cx),Math.abs(cy))<=1&&!aboutFloor(seed).wet)return{z:0,pat:0}; const i=Math.floor(cx/SITE),j=Math.floor(cy/SITE); let b=null,bd=1e9,b2=null,d2=1e9; for(let a=-1;a<=1;a++)for(let c=-1;c<=1;c++){const s=site(seed,i+a,j+c),d=Math.hypot(cx+.5-s.x,cy+.5-s.y);if(d<bd){b2=b;d2=bd;bd=d;b=s}else if(d<d2){d2=d;b2=s}} return aboutFloor(seed).wet?{z:1,pat:Math.floor(b.wet*WETS)}:{z:0,pat:b.pat,next:d2-bd<1.7?b2.pat:b.pat}; }

// ---- stairs, pits, the endless hallway and the furniture shop: one chunk each ----
const spMemo=new Map(), plain=()=>true;
const RING=[1,2,3].flatMap(r=>{const o=[];for(let j=-r;j<=r;j++)for(let i=-r;i<=r;i++)if(Math.max(Math.abs(i),Math.abs(j))===r)o.push([i,j]);return o});
function first(base,f,salt,ok){ const k=hash(base,f,salt)%8; for(let i=0;i<RING.length;i++){const q=RING[i<8?(i+k)%8:i];if(ok(q[0],q[1]))return q} return null; }
function down(base,f,x,y){ if((x+y+f)&1)return false; const ok=(x,y)=>!((x+y+f)&1)&&Math.max(Math.abs(x),Math.abs(y))>1&&plain(floorSeed(base,f),x,y)&&plain(floorSeed(base,f+1),x,y); if(!ok(x,y))return false; if(U(base,f,x,y,81)<.045)return true; const n=first(base,f,82,ok); return !!n&&n[0]===x&&n[1]===y; }
// A pit goes through one floor. Below it lies an open spot with the same hole in its ceiling ('land')
function pit(base,f,x,y){ return U(base,f,x,y,83)<.010&&Math.max(Math.abs(x),Math.abs(y))>1&&!down(base,f,x,y)&&!down(base,f-1,x,y)&&!down(base,f+1,x,y)&&!pit(base,f-1,x,y); }
// A room that stands on its head or lies on its side, with a hall that turns until everything is upright again (twist.js). It takes two squares: 'twist' and the one after it, 'twist2'
const tw0=(base,f,x,y)=>U(base,f,x,y,85)<.009;
function twist(base,f,x,y){ if(!tw0(base,f,x,y)||poolLevel(base,f)||poolLevel(base,f-1)||Math.abs(x)<3&&Math.abs(y+.5)<4)return false; for(const j of[-1,0,1])if(j&&tw0(base,f,x,y+j)||tw0(base,f-1,x,y+j))return false; for(const j of[0,1])for(const g of[f,f-1])if(down(base,g,x,y+j)||pit(base,g,x,y+j))return false; return true; }
export const isTwist=s=>s==='twist'||s==='twist2';
export const PITS=[[3,3],[8,7]];
export function special(base,f,x,y){ const v=special0(base,f,x,y); return hook.special?hook.special(v,base,f,x,y):v; }
function special0(base,f,x,y){ const k=base+'|'+f+'|'+x+'|'+y; let v=spMemo.get(k); if(v!==undefined)return v; if(spMemo.size>30000)spMemo.clear(); const sd=floorSeed(base,f),far=Math.max(Math.abs(x),Math.abs(y))>1; v=null;
  if(far&&plain(sd,x,y)){ if(down(base,f,x,y))v='down';else if(down(base,f-1,x,y))v='up'; else if(pit(base,f-1,x,y))v='land'; else if(pit(base,f,x,y))v='pits'; else if(twist(base,f,x,y))v='twist'; else if(twist(base,f,x,y-1))v='twist2'; else { const u=U(base,f,x,y,83); if(u>.992)v='loop'; else if(u>.988)v='show'; } }
  spMemo.set(k,v); return v; }

// ---- districts: every so often there is one stretch the place remembers well. Around it lie copies of it, each a little more forgotten ----
const DS=13, COPY=4; const dMemo=new Map();
export function district(seed,i,j){ const k=seed+','+i+','+j; let v=dMemo.get(k); if(v)return v; if(dMemo.size>8000)dMemo.clear(); const a=Math.floor(i/DS),b=Math.floor(j/DS); let best=null,bd=1e9; for(let q=-1;q<=1;q++)for(let p=-1;p<=1;p++){const A=a+p,B=b+q,home=!A&&!B,x=home?0:(A+.2+.6*U(seed,A,B,31))*DS,y=home?0:(B+.2+.6*U(seed,A,B,32))*DS,d=Math.hypot(i-x,j-y);if(d<bd){bd=d;best={s:hash(seed,A,B,33),x:Math.round(x),y:Math.round(y)}}}
  const w=Math.max(0,Math.min(6,Math.floor((bd-3.2)/1.5+.9*(U(seed,i>>1,j>>1,34)-.5)))); v={...best,d:bd,w}; dMemo.set(k,v); return v; }

// How worn and how forgotten the place is at a point (in squares of the plan), both 0 to 1 and both without any hard edge
const vn=(seed,x,y)=>{const i=Math.floor(x),j=Math.floor(y),f=x-i,g=y-j,a=f*f*(3-2*f),b=g*g*(3-2*g),q=(p,r)=>U(seed,i+p,j+r,55);return(q(0,0)*(1-a)+q(1,0)*a)*(1-b)+(q(0,1)*(1-a)+q(1,1)*a)*b};
export function wearAt(base,fl,x,y){ if(hook.wear)return hook.wear(wear0(base,fl,x,y),fl,x,y); return wear0(base,fl,x,y); }
const around=new Map(); // where the well remembered stretches round a district lie
function homes(seed,a,b){ const k=seed+','+a+','+b; let v=around.get(k); if(v)return v; if(around.size>8000)around.clear(); v=[]; for(let q=-1;q<=1;q++)for(let p=-1;p<=1;p++){const A=a+p,B=b+q,home=!A&&!B;v.push(home?0:(A+.2+.6*U(seed,A,B,31))*DS,home?0:(B+.2+.6*U(seed,A,B,32))*DS)} around.set(k,v); return v; }
let near0=null,ns=NaN,na=NaN,nb=NaN;
function wear0(base,fl,x,y){ const F=aboutFloor(floorSeed(base,fl)),seed=F.mem,deep=Math.min(.16,F.n*.018),i=x/K,j=y/K,a=Math.floor(i/DS),b=Math.floor(j/DS); let bd=1e9; if(seed!==ns||a!==na||b!==nb){near0=homes(seed,a,b);ns=seed;na=a;nb=b} for(let k=0;k<18;k+=2)bd=Math.min(bd,Math.hypot(i-.5-near0[k],j-.5-near0[k+1])); const n=vn(seed,i/2.6,j/2.6)-.5,m=vn(seed+1,i/6,j/6); const S=(p,q,v)=>{const t=Math.max(0,Math.min(1,(v-p)/(q-p)));return t*t*(3-2*t)};
  bd+=Math.min(5,F.n*.42); const forget=S(5.6,10.5,bd+n*2.4),near=S(2,4,Math.hypot(i-.5,j-.5)+(fl?9:0)),dirt=Math.min(1,(.85*S(.70,.86,m)+.30*S(4.6,8.5,bd+n*3)+deep)*near); return[dirt,forget]; }

// ---- shapes: unions of eight-sided boxes [x0,x1,y0,y1, x+y from,to, x-y from,to] ----
const INF=1e7, rect=(x0,y0,x1,y1)=>[x0,x1,y0,y1,-INF,INF,-INF,INF]; export{rect};
const inOct=(o,x,y)=>x>o[0]&&x<o[1]&&y>o[2]&&y<o[3]&&x+y>o[4]&&x+y<o[5]&&x-y>o[6]&&x-y<o[7];
const boxOf=o=>{ // the sides of its bounding box, with the slanted sides taken into account
  return[Math.max(o[0],(o[4]+o[6])/2,o[4]-o[3],o[6]+o[2]),Math.min(o[1],(o[5]+o[7])/2,o[5]-o[2],o[7]+o[3]),Math.max(o[2],(o[4]-o[7])/2,o[4]-o[1],o[0]-o[7]),Math.min(o[3],(o[5]-o[6])/2,o[5]-o[0],o[1]-o[6])] };
const DIR=[[1,0],[1,1],[0,1],[-1,1],[-1,0],[-1,-1],[0,-1],[1,-1]];
// A band that walks from point to point, turning by 45 or 90 degrees. a: half its width
function path(r,n,a,len,turns){ let d=Math.floor(r()*8),x=0,y=0; const legs=[],O=[]; let was=d; for(let k=0;k<n;k++){ const L=Math.max(a+1,Math.round(len*(.6+.8*r())*(d&1?.72:1))),X=x+DIR[d][0]*L,Y=y+DIR[d][1]*L; let nd=d; if(k<n-1){const u=r();nd=(d+(u<turns?(r()<.5?1:7):(r()<.5?2:6)))%8}
    const sq0=!k?0:(d-was)&1?0:a,sq1=k===n-1?0:(nd-d)&1?0:a; if(d&1){const up=d===1||d===5,s0=Math.min(x+(up?y:-y),X+(up?Y:-Y))-a,s1=Math.max(x+(up?y:-y),X+(up?Y:-Y))+a,c=up?x-y:x+y;O.push(up?[-INF,INF,-INF,INF,s0,s1,c-a,c+a]:[-INF,INF,-INF,INF,c-a,c+a,s0,s1])}
    else{const e0=sq0,e1=sq1,hx=DIR[d][0],hy=DIR[d][1],ax=x-hx*e0,ay=y-hy*e0,bx=X+hx*e1,by=Y+hy*e1;O.push(hx?rect(Math.min(ax,bx),y-a,Math.max(ax,bx),y+a):rect(x-a,Math.min(ay,by),x+a,Math.max(ay,by)))}
    legs.push({x,y,d,L}); was=d; x=X;y=Y;d=nd; } return{O,legs}; }
// The same band along given legs [way, length]. shut: its end is its beginning
function band(way,a,shut){ const N=way.length,legs=[],O=[]; let x=0,y=0; way.forEach(([d,L],k)=>{ const X=x+DIR[d][0]*L,Y=y+DIR[d][1]*L,sq=(e,on)=>on&&!((d-e)&1)?a:0,s0=sq(way[(k+N-1)%N][0],k||shut),s1=sq(way[(k+1)%N][0],k<N-1||shut);
    if(d&1){const up=d===1||d===5,p=up?x+y:x-y,q=up?X+Y:X-Y,c=up?x-y:x+y,lo=Math.min(p,q)-a,hi=Math.max(p,q)+a;O.push(up?[-INF,INF,-INF,INF,lo,hi,c-a,c+a]:[-INF,INF,-INF,INF,c-a,c+a,lo,hi])}
    else{const[hx,hy]=DIR[d],ax=x-hx*s0,ay=y-hy*s0,bx=X+hx*s1,by=Y+hy*s1;O.push(hx?rect(Math.min(ax,bx),y-a,Math.max(ax,bx),y+a):rect(x-a,Math.min(ay,by),x+a,Math.max(ay,by)))}
    legs.push({x,y,d,L}); x=X;y=Y }); return{O,legs}; }
// Corridors with a will of their own: one that goes round and comes back to itself, round eight corners, winding inwards, in steps, or with bays along it
function winding(r){ const u=r(),t=r()<.5?2:6,d0=2*Math.floor(r()*4),n=k=>(d0+k*t)%8; 
  if(u<.26){const a=8+Math.floor(r()*12),b=8+Math.floor(r()*10);return band([[n(0),a],[n(1),b],[n(2),a],[n(3),b]],1,true)}
  if(u<.44){const L=4+Math.floor(r()*5),g=3+Math.floor(r()*3),s=t===2?1:7;return band([...Array(8)].map((_,k)=>[(d0+k*s)%8,k&1?g:L]),1,true)}
  if(u<.66){const m=5+Math.floor(r()*2),L=19+Math.floor(r()*4);return band([...Array(m)].map((_,k)=>[n(k),L-4*Math.floor((k+1)/2)]).filter(q=>q[1]>2),1,false)}
  if(u<.84){const m=5+Math.floor(r()*4),g=3+Math.floor(r()*3);return band([...Array(m)].map((_,k)=>[k&1?(d0+t)%8:d0,g]),1,false)}
  const L=20+Math.floor(r()*12),q=band([[d0,L]],1,false),h=!(d0&3),s=r()<.5?-1:1; for(let k=2;k<L-3;k+=5){const e=DIR[d0][h?0:1]*k,f=DIR[d0][h?0:1]*(k+2),lo=Math.min(e,f),hi=Math.max(e,f),z=r()<.4?-s:s,A=z>0?1:-3,B=z>0?3:-1;q.O.push(h?rect(lo,A,hi,B):rect(A,lo,B,hi))} return q; }
// Rooms that are more than a box: a cross, an H, a U, steps, a pair of overlapping squares, a square with a diamond laid over it
function odd(r,w,h){ const u=r(),p=(n,a,b)=>Math.max(2,Math.round(n*(a+b*r()))),fx=r()<.5,fy=r()<.5; 
  if(u<.2){const a=p(w,.3,.2),b=p(h,.3,.2),x=(w-a)>>1,y=(h-b)>>1;return{O:[rect(x,0,x+a,h),rect(0,y,w,y+b)]}}
  if(u<.34){const a=p(w,.24,.1),b=p(h,.26,.14),y=(h-b)>>1;return{O:[rect(0,0,a,h),rect(w-a,0,w,h),rect(0,y,w,y+b)]}}
  if(u<.5){const a=p(w,.24,.1),b=p(h,.26,.14);return{O:[rect(0,0,a,h),rect(w-a,0,w,h),fy?rect(0,0,w,b):rect(0,h-b,w,h)]}}
  if(u<.68){const n=3+(r()<.4?1:0),O=[];for(let k=0;k<n;k++){const y0=Math.round(h*k/n),y1=Math.round(h*(k+1)/n),x=Math.round(w*(k+1)/n);O.push(fx?rect(0,y0,x,y1):rect(w-x,y0,w,y1))}return{O}}
  if(u<.84){const a=Math.ceil(w*.65),b=Math.ceil(h*.65);return{O:[fx?rect(0,0,a,b):rect(w-a,0,w,b),fx?rect(w-a,h-b,w,h):rect(0,h-b,a,h)]}}
  const s=Math.max(4,Math.min(w,h)&~1),c=s>>1,e=c+Math.max(1,s>>2);return{O:[rect(0,0,s,s),[-INF,INF,-INF,INF,s-e*1,s+e*1,-e,e].map((v,k)=>k<4?v:k<6?s+(k===4?-1:1)*(c+e):(k===6?-1:1)*(c+e))]}; }
// Rooms: plain, with cut corners, L and T shaped, leaning, turned by 45 degrees, bent, or odd
function shape(r,w,h){ if(Math.min(w,h)>5&&r()<.3)return odd(r,w,h); const u=r(),m=Math.min(w,h),R=rect(0,0,w,h),cut=(o,k,c)=>{if(k===0)o[4]=c;else if(k===1)o[7]=w-c;else if(k===2)o[5]=w+h-c;else o[6]=c-h}; 
  if(u<.36||m<3)return{O:[R]}; if(u<.52){const c=1+Math.floor(r()*(m*.55));cut(R,Math.floor(r()*4),c);if(r()<.4)cut(R,Math.floor(r()*4),c);return{O:[R]}} if(u<.60){const c=1+Math.floor(r()*m*.33);for(let k=0;k<4;k++)cut(R,k,c);return{O:[R]}}
  if(u<.76){const a=Math.max(2,Math.round(w*(.3+.35*r()))),b=Math.max(2,Math.round(h*(.3+.35*r()))),fx=r()<.5,fy=r()<.5;return{O:[rect(fx?w-a:0,0,fx?w:a,h),rect(0,fy?h-b:0,w,fy?h:b)]}} if(u<.84){const a=Math.max(2,Math.round(w*.4)),b=Math.max(2,Math.round(h*.4)),x=Math.floor(r()*(w-a+1));return{O:[rect(x,0,x+a,h),rect(0,0,w,b)]}}
  if(u<.92&&m>4){const a=Math.floor(w*.75),b=Math.floor(h*.75);return{O:[[-INF,INF,-INF,INF,0,2*(a>>1)+a%2,-b,0]]}} const a=Math.max(2,m>>1)>4?4:Math.max(2,m>>1);return path(r,2,a,Math.max(w,h)*.7,1); }
export const HIGH=2.74; // rooms a little higher than usual, for lamps that hang
export const TALL=[H,H+FH,H+2*FH];
const rMemo=new Map();
// The rooms one square of the plan proposes. pr: which one wins where they overlap
export function roomsOf(base,fl,i,j){ const key=base+'|'+fl+'|'+i+'|'+j; let out=rMemo.get(key); if(out)return out; if(rMemo.size>9000)rMemo.clear(); out=[]; const F=aboutFloor(floorSeed(base,fl)),D0=district(F.mem,i,j),swap=F.wet?0:swapped(F.mem,F.n,i,j),seed=swap?hash(F.mem,swap,9003):F.mem,D=swap?{...D0,s:hash(D0.s,swap)}:D0,md=(a,n)=>((a%n)+n)%n,mi=md(i-D.x,COPY),mj=md(j-D.y,COPY),r=rng(hash(D.s,mi,mj,5)),q=rng(hash(seed,i,j,6)),X=i*K,Y=j*K; let n=0;
  const slip=()=>q()<.05+.10*D.w?Math.round((q()-.5)*3):0; // copies are not quite the size they were
  const add=(kind,pr,sh,o={})=>{ const lost=q()<.035*D.w,sx=slip(),sy=slip(),tw=q(),k=n++; let bb=[1e9,-1e9,1e9,-1e9];for(const c of sh.O){const b=boxOf(c);bb=[Math.min(bb[0],b[0]),Math.max(bb[1],b[1]),Math.min(bb[2],b[2]),Math.max(bb[3],b[3])]} const at=o.put||[Math.floor(r()*K),Math.floor(r()*K)],dx=X+at[0]+sx-Math.floor(bb[0]),dy=Y+at[1]+sy-Math.floor(bb[2]),vary=[r(),r(),r(),r(),r(),r()]; if(lost)return;
    out.push({id:hash(seed,i,j,k,7),k,kind,pr:pr+vary[0]*.9,O:sh.O.map(c=>[c[0]+dx,c[1]+dx,c[2]+dy,c[3]+dy,c[4]+dx+dy,c[5]+dx+dy,c[6]+dx-dy,c[7]+dx-dy]),bb:[bb[0]+dx,bb[1]+dx,bb[2]+dy,bb[3]+dy],legs:sh.legs?.map(l=>({...l,x:l.x+dx,y:l.y+dy})),w:D.w,v:vary,tw,...o}); };
  { const u=r(),s=r(); // the big ones are rare, and worth finding
    if(u<.020){const w=26+Math.floor(r()*17),h=17+Math.floor(r()*16),t=s<.5;add('vast',6,{O:t?[rect(0,0,h,w)]:[rect(0,0,w,h)]},{lv:r()<.62?1+(r()<.3?1:0):0})}
    else if(u<.034){const w=28+Math.floor(r()*14),h=26+Math.floor(r()*14),a=11+Math.floor(r()*6),b=11+Math.floor(r()*6),fx=r()<.5,fy=r()<.5;add('vast',6,{O:[rect(fx?w-a:0,0,fx?w:a,h),rect(0,fy?h-b:0,w,fy?h:b)]},{lv:r()<.4?1:0})}
    else if(u<.046){const w=15+Math.floor(r()*8);add('vast',6,{O:[[-INF,INF,-INF,INF,0,2*w,-w,w-(w&1)]]},{lv:r()<.5?1:0})}
    else if(u<.17){add('big',4.2,shape(r,12+Math.floor(r()*10),9+Math.floor(r()*9)),{lv:r()<.14?1:0})}
    else if(u<.31){const L=22+Math.floor(r()*21),w=3+Math.floor(r()*4);if(r()<.28){const d=Math.floor(L*.7),up=r()<.5;add('long',4.1,{O:[up?[-INF,INF,-INF,INF,0,2*d,-w,w]:[-INF,INF,-INF,INF,-w,w,0,2*d]]})}else add('long',4.1,{O:[s<.5?rect(0,0,L,w):rect(0,0,w,L)]})} }
  if(r()<.30){const wide=r()<.22;add('hall',4,r()<.26?winding(r):path(r,2+Math.floor(r()*3),wide?2:1,wide?13:11,.72))}
  // a row of rooms, one behind the other, with their doorways in one line
  if(r()<.05){const n=4+Math.floor(r()*4),a=4+Math.floor(r()*2),b=4+Math.floor(r()*3),h=r()<.5,x0=Math.floor(r()*K),y0=Math.floor(r()*K);for(let k=0;k<n;k++){const x=x0+(h?k*a:0),y=y0+(h?0:k*a);add('small',2.6,{O:[h?rect(0,0,a,b):rect(0,0,b,a)]},{put:[x,y],row:1})}}
  for(let k=0,m=r()<.45?2:1;k<m;k++){const a=5+Math.floor(r()*7),b=4+Math.floor(r()*6);add('room',2,shape(r,r()<.5?a:b,r()<.5?b:a))}
  if(r()<.5)add('small',2.4,shape(r,2+Math.floor(r()*4),2+Math.floor(r()*4)));
  { const g=n++; out.push({id:hash(seed,i,j,g,7),k:g,kind:'open',pr:U(seed,i,j,8)*.9,O:[rect(X-3,Y-3,X+K+3,Y+K+3)],bb:[X-3,X+K+3,Y-3,Y+K+3],w:D.w,v:[0,1,2,3,4,5].map(a=>U(D.s,mi,mj,a,9)),tw:U(seed,i,j,10)}); }
  // What another remembering does to a room: it slides a little, or is no longer there. Whatever was lost stays lost on every floor further down
  if(F.n&&!F.wet)for(let k=out.length-1;k>=0;k--){ const R=out[k]; if(R.kind==='open')continue; if(U(R.id,90)<Math.min(.34,.035*(F.n-2))){out.splice(k,1);continue} if(U(R.id,91)<.045*F.n){const dx=Math.floor(U(R.id,94)*3)-1,dy=Math.floor(U(R.id,96)*3)-1;R.O=R.O.map(c=>[c[0]+dx,c[1]+dx,c[2]+dy,c[3]+dy,c[4]+dx+dy,c[5]+dx+dy,c[6]+dx-dy,c[7]+dx-dy]);R.bb=[R.bb[0]+dx,R.bb[1]+dx,R.bb[2]+dy,R.bb[3]+dy];R.legs=R.legs?.map(l=>({...l,x:l.x+dx,y:l.y+dy}))} }
  for(const R of out){ R.echo=F.n;R.at=F.at;R.w0=R.w; if(F.n&&!F.wet)R.w=Math.min(6,R.w+Math.floor(F.n*.5+U(R.id,89)*.9)); dress(R,base,fl,floorSeed(base,fl)); }
  rMemo.set(key,out); return out; }
// What a room is made of: its zone, height, floor level and what stands in it
export function dress(R,base,fl,seed){ const cx=Math.floor((R.bb[0]+R.bb[1])/2/K),cy=Math.floor((R.bb[2]+R.bb[3])/2/K),Z=zoneAt(seed,cx,cy),v=R.v; R.z=Z.z===1?1:0;R.pat=Z.pat; R.lv??=0;
  if(!R.z){ // near the edge of a stretch rooms already borrow the neighbour's floor, or its walls; and now and then one room is from somewhere else altogether
    if(Z.next!==Z.pat){const u=U(R.id,76);if(u<.36)R.mix=[Z.pat,Z.next,Z.pat];else if(u<.5)R.mix=[Z.next,Z.pat,Z.pat]}
    if((R.kind==='room'||R.kind==='small'||R.kind==='big')&&U(R.id,77)<.06+.006*Math.min(20,Math.abs(fl))&&Math.max(Math.abs(cx),Math.abs(cy))>1){R.pat=pickTheme(.35+.65*U(R.id,78),U(R.id,79),R.at??fl);R.mix=null}
    // further down rooms begin to mix up what belongs to them: first the wallpaper, then the floor, then the ceiling
    const n=R.echo||0; if(n>1&&Math.max(Math.abs(cx),Math.abs(cy))+n>3){ const s=U(R.id,97)*1.25,h=n*.075,p=[0,1,2].map(k=>R.mix?.[k]??R.pat),o=k=>pickTheme(.2+.8*U(R.id,98,k),U(R.id,99,k),(R.at||0)+9); let any=false; [0,1,2].forEach(k=>{if(s<Math.min(.8,h*[1,.62,.4][k])-.05){p[k]=o(U(R.id,100)<.5?0:k);any=true}}); if(any){R.mix=p;R.odd=true} } }
  // a hall that is two or three floors high fills the floors above it, so it can only come back every third floor. In between it is remembered with an ordinary ceiling
  if(R.lv&&R.echo){const o=U(R.id,88)<.6?0:R.id%3;if(((fl-o)%3+3)%3)R.lv=0}
  if(R.lv){for(let f=1;f<=R.lv&&R.lv;f++)for(let y=Math.floor(R.bb[2]/K);y<=Math.floor(R.bb[3]/K)&&R.lv;y++)for(let x=Math.floor(R.bb[0]/K);x<=Math.floor(R.bb[1]/K);x++)if(special(base,fl-f,x,y)||poolLevel(base,fl-f)!==poolLevel(base,fl)||Math.max(Math.abs(x),Math.abs(y))<2){R.lv=f-1;break}} if(R.lv&&hook.tall)R.lv=hook.tall(R,fl);
  const low=R.kind==='hall'?.22:R.kind==='room'||R.kind==='small'?.16:.05; R.H=R.lv?TALL[R.lv]:R.z?H:v[1]<low?2.2:v[1]<low+.05?1.98+.2*v[2]:v[1]>.62&&fl>-99&&!poolLevel(base,fl-1)&&themeOf(R.pat).fam!==0?HIGH:H; R.fz=R.z?-.34:v[2]<.07&&R.kind!=='hall'?-.17:v[2]>.95&&R.kind!=='hall'&&R.H>2.5&&!R.lv?.17:0;
  if(R.H===HIGH)for(let y=Math.floor(R.bb[2]/K);y<=Math.floor(R.bb[3]/K);y++)for(let x=Math.floor(R.bb[0]/K);x<=Math.floor(R.bb[1]/K);x++)if(isTwist(special(base,fl-1,x,y)))R.H=H; // nor a higher ceiling under one
  if(R.fz<0&&!R.z)for(let y=Math.floor(R.bb[2]/K);y<=Math.floor(R.bb[3]/K);y++)for(let x=Math.floor(R.bb[0]/K);x<=Math.floor(R.bb[1]/K);x++)if(isTwist(special(base,fl+1,x,y)))R.fz=0; // no sunken floor over a turning hall
  if(R.w>2&&R.tw<.12*R.w&&!R.lv&&!R.z&&R.kind!=='hall')R.H=1.9+.6*v[3]; // the copies get the height wrong
  // Now and then a room is far too low to stand up in, and some you can only crawl through. Copies of a room keep its height, so this comes from v
  { const q=(v[1]*613+v[2]*317)%1,k=(v[3]*431+v[4]*211)%1,p=(R.kind==='vast'?.10:R.kind==='open'?.012:R.kind==='hall'?.05:.055)+.003*Math.min(12,Math.max(0,fl)); if(!R.lv&&!R.z&&q<p&&Math.max(Math.abs(cx),Math.abs(cy))>1){R.low=true;R.fz=0;R.H=k<.16&&(R.kind==='room'||R.kind==='small'||R.kind==='hall')?.92+.12*v[3]:1.18+.5*k} }
  R.inner=R.kind==='vast'?(v[3]<.55?'pillars':v[3]<.7?'none':'parts'):R.kind==='big'?(v[3]<.35?'pillars':v[3]<.75?'parts':'none'):R.kind==='open'?(v[3]<.62?'parts':v[3]<.72?'pillars':'none'):R.kind==='long'&&v[3]<.25&&R.bb[1]-R.bb[0]>5?'pillars':'none'; R.gap=R.kind==='vast'?5+Math.floor(v[4]*3):4+Math.floor(v[4]*2);
  // Some rooms were built for something (made.js). What for goes with the kind of place more often than not, and a large room can be two things at once
  { const u=(v[2]*733+v[5]*389)%1,g=(v[0]*617+v[3]*271)%1,g2=(v[1]*919+v[4]*157)%1,w=R.bb[1]-R.bb[0],d=R.bb[3]-R.bb[2],s=Math.min(w,d),p=R.kind==='vast'?.52:R.kind==='big'?.30:R.kind==='room'&&s>=6?.2:R.kind==='long'&&s>=5?.22:0;
    if(u<p&&!R.z&&R.H-R.fz>2.35&&Math.max(Math.abs(cx),Math.abs(cy))>1){ const T=themeOf(R.pat).n,like={'The Office':'cubicles','The Yellow Rooms':'tunnel,cubicles,forest,nested,zigzag,lowwalls,maze,pile,windows,ceiling','The Washrooms':'stalls','The Bookshop':'aisles','The Tunnels':'arches','The Station':'arches,stalls','The Lodge':'slats','The Den':'slats,lowwalls,ceiling','The Grand Hotel':'rotunda,arches,ceiling,pile','The Gallery':'zigzag,tunnel,nested','The School':'aisles,stalls,ceiling,windows','The Chapel':'arches,rotunda','The Lobby':'rotunda,slats,ceiling,windows','The Cold Store':'aisles','The Pale Rooms':'cubicles','The Sports Hall':'stalls,lowwalls','The Theatre':'rotunda,arches'}[T]?.split(','),all=['arches','cubicles','aisles','tunnel','stairsup','zigzag','rotunda','nested','forest','stalls','lowwalls','slats','maze','windows','ceiling','pile'],ok=k=>!(R.lv&&(k==='stairsup'||k==='tunnel'||k==='nested'))&&!((k==='nested'||k==='rotunda')&&s<9)&&!(k==='pile'&&s<7)&&!(k==='ceiling'&&R.lv)&&!((k==='cubicles'||k==='stairsup'||k==='stalls')&&(s<7||Math.max(w,d)<9))&&!((k==='slats'||k==='zigzag'||k==='aisles')&&Math.max(w,d)<7);
      const pick=q=>{const l=(like&&q<.62?like:all).filter(ok);return l.length?l[Math.floor(q*7919%1*l.length)]:null},a=pick(g),b=g2<(R.kind==='vast'?.45:.18)?pick((g2*13+.31)%1):null; R.made=a==='pile'?[a]:[a,b!==a&&b!=='pile'&&b].filter(Boolean); if(R.made.length)R.inner='none';else R.made=null } }
  R.dark=v[5]<.05; R.dirt=v[5]>.965; hook.room?.(R,base,fl); }
// Which way a corridor or a hall of its own keeps closed
// Is a point inside a thing that blocks the way, or closer to it than p? Things are boxes along the plan, or turned ones
export function inBox(b,x,y,p=0){ if(b.length<6)return x>b[0]-p&&x<b[2]+p&&y>b[1]-p&&y<b[3]+p; const dx=x-b[7],dy=y-b[8]; return Math.abs(dx*b[5]+dy*b[6])<b[9]+p&&Math.abs(dy*b[5]-dx*b[6])<.08+p; }
export const flatRoom=(id,o)=>({id,k:0,kind:'open',w:0,v:[.5,.5,.5,.5,.5,.5],tw:.5,z:0,pat:0,lv:0,H,fz:0,inner:'none',gap:4,...o});
// Rooms fixed to one chunk: the start, stairs, pits
function fixedOf(base,fl,i,j,out){ const own=floorSeed(base,fl),{mem:seed,n,wet}=aboutFloor(own),X=i*K,Y=j*K,sp=special(base,fl,i,j),Z=zoneAt(own,i,j),R=rect(X,Y,X+K,Y+K),bb=[X,X+K,Y,Y+K]; 
  if(seed===base&&!wet&&!i&&!j)out.push(flatRoom(hash(seed,3),{echo:n,start:!n,w:Math.min(6,Math.floor(n*.6)),kind:'big',pr:8,O:[rect(-4,-3,15,13)],bb:[-4,15,-3,13],inner:'pillars',gap:5})); if(seed===base&&!wet&&!i&&!j)hook.room?.(out[out.length-1],base,fl); // the hall one starts in listens to the add-on too
  if(sp==='twist2')return; if(sp==='twist'){out.push(flatRoom(hash(seed,i,j,71),{pr:8.2,pat:Z.pat,O:[rect(X,Y,X+K,Y+2*K)],bb:[X,X+K,Y,Y+2*K],sp,w:Math.min(2,district(seed,i,j).w)}),flatRoom(hash(seed,i,j,72),{pr:10,type:'block',O:[rect(X+2,Y+1,X+9,Y+8),rect(X+4,Y+8,X+7,Y+23)],bb:[X+2,X+9,Y+1,Y+23]}));return}
  if(sp){ out.push(flatRoom(hash(seed,i,j,71),{pr:8.2,pat:Z.pat,wet:Z.z,O:[R],bb,sp,w:Math.min(2,district(seed,i,j).w)})); if(sp==='down'||sp==='up')out.push(flatRoom(hash(seed,i,j,72),{pr:10,type:'block',O:[rect(X+4,Y+3,X+8,Y+9)],bb:[X+4,X+8,Y+3,Y+9]})); }
 }

export const M=12, W=K+2*M; // how far round a chunk its plan is worked out
// Which room every triangle of the plan belongs to. Triangles of a cell: 0 south, 1 east, 2 north, 3 west
const TC=[[.5,1/6],[5/6,.5],[.5,5/6],[1/6,.5]];
export function planOf(base,fl,cx,cy){ const X0=cx*K-M,Y0=cy*K-M,X1=X0+W,Y1=Y0+W,R=[],hit=b=>b[0]<X1&&b[1]>X0&&b[2]<Y1&&b[3]>Y0;
  for(let j=cy-5;j<=cy+1;j++)for(let i=cx-5;i<=cx+1;i++){for(const q of roomsOf(base,fl,i,j))if(hit(q.bb))R.push(q); for(let f=1;f<=2;f++)for(const q of roomsOf(base,fl+f,i,j))if(q.lv>=f&&hit(q.bb))R.push({...q,id:hash(q.id,f),pr:9+q.pr*.01,type:'void',of:q.id,below:f});}
  for(let j=cy-2;j<=cy+1;j++)for(let i=cx-1;i<=cx+1;i++){const o=[];fixedOf(base,fl,i,j,o);R.push(...o)} if(Math.abs(cx)<4&&Math.abs(cy)<4&&!(Math.abs(cx)<2&&Math.abs(cy)<2)){const o=[];fixedOf(base,fl,0,0,o);R.push(...o.filter(q=>hit(q.bb)))} if(hook.extra)R.push(...hook.extra(base,fl).filter(q=>hit(q.bb)));
  R.sort((a,b)=>b.pr-a.pr||a.id-b.id); const L=new Int16Array(W*W*4).fill(-1);
  for(let n=0;n<R.length;n++)for(const o of R[n].O){ const b=boxOf(o),x0=Math.max(0,Math.floor(b[0])-X0),x1=Math.min(W,Math.ceil(b[1])-X0),y0=Math.max(0,Math.floor(b[2])-Y0),y1=Math.min(W,Math.ceil(b[3])-Y0); for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++)for(let t=0;t<4;t++){const c=(y*W+x)*4+t;if(L[c]<0&&(!hook.fits||hook.fits(R[n],fl,x+X0,y+Y0))&&inOct(o,x+X0+TC[t][0],y+Y0+TC[t][1]))L[c]=n} }
  hook.cut?.(R,L,fl,X0,Y0,W);
  // slivers left over between rooms join the neighbour they share most of their edge with
  const nb=c=>{const t=c&3,k=c>>2,x=k%W,y=k/W|0,o=[(k<<2)+((t+1)&3),(k<<2)+((t+3)&3)];if(t===0&&y>0)o.push(((k-W)<<2)+2);if(t===2&&y<W-1)o.push(((k+W)<<2));if(t===1&&x<W-1)o.push(((k+1)<<2)+3);if(t===3&&x>0)o.push(((k-1)<<2)+1);return o};
  const seen=new Int32Array(L.length).fill(-1),small=[];let C=0;for(let s=0;s<L.length;s++){if(seen[s]>=0)continue;const q=[s];seen[s]=C;for(let a=0;a<q.length;a++)for(const e of nb(q[a]))if(seen[e]<0&&L[e]===L[s]){seen[e]=C;q.push(e)}if(q.length<16&&!R[L[s]]?.type)small.push([C,q]);C++}
  const tiny=new Set(small.map(q=>q[0])),set=[]; for(const[,q]of small){const n=new Map();for(const c of q)for(const e of nb(c))if(L[e]!==L[c]&&!tiny.has(seen[e])&&!R[L[e]].type&&!R[L[e]].lv)n.set(L[e],(n.get(L[e])||0)+(((c^e)>>2)===0?.7:1));let b=-1,bn=0;for(const[l,k]of n)if(k>bn||(k===bn&&R[l].id<R[b].id)){b=l;bn=k}if(b>=0)set.push([q,b])} for(const[q,b]of set)for(const c of q)L[c]=b;
  return new Plan(base,fl,cx,cy,X0,Y0,R,L); }
export const STEP=[[2,0],[1,1],[0,2],[-1,1],[-2,0],[-1,-1],[0,-2],[1,-1]]; // the eight ways a wall can leave a point, on a grid twice as fine
class Plan{
  constructor(base,fl,cx,cy,X0,Y0,R,L){ Object.assign(this,{base,fl,cx,cy,X0,Y0,R,L,seed:memoryOf(floorSeed(base,fl)),memo:new Map(),extra:new Set()}); }
  tri(x,y,t){ const a=x-this.X0,b=y-this.Y0; return a<0||b<0||a>=W||b>=W?-1:this.L[(b*W+a)*4+t]; }
  // The room at a point, in lattice units
  at(x,y){ const i=Math.floor(x),j=Math.floor(y),u=x-i,v=y-j; return this.tri(i,j,v<u?(v<1-u?0:1):(v<1-u?3:2)); }
  // The two rooms on the left and right of the piece of wall that leaves point (X,Y) in direction k (0..3)
  pair(X,Y,k){ const x=X>>1,y=Y>>1; if(k===0)return[this.tri(x,y,0),this.tri(x,y-1,2)]; if(k===2)return[this.tri(x-1,y,1),this.tri(x,y,3)]; if(k===1)return X&1?[this.tri(x,y,2),this.tri(x,y,1)]:[this.tri(x,y,3),this.tri(x,y,0)]; return X&1?[this.tri(x,y,3),this.tri(x,y,2)]:[this.tri(x-1,y,0),this.tri(x-1,y,1)]; }
  // What stands there: nothing, a wall 'w', a doorway 'd', or an open passage 'l' where only height or floor level changes
  unit(X,Y,k){ if(k>3){const s=STEP[k],u=this.unit(X+s[0],Y+s[1],k-4);return u&&{...u,a:u.b,b:u.a}} if(X&1&&!(k&1))return null; const key=(X-2*this.X0)*4096+(Y-2*this.Y0)*4+k; let u=this.memo.get(key); if(u===undefined)this.memo.set(key,u=this.make(X,Y,k)); return u; }
  open(A,B,head=0){ const lo=Math.min(A.H,B.H),hi=Math.max(A.fz,B.fz),zh=head&&head<lo-.05?head:lo; return A.H!==B.H||A.fz!==B.fz||zh<lo?{t:'l',a:A,b:B,zh,lo:hi}:null; }
  make(X,Y,k){ const[p,q]=this.pair(X,Y,k); if(p<0||q<0)return null; const A=this.R[p],B=this.R[q],E=hook.edge?.(this,X,Y,k,A,B); if(E==='w')return{t:'w',a:A,b:B,in:p===q}; if(E==='o')return p===q?null:this.open(A,B); if(E==='h')return p===q?null:this.open(A,B,2.14); if(p===q)return this.extra.has(X+','+Y+','+k)?{t:'w',a:A,b:B,in:true}:null; if(A.type==='block'||B.type==='block'||(A.type==='void'&&B.type==='void'))return null; const wall={t:'w',a:A,b:B}; if(A.type==='void'||B.type==='void')return wall;
    const s=STEP[k],same=n=>{const w=this.pair(X+s[0]*n,Y+s[1]*n,k);return(w[0]===p&&w[1]===q)||(w[0]===q&&w[1]===p)},lo=Math.min(A.id,B.id),hi=Math.max(A.id,B.id),hall=A.kind==='hall'||B.kind==='hall',P=U(lo,hi,41),far=!A.z&&!A.wet&&!B.wet&&(themeOf(A.pat).fam!==themeOf(B.pat).fam||(A.odd||B.odd)&&[0,1,2].some(k=>{const a=themeOf(A.mix?.[k]??A.pat),b=themeOf(B.mix?.[k]??B.pat);return k?a.f!==b.f||a.c!==b.c:a.w!==b.w})); /* where paper and carpet change there is always a wall, with a doorway in it */ if(far);else if(A.sp||B.sp){if(P<.3)return this.open(A,B)} else if(!hall&&P<(A.kind==='open'&&B.kind==='open'?.55:A.kind==='open'||B.kind==='open'?.22:.12))return this.open(A,B); // no wall at all between these two
    let b=0,f=0;while(b<4&&same(-b-1))b++;while(f<4&&same(f+1))f++; const n=b+f+1,g=k&1; if(b<4&&f<4&&n<=(g?4:3)){ // a short stretch is open or closed as a whole
      const u=U(this.seed,X-s[0]*b,Y-s[1]*b,k,42);return !far&&u<.62&&(!g||n>1)?this.open(A,B,u<.12?2.12:0):wall}
    const line=k===0?Y:k===2?X:k===1?X-Y:X+Y,pos=k===0?X>>1:k===2?Y>>1:k===1?X:Y,Ls=g?8:6,off=hash(this.seed,k,line,43)%Ls,m=Math.floor((pos+off)/Ls),h=rng(hash(this.seed,k,line,m,44)); if(P>.93||h()>(hall?.40:.58))return wall;
    const u=h(),wd=g?2+Math.floor(u*2.2):far?1:u<.42?1:u<.80?2:3,st=Math.floor(h()*(Ls-wd+1)),i=pos+off-m*Ls,door=wd===1&&h()<.55,head=far||h()<.4?2.12:0; if(i<st||i>=st+wd)return wall; for(let e=st-1;e<=st+wd;e++)if(!same(e-i))return wall; return door?{t:'d',a:A,b:B,zh:Math.min(2.08,A.H,B.H),lo:Math.max(A.fz,B.fz)}:this.open(A,B,head); }
  // Which ways walls leave a point
  around(X,Y){ const o=[];for(let k=X&1?1:0;k<8;k+=X&1?2:1)if(this.unit(X,Y,k))o.push(k);return o; }
}

// ---- finding places ----
// The nearest room that passes the test, and a clear spot in it. The search goes outwards from chunk (cx,cy)
export function findRoom(base,fl,cx,cy,reach,min,test){ const seen=new Set(); for(let r=min;r<reach;r++)for(let j=-r;j<=r;j++)for(let i=-r;i<=r;i++){ if(Math.max(Math.abs(i),Math.abs(j))!==r)continue; for(const R of roomsOf(base,fl,cx+i,cy+j)){ if(seen.has(R.id)||!test(R))continue; seen.add(R.id); const legs=R.legs?.map(l=>[l.x+[1,1,0,-1,-1,-1,0,1][l.d]*l.L*.4,l.y+[0,1,1,1,0,-1,-1,-1][l.d]*l.L*.4]),mid=[(R.bb[0]+R.bb[1])/2,(R.bb[2]+R.bb[3])/2],pts=legs||[mid,...[[.25,.5],[.75,.5],[.5,.25],[.5,.75],[.25,.25],[.75,.75],[.25,.75],[.75,.25]].map(([a,b])=>[R.bb[0]+(R.bb[1]-R.bb[0])*a,R.bb[2]+(R.bb[3]-R.bb[2])*b])];
    for(const[a,b]of pts){ const x=R.kind==='hall'?a:Math.round(a)+.5,y=R.kind==='hall'?b:Math.round(b)+.5,X=Math.floor(x/K),Y=Math.floor(y/K),p=planOf(base,fl,X,Y),g=R.kind==='hall'?.6:1.1; let ok=true; for(const u of[-g,0,g])for(const v of[-g,0,g])if(p.R[p.at(x+u*(u&&v?.7:1)+.003,y+v*(u&&v?.7:1)+.007)]?.id!==R.id)ok=false; if(ok)return{x:(x-X*K)*Q,y:(y-Y*K)*Q,cx:X,cy:Y,R}; } } } return null; }
