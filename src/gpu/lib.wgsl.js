export const LIB = /* wgsl */`
const PI=3.14159265359;
fn lum(c:vec3f)->f32{return dot(c,vec3f(.2126,.7152,.0722));}
fn safeDiv(a:f32,b:f32)->f32{return select(a/b,0.,abs(b)<1e-12);}
fn sstep01(x:f32)->f32{let t=clamp(x,0.,1.);return t*t*(3.-2.*t);}
fn pcg3(v0:vec3u)->vec3u{var v=v0*1664525u+1013904223u;v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;v^=v>>vec3u(16u);v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;return v;}
fn h33(p:vec3f)->vec3f{return vec3f(pcg3(bitcast<vec3u>(vec3i(floor(p)))))*(1./4294967295.);}
fn h31(p:vec3f)->f32{return h33(p).x;}
fn h22(p:vec2f)->vec2f{return h33(vec3f(p,7.)).xy;}
fn h21(p:vec2f)->f32{return h33(vec3f(p,3.)).x;}
fn gn(i:vec3f,f:vec3f)->f32{return dot(h33(i)*2.-1.,f);}
fn perlin(p:vec3f)->f32{ // about -1..1
  let i=floor(p);let f=p-i;let u=f*f*f*(f*(f*6.-15.)+10.);
  var a=0.;for(var k=0u;k<8u;k++){let o=vec3f(f32(k&1u),f32((k>>1u)&1u),f32(k>>2u));let w=mix(1.-u,u,o);a+=w.x*w.y*w.z*gn(i+o,f-o);}
  return a*1.15;}
var<private> octCap:u32=9u; // light that has already bounced does not need the finest detail
fn fbmS(p0:vec3f,det:f32,rough:f32)->f32{var p=p0;var a=1.;var s=0.;var w=0.;let n=clamp(det,0.,8.);let k=min(u32(ceil(n))+1u,octCap);
  for(var i=0u;i<k;i++){let e=a*clamp(n+1.-f32(i),0.,1.);s+=e*perlin(p);w+=e;a*=rough;p=p*2.03+vec3f(13.7,5.1,9.2);}return s/max(w,1e-5);}
fn nFbm(p:vec3f,det:f32,rough:f32,dist:f32)->f32{var q=p;if(dist>0.){q+=dist*vec3f(perlin(p+7.1),perlin(p+31.7),perlin(p+53.3));}return clamp(.5+.6*fbmS(q,det,rough),0.,1.);}
fn nFbm3(p:vec3f,det:f32,rough:f32,dist:f32)->vec3f{return vec3f(nFbm(p,det,rough,dist),nFbm(p+vec3f(41.3,0.,17.),det,rough,dist),nFbm(p+vec3f(0.,73.1,29.),det,rough,dist));}
struct Vor{d:f32,e:f32,c:vec3f}
fn voronoi(p:vec3f,r:f32)->Vor{let i=floor(p);var a=1e9;var b=1e9;var id=vec3f(0.);
  for(var z=-1;z<=1;z++){for(var y=-1;y<=1;y++){for(var x=-1;x<=1;x++){let c=i+vec3f(f32(x),f32(y),f32(z));let q=c+mix(vec3f(.5),h33(c),r)-p;let d=dot(q,q);if(d<a){b=a;a=d;id=c;}else if(d<b){b=d;}}}}
  return Vor(sqrt(a),sqrt(b)-sqrt(a),h33(id+vec3f(91.)));}
struct Tile{m:f32,h:f32,r:f32,uv:vec2f}
fn tileTex(p:vec2f,s:vec2f,g:f32,bev:f32,off:f32,un:f32,foot:f32)->Tile{var q=p/s;let row=floor(q.y);q.x+=off*(row-2.*floor(row*.5));let id=floor(q);let f=q-id;let r=h33(vec3f(id,11.));
  let d=min(f,1.-f)*s-g*.5;let aa=max(foot*.5,1e-5);
  let k=max(bev,1e-5);let c=max(vec2f(k)-d,vec2f(0.));let e=k-length(c); // rounded distance from the tile edge
  let m=smoothstep(-aa,aa,e);let h=sqrt(clamp(1.-pow(1.-clamp(e/k,0.,1.),2.),0.,1.))*k;
  let tilt=dot((r.yz-.5),(f-.5)*s)*un*.06*m;return Tile(m,h+tilt+(r.x-.5)*un*.0006*m,r.x,f);}
fn sdSeg(p:vec2f,a:vec2f,b:vec2f)->f32{let q=p-a;let r=b-a;return length(q-r*clamp(dot(q,r)/dot(r,r),0.,1.));}
fn wallpaperarrows(p0:vec2f)->f32{ // columns of stacked chevrons with little tails, alternate columns shifted by half
  var p=p0;let col=floor(p.x);p.y+=.5*(col-2.*floor(col*.5));p.y*=.62;let f=fract(p);let x=abs(f.x-.5);var a=0.;
  for(var i=0;i<4;i++){let y=f.y-.2-f32(i)*.13;let w=.36-f32(i)*.055;let d=abs(y+x*.85);a=max(a,smoothstep(.034,.012,d)*step(x,w)*(.55+.45*step(.5,fract(x*17.+f32(i)*.5))));}
  a=max(a,smoothstep(.045,.02,x)*step(.62,f.y)*step(f.y,.86));let dm=abs(f.x-.5)+abs(f.y-.9)*1.1;a=max(a,smoothstep(.09,.06,dm));
  let e=min(f.x,1.-f.x);a=max(a,.35*smoothstep(.03,.012,e));return a*(.8+.35*h21(floor(p0*60.)));}
fn wallpaperdots(p:vec2f)->f32{let q=vec2f(p.x+.5*(floor(p.y)-2.*floor(floor(p.y)*.5)),p.y);let f=fract(q)-.5;let k=length(f);return smoothstep(.13,.07,k)+.4*smoothstep(.03,.01,abs(k-.21));}
fn wallpaperstripes(p:vec2f)->f32{let f=fract(p.x);return smoothstep(.02,.05,f)*smoothstep(.52,.48,f)*.6+.8*smoothstep(.02,.008,abs(f-.6))+.8*smoothstep(.02,.008,abs(f-.92));}
fn wallpaperdamask(p:vec2f)->f32{let q=vec2f(p.x+.5*(floor(p.y)-2.*floor(floor(p.y)*.5)),p.y);let f=fract(q)-.5;let a=atan2(f.y,abs(f.x)+1e-5);let r=length(f*vec2f(1.35,1.));let k=.26+.09*cos(a*6.)+.05*cos(a*14.);return smoothstep(.02,-.01,abs(r-k)-.022)+smoothstep(.02,0.,r-.1*(1.+.4*cos(a*8.)))+smoothstep(.02,0.,abs(r-k*.62)-.012);}
fn waterH(p:vec2f,t:f32,det:f32,seed:f32)->f32{var h=0.;var a=1.;var w=0.;
  for(var i=0;i<7;i++){let r=h33(vec3f(f32(i),seed,5.));let an=r.x*6.2832;let k=1.+f32(i)*.83;let d=vec2f(cos(an),sin(an));h+=a*sin(dot(p,d)*k+t*sqrt(k)*3.+r.y*6.28);w+=a;a*=.8;}
  h/=w;let q=vec3f(p*.9,t*.45);h+=.55*perlin(q+vec3f(perlin(q*1.3),perlin(q*1.3+9.),0.)*.7)+det*(.3*perlin(vec3f(p*2.7,t*.9+4.))+.13*perlin(vec3f(p*6.3,t*1.6+8.)));return h*.5+.5;}
fn checker(p:vec3f)->f32{let q=floor(p+1e-5);let s=q.x+q.y+q.z;return s-2.*floor(s*.5);}
fn rgb2hsv(c:vec3f)->vec3f{let K=vec4f(0.,-1./3.,2./3.,-1.);let p=mix(vec4f(c.bg,K.wz),vec4f(c.gb,K.xy),step(c.b,c.g));let q=mix(vec4f(p.xyw,c.r),vec4f(c.r,p.yzx),step(p.x,c.r));let d=q.x-min(q.w,q.y);return vec3f(abs(q.z+(q.w-q.y)/(6.*d+1e-10)),d/(q.x+1e-10),q.x);}
fn hsv2rgb(c:vec3f)->vec3f{let p=abs(fract(c.xxx+vec3f(1.,2./3.,1./3.))*6.-3.);return c.z*mix(vec3f(1.),clamp(p-1.,vec3f(0.),vec3f(1.)),c.y);}
fn hsvAdj(c:vec3f,h:f32,s:f32,v:f32)->vec3f{let k=rgb2hsv(max(c,vec3f(0.)));return hsv2rgb(vec3f(fract(k.x+h+.5),clamp(k.y*s,0.,1.),k.z*v));}
fn rotE(p0:vec3f,e:vec3f)->vec3f{var p=p0;let c=cos(e);let s=sin(e);p=vec3f(p.x,c.x*p.y-s.x*p.z,s.x*p.y+c.x*p.z);p=vec3f(c.y*p.x+s.y*p.z,p.y,-s.y*p.x+c.y*p.z);return vec3f(c.z*p.x-s.z*p.y,s.z*p.x+c.z*p.y,p.z);}
fn fresnelD(c:f32,ior:f32)->f32{let g2=ior*ior-1.+c*c;if(g2<0.){return 1.;}let g=sqrt(g2);let a=(g-c)/(g+c);let b=(c*(g+c)-1.)/(c*(g-c)+1.);return .5*a*a*(1.+b*b);}
`;
