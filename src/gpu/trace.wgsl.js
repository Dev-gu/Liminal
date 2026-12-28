// The path tracer. MATERIALS is replaced with code generated from the node graphs.
export const FRAME_VEC4 = 24;
export const TRACE = /* wgsl */`
struct Frame{
  c0:array<vec4f,4>, c1:array<vec4f,4>, pc:array<vec4f,4>, // camera at shutter open/close, previous camera (right,up,back,pos)
  res:vec4f,   // width, height, tan(half fov) x, y
  lens:vec4f,  // lens radius, focus distance, blades, distortion
  ptan:vec4f,  // previous tan x,y, time, max bounces
  seed:vec4u,  // sample index, frame counter, flags, light count
  sun:vec4f,   // direction, cos of angular radius
  sunc:vec4f,  // radiance, solid angle
  fog:vec4f,   // colour, density
  misc:vec4f,  // total light power, firefly clamp, sky strength, history cap
  shift:vec4f, // lens shift xy, fog anisotropy, mode (0 rendered, 1 solid, 2 material)
  tile:vec4u,  // dispatch offset
  sel:vec4f,   // k2, game mode, ambient scale, torch strength
  extra:vec4f, // light grid: origin xy, cell size, cells across
  tp:vec4f, td:vec4f, // torch position + cos outer, direction + cos inner
  info:vec4u,  // world the camera is in, doorway count, first and last doorway material
  hr:vec4f,    // shadow rays per pixel, lens bend, finer texture detail by this many levels, opening material
  worlds:array<World,6>, ports:array<Port,16>, actors:array<Actor,6>,
  hm:array<vec4f,3>, // turns last frame's normals after stepping through an opening
  act:vec4u, tp0:vec4f, td0:vec4f } // the flashlight one frame ago: position + strength, direction | how many actors, where in its pixel this frame looks (two floats)
struct World{r:vec4u,grid:vec4f,sun:vec4f,sunc:vec4f,m:vec4f,h:vec4f} // h: haze colour, density | tree root, instance base, light base, light count | light grid | sun dir, cos | radiance, solid angle | ambient, sky strength, sky layer
struct Port{a:vec4f,b:vec4f,c:vec4f,k:vec4f,at:vec4f} // rows of the 3x4 matrix that carries you through | from, to | centre, reach
struct Actor{lo:vec4f,hi:vec4f,k:vec4u} // box, world | box | tree root, first triangle, instance, distance to last frame's triangles
struct Px{col:vec4f,alb:vec4f,nd:vec4f,aux:vec4f,dir:vec4f,tor:vec4f} // col: light that bounced, dir: light straight from the lamps + its second moment (kept apart so shadows stay crisp), aux: luminance second moment, object id (in the game: 1 / distance to what the bounce met), material id, motion
@group(0)@binding(0) var<uniform> F:Frame;
@group(0)@binding(1) var<storage,read> nodes:array<vec4f>;
@group(0)@binding(2) var<storage,read> tris:array<vec4f>;
@group(0)@binding(3) var<storage,read> attr:array<f32>;
@group(0)@binding(4) var<storage,read> inst:array<vec4f>;
@group(0)@binding(5) var<storage,read> P:array<f32>;
@group(0)@binding(6) var<storage,read> lights:array<vec4f>;
@group(0)@binding(7) var<storage,read_write> px:array<Px>;
@group(0)@binding(8) var<storage,read> pxPrev:array<Px>;
@group(0)@binding(9) var skyT:texture_2d_array<f32>;
@group(0)@binding(10) var imgs:texture_2d_array<f32>;
@group(0)@binding(11) var smp:sampler;
@group(0)@binding(12) var imgN:texture_2d_array<f32>;
@group(0)@binding(13) var bigs:texture_2d_array<f32>;
@group(0)@binding(14) var bigN:texture_2d_array<f32>;
var<private> rs:vec4u;var<private> cw:World;var<private> bias:f32;var<private> wid:u32;
fn rnd()->f32{ // pcg4d
  rs=rs*1664525u+1013904223u;rs.x+=rs.y*rs.w;rs.y+=rs.z*rs.x;rs.z+=rs.x*rs.y;rs.w+=rs.y*rs.z;let v=rs^(rs>>vec4u(16u));return f32((v.x+v.y*v.w)>>8u)*(1./16777216.);}
fn rnd2()->vec2f{return vec2f(rnd(),rnd());}
// Evenly spread numbers for what matters most: neighbouring pixels and successive frames fill each other's gaps, so soft shadows settle without smearing
var<private> spot:vec2f;var<private> again:u32=0u;
fn ign(p:vec2f)->f32{return fract(52.9829189*fract(dot(p,vec2f(.06711056,.00583715))));}
fn even(k:u32)->vec2f{let o=f32(k);let q=vec2f(ign(spot+o*vec2f(37.,11.)),ign(spot+vec2f(83.,59.)+o*vec2f(17.,43.)));let n=(F.seed.x+again*601u)&4095u;return fract(q+vec2f(f32((n*49471u)&65535u),f32((n*37345u)&65535u))/65536.);}
struct Ctx{P:vec3f,O:vec3f,N:vec3f,V:vec3f,T:vec3f,B:vec3f,To:vec3f,Bo:vec3f,uv:vec2f,uvT:vec2f,uvB:vec2f,rnd:f32,foot:f32,time:f32,wr:vec4f}
struct Surf{base:vec3f,metal:f32,rough:f32,spec:f32,ior:f32,trans:f32,transl:f32,sheen:f32,alpha:f32,emis:vec3f,N:vec3f}
fn mkSurf(b:vec3f,m:f32,r:f32,s:f32,i:f32,t:f32,tl:f32,sh:f32,a:f32,e:vec3f,n:vec3f)->Surf{return Surf(clamp(b,vec3f(0.),vec3f(1.)),clamp(m,0.,1.),clamp(r,0.,1.),clamp(s,0.,1.),max(i,1.0001),clamp(t,0.,1.),clamp(tl,0.,1.),clamp(sh,0.,1.),clamp(a,0.,1.),max(e,vec3f(0.)),n);}
fn emitSurf(e:vec3f,n:vec3f)->Surf{return Surf(vec3f(0.),0.,1.,0.,1.45,0.,0.,0.,1.,max(e,vec3f(0.)),n);}
fn mixSurf(a:Surf,b:Surf,t:f32)->Surf{return Surf(mix(a.base,b.base,t),mix(a.metal,b.metal,t),mix(a.rough,b.rough,t),mix(a.spec,b.spec,t),mix(a.ior,b.ior,t),mix(a.trans,b.trans,t),mix(a.transl,b.transl,t),mix(a.sheen,b.sheen,t),mix(a.alpha,b.alpha,t),mix(a.emis,b.emis,t),normalize(mix(a.N,b.N,t)));}
fn shiftT(c0:Ctx)->Ctx{var c=c0;c.P+=c.T*c.foot;c.O+=c.To*c.foot;c.uv+=c.uvT*c.foot;return c;}
fn shiftB(c0:Ctx)->Ctx{var c=c0;c.P+=c.B*c.foot;c.O+=c.Bo*c.foot;c.uv+=c.uvB*c.foot;return c;}
fn bumpN(c:Ctx,k:f32,h:f32,hx:f32,hy:f32)->vec3f{return normalize(c.N-k*((hx-h)*c.T+(hy-h)*c.B)/c.foot);}
// A normal map painted along the texture's own directions
fn nmapN(c:Ctx,col:vec3f,k:f32)->vec3f{let n=col*2.-1.;let d=c.uvT.x*c.uvB.y-c.uvB.x*c.uvT.y;let s=select(-1.,1.,d>0.);let t=(c.T*c.uvB.y-c.B*c.uvT.y)*s;let b=(c.B*c.uvT.x-c.T*c.uvB.x)*s;let lt=length(t);let lb=length(b);if(lt<1e-9||lb<1e-9){return c.N;}return normalize(t/lt*n.x*k+b/lb*n.y*k+c.N*max(n.z,.05));}
fn ramp(x:f32,b:u32,n:u32,mode:u32)->vec3f{if(n==0u){return vec3f(x);}var i=0u;while(i<n&&P[b+i*4u]<=x){i++;}
  let c=vec3f(P[b+min(i,n-1u)*4u+1u],P[b+min(i,n-1u)*4u+2u],P[b+min(i,n-1u)*4u+3u]);if(i==0u){return c;}let j=i-1u;let a=vec3f(P[b+j*4u+1u],P[b+j*4u+2u],P[b+j*4u+3u]);if(i==n||mode==2u){return a;}
  var t=(x-P[b+j*4u])/max(P[b+i*4u]-P[b+j*4u],1e-6);if(mode==1u){t=t*t*(3.-2.*t);}return mix(a,c,t);}
fn lin(c:vec3f)->vec3f{return select(pow((c+.055)/1.055,vec3f(2.4)),c/12.92,c<=vec3f(.04045));}
struct Tx{c:vec4f,n:vec2f}
fn texAt(uv:vec2f,layer:u32,lod:f32,nor:bool)->Tx{let p=vec2f(uv.x,1.-uv.y);var o:Tx;o.n=vec2f(0.);if(layer>255u){o.c=textureSampleLevel(bigs,smp,p,layer-256u,lod);if(nor){o.n=textureSampleLevel(bigN,smp,p,layer-256u,lod).xy*2.-1.;}}else{o.c=textureSampleLevel(imgs,smp,p,layer,lod);if(nor){o.n=textureSampleLevel(imgN,smp,p,layer,lod).xy*2.-1.;}}return o;}
struct Sf{col:vec3f,n:vec3f,ro:f32}
// A tileable surface. Vary lays a second, turned copy over the first in soft patches, so the eye does not find the repeat
// How much of a pixel (half size f) a line of half width w covers, d away from its middle. The lines repeat every .61 m
fn cover(d:vec2f,w:f32,f:vec2f)->f32{let q=clamp((min(d+f,vec2f(w))-max(d-f,vec2f(-w)))/(2.*f),vec2f(0.),vec2f(1.));let k=mix(q,vec2f(2.*w/.61),smoothstep(vec2f(.17),vec2f(.40),f));return 1.-(1.-k.x)*(1.-k.y);}
fn surfTex(c:Ctx,layer:u32,size:f32,relief:f32,vary:f32,turned:f32,shift:f32)->Sf{var uv=c.uv+shift;if(vary!=4.){uv+=c.wr.w*vec2f(.3713,.2171);}var ta=c.uvT;var tb=c.uvB;if(turned>.5){uv=vec2f(uv.y,-uv.x);ta=vec2f(ta.y,-ta.x);tb=vec2f(tb.y,-tb.x);}
  uv/=size;let res=f32(select(textureDimensions(imgs).x,textureDimensions(bigs).x,layer>255u));let k=max(length(ta),length(tb));let near=octCap>4u;let lod=max(0.,log2(max(k*c.foot/size*res,1e-6))-.35-select(0.,bias,near));
  var a:Tx;let nv=max(dot(c.N,c.V),.06);if(near&&nv<.6){// seen at a slant a pixel covers a long strip: several looks along it, so it neither smears nor sparkles
    let e=c.V-c.N*dot(c.V,c.N);let st=(ta*dot(e,c.T)+tb*dot(e,c.B))/max(length(e),1e-4)*c.foot/size/nv;let n=i32(clamp(ceil(1./nv),2.,8.));for(var i=0;i<n;i++){let b=texAt(uv+st*((f32(i)+.5)/f32(n)-.5),layer,lod,true);a.c+=b.c;a.n+=b.n;}a.c/=f32(n);a.n/=f32(n);}
  else{a=texAt(uv,layer,lod,near);}
  if(vary==1.&&near){let w=smoothstep(.42,.58,nFbm(vec3f(uv*size*1.3,3.7),2.,.5,0.));if(w>.01){let b=texAt(vec2f(-uv.y,uv.x)+vec2f(.37,.61),layer,lod,true);a.c=mix(a.c,b.c,w);a.n=mix(a.n,vec2f(b.n.y,-b.n.x),w);}}
  var n=c.N;if(near){let d=ta.x*tb.y-tb.x*ta.y;let s=select(-1.,1.,d>0.);let t=(c.T*tb.y-c.B*ta.y)*s;let q=(c.B*ta.x-c.T*tb.x)*s;let lt=length(t);let lb=length(q);if(lt>1e-9&&lb>1e-9){n=normalize(t/lt*a.n.x*relief+q/lb*a.n.y*relief+c.N*sqrt(max(1.-dot(a.n,a.n),.05)));}}
  if(near&&vary==0.&&abs(c.N.z)<.4){ // plaster under the paper is never quite flat, which shows where light grazes it
    let q=vec3f(c.uv*1.15,2.);let h=perlin(q);let g=vec2f(perlin(q+vec3f(.09,0.,0.))-h,perlin(q+vec3f(0.,.09,0.))-h)*.12;let t=c.T*c.uvT.x+c.B*c.uvB.x;let b=c.T*c.uvT.y+c.B*c.uvB.y;n=normalize(n-t*g.x-b*g.y);}
  var col=lin(a.c.rgb);if(vary==2.){let id=floor((c.uv+shift)/.61);let r=h33(vec3f(id,19.));col*=.955+.09*r.x;if(near){n=normalize(n+vec3f((r.yz-.5)*.026,0.));
    // the painted metal grid the boards rest in, with a thin dark joint on both sides of it
    let g=abs(fract((c.uv+shift)/.61+.5)-.5)*.61;let e=c.V-c.N*dot(c.V,c.N);let f=c.foot*.5*(vec2f(1.)+abs(vec2f(dot(e,c.T)*c.uvT.x+dot(e,c.B)*c.uvB.x,dot(e,c.T)*c.uvT.y+dot(e,c.B)*c.uvB.y))/nv);
    col=mix(col,col*.30,cover(g,.0165,f));let m=cover(g,.0118,f);col=mix(col,vec3f(.70,.665,.55),m);a.c.a=mix(a.c.a,.42,m);n=normalize(mix(n,c.N,m));}} // every ceiling board hangs a little differently
  if(vary==1.&&near){col*=1.+.09*(nFbm(vec3f(c.P.xy*.55,1.3),2.,.5,0.)-.5);} // slow, never repeating change of tone
  return Sf(col,n,a.c.a);}
// amounts of tide marks, runs, scuffs. Walls get the runs near the ceiling and the scuffs near the floor
// The line water leaves where it stopped: crisp on the dry side, fading back into the stain, and missing in places
fn tide(d:f32,k:f32)->f32{return smoothstep(-.0035,.0005,d)*exp(-max(d,0.)/.013)*smoothstep(.34,.66,k);}
// Age that has no edges: stains spread and the pattern pales as the place gets worse. kind: 0 wall, 1 floor, 2 ceiling. pale: what is left when all is forgotten
fn agedN(c:Ctx,col0:vec3f,kind:f32,pale:vec3f,ro:f32)->vec4f{let w=wearHere(vec3f(c.P.xy,c.P.z-c.O.z+1.));var col=mix(col0,pale,w.y*.88);if(w.x<.02){return vec4f(col,ro);}if(octCap<5u){return vec4f(col*(1.-.16*w.x),ro);}
  let h=select(c.O.z,c.O.z+3.,c.O.z<-.6);let q=vec3f(c.uv,kind*7.+1.3);var r=ro;
  if(kind<.5){ // paper: damp comes down from the ceiling and up from the floor, with a thin brown line where it dried
    let up=smoothstep(1.2,2.7,h);let lo=1.-smoothstep(.0,.9,h);let s=vec3f(q.x*.55,q.y*.30,q.z);let n=nFbm(s,5.,.52,.35)+.17*up+.13*lo;let th=1.02-.42*w.x;let d=n-th;let sp=nFbm(vec3f(q.x*1.7,q.y*1.3,6.6),3.,.55,0.);let a=smoothstep(-.012,.03,d)*(.45+.75*sp);let ring=tide(d,sp)+.45*tide(d-.050-.03*sp,1.-sp);
    let run=smoothstep(.56,.80,nFbm(vec3f(q.x*7.,q.y*.22,9.1),3.,.5,0.))*up*w.x;let hand=smoothstep(.55,.9,nFbm(vec3f(q.x*2.1,q.y*2.6,4.4),4.,.6,.2))*exp(-pow((h-1.05)/.45,2.))*w.x;
    col*=mix(vec3f(1.),vec3f(.83,.755,.60),a);col*=mix(vec3f(1.),vec3f(.60,.47,.30),clamp(ring,0.,1.)*.50);col*=mix(vec3f(1.),vec3f(.80,.72,.56),run*.6);col*=1.-.16*hand;col*=1.-.20*lo*w.x*w.x;r=mix(r,.62,a*.4);}
  else if(kind<1.5){ // carpet: trodden and damp, darker without a sharp line
    let n=nFbm(vec3f(q.xy*.42,q.z),5.,.55,.4);let a=smoothstep(.72-.34*w.x,1.02-.30*w.x,n);let f=smoothstep(.50,.78,nFbm(vec3f(q.xy*3.1,2.2),4.,.62,0.))*w.x;col*=mix(vec3f(1.),vec3f(.56,.50,.42),a*.85);col*=1.-.20*f;r=mix(r,.55,a*.5);}
  else{ // ceiling boards: each one drinks for itself, so a stain is strongest in some boards and stops short in the next
    let id=floor((c.uv+.305)/.61);let b=h33(vec3f(id,31.));let n=nFbm(vec3f(q.xy*.62,q.z),5.,.55,.3)+(b.x-.5)*.16;let d=n-(1.0-.40*w.x);let sp=nFbm(vec3f(q.xy*2.3,5.5),3.,.55,0.);let a=smoothstep(-.012,.03,d)*(.45+.75*sp);let ring=tide(d,sp)+.5*tide(d-.045-.03*sp,1.-sp);
    col*=mix(vec3f(1.),vec3f(.80,.69,.49),a);col*=mix(vec3f(1.),vec3f(.58,.43,.24),clamp(ring,0.,1.)*.6);}
  return vec4f(col,r);}
fn grimeN(c:Ctx,col:vec3f,layer:u32,k:vec3f,ro:f32)->vec4f{if(k.x>9.){let u=u32(k.y);return agedN(c,col,k.x-10.,vec3f(f32(u&255u),f32((u>>8u)&255u),f32(u>>16u))/255.,ro);}if(octCap<5u){return vec4f(col*(1.-.10*(k.x+k.y)),ro);}let S=7.3;let lod=max(0.,log2(max(c.foot/S*f32(textureDimensions(imgs).x),1e-6))-.35-bias);let wall=1.-smoothstep(.3,.7,abs(c.N.z));var g=texAt(c.uv/S+vec2f(floor(c.uv.x/S)*.37,0.),layer,lod,false).c.rgb;
  let h=select(c.O.z,c.O.z+3.,c.O.z<-.6);g*=k*mix(vec3f(1.,0.,1.),vec3f(.8,mix(.35,1.,smoothstep(.4,2.6,h)),1.-smoothstep(.05,1.1,h)),wall);let low=wall*(1.-smoothstep(0.,.30,h))*k.z*.35;
  var o=mix(col,col*vec3f(.60,.47,.28),clamp(g.x,0.,1.));o=mix(o,col*vec3f(.42,.32,.20),clamp(g.y,0.,1.));o=mix(o,col*.30+vec3f(.012),clamp(g.z*.8+low,0.,1.));return vec4f(o,clamp(ro-.18*g.y+.12*g.z,.05,1.));}
// What use does to a thing. wr: how close an outer edge is, how close an inner corner, how hidden the spot is, which part of the thing it belongs to (0: not a thing but a room)
struct Wr{col:vec3f,ro:f32,e:f32}
fn wearN(c:Ctx,col0:vec3f,ro0:f32,edge:f32,dust:f32,grime:f32,under:vec3f)->Wr{if(c.wr.w<.5){return Wr(col0,ro0,0.);}var col=col0*(.95+.10*fract(c.wr.w*.6180));var ro=ro0;if(octCap<5u){return Wr(col*(1.-.4*grime*c.wr.z),ro,0.);}
  let s=vec3f(c.wr.w*1.71,c.wr.w*.37,c.rnd*9.);let n=nFbm(c.O*36.+s,4.,.6,0.);let f=nFbm(c.O*300.+s,2.,.5,0.);
  let g=clamp(clamp(c.wr.z*1.25+.55*c.wr.y,0.,1.)*(.15+1.5*n)*grime,0.,1.);col*=mix(vec3f(1.),vec3f(.42,.36,.28),g*.8);ro=mix(ro,.78,g*.6);
  let d=clamp(smoothstep(.45,.95,c.N.z)*(.35+.65*c.wr.z)*smoothstep(.22,.72,n*.75+f*.25)*dust,0.,1.);col=mix(col,vec3f(.40,.365,.30),d*.55);ro=mix(ro,.92,d*.75);
  ro=clamp(ro+(nFbm(c.O*9.+s,3.,.55,0.)-.5)*.20*(1.-ro),.03,1.);var e=0.;
  if(edge>0.&&c.wr.x>0.){let w=.05+c.foot*30.;e=smoothstep(-w,w,c.wr.x+(n-.5)*1.9+(f-.5)*.8-1.12+.42*edge)*min(edge*1.6,1.);col=mix(col,under*(.8+.4*f),e);ro=mix(ro,.5,e*.7);}
  return Wr(col,ro,e);}
fn imgTex(q:Ctx,uv:vec2f,layer:u32,srgb:bool,clip:bool)->vec4f{let lod=max(0.,log2(max(max(length(q.uvT),length(q.uvB))*q.foot*f32(textureDimensions(imgs).x),1e-6))-.35-select(0.,bias,octCap>4u));if(clip&&(any(uv<vec2f(0.))||any(uv>vec2f(1.)))){return vec4f(0.);}let c=texAt(uv,layer,lod,false).c;if(!srgb){return c;}return vec4f(lin(c.rgb),1.);}
//MATERIALS

// ---- game mode: many lamps, so each grid cell keeps a short list of the ones that matter there ----
// Each floor has its own layer of the grid: the one below, this one and two above. cw.h.x: how high the lowest layer starts
fn layerOf(p:vec3f)->u32{return u32(clamp(floor((p.z-cw.h.x)/3.),0.,3.));}
fn cellAt(p:vec3f)->u32{let g=clamp(vec2i(floor((p.xy-cw.grid.xy)/cw.grid.z)),vec2i(0),vec2i(i32(cw.grid.w)-1));let n=i32(cw.grid.w);return cw.r.z+cw.r.w*4u+(layerOf(p)*u32(n*n)+u32(g.y*n+g.x))*10u;}
// How dirty (x) and how forgotten (y) the place is here, blended between the squares of the light grid
fn wearHere(p:vec3f)->vec2f{return gridMix(p).xy;}
// ... and how far lamps reach here (z), with what that makes up for (w). They fade out before they leave a square's list, so no edge shows between squares
fn gridMix(p:vec3f)->vec4f{let q=(p.xy-cw.grid.xy)/cw.grid.z-.5;let i=vec2i(floor(q));let f=smoothstep(vec2f(0.),vec2f(1.),q-floor(q));let n=i32(cw.grid.w);let b=cw.r.z+cw.r.w*4u+layerOf(p)*u32(n*n)*10u;var o=vec4f(0.);for(var k=0;k<4;k++){let c=vec2i(k&1,k>>1u);let g=clamp(i+c,vec2i(0),vec2i(n-1));o+=lights[b+u32(g.y*n+g.x)*10u+9u]*mix(1.-f.x,f.x,f32(c.x))*mix(1.-f.y,f.y,f32(c.y));}return o;}
fn reach(gm:vec4f,q:vec2f)->f32{return gm.w*(1.-smoothstep(gm.z*.72,gm.z,length(q)));}
fn ambientAt(p:vec3f)->vec3f{return lights[cellAt(p)+8u].rgb*cw.m.x;}
fn sampleCell(p:vec3f,n:vec3f,useN:bool,ph:vec4f)->LS{let pc=p+n*select(0.,.25,useN);let ce=cellAt(pc);let cnt=u32(lights[ce+8u].w)&31u;var o=LS(vec3f(0.,0.,1.),1.,vec3f(0.),1.,false);if(cnt==0u){return o;}
  let gm=gridMix(pc);let K=min(cnt,6u);var ws=0.;var best=0.;let r0=rnd();for(var k=0u;k<K;k++){let j=min(u32((f32(k)+rnd())/f32(K)*f32(cnt)+0.),cnt-1u);let li=u32(lights[ce+j/4u][j%4u]);
    let lk=cw.r.z+li*4u;let a=lights[lk].xyz;let b=lights[lk+1u].xyz;let c=lights[lk+2u].xyz;let u=rnd2();let q=a+b*u.x+c*u.y-p;let e=lights[lk+3u].rgb*reach(gm,q.xy);let d2=max(dot(q,q),1e-4);let D=sqrt(d2);let L=q/D;let nn=cross(b,c);let body=lights[lk+2u].w;let cs=select(-dot(nn,L),length(nn),body>0.); // |nn| = area. body: a round lamp shines every way, and is that thick
    if(cs<=0.){continue;}var g=cs/d2;if(useN){g*=max(dot(n,L),0.)+ph.x*max(-dot(n,L),0.);}let w=lum(e)*g*f32(cnt);if(w<=0.){continue;}ws+=w;if(rnd()*ws<w){best=w;o.L=L;o.d=max(D-body,.01);o.E=e;let G=cs/d2*f32(cnt);o.pdf=1./G;}}
  if(best<=0.){o.E=vec3f(0.);return o;}o.pdf*=best*f32(K)/ws;return o;}

// All lamps that matter here, weighed against each other, for the surface you look at. r picks one, u is the point on it.
// A real lens panel throws most of its light from the middle, so shadows keep a firm core and a soft edge
fn pickCell(p:vec3f,n:vec3f,tl:f32,r:f32,u0:vec2f)->LS{let pc=p+n*.25;let ce=cellAt(pc);let cnt=min(u32(lights[ce+8u].w)&31u,30u);let gm=gridMix(pc);var o=LS(vec3f(0.,0.,1.),1.,vec3f(0.),1.,false);var W:array<f32,30>;var sum=0.;
  for(var j=0u;j<cnt;j++){let lk=cw.r.z+u32(lights[ce+j/4u][j%4u])*4u;let u=.5+(fract(u0+f32(j)*vec2f(.7548777,.5698403))-.5)*.6;let q=lights[lk].xyz+lights[lk+1u].xyz*u.x+lights[lk+2u].xyz*u.y-p;let d2=max(dot(q,q),1e-4);let L=q/sqrt(d2);let nn=cross(lights[lk+1u].xyz,lights[lk+2u].xyz);let cs=select(-dot(nn,L),length(nn),lights[lk+2u].w>0.);W[j]=0.;if(cs<=0.){continue;}let nl=dot(n,L);W[j]=lum(lights[lk+3u].rgb)*reach(gm,q.xy)*cs/d2*(max(nl,0.)+tl*max(-nl,0.));sum+=W[j];}
  if(sum<=0.){return o;}var t=r*sum;var j=0u;loop{if(j>=cnt-1u||t<W[j]){break;}t-=W[j];j++;}if(W[j]<=0.){return o;}
  let lk=cw.r.z+u32(lights[ce+j/4u][j%4u])*4u;let b=lights[lk+1u].xyz;let c=lights[lk+2u].xyz;let u=.5+(fract(u0+f32(j)*vec2f(.7548777,.5698403))-.5)*.6;let q=lights[lk].xyz+b*u.x+c*u.y-p;let d2=max(dot(q,q),1e-4);o.d=sqrt(d2);o.L=q/o.d;o.E=lights[lk+3u].rgb*reach(gm,q.xy);let body=lights[lk+2u].w;o.pdf=W[j]/sum*d2/max(select(-dot(cross(b,c),o.L),length(cross(b,c)),body>0.),1e-9);o.d=max(o.d-body,.01);return o;}

struct Hit{t:f32,inst:u32,tri:u32,u:f32,v:f32}
fn boxT(o:vec3f,id:vec3f,n:u32,tm:f32)->f32{let a=(nodes[n*2u].xyz-o)*id;let b=(nodes[n*2u+1u].xyz-o)*id;let lo=min(a,b);let hi=max(a,b);let t0=max(max(lo.x,lo.y),max(lo.z,0.));let t1=min(min(hi.x,hi.y),min(hi.z,tm));return select(1e31,t0,t0<=t1*1.0000004);}
var<private> stk:array<u32,72>;
fn safeInv(d:vec3f)->vec3f{return 1./select(d,vec3f(1e-20),abs(d)<vec3f(1e-20));}
fn matOf(slot:u32,ii:u32)->u32{let m=bitcast<vec4u>(inst[ii*8u+6u]);return bitcast<u32>(P[m.z+slot]);}
// any=true: shadow ray, T collects the tint of see-through surfaces. any=false: nearest hit goes into h.
fn walk(ro:vec3f,rd:vec3f,tmax:f32,any:bool,h:ptr<function,Hit>,T:ptr<function,vec3f>,mask:u32)->bool{
  (*h)=Hit(tmax,0xffffffffu,0u,0.,0.);if(arrayLength(&inst)<8u){return false;}
  let wi=safeInv(rd);let wr=cw.r.x;var sp=0u;var cur=wr;var o=ro;var d=rd;var id=wi;var inB=false;var base=wr;var ent=0u;var ii=0u;var tb=0u;
  let nA=F.act.x;var ai=0u;var live=boxT(ro,wi,wr,tmax)<1e30;
  loop{if(!live){ // the main tree first, then anyone who is walking about
    loop{if(ai>=nA){return (*h).inst!=0xffffffffu;}let A=F.actors[ai];ai++;if(u32(A.lo.w)!=wid){continue;}
      let p=(A.lo.xyz-ro)*wi;let q=(A.hi.xyz-ro)*wi;let l=min(p,q);let g=max(p,q);if(max(max(l.x,l.y),max(l.z,0.))>min(min(g.x,g.y),min(g.z,(*h).t))){continue;}
      base=A.k.x;cur=base;tb=A.k.y;ii=A.k.z;o=ro;d=rd;id=wi;inB=true;sp=0u;ent=9999u;live=true;break;}}
  for(var guard=0u;guard<6000u;guard++){
    let cnt=bitcast<u32>(nodes[cur*2u+1u].w);let lf=bitcast<u32>(nodes[cur*2u].w);var pop=true;
    if(cnt==0u){let a=base+lf;let ta=boxT(o,id,a,(*h).t);let tc=boxT(o,id,a+1u,(*h).t);
      if(ta<1e30||tc<1e30){pop=false;if(ta<=tc){if(tc<1e30&&sp<72u){stk[sp]=a+1u;sp++;}cur=a;}else{if(ta<1e30&&sp<72u){stk[sp]=a;sp++;}cur=a+1u;}}}
    else if(!inB){ // top-level leaves always hold exactly one instance
      ii=lf+cw.r.y;let m=bitcast<vec4u>(inst[ii*8u+6u]);let fl=bitcast<u32>(inst[ii*8u+7u].y);
      if((fl&mask)==0u){let a=inst[ii*8u];let b=inst[ii*8u+1u];let c=inst[ii*8u+2u];
        o=vec3f(dot(a,vec4f(ro,1.)),dot(b,vec4f(ro,1.)),dot(c,vec4f(ro,1.)));d=vec3f(dot(a.xyz,rd),dot(b.xyz,rd),dot(c.xyz,rd));id=safeInv(d);
        inB=true;ent=sp;base=m.x;tb=m.y;cur=m.x;pop=false;}}
    else{for(var k=0u;k<cnt;k++){let q=(tb+lf+k)*3u;let v0=tris[q];let e1=tris[q+1u].xyz;let e2=tris[q+2u].xyz;let pv=cross(d,e2);let det=dot(e1,pv);if(det==0.){continue;}let iv=1./det;let tv=o-v0.xyz;let u=dot(tv,pv)*iv;if(u<0.||u>1.){continue;}let qv=cross(tv,e1);let v=dot(d,qv)*iv;if(v<0.||u+v>1.){continue;}let t=dot(e2,qv)*iv;
        if(t>0.&&t<(*h).t){if(any){let m=matOf(bitcast<u32>(v0.w),ii);if(P[m*8u]>0.){(*T)*=vec3f(P[m*8u+2u],P[m*8u+3u],P[m*8u+4u]);if(max((*T).x,max((*T).y,(*T).z))<.12){(*T)=vec3f(0.);return true;}}else{(*T)=vec3f(0.);return true;}}else{(*h)=Hit(t,ii,tb+lf+k,u,v);}}}}
    if(pop){if(inB&&sp==ent){inB=false;base=wr;o=ro;d=rd;id=wi;}if(sp==0u){break;}sp--;cur=stk[sp];}
  }
  live=false;}
  return false;}
fn shadow(o:vec3f,d:vec3f,t:f32)->vec3f{var h:Hit;var T=vec3f(1.);walk(o,d,t,true,&h,&T,2u);if(F.fog.w>0.){T*=exp(-F.fog.w*min(t,60.));}return T;}
// How brightly the flashlight shines on a point, without the surface
fn beam(q:vec3f,d:vec3f,p:vec3f)->f32{let v=p-q;let d2=dot(v,v);let k=dot(v,d)/sqrt(max(d2,1e-8));return smoothstep(F.tp.w,F.td.w,k)*(.72+.28*smoothstep(.55,1.,(k-F.tp.w)/(1.-F.tp.w)))/(d2+.9);}
fn torchVis(o:vec3f,d:vec3f,t:f32)->vec3f{if(wid!=F.info.x){return vec3f(1.);}return shadow(o,d,t);}
fn onb(n:vec3f)->mat2x3f{let s=select(-1.,1.,n.z>=0.);let a=-1./(s+n.z);let b=n.x*n.y*a;return mat2x3f(vec3f(1.+s*n.x*n.x*a,s*b,-s*n.x),vec3f(b,s+n.y*n.y*a,-n.y));}
// indoors there is no sky: what lies beyond the loaded rooms is dark, except straight up in a courtyard
fn sky(d:vec3f)->vec3f{if(cw.m.w>.5&&(cw.m.w<1.5||d.z<.22)){return vec3f(.010,.0085,.005);}return textureSampleLevel(skyT,smp,vec2f(atan2(d.y,d.x)/(2.*PI)+.5,acos(clamp(d.z,-1.,1.))/PI),u32(cw.m.z),0.).rgb*cw.m.y;}
fn sunDisc(d:vec3f)->vec3f{return select(vec3f(0.),cw.sunc.rgb,dot(d,cw.sun.xyz)>cw.sun.w);}

struct Geo{c:Ctx,Ng:vec3f,mat:u32,obj:u32,flags:u32,front:bool}
fn shade(h:Hit,ro:vec3f,rd:vec3f,cone:f32)->Geo{
  let ii=h.inst*8u;let q=h.tri*3u;let a=h.tri*9u;let f0=inst[ii+3u];let f1=inst[ii+4u];let f2=inst[ii+5u];let i0=inst[ii].xyz;let i1=inst[ii+1u].xyz;let i2=inst[ii+2u].xyz;
  let v0=tris[q].xyz;let e1=tris[q+1u].xyz;let e2=tris[q+2u].xyz;let w=1.-h.u-h.v;
  let O=v0+e1*h.u+e2*h.v;let Pw=vec3f(dot(f0,vec4f(O,1.)),dot(f1,vec4f(O,1.)),dot(f2,vec4f(O,1.)));
  let no=cross(e1,e2);var Ng=normalize(i0*no.x+i1*no.y+i2*no.z);
  let ns=oct(attr[a])*w+oct(attr[a+1u])*h.u+oct(attr[a+2u])*h.v;var N=normalize(i0*ns.x+i1*ns.y+i2*ns.z);
  let ua=vec2f(attr[a+3u],attr[a+4u]);let ub=vec2f(attr[a+5u],attr[a+6u]);let uc=vec2f(attr[a+7u],attr[a+8u]);
  let front=dot(Ng,rd)<0.;if(!front){Ng=-Ng;}if(dot(N,Ng)<0.){N=-N;}
  let vv=-rd;let nv=dot(N,vv);if(nv<.02){N=normalize(N+vv*(.02-nv));}
  let tb=onb(N);let T=tb[0];let B=tb[1];var c:Ctx;c.P=Pw;c.O=O;c.N=N;c.V=vv;c.T=T;c.B=B;c.uv=ua*w+ub*h.u+uc*h.v;
  c.To=vec3f(dot(inst[ii].xyz,T),dot(inst[ii+1u].xyz,T),dot(inst[ii+2u].xyz,T));c.Bo=vec3f(dot(inst[ii].xyz,B),dot(inst[ii+1u].xyz,B),dot(inst[ii+2u].xyz,B));
  // uv change per metre along T and B
  let n2=max(dot(no,no),1e-30);let gu=cross(e2,no)/n2;let gv=cross(no,e1)/n2;let d1=ub-ua;let d2=uc-ua;
  c.uvT=d1*dot(gu,c.To)+d2*dot(gv,c.To);c.uvB=d1*dot(gu,c.Bo)+d2*dot(gv,c.Bo);
  c.foot=clamp(h.t*cone,.0003,.05);c.time=F.ptan.z;c.rnd=inst[ii+7u].x;c.wr=vec4f(0.);
  let wa=bitcast<u32>(tris[q+1u].w);if(wa!=0u){let wb=bitcast<u32>(tris[q+2u].w);let ar=sqrt(n2);let dd=vec3f(h.v*ar/max(length(e1),1e-6),w*ar/max(length(e2-e1),1e-6),h.u*ar/max(length(e2),1e-6));let k=vec3f(f32(wa&255u),f32((wa>>8u)&255u),f32((wa>>16u)&255u));
    let near=max(1.-dd/vec3f(.011),vec3f(0.));let o=max(k-128.,vec3f(0.))/127.*near;let i=select(k/127.,vec3f(0.),k>vec3f(127.5))*max(1.-dd/vec3f(.018),vec3f(0.));
    c.wr=vec4f(max(o.x,max(o.y,o.z)),max(i.x,max(i.y,i.z)),dot(vec3f(f32(wb&255u),f32((wb>>8u)&255u),f32((wb>>16u)&255u)),vec3f(w,h.u,h.v))/255.,f32(wa>>24u));}
  let m=bitcast<vec4u>(inst[ii+6u]);
  return Geo(c,Ng,matOf(bitcast<u32>(tris[q].w),h.inst),m.w,bitcast<u32>(inst[ii+7u].y),front);}
fn oct(p:f32)->vec3f{let e=unpack2x16snorm(bitcast<u32>(p));var v=vec3f(e,1.-abs(e.x)-abs(e.y));if(v.z<0.){v=vec3f((1.-abs(v.yx))*select(vec2f(-1.),vec2f(1.),v.xy>=vec2f(0.)),v.z);}return v;}

// ---- surface scattering ----
fn schl(f0:vec3f,c:f32)->vec3f{return f0+(1.-f0)*pow(clamp(1.-c,0.,1.),5.);}
fn f0of(s:Surf)->vec3f{let r=(s.ior-1.)/(s.ior+1.);return mix(vec3f(min(r*r*2.*s.spec,1.)),s.base,s.metal);}
fn pSpec(s:Surf,nv:f32)->f32{let f=lum(schl(f0of(s),nv));let d=lum(s.base)*(1.-s.metal)*(1.-f);return select(clamp(f/max(f+d,1e-5),.08,1.),0.,f<=0.);}
fn ggxG1(c:f32,a2:f32)->f32{return 2.*c/(c+sqrt(a2+(1.-a2)*c*c));}
// Everything except the glass part. Returns bsdf*cos, pdf.
fn evalB(s:Surf,V:vec3f,L:vec3f)->vec4f{let nl=dot(s.N,L);let nv=max(dot(s.N,V),1e-4);let ps=pSpec(s,nv);let diff=s.base*(1.-s.metal);let kd=1.-lum(schl(f0of(s),nv));
  if(nl<=0.){if(s.transl<=0.){return vec4f(0.);}let c=-nl/PI;return vec4f(diff*kd*s.transl*c,c*s.transl*(1.-ps));}
  let c=nl/PI;var f=diff*kd*(1.-s.transl)*c;var pdf=c*(1.-s.transl)*(1.-ps);
  if(s.sheen>0.){let H=normalize(V+L);f+=s.sheen*mix(vec3f(1.),s.base,.5)*pow(1.-max(dot(L,H),0.),4.)*c*PI*.35;}
  if(ps>0.){let H=normalize(V+L);let nh=max(dot(s.N,H),0.);let a=max(s.rough*s.rough,.0012);let a2=a*a;let q=nh*nh*(a2-1.)+1.;let D=a2/(PI*q*q);let gv=ggxG1(nv,a2);let gl=ggxG1(nl,a2);
    f+=schl(f0of(s),max(dot(V,H),0.))*D*gv*gl/(4.*nv);pdf+=ps*D*gv/(4.*nv);}
  return vec4f(f,pdf);}
fn vndf(V:vec3f,a:f32,u:vec2f)->vec3f{let vh=normalize(vec3f(a*V.x,a*V.y,V.z));let phi=2.*PI*u.x;let z=fma(1.-u.y,1.+vh.z,-vh.z);let st=sqrt(clamp(1.-z*z,0.,1.));let h=vec3f(st*cos(phi),st*sin(phi),z)+vh;return normalize(vec3f(a*h.x,a*h.y,max(h.z,1e-6)));}
fn sampleH(s:Surf,V:vec3f)->vec3f{let t=onb(s.N);let v=vec3f(dot(V,t[0]),dot(V,t[1]),max(dot(V,s.N),1e-4));let h=vndf(v,max(s.rough*s.rough,.0012),rnd2());return t[0]*h.x+t[1]*h.y+s.N*h.z;}
fn cosHemi(n:vec3f)->vec3f{return cosAt(n,rnd2());}
fn cosAt(n:vec3f,u:vec2f)->vec3f{let z=1.-2.*u.x;let r=sqrt(max(0.,1.-z*z));let p=2.*PI*u.y;return normalize(n+vec3f(r*cos(p),r*sin(p),z)*.9999);}
struct LS{L:vec3f,d:f32,E:vec3f,pdf:f32,delta:bool}
fn sampleLight(p:vec3f)->LS{ // E = radiance, pdf in solid angle
  let n=F.seed.w;var lo=0u;var hi=n-1u;let r=rnd();while(lo<hi){let m=(lo+hi)/2u;if(lights[m*4u+1u].w<r){lo=m+1u;}else{hi=m;}}
  let a=lights[lo*4u];let b=lights[lo*4u+1u];let c=lights[lo*4u+2u];let e=lights[lo*4u+3u];
  if(a.w>0.){ // sphere or spot
    let q=a.xyz-p;let D=length(q);let R=min(c.x,D*.98);let w=q/D;let sm=(R/D)*(R/D);let cm=sqrt(max(0.,1.-sm));let u=rnd2();let ct=1.-u.x*(1.-cm);let st=sqrt(max(0.,1.-ct*ct));let t=onb(w);let L=t[0]*st*cos(2.*PI*u.y)+t[1]*st*sin(2.*PI*u.y)+w*ct;
    var E=e.rgb;if(a.w>1.){E*=smoothstep(c.y,c.z,dot(-w,b.xyz));}return LS(L,D-R,E,c.w/max(2.*PI*(1.-cm),1e-9),true);}
  var u=rnd2();if(u.x+u.y>1.){u=1.-u;}let q=a.xyz+b.xyz*u.x+c.xyz*u.y-p;let d2=dot(q,q);let D=sqrt(d2);let L=q/D;let ng=cross(b.xyz,c.xyz);let ar=length(ng);let cs=-dot(ng/ar,L);
  if(e.w>0.&&cs<=0.){return LS(L,D,vec3f(0.),1.,false);}return LS(L,D,e.rgb,c.w*d2/max(abs(cs),1e-6),false);}
fn hg(c:f32,g:f32)->f32{let k=1.+g*g-2.*g*c;return (1.-g*g)/(4.*PI*k*sqrt(k));}
fn sampleSun()->vec3f{let u=rnd2();let ct=1.-u.x*(1.-cw.sun.w);let st=sqrt(max(0.,1.-ct*ct));let t=onb(cw.sun.xyz);return t[0]*st*cos(2.*PI*u.y)+t[1]*st*sin(2.*PI*u.y)+cw.sun.xyz*ct;}
fn clampL(c:vec3f,b:u32)->vec3f{if(b==0u||F.misc.y<=0.){return c;}let m=max(c.x,max(c.y,c.z));return c*min(1.,F.misc.y/max(m,1e-6));}

// A wide lens bends straight lines a little towards the edges. b=1 would be a perfect flat projection, smaller is rounder
fn bendOut(v:vec2f)->vec3f{let b=F.hr.y;let r=length(v);if(b<=0.||r<1e-6){return vec3f(v,-1.);}let a=atan(r*b)/b;return vec3f(v/r*sin(a),-cos(a));}
fn prevPixel(P0:vec3f)->vec3f{let d=P0-F.pc[3].xyz;var z=-dot(d,F.pc[2].xyz);var x=dot(d,F.pc[0].xyz);var y=dot(d,F.pc[1].xyz);
  let bn=F.hr.y;if(bn>0.){let l=length(vec2f(x,y));let a=atan2(l,z)*bn;if(a>1.4){return vec3f(-1.);}let r=tan(a)/bn;x=x/max(l,1e-9)*r;y=y/max(l,1e-9)*r;z=1.;}
  return vec3f((x/(z*F.ptan.x)-F.shift.x)*.5+.5,.5-(y/(z*F.ptan.y)-F.shift.y)*.5,z);}

@compute @workgroup_size(8,8) fn main(@builtin(global_invocation_id) g0:vec3u){
  let g=g0.xy+F.tile.xy;let W=u32(F.res.x);if(g.x>=W||g.y>=u32(F.res.y)){return;}let pi=g.y*W+g.x;
  rs=vec4u(g.x,g.y,F.seed.x,F.seed.y);rnd();rnd();spot=vec2f(g);
  wid=F.info.x;cw=F.worlds[wid];bias=F.hr.z;var xr=mat3x3f(1.,0.,0.,0.,1.,0.,0.,0.,1.);var xt=vec3f(0.);var moved=vec3f(0.);var isAct=false; // xr, xt: from the world the ray is in back to the camera's
  let mode=u32(F.shift.w);let still=(F.seed.z&1u)!=0u;let hist=(F.seed.z&2u)!=0u;
  let game0=F.sel.y>0.;let look=bitcast<vec2f>(F.act.yz);var jit=rnd2();if(mode>0u&&!still){jit=vec2f(.5);}if(game0){jit=look;} // the game looks through the same point of every pixel; upscale.wgsl.js puts the looks together
  var nd=((vec2f(g)+jit)/F.res.xy*2.-1.)*vec2f(1.,-1.)+F.shift.xy;
  {let q=nd*vec2f(1.,F.res.y/F.res.x);let r2=dot(q,q);nd*=1.+F.lens.w*r2+F.sel.x*r2*r2;}
  let tm=rnd();let R=normalize(mix(F.c0[0].xyz,F.c1[0].xyz,tm));let U=normalize(mix(F.c0[1].xyz,F.c1[1].xyz,tm));let K=normalize(mix(F.c0[2].xyz,F.c1[2].xyz,tm));let E=mix(F.c0[3].xyz,F.c1[3].xyz,tm);
  let dl=bendOut(nd*F.res.zw);var ro=E;var rd=normalize(R*dl.x+U*dl.y+K*dl.z);
  if(F.lens.x>0.&&mode==0u){var a=2.*PI*rnd();var r=sqrt(rnd());if(F.lens.z>2.5){let k=2.*PI/F.lens.z;let f=a-k*floor(a/k)-k*.5;r*=cos(k*.5)/cos(f);}let fp=E+(R*dl.x+U*dl.y+K*dl.z)*F.lens.y;ro=E+(R*cos(a)+U*sin(a))*r*F.lens.x;rd=normalize(fp-ro);}
  // cutaway: seen from above, everything over this height is left out, so you look down into the rooms
  var skip=0.;var void0=false;if(F.tile.z>0u){let ch=bitcast<f32>(F.tile.z);if(ro.z>ch){if(rd.z<-1e-4){skip=(ro.z-ch)/-rd.z;ro+=rd*skip;}else{void0=true;}}}
  let cone=F.res.w*2./F.res.y;let ro1=ro;let rd1=rd;let wid1=wid;var sumO=vec3f(0.);var sumD=vec3f(0.);var sumT=vec3f(0.);var Lt=vec3f(0.);var more=1u;var rep=0u;var hazeL=vec3f(0.);var hazeT=vec3f(1.);
  var Lo=vec3f(0.);var Ld=vec3f(0.);var near=0.;var T=vec3f(1.);var alb=vec3f(1.);var N0=vec3f(0.);var dep=1e9;var alpha=1.;var obj=-1.;var mid=-1.;var P0=ro+rd*1e4;var pdfB=0.;var spec=true;var lastP=ro;var h:Hit;var dum=vec3f(1.);var dist=skip;var passes=0u;var got=false;var fast=false;var lit=false;var stut=false;var fresh=false;var grassy=false;
  let maxB=u32(F.ptan.w);var b=0u;
  loop{ // what has only just come into view is looked at several times over, everything else once
  loop{if(b>maxB){break;}
    let hit=walk(ro,rd,1e8,false,&h,&dum,select(0u,1u,b==0u&&passes==0u));
    if(F.fog.w>0.&&mode==0u){let ts=-log(1.-rnd())/F.fog.w;if(ts<h.t&&ts<400.){ // light scattered by the air
        let p=ro+rd*ts;T*=F.fog.rgb;if(F.seed.w>0u){let l=sampleLight(p);let ph=hg(dot(rd,l.L),F.shift.z);if(lum(l.E)>0.){let v=shadow(p,l.L,l.d*.9995);Lo+=clampL(T*l.E*v*ph/l.pdf,1u);}}
        if(cw.sunc.w>0.){let l=sampleSun();Lo+=clampL(T*cw.sunc.rgb*cw.sunc.w*shadow(p,l,1e6)*hg(dot(rd,l),F.shift.z),1u);}
        if(!got){got=true;dep=ts;P0=p;N0=-rd;}
        let gg=F.shift.z;let u=rnd2();var ct=1.-2.*u.x;if(abs(gg)>.01){let q=(1.-gg*gg)/(1.-gg+2.*gg*u.x);ct=(1.+gg*gg-q*q)/(2.*gg);}let st=sqrt(max(0.,1.-ct*ct));let t=onb(rd);ro=p;rd=normalize(t[0]*st*cos(6.2831853*u.y)+t[1]*st*sin(6.2831853*u.y)+rd*ct);
        spec=false;pdfB=hg(ct,gg);lastP=p;b++;if(b>2u){let q=max(T.x,max(T.y,T.z));if(rnd()>q){break;}T/=q;}continue;}}
    if(!hit){if(b==0u&&wid==F.info.x&&F.tile.w>0u&&F.tile.z>0u&&(skip>0.||void0)){alpha=0.;break;}if(mode>0u){Lo=vec3f(.045);alpha=0.;break;}var s=sky(rd);if(spec){s+=sunDisc(rd);}Lo+=clampL(T*s,b);if(b==0u){alpha=0.;}break;}
    if(F.sel.y>0.){let pm=matOf(bitcast<u32>(tris[h.tri*3u].w),h.inst);let gate=f32(pm)==F.hr.w;if(gate||(pm>=F.info.z&&pm<=F.info.w)){ // an open doorway: carry on in the world behind it
        let q=ro+rd*h.t;let i3=h.inst*8u;let no=cross(tris[h.tri*3u+1u].xyz,tris[h.tri*3u+2u].xyz);let n=normalize(inst[i3].xyz*no.x+inst[i3+1u].xyz*no.y+inst[i3+2u].xyz*no.z);dist+=h.t;passes++;if(passes>24u){break;}
        if(dot(rd,n)>=0.){ro=q+rd*2e-3;continue;} // from behind there is only an empty frame
        if(b>0u&&!spec&&!gate){break;} // its light on walls and floor comes from the lamp list
        var k=0u;for(;k<F.info.y;k++){let o=F.ports[k];if(u32(o.k.x)==wid&&distance(q,o.at.xyz)<o.at.w){break;}}
        if(k<F.info.y){let o=F.ports[k];let At=mat3x3f(o.a.xyz,o.b.xyz,o.c.xyz);let tr=vec3f(o.a.w,o.b.w,o.c.w);ro=q*At+tr;rd=normalize(rd*At);ro+=rd*1e-4;xr=xr*At;xt=xt-xr*tr;wid=u32(o.k.y);cw=F.worlds[wid];continue;}
        if(gate){ro=q+rd*2e-3;continue;} // not linked: an empty frame from both sides
        // too far away to have its world loaded: the right sky over plain ground
        var e=vec3f(.16,.135,.075);if(pm>F.info.z){let d=normalize(vec3f(dot(rd,vec3f(-n.y,n.x,0.)),dot(rd,-n),rd.z));if(d.z>0.){e=textureSampleLevel(skyT,smp,vec2f(atan2(d.y,d.x)/(2.*PI)+.5,acos(clamp(d.z,-1.,1.))/PI),pm-F.info.z,0.).rgb*.34;}else{e=vec3f(.10,.20,.03);}}
        Lo+=T*e;if(!got){P0=xr*q+xt;dep=dist;N0=xr*n;}break;}}
    if(b==1u&&near==0.&&!spec){near=1./max(h.t,.03);}
    var G=shade(h,ro,rd,cone);var c=G.c;dist+=h.t;c.foot=clamp(dist*cone*select(1.,4.,b>0u),.0001,.4);
    if(mode==1u){let q=max(dot(c.N,c.V),0.);let k=.5+.5*dot(c.N,normalize(R*-.5+U*.8+K*.4));Lo=vec3f(.62,.62,.64)*(.18+.45*k+.25*q);P0=c.P;dep=h.t;N0=c.N;obj=f32(G.obj);mid=f32(G.mat);break;}
    octCap=select(9u,2u,b>0u&&F.sel.y>0.);var s=evalMat(G.mat,c);
    if(s.alpha<1.&&passes<24u){if(rnd()>=s.alpha){ro=c.P-G.Ng*max(2e-4,h.t*2e-6);passes++;continue;}}
    if(F.sel.y>0.&&b==0u&&!got&&s.metal>.9&&s.rough<.03&&passes<20u&&dot(c.N,G.Ng)>.999){ // a mirror: what you see in it is looked at exactly like the room itself, from the place your mirror image stands
      let n=normalize(c.N);let v=c.P;ro=v+n*max(1e-4,h.t*2e-6);rd=reflect(rd,n);T*=s.base;let k=2.*dot(v,n);xt=xt+xr*(n*k);xr=xr*mat3x3f(vec3f(1.,0.,0.)-2.*n*n.x,vec3f(0.,1.,0.)-2.*n*n.y,vec3f(0.,0.,1.)-2.*n*n.z);passes++;continue;}
    if(dot(s.N,G.Ng)<=0.||dot(s.N,c.V)<=0.){s.N=c.N;}
    if(mode==2u){let k=.5+.5*dot(s.N,normalize(R*-.5+U*.8+K*.4));let hh=normalize(c.V+normalize(R*-.5+U*.8+K*.4));Lo=s.base*(.15+.95*k)+vec3f(pow(max(dot(s.N,hh),0.),2./max(pow(s.rough,4.),.002)))*.25*(1.-s.rough)+s.emis*.3;P0=c.P;dep=h.t;N0=s.N;obj=f32(G.obj);mid=f32(G.mat);break;}
    let leafy=F.sel.y>0.&&s.transl>0.;if(leafy){s.N=normalize(mix(s.N,vec3f(0.,0.,1.),.7));if(dot(s.N,G.Ng)<0.){G.Ng=-G.Ng;}} // a lawn is lit as one soft surface, blade by blade it only sparkles
    if(b==0u&&!got){got=true;grassy=leafy;P0=c.P;dep=dist;N0=s.N;if(F.sel.y>0.){N0=xr*normalize(mix(s.N,c.N,.35+.65*smoothstep(3.,14.,dist)));P0=xr*c.P+xt;
        for(var k=0u;k<F.act.x;k++){let A=F.actors[k].k;if(A.z==h.inst&&A.w!=0u){let q=(h.tri+A.w-0x40000000u)*3u;moved=xr*(tris[q].xyz+tris[q+1u].xyz*h.u+tris[q+2u].xyz*h.v-c.P);isAct=true;}}
        if(hist){let pp=prevPixel(P0+moved);var ok=pp.z>0.&&all(pp.xy>vec2f(0.))&&all(pp.xy<vec2f(1.));if(ok){let r=pxPrev[u32(pp.y*F.res.y)*W+u32(pp.x*F.res.x)].nd.w;let dp=length(P0+moved-F.pc[3].xyz);ok=abs(r-dp)<dp*.06+.05;}fresh=!ok;}else{fresh=true;}
        if(cw.h.w>0.){let k=exp(-cw.h.w*dist);hazeL=T*cw.h.rgb*(1.-k);Lo+=hazeL;T*=k;}hazeT=T;}obj=f32(G.obj);mid=f32(G.mat);fast=s.trans>.5&&F.sel.y>0.;lit=F.sel.y>0.&&(lum(s.emis)>1.||lum(s.base)<.001);stut=F.sel.y>1.5&&(u32(lights[cellAt(c.P)+8u].w)&32u)!=0u;
      alb=select(max(s.base*(1.-s.metal)*(1.-s.trans)+f0of(s),vec3f(.02)),vec3f(1.),s.trans>.5||lum(s.emis)>.5||(s.metal>.5&&s.rough<.2));
      if((G.flags&8u)!=0u){ // shadow catcher: only its shadow is kept
        var U0=0.;var S0=0.;let p=c.P+G.Ng*max(1e-4,h.t*2e-6);if(cw.sunc.w>0.){let l=sampleSun();let k=max(dot(s.N,l),0.)*lum(cw.sunc.rgb)*cw.sunc.w;U0+=k;S0+=k*lum(shadow(p,l,1e6));}
        if(F.seed.w>0u){let l=sampleLight(p);let k=max(dot(s.N,l.L),0.)*lum(l.E)/l.pdf;U0+=k;S0+=k*lum(shadow(p,l.L,l.d*.9995));}
        {let l=cosHemi(s.N);let k=lum(sky(l))*PI;U0+=k;S0+=k*lum(shadow(p,l,1e6));}
        alpha=clamp(1.-S0/max(U0,1e-6),0.,1.);Lo=vec3f(0.);break;}}
    if(lum(s.emis)>0.&&(G.front||(G.flags&4u)==0u)){var w=1.;let ll=P[G.mat*8u+1u];
      if(!spec&&ll>0.&&F.sel.y>0.){w=0.;}else if(!spec&&ll>0.&&F.misc.x>0.){let q=c.P-lastP;let pl=ll/F.misc.x*dot(q,q)/max(abs(dot(G.Ng,rd)),1e-6);w=pdfB*pdfB/(pdfB*pdfB+pl*pl);}
      var em=s.emis;if(F.sel.y>0.&&b==0u){let l=lum(em);em*=pow(min(1.,1.1/max(l,1e-4)),.68);} // looked at directly, a lamp keeps its tubes and its dirt instead of burning out
      Lo+=clampL(T*em*w,b);}
    if(b==maxB){if(F.sel.y>0.&&s.trans<.5){Lo+=T*(s.base*(1.-s.metal)+f0of(s)*.5)*ambientAt(c.P);}break;}
    let eps=max(1e-4,(abs(c.P.x)+abs(c.P.y)+abs(c.P.z)+h.t)*3e-6);
    let pt=s.trans*(1.-s.metal);
    if(pt>0.&&rnd()<pt){ // glass and water
      let H=sampleH(s,c.V);let cv=max(dot(c.V,H),1e-4);let eta=select(s.ior,1./s.ior,G.front);let fr=fresnelD(cv,1./eta);
      if(rnd()<fr){rd=reflect(-c.V,H);if(dot(rd,G.Ng)<=0.){rd=reflect(-c.V,c.N);}ro=c.P+G.Ng*eps;if(!(s.rough<.15&&!spec)){spec=true;}}
      else{let k=1.-eta*eta*(1.-cv*cv);if(k<0.){rd=reflect(-c.V,H);ro=c.P+G.Ng*eps;}else{rd=normalize(-c.V*eta+(eta*cv-sqrt(k))*H);if(dot(rd,G.Ng)>=0.){rd=normalize(rd-G.Ng*(dot(rd,G.Ng)+.02));}ro=c.P-G.Ng*eps;T*=s.base;}}
      // see-through surfaces let shadow rays pass, so a diffuse bounce keeps its MIS weight across them
      if(P[G.mat*8u]<=0.){spec=true;}
      b++;}
    else{
      let p=c.P+G.Ng*eps;let pb=c.P-G.Ng*eps;
      let game=F.sel.y>0.;let split=game&&s.rough<.3&&s.transl<=0.;
      if(game){var sd=s;if(split){sd.spec=0.;sd.metal=0.;sd.base=s.base*(1.-s.metal)*(1.-lum(schl(f0of(s),max(dot(s.N,c.V),0.))));}
        if(b==0u){let n=u32(F.hr.x)*select(1u,2u,fresh);let r0=even(7u).x; // what has only just come into view gets more looks at the lamps
          for(var i=0u;i<n;i++){let l=pickCell(p,s.N,s.transl,(f32(i)+r0)/f32(n),even(i));if(lum(l.E)>0.&&dot(l.L,G.Ng)*dot(l.L,s.N)>0.){let f=evalB(sd,c.V,l.L);if(lum(f.rgb)>0.){Ld+=clampL(T*f.rgb*l.E/(l.pdf*f32(n))*shadow(select(pb,p,dot(l.L,G.Ng)>0.),l.L,l.d*.9995-eps),1u);}}}}
        else{let l=sampleCell(p,s.N,true,vec4f(s.transl));if(lum(l.E)>0.&&dot(l.L,G.Ng)*dot(l.L,s.N)>0.){let f=evalB(sd,c.V,l.L);if(lum(f.rgb)>0.){Lo+=clampL(T*f.rgb*l.E/l.pdf*shadow(select(pb,p,dot(l.L,G.Ng)>0.),l.L,l.d*.9995-eps),b);}}}
        if(F.sel.w>0.&&b<2u){let q=F.tp.xyz-xr*c.P-xt;let d2=dot(q,q);let D=sqrt(d2);let Lc=q/D;let k=dot(-Lc,F.td.xyz);let L=Lc*xr;if(k>F.tp.w&&dot(L,G.Ng)>0.){let a=smoothstep(F.tp.w,F.td.w,k);let ring=.72+.28*smoothstep(.55,1.,(k-F.tp.w)/(1.-F.tp.w));let f=evalB(sd,c.V,L);if(lum(f.rgb)>0.){let q=clampL(T*f.rgb*vec3f(1.,.965,.90)*F.sel.w*a*ring/(d2+.9)*torchVis(p,L,D*.999),max(b,1u));if(b==0u){Lt+=q;}else{Lo+=q;}}}}}
      else if(F.seed.w>0u){let l=sampleLight(p);if(lum(l.E)>0.){let f=evalB(s,c.V,l.L);if(lum(f.rgb)>0.){let o=select(pb,p,dot(l.L,G.Ng)>0.);if(dot(l.L,G.Ng)*dot(l.L,s.N)>0.){let w=select(l.pdf*l.pdf/(l.pdf*l.pdf+f.w*f.w),1.,l.delta);Lo+=clampL(T*f.rgb*l.E*w/l.pdf*shadow(o,l.L,l.d*.9995-eps),b);}}}}
      if(cw.sunc.w>0.){let l=sampleSun();let f=evalB(s,c.V,l);if(lum(f.rgb)>0.&&(b==0u||F.sel.y<=0.||rnd()<2.)&&dot(l,G.Ng)*dot(l,s.N)>0.){let o=select(pb,p,dot(l,G.Ng)>0.);let q=clampL(T*f.rgb*cw.sunc.rgb*cw.sunc.w*shadow(o,l,1e6),b);if(b==0u&&game){Ld+=q;}else{Lo+=q;}}}
      if(game&&s.transl>0.){Lo+=T*s.base*ambientAt(c.P)*mix(.24,1.2,c.uv.y)*(.65+.35*s.N.z);break;} // leaves: sky light by height on the blade instead of more bounces
      let nv=max(dot(s.N,c.V),1e-4);let ps=pSpec(s,nv);var L:vec3f;
      if(split&&rnd()<ps){let H=sampleH(s,c.V);L=reflect(-c.V,H);let gl=dot(L,G.Ng);if(gl<=0.){L=L-2.*gl*G.Ng;}let nl=max(dot(L,s.N),.02);T*=schl(f0of(s),max(dot(c.V,H),0.))*ggxG1(nl,max(pow(s.rough,4.),1.5e-6))/ps;spec=true;ro=p;rd=L;b++;continue;}
      if(split){if(b==0u){L=cosAt(s.N,even(9u));}else{L=cosHemi(s.N);}let gl=dot(L,G.Ng);if(gl<=0.){L=L-2.*gl*G.Ng;}T*=s.base*(1.-s.metal)*(1.-lum(schl(f0of(s),nv)))/(1.-ps);pdfB=1.;spec=false;lastP=c.P;ro=p;rd=L;b++;continue;}
      if(rnd()<ps){L=reflect(-c.V,sampleH(s,c.V));if(dot(L,s.N)<=0.){break;}}else{if(b==0u&&game){L=cosAt(s.N,even(9u));}else{L=cosHemi(s.N);}if(rnd()<s.transl){L=-L;}}
      let f=evalB(s,c.V,L);if(f.w<=1e-9){break;}if(dot(L,G.Ng)*dot(L,s.N)<=0.){break;}
      T*=f.rgb/f.w;pdfB=f.w;spec=false;lastP=c.P;ro=select(pb,p,dot(L,G.Ng)>0.);rd=L;b++;}
    if(b>3u){let q=clamp(max(T.x,max(T.y,T.z)),.03,.97);if(rnd()>q){break;}T/=q;}
  }
  if(any(Lo!=Lo)||any(abs(Lo)>vec3f(1e6))){Lo=vec3f(0.);}if(any(Ld!=Ld)||any(abs(Ld)>vec3f(1e6))){Ld=vec3f(0.);}
  sumO+=Lo;sumD+=Ld;sumT+=Lt;Lt=vec3f(0.);if(rep==0u&&game0&&fresh&&!lit&&mode==0u){more=select(3u,8u,hist);}rep++;if(rep>=more){break;}
  rs.w+=rep*7919u;rnd();again=rep;Lo=hazeL;Ld=vec3f(0.);T=hazeT;b=0u;ro=ro1;rd=rd1;wid=wid1;cw=F.worlds[wid];pdfB=0.;spec=true;lastP=ro;dist=skip;passes=0u;xr=mat3x3f(1.,0.,0.,0.,1.,0.,0.,0.,1.);xt=vec3f(0.);}
  Lo=sumO/f32(more);Ld=sumD/f32(more);Lt=sumT/f32(more);if(any(Lt!=Lt)||any(abs(Lt)>vec3f(1e6))){Lt=vec3f(0.);}
  if(any(Lo!=Lo)||any(abs(Lo)>vec3f(1e6))){Lo=vec3f(0.);}if(any(Ld!=Ld)||any(abs(Ld)>vec3f(1e6))){Ld=vec3f(0.);}
  Lo/=max(alb,vec3f(.02));Ld/=max(alb,vec3f(.02));Lt/=max(alb,vec3f(.02)); // light is remembered without the surface's own colour, so that colour stays as sharp as this frame saw it
  var o=Px(vec4f(Lo,select(f32(more),8.25,more==8u)),vec4f(alb,alpha),vec4f(N0,dep),vec4f(0.,select(obj,near,F.sel.y>0.),select(mid,0.,game0),0.),vec4f(Ld,0.),vec4f(Lt,0.));let l1=lum(Lo);o.aux.x=l1*l1;let l2=lum(Ld);o.dir.w=l2*l2;
  if(hist){var n=0.;var q:Px;q.col=vec4f(0.);q.alb=vec4f(0.);q.nd=vec4f(0.);q.aux=vec4f(0.);q.dir=vec4f(0.);q.tor=vec4f(0.);
    if(still&&F.sel.y<=0.){q=pxPrev[pi];n=q.col.w;}
    else{let pp=prevPixel(P0+moved);let v=vec2f(g)+jit-pp.xy*F.res.xy;if(game0){o.aux.z=select(1e4,v.x,pp.z>0.);o.aux.w=select(1e4,v.y,pp.z>0.);}var f=pp.xy*F.res.xy-jit;if(dot(v,v)<1e-4){f=vec2f(g);}let i0=vec2i(floor(f));let fr=f-floor(f);var ws=0.;
      if(pp.z>0.){let dp=length(P0+moved-F.pc[3].xyz);for(var k=0;k<4;k++){let o2=vec2i(k&1,k>>1u);let i=i0+o2;if(any(i<vec2i(0))||any(i>=vec2i(F.res.xy))){continue;}
        let r=pxPrev[u32(i.y)*W+u32(i.x)];let bgd=dep>1e8;let rn=vec3f(dot(F.hm[0].xyz,r.nd.xyz),dot(F.hm[1].xyz,r.nd.xyz),dot(F.hm[2].xyz,r.nd.xyz));if(!bgd&&(abs(r.nd.w-dp)>dp*select(.03,.2,grassy)+select(.01,.12,grassy)||dot(rn,N0)<select(select(.8,.5,isAct),-.2,grassy)*length(rn))){continue;}if(bgd&&r.nd.w<1e8){continue;}
        let w=mix(1.-fr.x,fr.x,f32(o2.x))*mix(1.-fr.y,fr.y,f32(o2.y));q.col+=r.col*w;q.alb+=r.alb*w;q.nd+=vec4f(rn,r.nd.w)*w;q.aux.x+=r.aux.x*w;q.aux.y+=r.aux.y*w;q.dir+=r.dir*w;q.tor+=r.tor*w;ws+=w;}}
      if(ws>.05){q.col/=ws;q.alb/=ws;q.nd/=ws;q.aux.x/=ws;q.aux.y/=ws;q.dir/=ws;q.tor/=ws;n=min(q.col.w,select(select(F.misc.w,min(F.misc.w,select(5.,3.,stut)),fast||stut),6.,lit));}
      else if(pp.z>0.){let i1=vec2i(floor(f+.5));let dp=length(P0+moved-F.pc[3].xyz);
        // was something nearer in front of this a moment ago, and did we step aside? then the finished picture must not remember that thing here (mark: 3)
        if(game0){let z1=pxPrev[u32(clamp(i1.y,0,i32(F.res.y)-1))*W+u32(clamp(i1.x,0,i32(F.res.x)-1))].nd.w;if(z1<dp&&length(F.c0[3].xyz-F.pc[3].xyz)*(1./max(z1,.05)-1./dp)*F.res.y>.35){o.alb.a=3.;}}
        if(dep<1e8){ // the frame before looked just past the edge: the same surface is next door
        for(var k=0;k<25;k++){let o2=vec2i(k%5-2,k/5-2);let i=i1+o2;if(any(i<vec2i(0))||any(i>=vec2i(F.res.xy))){continue;}let r=pxPrev[u32(i.y)*W+u32(i.x)];let rn=vec3f(dot(F.hm[0].xyz,r.nd.xyz),dot(F.hm[1].xyz,r.nd.xyz),dot(F.hm[2].xyz,r.nd.xyz));if(abs(r.nd.w-dp)>dp*.04+.02||dot(rn,N0)<.8*length(rn)){continue;}
          let w=exp(-f32(dot(o2,o2))*.7);q.col+=r.col*w;q.alb+=r.alb*w;q.nd+=vec4f(rn,r.nd.w)*w;q.aux.x+=r.aux.x*w;q.aux.y+=r.aux.y*w;q.dir+=r.dir*w;q.tor+=r.tor*w;ws+=w;}
        if(ws>0.){q.col/=ws;q.alb/=ws;q.nd/=ws;q.aux.x/=ws;q.aux.y/=ws;q.dir/=ws;q.tor/=ws;n=min(q.col.w,select(14.,5.,isAct||stut));}
        else if(!isAct&&dot(v,v)<.02){q=pxPrev[pi];q.nd=vec4f(N0,dep);n=min(q.col.w,4.);}}}}
    // The flashlight is worked out afresh every frame. The finished picture is told by how much the beam itself got brighter or darker here, so it can turn its memory
    // up or down with it. Only where a shadow has moved, or the light went on or off, must it forget. (Relief in the surface is no change: taking it for one made the picture boil)
    if(n>0.&&game0){let b1=F.sel.w*beam(F.tp.xyz,F.td.xyz,P0);let b0=F.tp0.w*beam(F.tp0.xyz,F.td0.xyz,P0+moved);let a=lum(o.tor.rgb);let c=lum(q.tor.rgb);let rest=lum(q.col.rgb)+lum(q.dir.rgb);var r=1.;var gone=0.;
      if(b1>0.&&b0>0.){let e=c*b1/b0;r=(e+rest)/(c+rest+1e-6);gone=smoothstep(.6,.9,abs(a-e)/(max(a,e)+rest*.5+1e-5));}else{gone=smoothstep(.02,.22,abs(a-c)/(max(a,c)*.6+rest+1e-5));}
      if(r<.3||r>3.){gone=1.;}o.tor.w=clamp(r,.3,3.)+8.*round(gone*16.);}
    if(n>0.){let mm=f32(more);let k=mm/(n+mm);o.col=vec4f(mix(q.col.rgb,o.col.rgb,k),n+mm);if(!game0){o.alb=mix(q.alb,o.alb,k);}o.nd=vec4f(mix(q.nd.xyz,o.nd.xyz,k),o.nd.w);if(still&&!game0){o.nd.w=select(mix(q.nd.w,o.nd.w,k),min(q.nd.w,o.nd.w),max(q.nd.w,o.nd.w)>1e8);if(q.aux.y>=0.){o.aux.y=q.aux.y;o.aux.z=q.aux.z;}}o.aux.x=mix(q.aux.x,o.aux.x,k);o.dir=mix(q.dir,o.dir,k);if(F.sel.y>0.){o.aux.y=mix(q.aux.y,o.aux.y,k);}}}
  px[pi]=o;}
`;
