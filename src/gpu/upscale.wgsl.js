// Builds the full-resolution picture. Every frame looks through a slightly different point of each traced pixel, and this pass
// gathers those looks over time on a finer grid, so far stripes and thin edges end up as sharp as the screen can show them.
export const UPSCALE = /* wgsl */`
struct Px{col:vec4f,alb:vec4f,nd:vec4f,aux:vec4f,dir:vec4f,tor:vec4f}
struct D{a:vec4f,b:vec4f,c:vec4f} // traced size, picture size | where in its pixel this frame looked, 1 to start over, exposure | most looks kept: still, moving; the exposure the old picture was stored with, 1 when the flashlight has just gone on or off
@group(0)@binding(0) var<uniform> D0:D;@group(0)@binding(1) var<storage,read> px:array<Px>;@group(0)@binding(2) var src:texture_2d<f32>;@group(0)@binding(3) var old:texture_2d<f32>;@group(0)@binding(4) var smp:sampler;
@group(0)@binding(5) var dst:texture_storage_2d<rgba32float,write>;@group(0)@binding(6) var keep:texture_storage_2d<rgba16float,write>;
fn lum(c:vec3f)->f32{return dot(c,vec3f(.25,.5,.25));}
fn tm(c:vec3f)->vec3f{let x=max(c,vec3f(0.))*D0.b.w;return x/(1.+max(x.x,max(x.y,x.z)));}
fn un(c:vec3f)->vec3f{return c/(max(1.-max(c.x,max(c.y,c.z)),.0015)*D0.b.w);}
fn old2(c:vec3f)->vec3f{return c/(max(1.-max(c.x,max(c.y,c.z)),.0015)*D0.c.z);} // the eye may have adjusted since
fn yc(c:vec3f)->vec3f{return vec3f(dot(c,vec3f(.25,.5,.25)),c.x*.5-c.z*.5,-c.x*.25+c.y*.5-c.z*.25);}
fn cy(c:vec3f)->vec3f{let t=c.x-c.z;return vec3f(t+c.y,c.x+c.z,t-c.y);}
// smooth reading of the old picture that keeps its sharpness when it moves by a part of a pixel
fn cubic(uv:vec2f)->vec4f{let R=D0.a.zw;let p=uv*R;let c=floor(p-.5)+.5;let f=p-c;let w0=f*(-.5+f*(1.-.5*f));let w1=1.+f*f*(-2.5+1.5*f);let w2=f*(.5+f*(2.-1.5*f));let w3=f*f*(-.5+.5*f);let wm=w1+w2;let a=(c-1.)/R;let b=(c+w2/wm)/R;let d=(c+2.)/R;
  var s=vec4f(0.);var w=0.;let k=array<vec3f,5>(vec3f(b.x,a.y,wm.x*w0.y),vec3f(a.x,b.y,w0.x*wm.y),vec3f(b,wm.x*wm.y),vec3f(d.x,b.y,w3.x*wm.y),vec3f(b.x,d.y,wm.x*w3.y));
  for(var i=0;i<5;i++){s+=textureSampleLevel(old,smp,k[i].xy,0.)*k[i].z;w+=k[i].z;}return s/w;}
@compute @workgroup_size(8,8) fn main(@builtin(global_invocation_id) g:vec3u){let R=D0.a.zw;if(f32(g.x)>=R.x||f32(g.y)>=R.y){return;}
  let I=vec2i(D0.a.xy);let uv=(vec2f(g.xy)+.5)/R;let at=uv*D0.a.xy;let up=R.y/D0.a.y;let q=at-D0.b.xy;let i0=vec2i(floor(q+.5));
  var s=vec3f(0.);var w=0.;var m1=vec3f(0.);var m2=vec3f(0.);var lo=vec3f(1e9);var hi=vec3f(-1e9);var best=0.;var near=1e30;var mv=vec2f(0.);var n=0.;var seen=9.;var C9:array<vec3f,9>;var veil=0.;var lit=D0.c.w;var gain=1.;var mlo=vec2f(1e9);var mhi=vec2f(-1e9);
  for(var y=-1;y<=1;y++){for(var x=-1;x<=1;x++){let i=clamp(i0+vec2i(x,y),vec2i(0),I-1);let c=yc(tm(textureLoad(src,i,0).rgb));let d=(vec2f(i0+vec2i(x,y))-q);let r2=dot(d,d);let k=exp(-2.4*r2*mix(1.,up,.35));C9[(y+1)*3+x+1]=c;s+=c*k;w+=k;best=max(best,exp(-2.6*r2*up*up));m1+=c;m2+=c*c;n+=1.;lo=min(lo,c);hi=max(hi,c);
    let P=&px[u32(i.y)*u32(I.x)+u32(i.x)];if(r2<.6&&(*P).alb.a>2.){veil=1.;}lit=max(lit,floor((*P).tor.w/8.)/16.*step(r2,2.));if(r2<.6){let r=(*P).tor.w-8.*floor((*P).tor.w/8.);if(r>0.){gain=r;}}let z=(*P).nd.w;mlo=min(mlo,(*P).aux.zw);mhi=max(mhi,(*P).aux.zw);if(z<near&&r2<2.){near=z;mv=(*P).aux.zw;}if(r2<.8){let c8=(*P).col.w;if(c8<2.5||abs(c8-8.25)<.01||abs(c8-9.25)<.01){seen=0.;} /* 8.25: first seen in this frame, see trace.wgsl.js */ }}}
  var now=s/w;m1/=n;m2/=n;let sd=sqrt(max(m2-m1*m1,vec3f(0.)));
  let was=uv-mv/D0.a.xy;let speed=length(mv);var N=0.;
  // Parts that have only just come into view have no past to smooth them, so there the picture is read along its edges instead of across them
  { let gx=C9[2].x+2.*C9[5].x+C9[8].x-C9[0].x-2.*C9[3].x-C9[6].x;let gy=C9[6].x+2.*C9[7].x+C9[8].x-C9[0].x-2.*C9[1].x-C9[2].x;let gl=length(vec2f(gx,gy));let thin=select(.45,1.,seen<1.||D0.b.z>.5)*smoothstep(.02,2.,speed+D0.b.z*4.);
    if(gl>.03&&thin>0.){let e=vec2f(-gy,gx)/gl;var s2=vec3f(0.);var w2=0.;for(var y=-1;y<=1;y++){for(var x=-1;x<=1;x++){let d=vec2f(i0+vec2i(x,y))-q;let u=dot(d,e);let v=d.x*e.y-d.y*e.x;let k=exp(-.75*u*u-3.4*v*v);s2+=C9[(y+1)*3+x+1]*k;w2+=k;}}now=mix(now,s2/w2,thin*smoothstep(.03,.12,gl));} }
  var o=now;
  if(D0.b.z<.5&&speed<200.&&all(was>=vec2f(0.))&&all(was<=vec2f(1.))){var h:vec4f;if(speed<.02){h=textureLoad(old,vec2i(g.xy),0);}else{h=cubic(was);h.w=textureSampleLevel(old,smp,was,0.).w;}
    // what the neighbourhood shows now limits what may be remembered: loosely while nothing moves, tightly in motion
    let a=max(smoothstep(.02,1.5,speed),lit);let g0=mix(3.2,1.35,a);let c0=mix((lo+hi)*.5,m1,a);var e=max(mix((hi-lo)*.75,sd*g0,a),vec3f(mix(.11,.045,a),vec2f(mix(.03,.008,a)))*(1.-.9*lit));if(a>0.&&seen<1.){e=max((hi-lo)*.5,vec3f(.004));}let H=yc(tm(old2(clamp(h.rgb,vec3f(0.),vec3f(1.)))*gain));let v=(H-c0)/e;let k=max(abs(v.x),max(abs(v.y),abs(v.z)));let C=select(H,c0+(H-c0)/k,k>1.);
    N=min(h.w,mix(D0.c.x,D0.c.y,a))*select(1.,.25,a>0.&&seen<1.)*mix(1.,.55,clamp((k-1.)*.6,0.,1.))*(1.-veil)*(1.-.75*lit);let b=clamp((best+.03)/(N+best+.03),0.,1.);o=mix(C,now,b);}
  // Where something near slides over something far, this point holds a bit of both. It is forgotten at once, or every step round a corner would leave a line behind
  let apart=smoothstep(.12,.6,length(mhi-mlo)-.02*speed);
  N=min(N+best+.03,mix(D0.c.x,.06,apart));let rgb=clamp(cy(o),vec3f(0.),vec3f(1.));textureStore(keep,g.xy,vec4f(rgb,N));
  let v=clamp(mv*up,vec2f(-500.),vec2f(500.));let c=floor(v*4.+2048.5);textureStore(dst,g.xy,vec4f(un(rgb),c.x*4096.+c.y));}
`;
