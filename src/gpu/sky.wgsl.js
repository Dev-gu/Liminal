// Bakes atmosphere, volumetric clouds and an optional halo into a latitude/longitude map.
export const SKY = /* wgsl */`
struct S{sun:vec4f,/*dir, turbidity*/ a:vec4f,/*coverage,density,scale,height km*/ b:vec4f,/*tint rgb, saturation*/ c:vec4f,/*halo strength, halo radius deg, seed, softness*/ d:vec4f,/*mode, colour rgb*/ e:vec4f,/*halo dir, sunlight on clouds*/ row:vec4u}
@group(0)@binding(0) var<uniform> S0:S;@group(0)@binding(1) var out:texture_storage_2d<rgba16float,write>;
@group(0)@binding(2) var hdr:texture_2d<f32>;@group(0)@binding(3) var hs:sampler;
const RP=6360.;const RA=6420.;
fn sph(p:vec3f,d:vec3f,r:f32)->f32{let b=dot(p,d);let c=dot(p,p)-r*r;let q=b*b-c;return select(-b+sqrt(max(q,0.)),-1.,q<0.);}
fn odepth(p:vec3f,d:vec3f)->vec3f{let t=sph(p,d,RA);var o=vec3f(0.);let ds=t/8.;for(var i=0;i<8;i++){let h=length(p+d*(f32(i)+.5)*ds)-RP;o+=vec3f(exp(-h/8.),exp(-h/1.2),max(0.,1.-abs(h-25.)/15.))*ds;}return o;}
fn ext(o:vec3f)->vec3f{return vec3f(.0058,.0135,.0331)*o.x+vec3f(.0044)*S0.sun.w*o.y+vec3f(.00065,.00188,.000085)*o.z;}
fn atmo(d0:vec3f)->vec3f{var d=d0;d.z=max(d.z,.004);d=normalize(d);let p=vec3f(0.,0.,RP+.15);let t=sph(p,d,RA);let ds=t/24.;var o=vec3f(0.);var r=vec3f(0.);var m=vec3f(0.);
  for(var i=0;i<24;i++){let q=p+d*(f32(i)+.5)*ds;let h=length(q)-RP;let k=vec3f(exp(-h/8.),exp(-h/1.2),max(0.,1.-abs(h-25.)/15.))*ds;o+=k;let T=exp(-ext(o+odepth(q,S0.sun.xyz)));r+=T*k.x;m+=T*k.y;}
  let mu=dot(d,S0.sun.xyz);let pr=.0596831*(1.+mu*mu);let g=.78;let pm=.1193662*((1.-g*g)*(1.+mu*mu))/((2.+g*g)*pow(1.+g*g-2.*g*mu,1.5));
  let ms=vec3f(.0095,.0165,.0300)*(1.-exp(-o.x*.10))*5.*max(S0.sun.z+.1,.05); // stand-in for light scattered more than once
  return 20.*(r*vec3f(.0058,.0135,.0331)*pr+m*.004*S0.sun.w*pm)+ms*2.;}
fn billow(p:vec3f)->f32{let v=voronoi(p,1.);return 1.-v.d;}
fn cden(p:vec3f,hi:bool)->f32{ // p in km
  let base=S0.a.w;let h=(p.z-base)/1.1;if(h<0.||h>1.){return 0.;}
  let q=p*S0.a.z+vec3f(S0.c.z*7.13,S0.c.z*3.71,0.);var n=.5+.62*fbmS(q*vec3f(.42,.42,.55),2.,.5);
  let big=billow(q*.95+vec3f(0.,0.,5.))*.6+billow(q*2.1)*.4;n=mix(n,n*.45+big*.62,.7);
  let shape=smoothstep(0.,.08,h)*(1.-h*h);let th=mix(.86,.34,S0.a.x);var d=(n-th)*1.6-(1.-shape)*.42+.02;if(d<=0.){return 0.;}
  if(hi){d-=(1.-smoothstep(0.,.35,d))*(.10*(1.-billow(q*5.3))+.07*(1.-billow(q*11.7))+.05*(.5+.5*perlin(q*21.)));}
  return max(d,0.)*S0.a.y*mix(9.,3.,S0.c.w);}
fn hgp(c:f32,g:f32)->f32{return (1.-g*g)/(12.566*pow(1.+g*g-2.*g*c,1.5));}
fn clouds(d:vec3f,bg:vec3f,rn:f32)->vec3f{if(S0.a.x<=0.||d.z<.012){return bg;}
  // a curved shell, so clouds bunch up toward the horizon
  let R=6360.;let o=vec3f(0.,0.,R);let t0=sph(o,d,R+S0.a.w);let t1=min(sph(o,d,R+S0.a.w+1.1),t0+9.);if(t0>70.){return bg;}let n=72;let ds=(t1-t0)/f32(n);var T=1.;var L=vec3f(0.);let sd=S0.sun.xyz;let mu=dot(d,sd);let ph=mix(hgp(mu,.75),hgp(mu,-.15),.55)*12.566;
  let od=exp(-ext(odepth(vec3f(0.,0.,RP+1.5),sd)));let sunc=od*S0.e.w*3.4;let up=atmo(vec3f(0.,0.,1.));let amb=up*1.6+vec3f(.10,.11,.12)*S0.e.w*max(sd.z,.05);
  for(var i=0;i<n;i++){let t=t0+(f32(i)+rn)*ds;var p=o+d*t;p=vec3f(p.xy,length(p)-R);let den=cden(p,true);if(den<=.001){continue;}
    var s=0.;var st=.05;var q=p;for(var j=0;j<6;j++){q+=sd*st;s+=cden(q,j<3)*st;st*=1.6;}
    let hh=(p.z-S0.a.w)/1.1;var li=exp(-s*6.)*ph+.55*exp(-s*1.6)+.22*exp(-s*.5);li*=1.-.55*exp(-den*2.5*ds*30.);
    let src=sunc*li*.8+amb*(.35+.75*hh);let a=1.-exp(-den*6.*ds*2.2);L+=T*a*src;T*=1.-a;if(T<.01){break;}}
  let fade=smoothstep(70.,14.,t0);return mix(bg,L+bg*T,fade);}
fn hue(x:f32)->vec3f{return clamp(vec3f(1.5)-abs(4.*x-vec3f(3.,2.,1.)),vec3f(0.),vec3f(1.));}
@compute @workgroup_size(8,8) fn main(@builtin(global_invocation_id) g0:vec3u){let g=vec2u(g0.x,g0.y+S0.row.x);let sz=textureDimensions(out);if(g.y>=sz.y||g.y>=S0.row.x+S0.row.y){return;}
  let uv=(vec2f(g)+.5)/vec2f(sz);let ph=(uv.x-.5)*2.*PI;let th=uv.y*PI;let d=vec3f(sin(th)*cos(ph),sin(th)*sin(ph),cos(th));var c:vec3f;
  if(S0.d.x<.5){c=S0.d.yzw;}
  else if(S0.d.x>1.5){c=textureSampleLevel(hdr,hs,uv,0.).rgb;}
  else{c=atmo(d);let rn=h33(vec3f(vec2f(g),1.)).x;
    if(d.z<0.){c=mix(c,c*vec3f(.35,.36,.3),smoothstep(0.,-.05,d.z));}
    // thin high cloud
    if(d.z>.02&&S0.a.x>0.){let q=d.xy/(d.z+.12)*1.1;let w=fbmS(vec3f(q.x*.7+S0.c.z,q.y*2.6,S0.c.z)+perlin(vec3f(q*1.3,2.))*.7,5.,.55);c=mix(c,vec3f(1.05,1.06,1.1)*max(lum(c)*1.6,.45*S0.e.w*max(S0.sun.z,.1)),smoothstep(.05,.75,w)*.42*smoothstep(.02,.2,d.z)*S0.a.x);}
    c=clouds(d,c,rn);
    c=max(mix(vec3f(lum(c)),c,S0.b.w),vec3f(0.))*S0.b.rgb;}
  if(S0.c.x>0.){let a=degrees(acos(clamp(dot(d,S0.e.xyz),-1.,1.)));let x=(a-S0.c.y)/9.;let r=hue(clamp(x*.5+.5,0.,1.))*exp(-x*x*1.6);c+=(r*vec3f(1.,.85,1.15)+.12*exp(-abs(x)*.7))*S0.c.x*.32*max(lum(c),.05)*2.;}
  textureStore(out,g,vec4f(min(c,vec3f(500.)),1.));}
`;
