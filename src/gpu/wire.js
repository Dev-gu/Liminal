// The wireframe view: every loaded floor at once, drawn as nothing but its edges. It reads the same triangle store the path tracer uses, so what you see is exactly what is there.
const CODE=`
struct U{vp:mat4x4f,eye:vec4f,res:vec4f,lamp:array<vec4u,4>}
struct I{r0:vec4f,r1:vec4f,r2:vec4f,col:vec3f,tri:u32}
struct T{a:vec3f,mat:u32,b:vec4f,c:vec4f}
@group(0)@binding(0) var<uniform> u:U;@group(0)@binding(1) var<storage,read> tris:array<T>;@group(0)@binding(2) var<storage,read> inst:array<I>;
struct V{@builtin(position) p:vec4f,@location(0) c:vec3f}
fn at(i:u32,p:vec3f)->vec3f{let q=vec4f(p,1.);return vec3f(dot(inst[i].r0,q),dot(inst[i].r1,q),dot(inst[i].r2,q));}
@vertex fn vs(@builtin(vertex_index) v:u32,@builtin(instance_index) i:u32)->V{ var o:V;o.p=vec4f(0.,0.,2.,1.);
  let t=tris[inst[i].tri+v/6u];let k=(v/2u)%3u;var P=array<vec3f,3>(t.a,t.a+t.b.xyz,t.a+t.c.xyz);let a=P[k];let b=P[(k+1u)%3u];let c=P[(k+2u)%3u];
  let ca=a-c;let cb=b-c;if(abs(dot(ca,cb))<.012*length(ca)*length(cb)){return o;} // the diagonal of a flat rectangle says nothing
  let A=at(i,a);let B=at(i,b);var pa=u.vp*vec4f(A,1.);var pb=u.vp*vec4f(B,1.);
  let d=max(.3,min(distance(A,u.eye.xyz),distance(B,u.eye.xyz)));let px=distance(A,B)/d*u.res.z; // how long it is on the screen
  let m=t.mat;let lit=m<512u&&((u.lamp[m/128u][(m/32u)%4u]>>(m%32u))&1u)==1u;
  o.c=select(inst[i].col,vec3f(1.,.93,.7)*max(.5,1.5*max(inst[i].col.r,max(inst[i].col.g,inst[i].col.b))),lit)*clamp(px/9.,.05,1.)*(exp(-d/26.)*.95+.05);o.p=select(pa,pb,(v&1u)==1u);return o;}
@fragment fn fs(q:V)->@location(0) vec4f{return vec4f(q.c,1.);}
@vertex fn bv(@location(0) p:vec3f,@location(1) c:vec3f)->V{var o:V;o.p=u.vp*vec4f(p,1.);o.c=c;return o;}`;
const TINT={0:[1,.80,.36],1:[.98,.34,.24],2:[.80,.20,.44],3:[.55,.16,.55],[-1]:[.26,.66,1],[-2]:[.24,.42,.95],[-3]:[.34,.30,.80]}; // floors: yours, those below (red to purple), those above (blue)
export const tintOf=d=>TINT[Math.max(-3,Math.min(3,d))];
export class Wire {
  constructor(R){ const d=R.dev,m=d.createShaderModule({code:CODE}),blend={color:{srcFactor:'one',dstFactor:'one'},alpha:{srcFactor:'one',dstFactor:'one'}}; this.R=R; this.cap=0; this.key=null; this.count=[0,0];
    this.bgl=d.createBindGroupLayout({entries:[{binding:0,visibility:1,buffer:{type:'uniform'}},{binding:1,visibility:1,buffer:{type:'read-only-storage'}},{binding:2,visibility:1,buffer:{type:'read-only-storage'}}]}); const layout=d.createPipelineLayout({bindGroupLayouts:[this.bgl]}),mk=(entryPoint,buffers)=>d.createRenderPipeline({layout,vertex:{module:m,entryPoint,buffers},fragment:{module:m,entryPoint:'fs',targets:[{format:R.fmt,blend}]},primitive:{topology:'line-list'},multisample:{count:4}});
    this.pipe=mk('vs',[]); this.lines=mk('bv',[{arrayStride:24,attributes:[{shaderLocation:0,offset:0,format:'float32x3'},{shaderLocation:1,offset:12,format:'float32x3'}]}]);
    this.u=d.createBuffer({size:160,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST}); this.vb=d.createBuffer({size:24*4096,usage:GPUBufferUsage.VERTEX|GPUBufferUsage.COPY_DST}); }
  // S: the loaded world. cam: camera. marks: extra lines [x,y,z, x,y,z, r,g,b]
  draw(S,cam,marks=[],into=null){ const R=this.R,d=R.dev,W=R.canvas.width,H=R.canvas.height,m=cam.m0,[tx,ty]=cam.tan; if(W!==this.w||H!==this.h){this.ms?.destroy();this.ms=d.createTexture({size:[W,H],format:R.fmt,sampleCount:4,usage:GPUTextureUsage.RENDER_ATTACHMENT});this.w=W;this.h=H}
    // world to screen: the camera's axes are the columns of its matrix, it looks along its own -z
    const e=[m[12],m[13],m[14]],ax=k=>[m[k],m[k+1],m[k+2],-(m[k]*e[0]+m[k+1]*e[1]+m[k+2]*e[2])],X=ax(0).map(v=>v/tx),Y=ax(4).map(v=>v/ty),Z=ax(8).map(v=>-v),D=[...Z];D[3]-=.04; const U=new Float32Array(40),UU=new Uint32Array(U.buffer); for(let c=0;c<4;c++)U.set([X[c],Y[c],D[c],Z[c]],c*4); U.set([...e,0,W,H,H/(2*ty)*(1),0],16); (R.mats||[]).forEach((q,i)=>{if(i<512&&q.sum?.lum>.4)UU[24+(i>>5)]|=1<<(i&31)}); d.queue.writeBuffer(this.u,0,U);
    // what is in front of the camera, sorted by model so that each is drawn once
    const wx=Math.hypot(1,tx),wy=Math.hypot(1,ty),r=S.cur,by=new Map(); let pieces=0,edges=0; const seen=(x,y,z,rad)=>{const w=Z[0]*x+Z[1]*y+Z[2]*z+Z[3];if(w<-rad)return false;const a=(X[0]*x+X[1]*y+X[2]*z+X[3])*tx,b=(Y[0]*x+Y[1]*y+Y[2]*z+Y[3])*ty;return Math.abs(a)-w*tx<rad*wx&&Math.abs(b)-w*ty<rad*wy};
    const add=(g,M,c)=>{const b=g.bb,p=[0,1,2].map(k=>(b[k]+b[k+3])/2),s=Math.max(Math.hypot(M[0],M[1],M[2]),Math.hypot(M[4],M[5],M[6]),Math.hypot(M[8],M[9],M[10])),rad=Math.hypot(b[3]-b[0],b[4]-b[1],b[5]-b[2])/2*s; if(!seen(M[0]*p[0]+M[4]*p[1]+M[8]*p[2]+M[12],M[1]*p[0]+M[5]*p[1]+M[9]*p[2]+M[13],M[2]*p[0]+M[6]*p[1]+M[10]*p[2]+M[14],rad))return;let a=by.get(g);if(!a)by.set(g,a=[]);a.push([M,c]);pieces++};
    const[ox,oy]=S.org,SZ=S.size,floors=new Set(); for(const c of r.chunks.values()){const k=c.fl-S.fl,t=tintOf(k).map(v=>v*(k?.32:.55));floors.add(c.fl);const M=[1,0,0,0,0,1,0,0,0,0,1,0,(c.cx-ox)*SZ,(c.cy-oy)*SZ,c.oz,1];c.geo.world=true;add(c.geo,M,t);if(c.water)add(c.water,M,[.1,.5,.6]);const q=k?t.map(v=>v*.8):[.34,.80,.46];for(const p of c.props){const g=S.props[p.k];if(g)add(g,p.m,q)}}
    if(pieces>this.cap){this.ib?.destroy();this.cap=Math.ceil(pieces*1.4)+256;this.ib=d.createBuffer({size:this.cap*64,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST});this.key=null}
    const F=new Float32Array(pieces*16),FU=new Uint32Array(F.buffer),draws=[]; let n=0; for(const[g,a]of by){const f=Math.max(.22,Math.min(1,Math.sqrt(500/g.n))),k=g.world?1:f; /* fine models have many edges, so each counts for less */draws.push([g.n*6,a.length,n]);edges+=g.n*a.length;for(const[M,c]of a){const o=n++*16;F.set([M[0],M[4],M[8],M[12],M[1],M[5],M[9],M[13],M[2],M[6],M[10],M[14],c[0]*k,c[1]*k,c[2]*k],o);FU[o+15]=g.tri}} if(n)d.queue.writeBuffer(this.ib,0,F);
    const lines=marks.slice(0,2048),B=new Float32Array(lines.length*12);lines.forEach((l,i)=>B.set([l[0],l[1],l[2],l[6],l[7],l[8],l[3],l[4],l[5],l[6],l[7],l[8]],i*12));if(lines.length)d.queue.writeBuffer(this.vb,0,B);
    if(this.key!==R.tris){this.key=R.tris;this.bg=d.createBindGroup({layout:this.bgl,entries:[{binding:0,resource:{buffer:this.u}},{binding:1,resource:{buffer:R.tris}},{binding:2,resource:{buffer:this.ib}}]})}
    const enc=d.createCommandEncoder(),p=enc.beginRenderPass({colorAttachments:[{view:this.ms.createView(),resolveTarget:(into||R.ctx.getCurrentTexture()).createView(),loadOp:'clear',clearValue:[.012,.014,.02,1],storeOp:'discard'}]}); p.setBindGroup(0,this.bg);p.setPipeline(this.pipe);for(const[v,c,f]of draws)p.draw(v,c,0,f); if(lines.length){p.setPipeline(this.lines);p.setVertexBuffer(0,this.vb);p.draw(lines.length*2)} p.end(); this.count=[pieces,edges]; this.floors=[...floors].sort((a,b)=>a-b); return enc; }
}
