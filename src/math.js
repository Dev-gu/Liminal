// Vectors are plain arrays. Matrices are 16-element column-major arrays (like WebGPU).
export const V = {
  add:(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]], sub:(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],
  mul:(a,s)=>[a[0]*s,a[1]*s,a[2]*s], mad:(a,b,s)=>[a[0]+b[0]*s,a[1]+b[1]*s,a[2]+b[2]*s],
  dot:(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2], cross:(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],
  len:a=>Math.hypot(a[0],a[1],a[2]), norm:a=>{const l=Math.hypot(a[0],a[1],a[2])||1;return[a[0]/l,a[1]/l,a[2]/l]},
  lerp:(a,b,t)=>a.map((x,i)=>x+(b[i]-x)*t),
};
export const DEG = Math.PI/180;
export const clamp=(x,a,b)=>x<a?a:x>b?b:x;
export const M = {
  id:()=>[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],
  mul(a,b){const o=new Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++)o[c*4+r]=a[r]*b[c*4]+a[4+r]*b[c*4+1]+a[8+r]*b[c*4+2]+a[12+r]*b[c*4+3];return o},
  trans:t=>[1,0,0,0,0,1,0,0,0,0,1,0,t[0],t[1],t[2],1],
  scale:s=>[s[0],0,0,0,0,s[1],0,0,0,0,s[2],0,0,0,0,1],
  // Blender's default XYZ euler: rotate about X first, then Y, then Z. Radians.
  euler(e){const[a,b,c]=e,ca=Math.cos(a),sa=Math.sin(a),cb=Math.cos(b),sb=Math.sin(b),cc=Math.cos(c),sc=Math.sin(c);
    return[cb*cc,cb*sc,-sb,0, sa*sb*cc-ca*sc,sa*sb*sc+ca*cc,sa*cb,0, ca*sb*cc+sa*sc,ca*sb*sc-sa*cc,ca*cb,0, 0,0,0,1]},
  toEuler(m){const sx=Math.hypot(m[0],m[1],m[2])||1,sy=Math.hypot(m[4],m[5],m[6])||1,sz=Math.hypot(m[8],m[9],m[10])||1;
    const r20=m[2]/sx,cb=Math.hypot(m[0]/sx,m[1]/sx);
    if(cb>1e-6)return[Math.atan2(m[6]/sy,m[10]/sz),Math.atan2(-r20,cb),Math.atan2(m[1]/sx,m[0]/sx)];
    return[Math.atan2(-m[9]/sz,m[5]/sy),Math.atan2(-r20,cb),0]},
  trs:(t,r,s)=>{const m=M.euler(r);for(let i=0;i<3;i++){m[i]*=s[0];m[4+i]*=s[1];m[8+i]*=s[2]}m[12]=t[0];m[13]=t[1];m[14]=t[2];return m},
  decompose(m){let s=[Math.hypot(m[0],m[1],m[2]),Math.hypot(m[4],m[5],m[6]),Math.hypot(m[8],m[9],m[10])];
    const q=m.slice();if(M.det3(m)<0){s[0]=-s[0];q[0]=-q[0];q[1]=-q[1];q[2]=-q[2]}return{loc:[m[12],m[13],m[14]],rot:M.toEuler(q),scale:s}},
  det3:m=>m[0]*(m[5]*m[10]-m[6]*m[9])-m[4]*(m[1]*m[10]-m[2]*m[9])+m[8]*(m[1]*m[6]-m[2]*m[5]),
  inv(m){ // affine inverse
    const d=M.det3(m),k=Math.abs(d)<1e-20?0:1/d,o=new Array(16).fill(0);
    o[0]=(m[5]*m[10]-m[6]*m[9])*k;o[4]=(m[8]*m[6]-m[4]*m[10])*k;o[8]=(m[4]*m[9]-m[8]*m[5])*k;
    o[1]=(m[9]*m[2]-m[1]*m[10])*k;o[5]=(m[0]*m[10]-m[8]*m[2])*k;o[9]=(m[8]*m[1]-m[0]*m[9])*k;
    o[2]=(m[1]*m[6]-m[5]*m[2])*k;o[6]=(m[4]*m[2]-m[0]*m[6])*k;o[10]=(m[0]*m[5]-m[4]*m[1])*k;
    for(let r=0;r<3;r++)o[12+r]=-(o[r]*m[12]+o[4+r]*m[13]+o[8+r]*m[14]);o[15]=1;return o},
  pt:(m,p)=>[m[0]*p[0]+m[4]*p[1]+m[8]*p[2]+m[12],m[1]*p[0]+m[5]*p[1]+m[9]*p[2]+m[13],m[2]*p[0]+m[6]*p[1]+m[10]*p[2]+m[14]],
  dir:(m,p)=>[m[0]*p[0]+m[4]*p[1]+m[8]*p[2],m[1]*p[0]+m[5]*p[1]+m[9]*p[2],m[2]*p[0]+m[6]*p[1]+m[10]*p[2]],
  // Camera matrix: looks down its own -Z, +Y up (same as Blender).
  look(eye,at,up=[0,0,1]){const z=V.norm(V.sub(eye,at));let x=V.cross(up,z);if(V.len(x)<1e-6)x=[1,0,0];x=V.norm(x);const y=V.cross(z,x);return[...x,0,...y,0,...z,0,...eye,1]},
  axis(a,t){a=V.norm(a);const c=Math.cos(t),s=Math.sin(t),k=1-c,[x,y,z]=a;return[c+x*x*k,y*x*k+z*s,z*x*k-y*s,0,x*y*k-z*s,c+y*y*k,z*y*k+x*s,0,x*z*k+y*s,y*z*k-x*s,c+z*z*k,0,0,0,0,1]},
};
export const Q = {
  fromM(m){const sx=Math.hypot(m[0],m[1],m[2]),sy=Math.hypot(m[4],m[5],m[6]),sz=Math.hypot(m[8],m[9],m[10]);
    const a=m[0]/sx,b=m[5]/sy,c=m[10]/sz,t=a+b+c,r=(i,s)=>m[i]/s;
    let q;if(t>0){const s=Math.sqrt(t+1)*2;q=[(r(6,sy)-r(9,sz))/s,(r(8,sz)-r(2,sx))/s,(r(1,sx)-r(4,sy))/s,s/4]}
    else if(a>b&&a>c){const s=Math.sqrt(1+a-b-c)*2;q=[s/4,(r(4,sy)+r(1,sx))/s,(r(8,sz)+r(2,sx))/s,(r(6,sy)-r(9,sz))/s]}
    else if(b>c){const s=Math.sqrt(1+b-a-c)*2;q=[(r(4,sy)+r(1,sx))/s,s/4,(r(9,sz)+r(6,sy))/s,(r(8,sz)-r(2,sx))/s]}
    else{const s=Math.sqrt(1+c-a-b)*2;q=[(r(8,sz)+r(2,sx))/s,(r(9,sz)+r(6,sy))/s,s/4,(r(1,sx)-r(4,sy))/s]}
    const l=Math.hypot(...q);return q.map(v=>v/l)},
  slerp(a,b,t){let d=a[0]*b[0]+a[1]*b[1]+a[2]*b[2]+a[3]*b[3];if(d<0){b=b.map(v=>-v);d=-d}
    let u=1-t,v=t;if(d<.9995){const h=Math.acos(d),s=Math.sin(h);u=Math.sin(u*h)/s;v=Math.sin(t*h)/s}const q=a.map((x,i)=>x*u+b[i]*v),l=Math.hypot(...q);return q.map(x=>x/l)},
  toM(q){const[x,y,z,w]=q;return[1-2*(y*y+z*z),2*(x*y+z*w),2*(x*z-y*w),0,2*(x*y-z*w),1-2*(x*x+z*z),2*(y*z+x*w),0,2*(x*z+y*w),2*(y*z-x*w),1-2*(x*x+y*y),0,0,0,0,1]},
};
export function rng(seed=1){let s=seed>>>0;return()=>{s=(s+0x6D2B79F5)>>>0;let t=s;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return((t^(t>>>14))>>>0)/4294967296}}
// Smooth 2D value noise for terrain
const h2=(x,y)=>{let n=Math.imul(x,374761393)+Math.imul(y,668265263)|0;n=Math.imul(n^(n>>>13),1274126177);return((n^(n>>>16))>>>0)/4294967296};
export function noise2(x,y){const i=Math.floor(x),j=Math.floor(y);let u=x-i,v=y-j;u=u*u*u*(u*(u*6-15)+10);v=v*v*v*(v*(v*6-15)+10);
  const a=h2(i,j),b=h2(i+1,j),c=h2(i,j+1),d=h2(i+1,j+1);return(a+(b-a)*u+(c-a)*v+(a-b-c+d)*u*v)*2-1}
export const fbm2=(x,y,o=4)=>{let s=0,a=.5;for(let i=0;i<o;i++){s+=a*noise2(x,y);x=x*2.03+17.1;y=y*2.03+9.2;a*=.5}return s};
