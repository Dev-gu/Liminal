// Compositor: every node is a small fullscreen shader. Colour stays scene-linear until a node needs a finished picture (grain),
// at which point the camera's view transform is applied automatically.
const f=(n,def,min=0,max=1)=>({n,t:'f',def,min,max}), c=(n,def=[1,1,1])=>({n,t:'c',def}), im=n=>({n,t:'i'}), oi=n=>({n,t:'i'});
export const COMP_NODES = {
  render:{label:'Render Layers',cat:'Input',in:[],out:[oi('Image'),oi('Depth')]},
  footage:{label:'Footage',cat:'Input',in:[],out:[oi('Image')],prop:{fit:['cover','contain','stretch']}},
  imagein:{label:'Image',cat:'Input',in:[],out:[oi('Image')],prop:{image:'image'}},
  exposure:{label:'Exposure',cat:'Color',in:[im('Image'),f('Stops',0,-8,8)],out:[oi('Image')],fs:'return vec4f(A.rgb*exp2(p(0)),A.a);'},
  grade:{label:'Color Balance',cat:'Color',in:[im('Image'),f('Temperature',0,-1,1),f('Tint',0,-1,1),f('Saturation',1,0,2),f('Contrast',1,.5,2),c('Lift',[0,0,0]),c('Gamma'),c('Gain')],out:[oi('Image')],
    fs:'var x=A.rgb*vec3f(1.+.35*p(0),1.-.18*p(1),1.-.35*p(0));x=mix(vec3f(lum(x)),x,p(2));x=.18*pow(max(x,vec3f(0.))/.18,vec3f(p(3)));x=pow(max(x*p3(10)+p3(4)*.2,vec3f(0.)),1./max(p3(7),vec3f(.05)));return vec4f(x,A.a);'},
  bloom:{label:'Glare / Bloom',cat:'Filter',in:[im('Image'),f('Strength',.08),f('Threshold',0,0,10),f('Size',.7)],out:[oi('Image')],custom:'bloom'},
  lens:{label:'Lens Distortion',cat:'Filter',in:[im('Image'),f('Distortion',.03,-.5,.5),f('Dispersion',.01,0,.2)],out:[oi('Image')],
    fs:'let q=(uv-.5)*vec2f(res.x/res.y,1.);let r2=dot(q,q);let k=p(0);let z=1.+k*r2;let e=p(1)*r2;let u=(uv-.5)/(1.+max(k+p(1),0.)*.25*(1.+res.x*res.x/(res.y*res.y)));let a=smp0(u*(z+e)+.5);let b=smp0(u*z+.5);let d=smp0(u*(z-e)+.5);return vec4f(a.r,b.g,d.b,b.a);'},
  vignette:{label:'Vignette',cat:'Filter',in:[im('Image'),f('Amount',.35),f('Softness',.6)],out:[oi('Image')],fs:'let q=(uv-.5)*vec2f(res.x/res.y,1.)/length(vec2f(res.x/res.y,1.))*2.;let vg=1.-p(0)*smoothstep(1.-p(1),1.1,length(q));return vec4f(A.rgb*vg,A.a);'},
  blur:{label:'Blur',cat:'Filter',in:[im('Image'),f('Radius',4,0,60)],out:[oi('Image')],fs:'var s=vec4f(0.);var w=0.;for(var i=0;i<48;i++){let r=sqrt((f32(i)+.5)/48.);let a=f32(i)*2.39996;let k=exp(-2.*r*r);s+=k*smp0(uv+vec2f(cos(a),sin(a))*r*p(0)*res.y/1080./res);w+=k;}return s/w;'},
  aa:{label:'Smooth Edges',cat:'Filter',in:[im('Image')],out:[oi('Image')],fs:'let e=1./res;let k=exp2(u.view.x);let L=vec4f(aal(smp0(uv+vec2f(-e.x,-e.y)).rgb*k),aal(smp0(uv+vec2f(e.x,-e.y)).rgb*k),aal(smp0(uv+vec2f(-e.x,e.y)).rgb*k),aal(smp0(uv+e).rgb*k));let m=aal(A.rgb*k);let lo=min(m,min(min(L.x,L.y),min(L.z,L.w)));let hi=max(m,max(max(L.x,L.y),max(L.z,L.w)));if(hi-lo<max(.02,hi*.09)){return A;}var d=vec2f(-((L.x+L.y)-(L.z+L.w)),(L.x+L.z)-(L.y+L.w));let r=max((L.x+L.y+L.z+L.w)*.03,.004);d=clamp(d/(min(abs(d.x),abs(d.y))+r),vec2f(-8.),vec2f(8.))*e;let a=aat((smp0(uv-d*.1667).rgb*k+smp0(uv+d*.1667).rgb*k)*.5);let b=a*.5+.25*(aat(smp0(uv-d*.5).rgb*k)+aat(smp0(uv+d*.5).rgb*k));let q=lum(b);let o=select(b,a,q<lo||q>hi);return vec4f(o/max(vec3f(1.)-o,vec3f(.002))/k,A.a);'},
  sharpen:{label:'Sharpen',cat:'Filter',in:[im('Image'),f('Amount',.3,0,2)],out:[oi('Image')],fs:'let e=1./res;let l=smp0(uv-vec2f(e.x,0.)).rgb;let r=smp0(uv+vec2f(e.x,0.)).rgb;let u=smp0(uv-vec2f(0.,e.y)).rgb;let d=smp0(uv+vec2f(0.,e.y)).rgb;let k=vec3f(1.);let T=A.rgb/(A.rgb+k);let b=(l/(l+k)+r/(r+k)+u/(u+k)+d/(d+k))*.25;let lo=min(A.rgb,min(min(l,r),min(u,d)));let hi=max(A.rgb,max(max(l,r),max(u,d)));let s=clamp(T+(T-b)*p(0),vec3f(0.),vec3f(.999));return vec4f(clamp(s/(1.-s),lo,hi),A.a);' /* never darker or brighter than what is next to it, so bright lamps get no black specks round them */},
  mist:{label:'Depth Mist',cat:'Filter',in:[im('Image'),im('Depth'),c('Color',[.7,.75,.8]),f('Start',5,0,200),f('End',80,0,1000),f('Amount',.5)],out:[oi('Image')],fs:'let d=smp1(uv).r;return vec4f(mix(A.rgb,p3(0),smoothstep(p(3),p(4),d)*p(5)),A.a);'},
  mix:{label:'Mix',cat:'Color',in:[im('A'),im('B'),f('Fac',.5)],out:[oi('Image')],prop:{mode:['mix','add','multiply','screen']},fs:'let B=smp1(uv);var x=B.rgb;if(mode==1u){x=A.rgb+B.rgb;}if(mode==2u){x=A.rgb*B.rgb;}if(mode==3u){x=1.-(1.-A.rgb)*(1.-B.rgb);}return vec4f(mix(A.rgb,x,p(0)),A.a);'},
  over:{label:'Alpha Over',cat:'Color',in:[im('Background'),im('Foreground')],out:[oi('Image')],fs:'let B=smp1(uv);return vec4f(A.rgb*(1.-B.a)+B.rgb*B.a,1.);'},
  grain:{label:'Film Grain',cat:'Effects',display:true,in:[im('Image'),f('Amount',.12),f('Size',1.6,1,6)],out:[oi('Image')],fs:'let q=uv*res/p(1);let n=vec3f(vn(vec3f(q,frame)),vn(vec3f(q+99.,frame)),vn(vec3f(q+57.,frame)));let l=lum(A.rgb);return vec4f(A.rgb+(mix(vec3f(n.x),n,.35)-.5)*p(0)*(1.2-l)*.9,A.a);'},
  motion:{label:'Motion Blur',cat:'Filter',in:[im('Image'),f('Shutter',.5,0,1)],out:[oi('Image')], // the render's alpha holds how far each pixel moved
    fs:'let R=vec2f(textureDimensions(t0));let at=vec2i(uv*R);let vel=mv(at,vec2i(R));var best=vel;for(var i=0;i<8;i++){let a=f32(i)*.7854;let v=mv(at+vec2i(vec2f(cos(a),sin(a))*(4.+f32(i%3)*6.)),vec2i(R));if(dot(v,v)>dot(best,best)*1.4){best=v;}}let d=best*p(0)/R;let L=length(best)*p(0);if(L<.6){return vec4f(A.rgb,1.);}let n=i32(clamp(L*1.1,6.,28.));let j=.5;var c=vec3f(0.);var w=0.;for(var i=0;i<n;i++){let t=(f32(i)+j)/f32(n)-.5;let q=uv+d*t;let g=textureLoad(t0,clamp(vec2i(q*R),vec2i(0),vec2i(R)-1),0).rgb;let k=1./(1.+lum(g)*.02);c+=g*k;w+=k;}return vec4f(c/w,1.);'},
  crt:{label:'CRT Screen',cat:'Effects',display:true,in:[im('Image'),f('Curve',.12),f('Scanlines',.35),f('Mask',.25),f('Glow',.3)],out:[oi('Image')],fs:'var q=uv*2.-1.;q*=1.+p(0)*vec2f(q.y*q.y,q.x*q.x)*.6;let u=q*.5+.5;if(any(u<vec2f(0.))||any(u>vec2f(1.))){return vec4f(0.,0.,0.,1.);}var x=smp0(u).rgb;var g=vec3f(0.);for(var i=0;i<12;i++){let a=f32(i)*2.4;let r=sqrt(f32(i)+.5)*.004;g+=smp0(u+vec2f(cos(a),sin(a)*res.x/res.y)*r).rgb/12.;}x+=g*p(3)*.5;let s=.5+.5*cos(u.y*480.*6.2832);x*=1.-p(1)*s*(1.-.5*lum(x));let m=u32(uv.x*res.x)%3u;x*=mix(vec3f(1.),vec3f(select(.6,1.5,m==0u),select(.6,1.5,m==1u),select(.6,1.5,m==2u)),p(2));let e=smoothstep(vec2f(0.),vec2f(.012),u)*smoothstep(vec2f(0.),vec2f(.012),1.-u);return vec4f(x*e.x*e.y,1.);'},
  composite:{label:'Composite',cat:'Output',in:[im('Image')],out:[]},
};
const HEAD = /* wgsl */`
struct U{res:vec2f,time:f32,frame:f32,p:array<vec4f,8>,view:vec4f,mode:vec4u}
@group(0)@binding(0) var<uniform> u:U;@group(0)@binding(1) var s:sampler;@group(0)@binding(2) var t0:texture_2d<f32>;@group(0)@binding(3) var t1:texture_2d<f32>;@group(0)@binding(4) var t2:texture_2d<f32>;
fn p(i:u32)->f32{return u.p[i/4u][i%4u];}fn p3(i:u32)->vec3f{return vec3f(p(i),p(i+1u),p(i+2u));}
fn lum(c:vec3f)->f32{return dot(c,vec3f(.2126,.7152,.0722));}
fn aat(c:vec3f)->vec3f{return c/(1.+c);}fn aal(c:vec3f)->f32{return lum(aat(c));}
fn smp0(q:vec2f)->vec4f{return textureSampleLevel(t0,s,q,0.);}fn smp1(q:vec2f)->vec4f{return textureSampleLevel(t1,s,q,0.);}fn smp2(q:vec2f)->vec4f{return textureSampleLevel(t2,s,q,0.);}
fn pcg3(v0:vec3u)->vec3u{var v=v0*1664525u+1013904223u;v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;v^=v>>vec3u(16u);v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;return v;}
fn h(p:vec3f)->f32{return f32(pcg3(bitcast<vec3u>(vec3i(floor(p)))).x>>8u)/16777216.;}
fn vn(p:vec3f)->f32{let i=floor(p.xy);let f=p.xy-i;let w=f*f*(3.-2.*f);return mix(mix(h(vec3f(i,p.z)),h(vec3f(i+vec2f(1.,0.),p.z)),w.x),mix(h(vec3f(i+vec2f(0.,1.),p.z)),h(vec3f(i+1.,p.z)),w.x),w.y);}
fn mv(q:vec2i,R:vec2i)->vec2f{let e=textureLoad(t0,clamp(q,vec2i(0),R-1),0).a;if(e<1.){return vec2f(0.);}let x=floor(e/4096.);return vec2f(x-2048.,e-x*4096.-2048.)/4.;}
fn n1(x:f32,s:f32)->f32{let i=floor(x);let f=x-i;return mix(h(vec3f(i,s,1.)),h(vec3f(i+1.,s,1.)),f*f*(3.-2.*f));}
struct VO{@builtin(position) q:vec4f,@location(0) uv:vec2f}
@vertex fn vs(@builtin(vertex_index) i:u32)->VO{let q=vec2f(f32((i<<1u)&2u),f32(i&2u));return VO(vec4f(q*2.-1.,0.,1.),vec2f(q.x,1.-q.y));}
`;
const wrap=b=>HEAD+`@fragment fn fs(v:VO)->@location(0) vec4f{let uv=v.uv;let res=u.res;let time=u.time;let frame=u.frame;let mode=u.mode.x;let A=smp0(uv);${b}}`;
// Scene-linear to display. 0 standard, 1 filmic (soft shoulder), 2 AgX-like (highlights lose colour the way film does).
export const VIEW_FN = /* wgsl */`
fn oetf(c:vec3f)->vec3f{let x=clamp(c,vec3f(0.),vec3f(1.));return select(1.055*pow(x,vec3f(1./2.4))-.055,x*12.92,x<=vec3f(.0031308));}
fn agx(c0:vec3f)->vec3f{let mi=mat3x3f(vec3f(.8424,.0423,.0424),vec3f(.0784,.8785,.0784),vec3f(.0792,.0791,.8791));let mo=mat3x3f(vec3f(1.1969,-.0529,-.0530),vec3f(-.0980,1.1519,-.0980),vec3f(-.0990,-.0990,1.1511));
  var x=mi*max(c0,vec3f(1e-10));x=clamp((log2(max(x,vec3f(1e-10)))+12.47393)/16.5,vec3f(0.),vec3f(1.));let x2=x*x;let x4=x2*x2;x=15.5*x4*x2-40.14*x4*x+31.96*x4-6.868*x2*x+.4298*x2+.1191*x-.00232;
  let l=lum(x);x=l+(pow(max(x,vec3f(0.)),vec3f(1.12))-l)*1.18;return clamp(mo*x,vec3f(0.),vec3f(1.));}
fn view(c:vec3f,ev:f32,m:f32)->vec3f{let x=c*exp2(ev);if(m<.5){return oetf(x);}if(m<1.5){let y=x*.8;return oetf((y*(2.51*y+.03))/(y*(2.43*y+.59)+.14));}return agx(x);}
`;
export class Compositor {
  constructor(r){ this.r=r; this.dev=r.dev; this.pipes=new Map(); this.state=new Map(); this.pool=[]; this.samp=this.dev.createSampler({magFilter:'linear',minFilter:'linear'});
    this.layout=this.dev.createBindGroupLayout({entries:[{binding:0,visibility:3,buffer:{type:'uniform',hasDynamicOffset:true}},{binding:1,visibility:2,sampler:{}},...[2,3,4].map(binding=>({binding,visibility:2,texture:{}}))]});
    this.ub=this.dev.createBuffer({size:256*128,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST}); this.black=this.tex(1,1); }
  tex(w,h,format='rgba16float',extra=0){ return this.dev.createTexture({size:[w,h],format,usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.TEXTURE_BINDING|GPUTextureUsage.COPY_SRC|GPUTextureUsage.COPY_DST|extra}); }
  take(w,h){ const i=this.pool.findIndex(t=>t.width===w&&t.height===h&&!t.busy); let t=i>=0?this.pool[i]:null; if(!t){t=this.tex(w,h);this.pool.push(t)} t.busy=true; t.used=this.tick; return t; }
  pipe(code,format='rgba16float',blend){ const k=code+format+(blend?'b':''); let p=this.pipes.get(k); if(!p){const m=this.dev.createShaderModule({code});p=this.dev.createRenderPipeline({layout:this.dev.createPipelineLayout({bindGroupLayouts:[this.layout]}),vertex:{module:m,entryPoint:'vs'},fragment:{module:m,entryPoint:'fs',targets:[{format,blend}]},primitive:{topology:'triangle-list'}});this.pipes.set(k,p)} return p; }
  pass(enc,code,target,tex,params=[],mode=[0,0]){ const o=(this.n++)*256; if(this.n>127)throw Error('Too many compositor passes'); const d=new ArrayBuffer(176),F=new Float32Array(d),I=new Uint32Array(d); F.set([target.width,target.height,this.time,this.frame]); F.set(params.slice(0,32),4); F.set([this.view.ev,this.view.mode],36); I.set(mode,40);
    this.dev.queue.writeBuffer(this.ub,o,d); const bg=this.dev.createBindGroup({layout:this.layout,entries:[{binding:0,resource:{buffer:this.ub,size:176}},{binding:1,resource:this.samp},...[0,1,2].map(i=>({binding:2+i,resource:(tex[i]||this.black).createView()}))]});
    const p=enc.beginRenderPass({colorAttachments:[{view:target.createView(),loadOp:'clear',storeOp:'store'}]}); p.setPipeline(this.pipe(code,target.format)); p.setBindGroup(0,bg,[o]); p.draw(3); p.end(); }
  // Runs the graph. inputs: {render, depth, footage, images}. Returns a display-ready texture.
  run(enc,graph,inputs,w,h,{time,frame,ev,view,advance=true}){ this.n=0; this.tick=(this.tick||0)+1; this.time=time; this.frame=frame; this.view={ev,mode:view}; for(const t of this.pool)t.busy=false; for(let i=this.pool.length-1;i>=0;i--)if(this.pool[i].used<this.tick-8){this.pool[i].destroy();this.pool.splice(i,1)}
    this.advance=advance; const memo=new Map(), by=new Map(graph.nodes.map(n=>[n.id,n])); let depth=0;
    const src=(node,name)=>{const l=graph.links.find(l=>l.to[0]===node.id&&l.to[1]===name);if(!l||!by.has(l.from[0]))return null;return ev1(by.get(l.from[0]),l.from[1])};
    const toDisp=x=>{ if(!x)return{t:this.black,disp:true}; if(x.disp)return x; const t=this.take(w,h); this.pass(enc,VIEWCODE,t,[x.t]); return{t,disp:true}; };
    const ev1=(n,out)=>{ const key=n.id+'|'+out; if(memo.has(key))return memo.get(key); if(depth++>60)return null; const d=COMP_NODES[n.type]; let r=null;
      if(n.type==='render')r={t:out==='Depth'?inputs.depth:inputs.render,disp:false}; else if(n.type==='footage'){ if(inputs.footage){const t=this.take(w,h),a=inputs.footage.width/inputs.footage.height;this.pass(enc,FOOT,t,[inputs.footage],[a],[{cover:0,contain:1,stretch:2}[n.prop?.fit]||0,0]);r={t,disp:false}} } else if(n.type==='imagein'){const t0=inputs.images?.(n.prop?.image);if(t0){const t=this.take(w,h);this.pass(enc,FOOT,t,[t0],[t0.width/t0.height]);r={t,disp:false}}}
      else if(d&&d.out.length){ if(n.mute)r=src(n,d.in.find(i=>i.t==='i').n); else { let ins=d.in.filter(i=>i.t==='i').map(i=>src(n,i.n)); if(!ins[0]&&!ins[1])r=null; else { if(d.display||(ins.some(i=>i?.disp)&&ins.some(i=>i&&!i.disp)))ins=ins.map(i=>i&&toDisp(i)); const disp=!!ins.find(i=>i)?.disp;
          const ps=d.in.filter(i=>i.t!=='i').flatMap(i=>{const v=n.in?.[i.n]??i.def;return i.t==='c'?v:[v]}); const T=ins.map(i=>i?.t);
          if(d.custom)r={t:this[d.custom](enc,n,T[0]||this.black,ps,w,h),disp}; else {const t=this.take(w,h);this.pass(enc,wrap(d.fs),t,T,ps,[Math.max(0,(d.prop?.mode||[]).indexOf(n.prop?.mode)),0]);r={t,disp}} } } }
      depth--; memo.set(key,r); return r; };
    const o=graph.nodes.find(n=>n.type==='composite'); return toDisp(o&&src(o,'Image')).t; }
  bloom(enc,n,src,p,w,h){ const lv=[]; let a=src,W=w,H=h; for(let i=0;i<7&&Math.min(W,H)>8;i++){W=Math.max(1,W>>1);H=Math.max(1,H>>1);const t=this.take(W,H);this.pass(enc,BDOWN,t,[a],[p[1]],[i?0:1,0]);lv.push(t);a=t}
    let up=lv[lv.length-1]; for(let i=lv.length-2;i>=0;i--){const t=this.take(lv[i].width,lv[i].height);this.pass(enc,BUP,t,[lv[i],up],[p[2]]);up=t} const o=this.take(w,h);this.pass(enc,BMIX,o,[src,up],[p[0]]);return o; }
  meter(enc,src){ this.mt??=this.tex(8,8); this.pass(enc,METER,this.mt,[src]); return this.mt; }
  resetState(){ for(const t of this.state.values())t.first=true; }
}
const VIEWCODE=HEAD+VIEW_FN+`@fragment fn fs(v:VO)->@location(0) vec4f{let a=smp0(v.uv);return vec4f(view(a.rgb,u.view.x,u.view.y),a.a);}`;
// Footage is video, so it is brought back to scene-linear in a way that survives the view transform.
const FOOT=HEAD+VIEW_FN+`@fragment fn fs(v:VO)->@location(0) vec4f{let a=u.res.x/u.res.y/p(0);var q=v.uv-.5;if(u.mode.x==0u){if(a>1.){q.y/=a;}else{q.x*=a;}}if(u.mode.x==1u){if(a>1.){q.x*=a;}else{q.y/=a;}}q+=.5;if(any(q<vec2f(0.))||any(q>vec2f(1.))){return vec4f(0.,0.,0.,1.);}let c=smp0(q).rgb;
  // invert the view transform by bisection on each channel along the neutral axis, then keep the video's channel ratios
  var o=vec3f(0.);for(var k=0;k<3;k++){var lo=-14.;var hi=7.;for(var i=0;i<14;i++){let m=(lo+hi)*.5;if(view(vec3f(exp2(m)),0.,u.view.y).g<c[k]){lo=m;}else{hi=m;}}o[k]=exp2((lo+hi)*.5);}return vec4f(o*exp2(-u.view.x),1.);}`;
