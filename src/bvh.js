// Binned SAH bounding volume hierarchy. Nodes are 8 floats: min xyz, leftOrFirst(u32), max xyz, count(u32; 0 = inner node).
// Children sit next to each other at [left, left+1].
const BINS = 16;
export function buildBVH(bounds, n, leafSize = 4) { // bounds: Float32Array, 6 per item
  const nodes = new Float32Array(Math.max(1, 2 * n) * 8), u = new Uint32Array(nodes.buffer), idx = new Uint32Array(n);
  for (let i = 0; i < n; i++) idx[i] = i;
  const cen = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) cen[i*3+k] = (bounds[i*6+k] + bounds[i*6+3+k]) * .5;
  let used = 1;
  const fit = (nd, a, c) => {
    let x0=1e30,y0=1e30,z0=1e30,x1=-1e30,y1=-1e30,z1=-1e30;
    for (let i = a; i < a + c; i++) { const o = idx[i]*6;
      if(bounds[o]<x0)x0=bounds[o]; if(bounds[o+1]<y0)y0=bounds[o+1]; if(bounds[o+2]<z0)z0=bounds[o+2];
      if(bounds[o+3]>x1)x1=bounds[o+3]; if(bounds[o+4]>y1)y1=bounds[o+4]; if(bounds[o+5]>z1)z1=bounds[o+5]; }
    const o = nd*8; nodes[o]=x0;nodes[o+1]=y0;nodes[o+2]=z0;nodes[o+4]=x1;nodes[o+5]=y1;nodes[o+6]=z1; u[o+3]=a;u[o+7]=c;
  };
  if (!n) return { nodes: new Float32Array(8), idx, count: 1 };
  fit(0, 0, n);
  const stack = [0, 0], bc = new Uint32Array(BINS), bb = new Float32Array(BINS*6), ra = new Float32Array(BINS), rc = new Uint32Array(BINS);
  while (stack.length) {
    const depth = stack.pop(), nd = stack.pop(), o = nd*8, first = u[o+3], count = u[o+7];
    if (count <= 1) continue;
    let bestCost = 1e30, bestAxis = -1, bestBin = 0, bestMin = 0, bestScale = 0;
    for (let ax = 0; ax < 3; ax++) {
      let lo = 1e30, hi = -1e30;
      for (let i = first; i < first+count; i++) { const c = cen[idx[i]*3+ax]; if (c<lo) lo=c; if (c>hi) hi=c; }
      if (hi - lo < 1e-9) continue;
      bc.fill(0); for (let b=0;b<BINS;b++){bb[b*6]=bb[b*6+1]=bb[b*6+2]=1e30;bb[b*6+3]=bb[b*6+4]=bb[b*6+5]=-1e30}
      const sc = BINS / (hi - lo);
      for (let i = first; i < first+count; i++) { const t = idx[i]; let b = (cen[t*3+ax]-lo)*sc|0; if (b>=BINS) b=BINS-1; bc[b]++; const q=b*6,p=t*6;
        for (let k=0;k<3;k++){ if(bounds[p+k]<bb[q+k])bb[q+k]=bounds[p+k]; if(bounds[p+3+k]>bb[q+3+k])bb[q+3+k]=bounds[p+3+k]; } }
      let x0=1e30,y0=1e30,z0=1e30,x1=-1e30,y1=-1e30,z1=-1e30,c=0;
      const grow=b=>{const q=b*6;if(bb[q]<x0)x0=bb[q];if(bb[q+1]<y0)y0=bb[q+1];if(bb[q+2]<z0)z0=bb[q+2];if(bb[q+3]>x1)x1=bb[q+3];if(bb[q+4]>y1)y1=bb[q+4];if(bb[q+5]>z1)z1=bb[q+5];c+=bc[b];
        return c?((x1-x0)*(y1-y0)+(y1-y0)*(z1-z0)+(z1-z0)*(x1-x0)):0};
      for (let b=BINS-1;b>0;b--){ ra[b]=grow(b); rc[b]=c; }
      x0=y0=z0=1e30;x1=y1=z1=-1e30;c=0;
      for (let b=0;b<BINS-1;b++){ const a=grow(b); if(!c||!rc[b+1])continue; const cost=a*c+ra[b+1]*rc[b+1]; if(cost<bestCost){bestCost=cost;bestAxis=ax;bestBin=b;bestMin=lo;bestScale=sc} }
    }
    const dx=nodes[o+4]-nodes[o],dy=nodes[o+5]-nodes[o+1],dz=nodes[o+6]-nodes[o+2],area=dx*dy+dy*dz+dz*dx;
    let mid;
    if (bestAxis < 0) { if (count <= leafSize) continue; mid = first + (count>>1); }
    else {
      if (count <= leafSize && bestCost + area >= area*count) continue;
      let i = first, j = first+count-1;
      while (i <= j) { let b=(cen[idx[i]*3+bestAxis]-bestMin)*bestScale|0; if(b>=BINS)b=BINS-1; if (b<=bestBin) i++; else { const t=idx[i];idx[i]=idx[j];idx[j]=t;j--; } }
      mid = i;
      if (depth > 26) { // keep the tree shallow enough for the GPU's fixed-size stack
        const ax=bestAxis; idx.subarray(first,first+count).sort((a,b)=>cen[a*3+ax]-cen[b*3+ax]); mid = first+(count>>1); }
    }
    if (mid === first || mid === first+count) mid = first + (count>>1);
    const l = used; used += 2;
    fit(l, first, mid-first); fit(l+1, mid, first+count-mid);
    u[o+3] = l; u[o+7] = 0; stack.push(l, depth+1, l+1, depth+1);
  }
  return { nodes: nodes.slice(0, used*8), idx, count: used };
}
export function meshBVH(pos) { // pos: 9 floats per triangle
  const n = pos.length/9, b = new Float32Array(n*6);
  for (let i=0;i<n;i++) for (let k=0;k<3;k++) { const a=pos[i*9+k],c=pos[i*9+3+k],d=pos[i*9+6+k]; b[i*6+k]=Math.min(a,c,d); b[i*6+3+k]=Math.max(a,c,d); }
  return buildBVH(b, n, 4);
}
// CPU ray cast against one mesh, used for picking and snapping. Returns {t, tri} or null.
export function castMesh(bvh, pos, o, d, tmax = 1e30) {
  const N = bvh.nodes, U = new Uint32Array(N.buffer, N.byteOffset, N.length), st = [0], inv = d.map(v => 1/(v||1e-20)); let best = null;
  while (st.length) {
    const q = st.pop()*8; let t0 = 0, t1 = best ? best.t : tmax;
    for (let k=0;k<3;k++){ let a=(N[q+k]-o[k])*inv[k], b=(N[q+4+k]-o[k])*inv[k]; if(a>b){const t=a;a=b;b=t} if(a>t0)t0=a; if(b<t1)t1=b; }
    if (t0 > t1) continue;
    const c = U[q+7], f = U[q+3];
    if (!c) { st.push(f, f+1); continue; }
    for (let i=f;i<f+c;i++){ const T=bvh.idx[i],p=T*9;
      const ax=pos[p],ay=pos[p+1],az=pos[p+2],e1x=pos[p+3]-ax,e1y=pos[p+4]-ay,e1z=pos[p+5]-az,e2x=pos[p+6]-ax,e2y=pos[p+7]-ay,e2z=pos[p+8]-az;
      const hx=d[1]*e2z-d[2]*e2y,hy=d[2]*e2x-d[0]*e2z,hz=d[0]*e2y-d[1]*e2x,a=e1x*hx+e1y*hy+e1z*hz; if(Math.abs(a)<1e-14)continue;
      const s=1/a,sx=o[0]-ax,sy=o[1]-ay,sz=o[2]-az,u=(sx*hx+sy*hy+sz*hz)*s; if(u<0||u>1)continue;
      const qx=sy*e1z-sz*e1y,qy=sz*e1x-sx*e1z,qz=sx*e1y-sy*e1x,v=(d[0]*qx+d[1]*qy+d[2]*qz)*s; if(v<0||u+v>1)continue;
      const t=(e2x*qx+e2y*qy+e2z*qz)*s; if(t>1e-6&&t<(best?best.t:tmax))best={t,tri:T}; }
  }
  return best;
}
