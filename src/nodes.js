// Node definitions and the material compiler.
// A material graph is {nodes:[{id,type,x,y,in:{name:value},prop:{}}], links:[{from:[id,out],to:[id,in]}]}.
// Unlinked inputs read from a parameter buffer, so moving a slider never needs a shader rebuild.
const f=(n,def=0,min=0,max=1,hint)=>({n,t:'f',def,min,max,hint}), c=(n,def=[.8,.8,.8])=>({n,t:'c',def}), v=(n,def=[0,0,0])=>({n,t:'v',def}), s=n=>({n,t:'s',def:null});
const o=(n,t='f')=>({n,t});
export const MAT_NODES = {
  // Input
  texcoord:{label:'Texture Coordinate',cat:'Input',in:[],out:[o('UV','v'),o('Object','v'),o('World','v'),o('Normal','v'),o('Reflection','v')],gen:(i,p,C)=>[`vec3f(${C}.uv,0.)`,`${C}.O`,`${C}.P`,`${C}.N`,`reflect(-${C}.V,${C}.N)`]},
  objinfo:{label:'Object Info',cat:'Input',in:[],out:[o('Random'),o('Time')],gen:(i,p,C)=>[`${C}.rnd`,`${C}.time`]},
  value:{label:'Value',cat:'Input',in:[f('Value',.5,0,10)],out:[o('Value')],gen:i=>[i.Value]},
  rgb:{label:'RGB',cat:'Input',in:[c('Color')],out:[o('Color','c')],gen:i=>[i.Color]},
  fresnel:{label:'Fresnel',cat:'Input',in:[f('IOR',1.45,1,3)],out:[o('Fac')],gen:(i,p,C)=>[`fresnelD(max(dot(${C}.N,${C}.V),0.),${i.IOR})`]},
  layerweight:{label:'Layer Weight',cat:'Input',in:[f('Blend',.5)],out:[o('Facing')],gen:(i,p,C)=>[`pow(1.-abs(dot(${C}.N,${C}.V)),${i.Blend}*4.+.2)`]},
  // Texture
  noise:{label:'Noise Texture',cat:'Texture',in:[v('Vector','@O'),f('Scale',5,0,100),f('Detail',3,0,8),f('Roughness',.5),f('Distortion',0,0,5)],out:[o('Fac'),o('Color','c')],
    gen:(i)=>[`nFbm(${i.Vector}*${i.Scale},${i.Detail},${i.Roughness},${i.Distortion})`,`nFbm3(${i.Vector}*${i.Scale},${i.Detail},${i.Roughness},${i.Distortion})`]},
  voronoi:{label:'Voronoi Texture',cat:'Texture',in:[v('Vector','@O'),f('Scale',5,0,100),f('Randomness',1)],out:[o('Distance'),o('Color','c'),o('Edge')],pre:(i,p,C,u)=>`let v${u}=voronoi(${i.Vector}*${i.Scale},${i.Randomness});`,gen:(i,p,C,u)=>[`v${u}.d`,`v${u}.c`,`v${u}.e`]},
  tile:{label:'Tiles',cat:'Texture',in:[v('Vector','@uv'),f('Width',.1,.005,2),f('Height',.1,.005,2),f('Grout',.003,0,.05),f('Bevel',.003,.0001,.05),f('Row Offset',0),f('Unevenness',.2)],out:[o('Tile'),o('Height'),o('Random'),o('Tile UV','v')],
    pre:(i,p,C,u)=>`let v${u}=tileTex(${i.Vector}.xy,vec2f(${i.Width},${i.Height}),${i.Grout},${i.Bevel},${i['Row Offset']},${i.Unevenness},${C}.foot);`,gen:(i,p,C,u)=>[`v${u}.m`,`v${u}.h`,`v${u}.r`,`vec3f(v${u}.uv,0.)`]},
  wallpaper:{label:'Wallpaper',cat:'Texture',in:[v('Vector','@uv'),f('Size',.15,.02,2)],out:[o('Fac')],prop:{pattern:['arrows','dots','stripes','damask']},gen:(i,p)=>[`wallpaper${p.pattern||'arrows'}(${i.Vector}.xy/${i.Size})`]},
  waves:{label:'Water Waves',cat:'Texture',in:[v('Vector','@P'),f('Scale',2,.1,30),f('Speed',.5,0,5),f('Detail',.5),f('Seed',0,0,100)],out:[o('Height')],gen:(i,p,C)=>[`waterH(${i.Vector}.xy*${i.Scale},${C}.time*${i.Speed},${i.Detail},${i.Seed})`]},
  checker:{label:'Checker Texture',cat:'Texture',in:[v('Vector','@uv'),c('Color1',[.8,.8,.8]),c('Color2',[.2,.2,.2]),f('Scale',5,0,100)],out:[o('Color','c'),o('Fac')],pre:(i,p,C,u)=>`let v${u}=checker(${i.Vector}*${i.Scale});`,gen:(i,p,C,u)=>[`mix(${i.Color2},${i.Color1},v${u})`,`v${u}`]},
  gradient:{label:'Gradient Texture',cat:'Texture',in:[v('Vector','@O')],out:[o('Fac')],prop:{axis:['x','y','z','spherical']},gen:(i,p)=>[p.axis==='spherical'?`max(0.,1.-length(${i.Vector}))`:`clamp(${i.Vector}.${p.axis||'x'},0.,1.)`]},
  wave:{label:'Wave Texture',cat:'Texture',in:[v('Vector','@O'),f('Scale',5,0,100),f('Distortion',0,0,20),f('Detail',2,0,8)],out:[o('Fac')],prop:{axis:['x','y','z']},gen:(i,p)=>[`(.5+.5*sin((${i.Vector}.${p.axis||'x'}*${i.Scale})*6.2832+${i.Distortion}*(nFbm(${i.Vector}*${i.Scale},${i.Detail},.5,0.)*2.-1.)))`]},
  image:{label:'Image Texture',cat:'Texture',in:[v('Vector','@uv')],out:[o('Color','c'),o('Alpha')],prop:{image:'image',space:['sRGB','linear'],wrap:['repeat','clip']},pre:(i,p,C,u,k)=>`let v${u}=imgTex(${C},${i.Vector}.xy,${k.image(p.image)},${p.space==='linear'?'false':'true'},${p.wrap==='clip'?'true':'false'});`,gen:(i,p,C,u)=>[`v${u}.rgb`,`v${u}.a`]},
  // What years do to a wall or floor, over the top of any surface: tide marks, runs from the ceiling, scuffs
  grime:{label:'Grime',cat:'Texture',in:[c('Color'),f('Tide',1,0,2),f('Runs',1,0,2),f('Scuffs',1,0,2),f('Rough',.6)],out:[o('Color','c'),o('Roughness')],prop:{tex:'image'},pre:(i,p,C,u,k)=>`let v${u}=grimeN(${C},${i.Color},${k.image(p.tex)},vec3f(${i.Tide},${i.Runs},${i.Scuffs}),${i.Rough});`,gen:(i,p,C,u)=>[`v${u}.rgb`,`v${u}.a`]},
  // Use: worn edges, dust on top, dirt in the hollows. Only things made in Blender know where their edges are
  wear:{label:'Wear',cat:'Texture',in:[c('Color'),f('Rough',.5),f('Edge',.5),f('Dust',.5),f('Grime',.5),c('Under',[.5,.5,.5])],out:[o('Color','c'),o('Roughness'),o('Edge')],pre:(i,p,C,u)=>`let v${u}=wearN(${C},${i.Color},${i.Rough},${i.Edge},${i.Dust},${i.Grime},${i.Under});`,gen:(i,p,C,u)=>[`v${u}.col`,`v${u}.ro`,`v${u}.e`]},
  // A painted surface: colour, normal and roughness. Its vector is the uv in metres, Size is how wide one tile is
  surface:{label:'Surface',cat:'Texture',in:[f('Size',1,.01,20),f('Relief',1,0,3),f('Vary',0),f('Turn',0),f('Shift',0,-2,2)],out:[o('Color','c'),o('Normal','v'),o('Roughness')],prop:{tex:'image'},pre:(i,p,C,u,k)=>`let v${u}=surfTex(${C},${k.image(p.tex)},${i.Size},${i.Relief},${i.Vary},${i.Turn},${i.Shift});`,gen:(i,p,C,u)=>[`v${u}.col`,`v${u}.n`,`v${u}.ro`]},
  // Color
  mix:{label:'Mix Color',cat:'Color',in:[f('Fac',.5),c('A',[.5,.5,.5]),c('B',[.5,.5,.5])],out:[o('Color','c')],prop:{mode:['mix','multiply','add','screen','overlay','subtract','difference','darken','lighten']},
    gen:(i,p)=>{const a=i.A,b=i.B,m={mix:b,multiply:`${a}*${b}`,add:`${a}+${b}`,screen:`(1.-(1.-${a})*(1.-${b}))`,overlay:`select(1.-2.*(1.-${a})*(1.-${b}),2.*${a}*${b},${a}<vec3f(.5))`,subtract:`max(${a}-${b},vec3f(0.))`,difference:`abs(${a}-${b})`,darken:`min(${a},${b})`,lighten:`max(${a},${b})`}[p.mode||'mix'];return[`mix(${a},${m},clamp(${i.Fac},0.,1.))`]}},
  ramp:{label:'Color Ramp',cat:'Color',in:[f('Fac',.5)],out:[o('Color','c')],prop:{stops:'ramp',interp:['linear','ease','constant']},gen:(i,p,C,u,k)=>{const n=(p.stops||[]).length,b=k.param((p.stops||[]).flatMap(s=>[s.p,...s.c]));return[`ramp(${i.Fac},${b}u,${n}u,${{linear:0,ease:1,constant:2}[p.interp||'linear']}u)`]}},
  hsv:{label:'Hue/Saturation',cat:'Color',in:[c('Color'),f('Hue',.5),f('Saturation',1,0,2),f('Value',1,0,2)],out:[o('Color','c')],gen:i=>[`hsvAdj(${i.Color},${i.Hue},${i.Saturation},${i.Value})`]},
  bright:{label:'Brightness/Contrast',cat:'Color',in:[c('Color'),f('Bright',0,-1,1),f('Contrast',0,-1,1)],out:[o('Color','c')],gen:i=>[`max((${i.Color}-.5)*(1.+${i.Contrast})+.5+${i.Bright},vec3f(0.))`]},
  invert:{label:'Invert',cat:'Color',in:[c('Color')],out:[o('Color','c')],gen:i=>[`(1.-${i.Color})`]},
  // Converter
  math:{label:'Math',cat:'Converter',in:[f('A',.5,-10,10),f('B',.5,-10,10)],out:[o('Value')],prop:{op:['add','subtract','multiply','divide','power','minimum','maximum','greater than','less than','modulo','sine','absolute','round','smoothstep','one minus']},
    gen:(i,p)=>{const a=i.A,b=i.B;return[{add:`(${a}+${b})`,subtract:`(${a}-${b})`,multiply:`(${a}*${b})`,divide:`safeDiv(${a},${b})`,power:`pow(max(${a},0.),${b})`,minimum:`min(${a},${b})`,maximum:`max(${a},${b})`,'greater than':`select(0.,1.,${a}>${b})`,'less than':`select(0.,1.,${a}<${b})`,modulo:`(fract(safeDiv(${a},${b}))*${b})`,sine:`sin(${a})`,absolute:`abs(${a})`,round:`round(${a})`,smoothstep:`sstep01(${a})`,'one minus':`(1.-${a})`}[p.op||'add']]}},
  maprange:{label:'Map Range',cat:'Converter',in:[f('Value',.5),f('From Min',0,-10,10),f('From Max',1,-10,10),f('To Min',0,-10,10),f('To Max',1,-10,10)],out:[o('Result')],gen:i=>[`mix(${i['To Min']},${i['To Max']},clamp(safeDiv(${i.Value}-${i['From Min']},${i['From Max']}-${i['From Min']}),0.,1.))`]},
  sepxyz:{label:'Separate XYZ',cat:'Converter',in:[v('Vector')],out:[o('X'),o('Y'),o('Z')],gen:i=>[`${i.Vector}.x`,`${i.Vector}.y`,`${i.Vector}.z`]},
  comxyz:{label:'Combine XYZ',cat:'Converter',in:[f('X',0,-10,10),f('Y',0,-10,10),f('Z',0,-10,10)],out:[o('Vector','v')],gen:i=>[`vec3f(${i.X},${i.Y},${i.Z})`]},
  // Vector
  mapping:{label:'Mapping',cat:'Vector',in:[v('Vector','@uv'),v('Location'),v('Rotation'),v('Scale',[1,1,1])],out:[o('Vector','v')],gen:i=>[`(rotE(${i.Vector}*${i.Scale},${i.Rotation})+${i.Location})`]},
  vecmath:{label:'Vector Math',cat:'Vector',in:[v('A'),v('B')],out:[o('Vector','v'),o('Value')],prop:{op:['add','subtract','multiply','cross','normalize']},gen:(i,p)=>[{add:`(${i.A}+${i.B})`,subtract:`(${i.A}-${i.B})`,multiply:`(${i.A}*${i.B})`,cross:`cross(${i.A},${i.B})`,normalize:`normalize(${i.A}+vec3f(1e-9))`}[p.op||'add'],`dot(${i.A},${i.B})`]},
  bump:{label:'Bump',cat:'Vector',in:[f('Strength',1,0,2),f('Distance',.01,0,1),{n:'Height',t:'f',def:0,min:0,max:1,lazy:true}],out:[o('Normal','v')],gen:(i,p,C,u)=>[`bumpN(${C},${i.Strength}*${i.Distance},${i.Height}(${C}),${i.Height}(shiftT(${C})),${i.Height}(shiftB(${C})))`]},
  normalmap:{label:'Normal Map',cat:'Vector',in:[c('Color',[.5,.5,1]),f('Strength',1,0,2)],out:[o('Normal','v')],gen:(i,p,C)=>[`nmapN(${C},${i.Color},${i.Strength})`]},
  // Shader
  principled:{label:'Principled BSDF',cat:'Shader',in:[c('Base Color'),f('Metallic',0),f('Roughness',.5),f('Specular',.5),f('IOR',1.45,1,3),f('Transmission',0),f('Translucency',0),f('Sheen',0),f('Alpha',1),c('Emission',[1,1,1]),f('Emission Strength',0,0,100),v('Normal','@N')],out:[o('BSDF','s')],
    gen:(i)=>[`mkSurf(${i['Base Color']},${i.Metallic},${i.Roughness},${i.Specular},${i.IOR},${i.Transmission},${i.Translucency},${i.Sheen},${i.Alpha},${i.Emission}*${i['Emission Strength']},${i.Normal})`]},
  emission:{label:'Emission',cat:'Shader',in:[c('Color',[1,1,1]),f('Strength',5,0,100)],out:[o('Emission','s')],gen:(i,p,C)=>[`emitSurf(${i.Color}*${i.Strength},${C}.N)`]},
  glass:{label:'Glass BSDF',cat:'Shader',in:[c('Color',[1,1,1]),f('Roughness',0),f('IOR',1.45,1,3),v('Normal','@N')],out:[o('BSDF','s')],gen:i=>[`mkSurf(${i.Color},0.,${i.Roughness},.5,${i.IOR},1.,0.,0.,1.,vec3f(0.),${i.Normal})`]},
  mixshader:{label:'Mix Shader',cat:'Shader',in:[f('Fac',.5),s('A'),s('B')],out:[o('Shader','s')],gen:i=>[`mixSurf(${i.A},${i.B},clamp(${i.Fac},0.,1.))`]},
  output:{label:'Material Output',cat:'Output',in:[s('Surface')],out:[],gen:()=>[]},
};
export const defOf=(defs,node,name)=>{const d=defs[node.type].in.find(q=>q.n===name);return node.in&&node.in[name]!==undefined?node.in[name]:d.def};

