// The flashlight in a dark place: on, off, waved about, walking. Pictures right after each change, and the settled picture to compare with. node tests/torch.mjs name seed quality "Label"
import{open}from'./drive.mjs';const[name,seed='7',quality='high',label='The Dark Rooms']=process.argv.slice(2),b=await open(undefined,{port:9371+Math.floor(Math.random()*80),w:+process.env.W||1280,h:+process.env.H||720});try{
console.log(await b.js(`for(let i=0;i<400&&!window.G?.ready;i++)await new Promise(r=>setTimeout(r,100));await G.full();G.hold=true;G.opt.quality='${quality}';dispatchEvent(new Event('resize'));G.begin('${seed}');G.play();const S=G.S,P=G.P;
const wait=async()=>{for(let i=0;i<700;i++){await G.step(1);if(S.whole&&G.info().trans===undefined)return;await new Promise(r=>setTimeout(r,8))}};await wait();
dispatchEvent(new KeyboardEvent("keydown",{code:"KeyM"}));[...document.querySelectorAll("#mod button")].find(x=>x.textContent.startsWith('${label}')).click();await wait();
const out=[],shot=async n=>{await G.shot('${name}_'+n);out.push(n+' ev '+G.ev.toFixed(2)+' meter '+(+G.meter).toFixed(2))};P.pitch=-.12;await G.step(90);await shot('a_off');
P.torch=true;await G.step(1);await shot('b_on1');await G.step(3);await shot('b_on4');await G.step(10);await shot('b_on14');await G.step(80);await shot('b_onsettled');
P.torch=false;await G.step(1);await shot('c_off1');await G.step(4);await shot('c_off5');await G.step(15);await shot('c_off20');P.torch=true;await G.step(70);
for(let i=0;i<14;i++){G.aim(.06*Math.sin(i/14*3.14),0);await G.step(1)}await shot('d_wave');await G.step(3);await shot('d_wave3');await G.step(80);await shot('d_wavesettled');
G.auto={f:1};await G.step(40);await shot('e_walk');G.auto={f:0};await G.step(60);await shot('e_walksettled');return out.join('\\n')`))
}finally{console.log(b.logs.slice(0,4));await b.close()}
