// A list of numbers that grows: as quick to fill as a plain array, without taking the memory of one
export class Grow {
  constructor(T = Float32Array, n = 1024) { this.T = T; this.a = new T(n); this.length = 0; }
  more(n) { if (this.length + n > this.a.length) { const b = new this.T(Math.max(this.a.length * 2, this.length + n)); b.set(this.a); this.a = b; } }
  one(x) { const n = this.length; if (n + 1 > this.a.length) this.more(1); this.a[n] = x; this.length = n + 1; }
  two(x, y) { const n = this.length; if (n + 2 > this.a.length) this.more(2); const a = this.a; a[n] = x; a[n + 1] = y; this.length = n + 2; }
  three(x, y, z) { const n = this.length; if (n + 3 > this.a.length) this.more(3); const a = this.a; a[n] = x; a[n + 1] = y; a[n + 2] = z; this.length = n + 3; }
  done() { return this.a.slice(0, this.length); }
}
