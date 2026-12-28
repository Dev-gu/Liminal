// The performance panel (F9): how fast the game runs, what the graphics card is doing, and how much of its memory the game has asked for.
const MB=1048576, size=b=>b>=1024*MB?(b/1024/MB).toFixed(2)+' GB':Math.round(b/MB)+' MB', num=n=>n>=1e6?(n/1e6).toFixed(2)+' million':Math.round(n).toLocaleString('en-US');
const card=i=>{ if(!i)return'unknown'; const t=i.description||[i.vendor,i.architecture].filter(Boolean).join(' '); return t?t.replace(/\b[a-z]/g,c=>c.toUpperCase()).replace(/^Nvidia/,'NVIDIA').replace(/^Amd/,'AMD'):'unknown'; };
export class Perf {
  constructor(el,R,facts){ Object.assign(this,{el,R,facts,on:false,T:new Float32Array(1200),n:0,cpu:0,gpu:0,t:0}); this.big=document.createElement('b'); this.sub=document.createElement('span'); this.cv=document.createElement('canvas'); this.cv.width=600;this.cv.height=96; this.dl=document.createElement('dl'); const head=document.createElement('div');head.append(this.big,this.sub); el.append(head,this.cv,this.dl); this.rows={};
    if(R.dev.features.has('timestamp-query')){ const d=R.dev; this.q=d.createQuerySet({type:'timestamp',count:2}); this.qb=d.createBuffer({size:256,usage:GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC}); this.rb=d.createBuffer({size:256,usage:GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ}); } }
  toggle(v=!this.on){ this.on=v;this.el.hidden=!v;this.t=0;this.n=0; }
  frame(ms,cpu){ if(!this.on)return; if(ms>0&&ms<2000)this.T[this.n++%this.T.length]=ms; this.cpu+=(cpu-this.cpu)*.08; const now=performance.now(); if(now-this.t>250){this.t=now;this.show()} }
  // The time the card itself measures between the first and the last thing drawn in a frame
  begin(){ if(!this.on||!this.q||this.busy)return; const e=this.R.dev.createCommandEncoder(); e.beginComputePass({timestampWrites:{querySet:this.q,beginningOfPassWriteIndex:0}}).end(); this.R.dev.queue.submit([e.finish()]); this.open=true; }
  end(e){ if(!this.open)return; e.beginComputePass({timestampWrites:{querySet:this.q,endOfPassWriteIndex:1}}).end(); e.resolveQuerySet(this.q,0,2,this.qb,0); e.copyBufferToBuffer(this.qb,0,this.rb,0,16); }
  sent(){ if(!this.open)return; this.open=false;this.busy=true; this.rb.mapAsync(1).then(()=>{const[a,b]=new BigUint64Array(this.rb.getMappedRange(0,16));this.rb.unmap();const v=Number(b-a)/1e6;if(v>0&&v<2000)this.gpu+=(v-this.gpu)*(this.gpu?.1:1)}).catch(()=>{}).finally(()=>this.busy=false); }
  row(k,v){ let r=this.rows[k]; if(!r){const a=document.createElement('dt'),b=document.createElement('dd');a.textContent=k;this.dl.append(a,b);r=this.rows[k]=b} if(r.textContent!==v)r.textContent=v; }
  show(){ const N=Math.min(this.n,this.T.length); if(!N)return; const last=[];for(let t=0,i=this.n-1;i>=Math.max(0,this.n-N)&&t<1000;i--){const v=this.T[i%this.T.length];last.push(v);t+=v} const avg=last.reduce((a,b)=>a+b,0)/last.length,all=[...this.T.subarray(0,N)].sort((a,b)=>b-a),k=Math.max(1,Math.round(N/100)),low=all.slice(0,k).reduce((a,b)=>a+b,0)/k,f=this.facts(),m=this.R.mem;
    this.big.textContent=Math.round(1000/avg)+' FPS'; this.sub.textContent=avg.toFixed(1)+' ms per frame';
    const mean=all.reduce((a,b)=>a+b,0)/N; this.row('Average',Math.round(1000/mean)+' FPS'); this.row('Slowest 1%',Math.round(1000/low)+' FPS'); this.row('Longest frame',all[0].toFixed(1)+' ms');
    this.row('Graphics card time',this.q?(this.gpu?this.gpu.toFixed(1)+' ms':'measuring'):'about '+f.wait.toFixed(1)+' ms'); this.row('Processor time',this.cpu.toFixed(1)+' ms');
    this.row('Screen',f.pace[1]>1?`${f.pace[0]} Hz, draws 1 in ${f.pace[1]}`:f.pace[0]+' Hz');
    this.row('Graphics card',card(this.R.info)); const sum=m.tex+m.pic+m.world; this.row('VRAM (estimate)',size(sum)); this.row('· surfaces',size(m.tex)); this.row('· world and models',size(m.world)); this.row('· picture',size(m.pic));
    const js=performance.memory?.usedJSHeapSize; if(js)this.row('Memory (browser)',size(js));
    for(const[a,b]of f.rows)this.row(a,typeof b==='number'?num(b):b); this.draw(); }
  // The last frames as a line, with 60 and 30 frames a second marked
  draw(){ const c=this.cv,g=c.getContext('2d'),W=c.width,H=c.height,n=Math.min(this.n,W/2); let top=40; for(let i=0;i<n;i++)top=Math.max(top,Math.min(120,this.T[(this.n-1-i)%this.T.length]*1.1)); const y=v=>H-Math.min(v,top)/top*(H-4)-2; g.clearRect(0,0,W,H); g.font='16px Consolas,monospace'; for(const[v,t]of[[16.67,'60'],[33.33,'30']]){g.fillStyle='#ffffff30';g.fillRect(0,y(v),W,1);g.fillStyle='#b5ac86';g.fillText(t,2,y(v)-4)} g.strokeStyle='#f5dc6b';g.lineWidth=2;g.beginPath(); for(let i=0;i<n;i++){const X=W-1-i*2,Y=y(this.T[(this.n-1-i)%this.T.length]);i?g.lineTo(X,Y):g.moveTo(X,Y)} g.stroke(); }
}
