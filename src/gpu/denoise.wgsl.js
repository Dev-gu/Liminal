// Edge-aware wavelet filter. It works on lighting with surface colour divided out, so textures stay sharp,
// and its strength follows the measured noise, so it fades away as samples add up.
export const DENOISE = /* wgsl */`
struct Px{col:vec4f,alb:vec4f,nd:vec4f,aux:vec4f,dir:vec4f,tor:vec4f}
struct D{res:vec2u,step:i32,stage:i32,k:vec4f} // k: strength, moving pictures, width of a pixel at 1 m, 1 for bounced light and 0 for lamp light
@group(0)@binding(0) var<uniform> D0:D;@group(0)@binding(1) var<storage,read> px:array<Px>;@group(0)@binding(2) var src:texture_2d<f32>;@group(0)@binding(3) var dst:texture_storage_2d<rgba32float,write>;@group(0)@binding(4) var src2:texture_2d<f32>;
fn lum(c:vec3f)->f32{return dot(c,vec3f(.2126,.7152,.0722));}
fn at(p:vec2i)->Px{return px[u32(p.y)*D0.res.x+u32(p.x)];}
@compute @workgroup_size(8,8) fn main(@builtin(global_invocation_id) g:vec3u){if(any(g.xy>=D0.res)){return;}let p=vec2i(g.xy);let hi=vec2i(D0.res)-1;let c=at(p);let A=max(c.alb.rgb,vec3f(.02));
  if(D0.stage==0||D0.stage==4){let dr=D0.stage==4; // the light comes without surface colour; estimate the variance of its mean
    let e=select(c.col.rgb,c.dir.rgb,dr);var m1=lum(e);var m2=select(c.aux.x,c.dir.w,dr);let n=c.col.w;var v=max(m2-m1*m1,0.)/max(n,1.);
    if(n<14.){var s1=0.;var s2=0.;var w=0.;for(var y=-2;y<=2;y++){for(var x=-2;x<=2;x++){let q=clamp(p+vec2i(x,y),vec2i(0),hi);let r=at(q);if(dot(r.nd.xyz,c.nd.xyz)<.8||abs(r.nd.w-c.nd.w)>c.nd.w*.05){continue;}let l=lum(select(r.col.rgb,r.dir.rgb,dr));s1+=l;s2+=l*l;w+=1.;}}if(w>0.){s1/=w;v=max(v,max(s2/w-s1*s1,0.)/max(n/8.25,1.));}}
    textureStore(dst,p,vec4f(e,v));return;}
  if(D0.stage==2){let e=textureLoad(src,p,0).rgb+textureLoad(src2,p,0).rgb+c.tor.rgb;textureStore(dst,p,vec4f(e*A,c.alb.a));return;}
  if(D0.stage==3){textureStore(dst,p,vec4f((c.col.rgb+c.dir.rgb+c.tor.rgb)*A,c.alb.a));return;}
  let e0=textureLoad(src,p,0);var vb=0.;var vw=0.;for(var y=-1;y<=1;y++){for(var x=-1;x<=1;x++){let w=exp(-f32(x*x+y*y)*.7);vb+=w*textureLoad(src,clamp(p+vec2i(x,y),vec2i(0),hi),0).w;vw+=w;}}
  let wide=D0.k.w>.5;let sl=D0.k.x*select(1.8,3.5,wide)*sqrt(max(vb/vw,0.))+1e-4;let reach=select(1e6,(.45/max(c.aux.y,.05))*(1.+6./max(c.col.w,1.)),wide);let pw=c.nd.w*D0.k.z*f32(D0.step);let l0=lum(e0.rgb);if(sl<l0*.004&&sl<.002){textureStore(dst,p,e0);return;}
  var s=e0.rgb;var v=e0.w;var w=1.;let kn=array<f32,2>(1.,.55);let bg=c.nd.w>1e8;let cn=normalize(c.nd.xyz+1e-6);
  for(var y=-1;y<=1;y++){for(var x=-1;x<=1;x++){if(x==0&&y==0){continue;}let q=p+vec2i(x,y)*D0.step;if(any(q<vec2i(0))||any(q>hi)){continue;}let ri=u32(q.y)*D0.res.x+u32(q.x);let rn=px[ri].nd;if((rn.w>1e8)!=bg){continue;}
    var k=kn[abs(x)]*kn[abs(y)];if(!bg){let dz=abs(rn.w-c.nd.w)/(c.nd.w*.012*f32(D0.step)*max(length(vec2f(f32(x),f32(y))),1.)+1e-3);k*=exp(-dz)*pow(max(dot(normalize(rn.xyz+1e-6),cn),0.),28.);}
    k*=exp(-pw*length(vec2f(f32(x),f32(y)))/reach);k*=exp(-length(px[ri].alb.rgb-c.alb.rgb)*1.6);let e=textureLoad(src,q,0);k*=exp(-abs(lum(e.rgb)-l0)/sl);s+=e.rgb*k;v+=e.w*k*k;w+=k;}}
  textureStore(dst,p,vec4f(s/w,v/(w*w)));}
`;