const BDOWN=wrap(`let e=1./vec2f(textureDimensions(t0));var c=vec3f(0.);let o=array<vec2f,5>(vec2f(0.),vec2f(-1.),vec2f(1.,-1.),vec2f(-1.,1.),vec2f(1.));var w=0.;for(var i=0;i<5;i++){let x=smp0(uv+o[i]*e).rgb;var k=select(1.,4.,i==0);if(mode==1u){k/=1.+lum(x);}c+=x*k;w+=k;}c/=w;if(mode==1u&&p(0)>0.){let l=lum(c);c*=max(l-p(0),0.)/max(l,1e-5);}return vec4f(c,1.);`);
const BUP=wrap(`let e=1./vec2f(textureDimensions(t1));var c=vec3f(0.);for(var y=-1;y<=1;y++){for(var x=-1;x<=1;x++){c+=smp1(uv+vec2f(f32(x),f32(y))*e).rgb*f32((2-abs(x))*(2-abs(y)))/16.;}}return vec4f(mix(A.rgb,c,p(0)*.9),1.);`);
const BMIX=wrap(`return vec4f(A.rgb*(1.-p(0)*.5)+smp1(uv).rgb*p(0),A.a);`);
const METER=wrap(`var l=0.;for(var i=0;i<48;i++){let q=v.uv+(vec2f(fract(f32(i)*.7549),fract(f32(i)*.5698))-.5)/8.;l+=log2(clamp(lum(smp0(q).rgb),1e-4,40.));}return vec4f(l/48.,0.,0.,1.);`);
