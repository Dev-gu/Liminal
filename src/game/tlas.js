// Turns a list of placed objects into the renderer's instance records and the tree over them. Used here and in the worker.
import { buildBVH } from '../bvh.js'; import { M } from '../math.js';
// items: [mesh record, matrix, flags, random 0..1, material table]
export function buildInstances(I,slotBase,nMat){ const n=I.length,B=new Float32Array(n*6); for(let i=0;i<n;i++){const[g,m]=I[i],b=g.bb;for(let r=0;r<3;r++){let a=m[12+r],c=a;for(let k=0;k<3;k++){const x=m[k*4+r]*b[k],y=m[k*4+r]*b[3+k];a+=Math.min(x,y);c+=Math.max(x,y)}B[i*6+r]=a-1e-4;B[i*6+3+r]=c+1e-4}}
  const t=buildBVH(B,n,1),D=new Float32Array(n*32),W=new Uint32Array(D.buffer); for(let j=0;j<n;j++){const[g,m,fl,rd,tb]=I[t.idx[j]],v=M.inv(m),o=j*32;for(let r=0;r<3;r++)for(let c=0;c<4;c++){D[o+r*4+c]=v[c*4+r];D[o+12+r*4+c]=m[c*4+r]}W[o+24]=g.root;W[o+25]=g.tri;W[o+26]=slotBase+(tb||0)*nMat;W[o+27]=1;D[o+28]=rd;W[o+29]=fl} return{n,nodes:t.nodes,D}; }