// ---- material virtual machine ----
// Graphs become small programs in a buffer that one fixed shader interprets. Editing nodes therefore never waits for a shader compile.
// An instruction is 12 words: opcode, 4 output registers, 6 arguments, spare. Arguments are registers, or constants when the top bit is set.
const CONST=0x80000000, IW=12, NREG=40;
export const OPS=new Map(); let CASES='';
const variants=d=>Object.entries(d.prop||{}).filter(([,v])=>Array.isArray(v)).reduce((acc,[k,vals])=>acc.flatMap(o=>vals.map(v=>({...o,[k]:v}))),[{}]);
const pkey=(type,d,p)=>type+'|'+Object.entries(d.prop||{}).filter(([,v])=>Array.isArray(v)).map(([k,v])=>v.includes(p[k])?p[k]:v[0]).join('|');
{ let op=1; const arg=(j)=>j<6?`ga(i,${j}u)`:`X[${j-6}]`;
  const sw={f:(q,e)=>`sr(${q},vec3f(${e}));`,c:(q,e)=>`sr(${q},${e});`,v:(q,e)=>`sr(${q},${e});`,s:(q,e)=>`SF[go(i,${q.slice(2)}u)]=${e};`};
  for(const [type,d] of Object.entries(MAT_NODES)){ if(['output','texcoord','value','rgb','ramp','noise'].includes(type))continue;
    for(const p of variants(d)){ let body=d.in.map((q,j)=>q.t==='s'?`let a${j}=SF[gr(i,${j}u)];`:`let a${j}=${arg(j)};`).join(''); const I=Object.fromEntries(d.in.map((q,j)=>[q.n,q.t==='f'?`a${j}.x`:`a${j}`]));
      if(type==='bump'){body='let a0=ga(i,0u);let a1=ga(i,1u);let h0=ga(i,2u).x;let h1=ga(i,3u).x;let h2=ga(i,4u).x;';d.vmOut=['bumpN(C,a0.x*a1.x,h0,h1,h2)'];}
      if(type==='image')body+='let lay=gr(i,1u);';if(type==='surface'||type==='grime')body+='let lay=gr(i,5u);'; const outs=type==='bump'?d.vmOut:null; const k={image:()=>'lay'}; const pre=d.pre&&!outs?d.pre(I,p,'C','t',k):''; const ex=outs||d.gen(I,p,'C','t',k);
      CASES+=`case ${op}u:{${body}${pre}${ex.map((e,j)=>sw[d.out[j].t](`go${j}`,e).replace(`sr(go${j}`,`sr(go(i,${j}u)`)).join('')}}\n`; OPS.set(pkey(type,d,p),op++); } }
  const add=(n,c)=>{CASES+=`case ${op}u:{${c}}\n`;OPS.set(n,op++)};
  add('$noise','sr(go(i,0u),vec3f(nFbm(ga(i,0u)*ga(i,1u).x,ga(i,2u).x,ga(i,3u).x,ga(i,4u).x)));');
  add('$ramp','sr(go(i,0u),ramp(ga(i,0u).x,gr(i,1u),gr(i,2u),gr(i,3u)));');
  add('$lum','sr(go(i,0u),vec3f(lum(ga(i,0u))));'); add('$avg','let q=ga(i,0u);sr(go(i,0u),vec3f((q.x+q.y+q.z)/3.));'); add('$emit','SF[go(i,0u)]=emitSurf(ga(i,0u),C.N);');
  add('$ext','for(var k=0u;k<6u;k++){X[k]=ga(i,k);}'); add('$s0','C=C0;ld();'); add('$sT','C=shiftT(C0);ld();'); add('$sB','C=shiftB(C0);ld();'); add('$add','sr(go(i,0u),ga(i,0u)+ga(i,1u));'); add('$rgb','sr(go(i,0u),vec3f(ga(i,0u).x,ga(i,1u).x,ga(i,2u).x));');
}
export const VM=/* wgsl */`
var<private> RG:array<vec3f,${NREG}>;var<private> X:array<vec3f,6>;var<private> SF:array<Surf,4>;var<private> C:Ctx;var<private> C0:Ctx;
fn gr(i:u32,k:u32)->u32{return bitcast<u32>(P[i+5u+k]);}fn go(i:u32,k:u32)->u32{return bitcast<u32>(P[i+1u+k]);}
fn ga(i:u32,k:u32)->vec3f{let a=gr(i,k);if((a&0x80000000u)!=0u){let q=a&0x7fffffffu;return vec3f(P[q],P[q+1u],P[q+2u]);}return RG[a];}
fn sr(r:u32,v:vec3f){RG[r]=v;}fn ld(){RG[0]=vec3f(C.uv,0.);RG[1]=C.O;RG[2]=C.P;RG[3]=C.N;}
fn evalMat(m:u32,c:Ctx)->Surf{C0=c;C=c;ld();var i=bitcast<u32>(P[m*8u+5u]);let n=bitcast<u32>(P[m*8u+6u]);SF[0]=emitSurf(vec3f(0.),c.N);
  for(var k=0u;k<n;k++){switch(bitcast<u32>(P[i])){${CASES}default:{}}i+=${IW}u;}return SF[0];}
`;
// Returns {slots:[offset, getter]} for constants, {code:[offset, words]} and per-material [program start, length].
export function compileMaterials(mats, imageIndex, base){
  const slots=[], progs=[]; let top=base;
  for(const mat of mats){ const g=mat.graph, by=new Map(g.nodes.map(n=>[n.id,n])), inl=new Map(g.links.map(l=>[l.to[0]+'|'+l.to[1],l])), prog=[]; let vr=100, sr=0;
    const K=get=>{const at=top;top+=3;slots.push([at,()=>{const v=get();return Array.isArray(v)?v:[v,v,v]},3]);return{c:at}}, R=()=>({v:vr++}), emit=(op,outs,args)=>prog.push({op,outs,args}); const E=(n,...a)=>{const o=R();emit(OPS.get(n),[o],a);return o};
    const conv=(x,a,b)=>a===b||b==='c'&&a==='v'||b==='v'&&a==='c'||a==='f'&&b!=='s'?x:b==='f'?(a==='s'?K(()=>0):E(a==='c'?'$lum':'$avg',x)):b==='s'?(()=>{const o={s:sr++%4};emit(OPS.get('$emit'),[o],[x]);return o})():K(()=>0);
    const scope=()=>{ const done=new Map(), busy=new Set();
      const node=id=>{ if(done.has(id))return done.get(id); const n=by.get(id),d=MAT_NODES[n?.type]; if(!d||busy.has(id))return null; busy.add(id); let outs;
        if(n.type==='texcoord')outs=[{v:0},{v:1},{v:2},{v:3},{v:3}]; else if(n.type==='value'||n.type==='rgb')outs=[K(()=>defOf(MAT_NODES,n,d.in[0].n))];
        else if(n.type==='noise'){ const a=d.in.map(q=>inp(n,q)), mk=off=>{const v=off?E('$add',a[0],K(()=>off)):a[0];return E('$noise',v,a[1],a[2],a[3],a[4])}; outs=[mk()]; if(g.links.some(l=>l.from[0]===id&&l.from[1]==='Color'))outs.push(E('$rgb',outs[0],mk([41.3,0,17]),mk([0,73.1,29]))); else outs.push(outs[0]); }
        else if(n.type==='ramp'){ const st=()=>(n.prop?.stops||[]).slice().sort((a,b)=>a.p-b.p).flatMap(s=>[s.p,...s.c]),len=(n.prop?.stops||[]).length*4,at=top; top+=len; if(len)slots.push([at,st,len]); outs=[E('$ramp',inp(n,d.in[0]),{raw:at},{raw:len/4},{raw:{linear:0,ease:1,constant:2}[n.prop?.interp||'linear']})]; }
        else if(n.type==='bump'){ const a=inp(n,d.in[0]),b=inp(n,d.in[1]),l=inl.get(id+'|Height'); if(!l||!by.has(l.from[0]))outs=[{v:3}]; else { const h=['$s0','$sT','$sB'].map(q=>{ if(q!=='$s0')emit(OPS.get(q),[],[]); return scope().get(l,'f'); }); emit(OPS.get('$s0'),[],[]); const o=R(); emit(OPS.get('bump'+'|'),[o],[a,b,...h]); outs=[o]; } }
        else { let a=d.in.map(q=>inp(n,q)); if(n.type==='image')a[1]={raw:imageIndex(n.prop?.image)};if(n.type==='surface'||n.type==='grime')a[5]={raw:imageIndex(n.prop?.tex)}; if(a.length>6)emit(OPS.get('$ext'),[],a.slice(6)); outs=d.out.map(q=>q.t==='s'?{s:sr++%4}:R()); emit(OPS.get(pkey(n.type,d,n.prop||{})),outs,a.slice(0,6)); }
        busy.delete(id); done.set(id,outs); return outs; };
      const get=(l,t)=>{ const n=by.get(l.from[0]),d=MAT_NODES[n?.type],outs=node(l.from[0]),j=d?d.out.findIndex(q=>q.n===l.from[1]):-1; if(!outs||j<0||!outs[j])return t==='s'?black():K(()=>0); return conv(outs[j],d.out[j].t,t); };
      const black=()=>{const o={s:sr++%4};emit(OPS.get('$emit'),[o],[K(()=>0)]);return o};
      const inp=(n,q)=>{ const l=inl.get(n.id+'|'+q.n); if(l&&by.has(l.from[0]))return get(l,q.t); if(q.t==='s')return black(); const cur=defOf(MAT_NODES,n,q.n); if(typeof cur==='string')return{v:{'@uv':0,'@O':1,'@P':2,'@N':3}[cur]??0}; return K(()=>defOf(MAT_NODES,n,q.n)??0); };
      return{get}; };
    const out=g.nodes.find(n=>n.type==='output'), l=out&&inl.get(out.id+'|Surface'); const res=l&&by.has(l.from[0])?scope().get(l,'s'):{s:0};
    // give virtual registers real ones, reusing each after its last use
    const last=new Map(); prog.forEach((q,i)=>q.args.forEach(a=>a?.v>=100&&last.set(a.v,i))); const free=[...Array(NREG-5).keys()].map(i=>i+4).reverse(), map=new Map(), exts=[]; const words=new Uint32Array(prog.length*IW), code=[];
    prog.forEach((q,i)=>{ const w=words.subarray(i*IW,i*IW+IW); w[0]=q.op; q.args.forEach((a,j)=>w[5+j]=a==null?0:a.c!==undefined?(CONST|a.c)>>>0:a.raw!==undefined?a.raw:a.s!==undefined?(a.s-res.s+4)%4:a.v<100?a.v:map.get(a.v));
      for(const a of q.args)if(a?.v>=100&&last.get(a.v)===i&&map.has(a.v)){free.push(map.get(a.v));map.delete(a.v)}
      q.outs.forEach((o,j)=>{ if(o.s!==undefined)w[1+j]=(o.s-res.s+4)%4; else if(!last.has(o.v))w[1+j]=NREG-1; else { const r=free.pop(); if(r===undefined)throw Error('Material "'+mat.name+'" is too large'); map.set(o.v,r); w[1+j]=r; } }); });
    progs.push(words); }
  const starts=[]; for(const w of progs){starts.push([top,w.length/IW]);top+=w.length}
  return {slots,progs,starts,top};
}
// Changes when (and only when) the program must be rebuilt, rather than just its values.
export const graphKey=g=>JSON.stringify([g.nodes.map(n=>[n.id,n.type,Object.entries(n.prop||{}).map(([k,v])=>k==='stops'?[k,v.length]:[k,v]),Object.entries(n.in||{}).filter(([,v])=>typeof v==='string')]),g.links]);

// ---- graph building helpers ----
export function graph(build){ const g={nodes:[],links:[]}; let k=0;
  const N=(type,inp={},prop={})=>{ const n={id:'n'+(++k),type,x:0,y:0,in:{},prop:{...prop}}; g.nodes.push(n);
    for(const [name,val] of Object.entries(inp)){ if(val&&val.$)g.links.push({from:val.$,to:[n.id,name]}); else n.in[name]=val; }
    return new Proxy(n,{get:(t,p)=>p==='$'?[n.id,MAT_NODES[type].out[0].n]:p==='o'?name=>({$:[n.id,name]}):t[p]}); };
  const r=build(N); if(r&&r.$)N('output',{Surface:r}); layout(g,MAT_NODES); return g; }
export function layout(g,defs){ // columns by distance from the output
  const depth=new Map(), visit=(id,d,seen)=>{ if(seen.has(id))return; if((depth.get(id)??-1)>=d)return; depth.set(id,d); const s2=new Set(seen).add(id); for(const l of g.links)if(l.to[0]===id)visit(l.from[0],d+1,s2); };
  const outs=g.nodes.filter(n=>!g.links.some(l=>l.from[0]===n.id)); outs.forEach(n=>visit(n.id,0,new Set())); const cols={};
  for(const n of g.nodes){const d=depth.get(n.id)||0;(cols[d]??=[]).push(n)} for(const [d,ns] of Object.entries(cols)){let y=0;for(const n of ns){n.x=-d*230;n.y=y;y+=70+((defs[n.type].in.length+defs[n.type].out.length+Object.keys(defs[n.type].prop||{}).length)*23)}ns.forEach(n=>n.y-=y/2)} }
export const simple=(color,rough=.5,extra={})=>graph(N=>N('principled',{'Base Color':color,Roughness:rough,...extra}));
export const glow=(color,strength)=>graph(N=>N('emission',{Color:color,Strength:strength}));
