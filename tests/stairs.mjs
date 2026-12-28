// Walks a whole flight of stairs down and up again, and flies through the floors. node tests/stairs.mjs [seed]
import{open}from'./drive.mjs';const seed=process.argv[2]||'7',b=await open(undefined,{port:9400+Math.floor(Math.random()*500)});try{
console.log(await b.js(`for(let i=0;i<600&&!window.G?.ready;i++)await new Promise(r=>setTimeout(r,50));await G.full();const out=[];const S=G.S,P=G.P;G.hold=true;G.opt.quality='low';dispatchEvent(new Event('resize'));G.begin('${seed}');G.play();
const wait=async()=>{for(let i=0;i<500;i++){await G.step(1);if(S.whole&&G.info().trans===undefined)return i;await new Promise(r=>setTimeout(r,8))}return 'never'};await wait();
const info=()=>'floor '+S.fl+' at '+[P.x,P.y,P.z].map(v=>v.toFixed(2)).join()+' ground '+S.floor(P.x,P.y).toFixed(2)+' errors '+G.R.errors.length;let jump=0;
const go=async(x,y)=>{let n=0;while(Math.hypot(x-P.x,y-P.y)>.25&&n++<400){P.yaw=Math.atan2(-(x-P.x),y-P.y);G.auto={f:1};const z=P.z+P.h;await G.step(1);jump=Math.max(jump,Math.abs(P.z+P.h-z))}G.auto={f:0};return n};
dispatchEvent(new KeyboardEvent("keydown",{code:"KeyM"}));[...document.querySelectorAll("#mod button")].find(x=>x.textContent.startsWith('Stairs down')).click();await wait();out.push('top: '+info());
const xa=P.x,xb=xa+3.1;P.pitch=-.15;for(const[x,y]of[[xa,9.6],[xb,9.6],[xb,1.6]])out.push('steps '+await go(x,y)+' '+info());await G.shot('st1');out.push('waiting '+await wait());P.yaw+=Math.PI;await G.step(40);await G.shot('st2');
for(const[x,y]of[[xb,9.6],[xa,9.6],[xa,1.6]])out.push('steps '+await go(x,y)+' '+info());await G.shot('st3');out.push('biggest jump of the eye in one frame '+jump.toFixed(3));
G.free(true);for(const dz of[-2.2,-3,-3,3,3,3,3]){G.free().z+=dz;await wait();out.push('flying at '+G.free().z.toFixed(2)+' floor '+S.fl+' wait '+S.wait.size)}out.push("space left "+S.pool.room+" of 1000000");G.free(false);await wait();out.push('landed: '+info());
return out.join('\\n')+G.R.errors.slice(0,3).join('\\n').slice(0,900)`),b.logs.slice(0,6))}finally{await b.close()}
