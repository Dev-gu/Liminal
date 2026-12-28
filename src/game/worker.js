// Builds areas off the main thread, already in the GPU's layout, so walking never stutters.
import { genChunk } from './build.js'; import { packGeo } from './pack.js';
const bufs=g=>[g.N.buffer,g.T.buffer,g.A.buffer];
onmessage=e=>{ const q=e.data;
  const{seed,cx,cy,ox,oy,id,mem}=q;const c=genChunk(seed,cx,cy,{...mem,ox,oy});const geo=packGeo(c.geo),water=c.water&&packGeo(c.water);postMessage({id,c:{...c,geo,water}},[geo,water].filter(Boolean).flatMap(bufs)) };
