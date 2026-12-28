// Opens the public page like a visitor and starts the game. node tests/web.mjs [address]
import{open}from'./drive.mjs';const t0=Date.now(),b=await open(process.argv[2]||'https://dev-gu.github.io/Liminal/',{port:9400+Math.floor(Math.random()*500)});try{
console.log(await b.js(`for(let i=0;i<1500&&!window.G?.ready;i++)await new Promise(r=>setTimeout(r,60));if(!G?.ready)return 'NOT READY: '+document.querySelector('#loadt').textContent;const t=performance.now();await G.full();G.begin('31');G.play();await new Promise(r=>setTimeout(r,6000));return JSON.stringify({readyAfterMs:Math.round(t),info:G.info()})`),'total',((Date.now()-t0)/1000).toFixed(0)+' s',b.logs.slice(0,6));
await b.snap('shots/web.png');}finally{await b.close()}
