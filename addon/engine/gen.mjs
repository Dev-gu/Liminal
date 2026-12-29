// Builds the rooms inside a volume for the Blender add-on, with the game's own generator.
// node gen.mjs request.json result.bin
// The request says which squares of which floors lie inside the volume (Python works that out from the shape it is given) and what should be different.
// The result: "LIMV", length of a JSON head, the head, then arrays of numbers. Everything is in metres round the volume's origin; the lowest floor is at z = 0.
import { readFileSync, writeFileSync } from 'node:fs';
import { hook, Q, K, SIZE, FH, H, TALL, HIGH, U, hash, floorSeed, special, dress, flatRoom, rect, wearAt, poolLevel } from './src/game/plan.js';
import { genChunk, look } from './src/game/build.js'; import { MAT } from './src/game/worldgen.js'; import { themeOf, THEMES } from './src/game/themes.js';
const q = JSON.parse(readFileSync(process.argv[2], 'utf8')), S = q.settings || {}, base = q.seed | 0, [PX, PY] = q.place, FL0 = q.floor, N = q.masks.length, W = q.w, D = q.h, X0 = PX * K + q.x, Y0 = PY * K + q.y;
const NAME = []; for (const k in MAT) NAME[MAT[k]] = k;
const masks = q.masks.map(m => Buffer.from(m, 'base64'));
const inside = (fl, x, y) => { const k = FL0 - fl, i = x - X0, j = y - Y0; if (k < 0 || k >= N || i < 0 || j < 0 || i >= W || j >= D) return false; const b = j * W + i; return (masks[k][b >> 3] >> (b & 7) & 1) === 1; };
const all = (fl, x0, y0, x1, y1) => { for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) if (!inside(fl, x, y)) return false; return true; };
const whole = (fl, x, y) => all(fl, x * K, y * K, x * K + K, y * K + K), core = (fl, x, y) => all(fl, x * K + 3, y * K + 1, x * K + 9, y * K + 11);

// ---- stairs, pits, halls that turn: only where the volume has room for all of them ----
const natural = new Map(), forced = new Map(), at = (f, x, y) => f + '|' + x + '|' + y;
const chunks = []; for (let y = Math.floor(Y0 / K); y <= Math.floor((Y0 + D) / K); y++) for (let x = Math.floor(X0 / K); x <= Math.floor((X0 + W) / K); x++) chunks.push([x, y]);
const keep = (v, f, x, y) => { switch (v) {
  case 'down': return S.stairs !== 'none' && core(f, x, y) && core(f + 1, x, y); case 'up': return S.stairs !== 'none' && core(f, x, y) && core(f - 1, x, y);
  case 'pits': return S.pits !== false && whole(f, x, y) && whole(f + 1, x, y); case 'land': return S.pits !== false && whole(f, x, y) && whole(f - 1, x, y);
  case 'twist': return S.twists !== false && whole(f, x, y) && whole(f, x, y + 1); case 'twist2': return S.twists !== false && whole(f, x, y) && whole(f, x, y - 1);
  case 'loop': return S.loops === true && whole(f, x, y); case 'show': return whole(f, x, y); } return false; };
const real = (f, x, y) => { const k = at(f, x, y); if (forced.has(k)) return forced.get(k); const v = special(base, f, x, y); return v && keep(v, f, x, y) ? v : null; };
if (S.stairs !== 'none') for (let k = 1; k < N; k++) { const f = FL0 - k; if (S.stairs !== 'always' && chunks.some(([x, y]) => real(f, x, y) === 'down')) continue; // every floor gets a way down
  const ok = chunks.filter(([x, y]) => core(f, x, y) && core(f + 1, x, y) && !real(f, x, y) && !real(f + 1, x, y)); if (!ok.length || chunks.some(([x, y]) => real(f, x, y) === 'down')) continue; const [x, y] = ok[hash(base, f, 4401) % ok.length]; forced.set(at(f, x, y), 'down'); forced.set(at(f + 1, x, y), 'up'); }
hook.special = (v, b, f, x, y) => { const k = at(f, x, y); if (forced.has(k)) return forced.get(k); return v && keep(v, f, x, y) ? v : null; };

// ---- what the volume and the person change about the rooms ----
const over = q.rooms || {}, allowed = S.themes?.length ? S.themes : null;
hook.tall = (R, fl) => { if (S.tall === false) return 0; for (let f = 1; f <= R.lv; f++) { if (FL0 - fl + f >= N) return f - 1; for (let y = R.bb[2]; y < R.bb[3]; y++) for (let x = R.bb[0]; x < R.bb[1]; x++) if (inside(fl, x, y) && !inside(fl - f, x, y)) return f - 1; } return R.lv; };
const change = (R, o) => { const id = v => typeof v === 'number' && v >= 0; if (id(o.theme)) { R.pat = o.theme; R.mix = null; } if (id(o.wall) || id(o.floor) || id(o.ceiling)) { const m = R.mix || [R.pat, R.pat, R.pat]; R.mix = [id(o.wall) ? o.wall : m[0], id(o.floor) ? o.floor : m[1], id(o.ceiling) ? o.ceiling : m[2]]; }
  if (o.height > 0 && !R.lv) { R.H = Math.max(1, Math.min(HIGH, o.height)); R.low = R.H < 1.8; } if (typeof o.level === 'number' && !R.z) R.fz = Math.max(-.17, Math.min(.17, o.level)); if (typeof o.forgotten === 'number') R.w = Math.max(0, Math.min(6, o.forgotten)); if (typeof o.dark === 'boolean') R.dark = o.dark;
  if (o.inner) R.inner = o.inner; if (o.made) { R.made = o.made.length ? o.made : null; if (R.made) R.inner = 'none'; } if (o.lamps) R.lamps = o.lamps; if (typeof o.more === 'number') R.more = o.more; };
hook.room = (R, b, fl) => { if (R.type) return; R.more = S.more ?? 1; if (!R.z) { if (allowed && !allowed.includes(R.pat)) { R.pat = allowed[R.id % allowed.length]; R.mix = null; } if (S.mix === false) R.mix = null; }
  if (S.low === false && R.low) { R.low = false; R.H = H; } if (S.made === false && R.made) R.made = null; if (S.lamps && !R.z) R.lamps = S.lamps; const o = over[R.id + '@' + fl]; if (o) change(R, o); };
if (typeof S.warp === 'number') hook.warp = S.warp;
// Rooms the person put there themself
const spawned = new Map(); for (const e of q.extra || []) { const f = FL0 - e.level, x = PX * K + e.x, y = PY * K + e.y, w = e.w, h = e.h, id = hash(base, 7001, e.uid), c = Math.max(1, Math.floor(Math.min(w, h) * .3)), O = rect(x, y, x + w, y + h);
  let L = [O]; const a = Math.max(1, Math.round(w * .36)), d = Math.max(1, Math.round(h * .36)); if (e.shape === 'cut') { O[4] = x + y + c; O[5] = x + y + w + h - c; O[6] = x - y + c - h; O[7] = x - y + w - c; } else if (e.shape === 'L') L = [rect(x, y, x + a, y + h), rect(x, y, x + w, y + d)]; else if (e.shape === 'cross') L = [rect(x + ((w - a) >> 1), y, x + ((w - a) >> 1) + a, y + h), rect(x, y + ((h - d) >> 1), x + w, y + ((h - d) >> 1) + d)]; else if (e.shape === 'T') L = [rect(x + ((w - a) >> 1), y, x + ((w - a) >> 1) + a, y + h), rect(x, y + h - d, x + w, y + h)]; else if (e.shape === 'U') L = [rect(x, y, x + a, y + h), rect(x + w - a, y, x + w, y + h), rect(x, y, x + w, y + d)];
  const R = flatRoom(id, { pr: 8, kind: e.kind || (Math.min(w, h) >= 14 ? 'vast' : Math.min(w, h) >= 8 ? 'big' : Math.min(w, h) <= 3 ? 'hall' : 'room'), O: L, bb: [x, x + w, y, y + h], v: [1, 2, 3, 4, 5, 6].map(k => U(id, k)), w: 0, lv: Math.max(0, Math.min(2, e.tall || 0)), mine: e.uid, echo: 0 });
  over[id + '@' + f] = { theme: 0, ...e.set, ...(over[id + '@' + f] || {}) }; dress(R, base, f, floorSeed(base, f)); (spawned.get(f) || spawned.set(f, []).get(f)).push(R); for (let g = 1; g <= R.lv; g++) (spawned.get(f - g) || spawned.set(f - g, []).get(f - g)).push({ ...R, id: hash(id, g), pr: 9.5, type: 'void', of: id, below: g }); }
hook.extra = (b, fl) => spawned.get(fl) || [];
hook.fits = (R, fl, x, y) => inside(fl, x, y) && (R.type !== 'void' || inside(fl + R.below, x, y));
const OUT = flatRoom(1, { type: 'void', out: true, H: 0 });
hook.cut = (R, L, fl, ax, ay, w) => { const n = R.push(OUT) - 1; for (let y = 0; y < w; y++) for (let x = 0; x < w; x++) if (!inside(fl, x + ax, y + ay)) L.fill(n, (y * w + x) * 4, (y * w + x) * 4 + 4); };

// ---- keeping apart what belongs to which room ----
const rooms = [], index = new Map(), LIT = new Set(['lamp', 'lampOff', 'flickA', 'flickB', 'flickC', 'lampB', 'lampC', 'lampRed', 'poolLamp', 'glowW', 'glowC', 'glowN', 'glowG', 'glowP', 'glowB'].map(k => MAT[k]));
const roomNo = (R, fl) => { const id = (R.of ?? R.id) + '@' + (fl + (R.below || 0)); let i = index.get(id); if (i === undefined) { index.set(id, i = rooms.length); rooms.push({ id, i }); } const o = rooms[i]; if (!R.of && o.name === undefined) { const t = R.z || R.wet ? { n: 'The Pools', id: -1 } : themeOf(R.pat), m = R.z ? null : R.mix; Object.assign(o, { name: t.n, theme: R.pat, mix: m, level: FL0 - fl, fl, kind: R.sp === 'down' || R.sp === 'up' ? 'stairs' : R.sp?.startsWith('twist') ? 'twist' : R.sp || R.kind, H: R.H, fz: R.fz, lv: R.lv, forgotten: R.w, dark: !!R.dark, made: R.made || [], inner: R.inner, low: !!R.low, pool: !!R.z, mine: R.mine ?? null, sum: [0, 0, 0], bb: [1e9, 1e9, -1e9, -1e9] }); } return i; };
let cur = null; // the chunk being built
const soups = new Map(), props = [], lights = [], opens = [];
hook.tris = (t, water, { roomAt, here }) => { const { fl } = cur, find = (x, y, nx, ny) => { for (const d of [.03, .12, -.03, .3, -.12]) { const R = roomAt(x + nx * d, y + ny * d); if (!R || R.out) continue; if (R.type === 'block') return here || null; return R; } return here || null; };
  for (let i = 0; i < t.n; i++) { const p = i * 9, x = (t.pos[p] + t.pos[p + 3] + t.pos[p + 6]) / 3, y = (t.pos[p + 1] + t.pos[p + 4] + t.pos[p + 7]) / 3, z = (t.pos[p + 2] + t.pos[p + 5] + t.pos[p + 8]) / 3, nz = t.nrm[p + 2], R = find(x, y, t.nrm[p], t.nrm[p + 1]); if (!R) { t.mat[i] |= 0x7fff << 14; continue; }
    const cls = water ? 4 : LIT.has(t.mat[i]) ? 3 : R.type !== 'void' && nz > .9 && Math.abs(z - R.fz) < .03 ? 1 : R.type !== 'void' && z > R.H - .03 && Math.abs(z - R.H) < .06 || R.type !== 'void' && nz < -.9 && z > R.H - .5 ? 2 : 0; t.mat[i] |= cls << 11 | roomNo(R, fl) << 14; } };
hook.tag = ({ roomAt, here, ox, oy, lights: L, props: P, gates }) => { const { fl } = cur, own = m => { const R = roomAt(m[0] - ox, m[1] - oy); return R && !R.out ? roomNo(R.type === 'block' ? here || R : R, fl) : here ? roomNo(here, fl) : -1; }; const by = new Map(); P.forEach((p, i) => { p.room = own([p.m[12], p.m[13]]); by.set(p.m, i); }); for (const l of L) { l.room = own([l.a[0] + l.b[0] / 2 + l.c[0] / 2, l.a[1] + l.b[1] / 2 + l.c[1] / 2]); l.prop = by.get(l.by) ?? -1; delete l.by; } };
// Straight stretches are cut along a wide grid, so that wear, which is kept at the corners, meets exactly from one piece to the next
function cut(t, step) { const P = [], Nn = [], T = [], M = [], side = (poly, a, k) => { const lo = [], hi = []; for (let i = 0; i < poly.length; i++) { const p = poly[i], r = poly[(i + 1) % poly.length], d = p[a] - k, e = r[a] - k; if (d <= 1e-6) lo.push(p); if (d >= -1e-6) hi.push(p); if (d < -1e-6 && e > 1e-6 || d > 1e-6 && e < -1e-6) { const s = d / (d - e), v = p.map((c, j) => c + (r[j] - c) * s); lo.push(v); hi.push(v); } } return [lo, hi]; };
  for (let i = 0; i < t.n; i++) { let L = [[0, 1, 2].map(k => [...t.pos.subarray(i * 9 + k * 3, i * 9 + k * 3 + 3), ...t.nrm.subarray(i * 9 + k * 3, i * 9 + k * 3 + 3), ...t.uv.subarray(i * 6 + k * 2, i * 6 + k * 2 + 2)])]; if ((t.mat[i] >> 11 & 7) !== 3) for (const a of [0, 1]) { const out = []; for (let poly of L) { const lo = Math.min(...poly.map(p => p[a])), hi = Math.max(...poly.map(p => p[a])); for (let k = Math.floor(lo / step + 1e-4) + 1; k * step < hi - 1e-4 && poly.length > 2; k++) { const [x, y] = side(poly, a, k * step); if (x.length > 2) out.push(x); poly = y; } if (poly.length > 2) out.push(poly); } L = out; }
    for (const v of L) for (let k = 2; k < v.length; k++) { for (const p of [v[0], v[k - 1], v[k]]) { P.push(p[0], p[1], p[2]); Nn.push(p[3], p[4], p[5]); T.push(p[6], p[7]); } M.push(t.mat[i]); } } return { pos: P, nrm: Nn, uv: T, mat: M, n: M.length }; }

const put = (geo, c, fl, warped) => { const g = warped ? geo : cut(geo, 2 * Q), ox = (c.cx - PX) * SIZE, oy = (c.cy - PY) * SIZE, z = (FL0 - fl) * FH, memo = new Map(), wear = (x, y) => { const k = Math.round(x * 200) * 1e5 + Math.round(y * 200); let v = memo.get(k); if (!v) memo.set(k, v = poolLevel(base, fl) ? [.1, 0] : wearAt(base, fl, x / Q, y / Q)); return v; };
  for (let i = 0; i < g.n; i++) { const m = g.mat[i], r = m >>> 14; if (r === 0x7fff) continue; const cls = m >> 11 & 7, key = r * 8 + cls; let s = soups.get(key); if (!s) soups.set(key, s = { room: r, cls, pos: [], nrm: [], uv: [], wear: [], mat: [] }); for (let k = 0; k < 3; k++) { const p = i * 9 + k * 3, x = g.pos[p] + ox, y = g.pos[p + 1] + oy; s.pos.push(x, y, g.pos[p + 2] + z); s.nrm.push(g.nrm[p], g.nrm[p + 1], g.nrm[p + 2]); s.uv.push(g.uv[i * 6 + k * 2], g.uv[i * 6 + k * 2 + 1]); s.wear.push(...wear(x + PX * SIZE, y + PY * SIZE)); } s.mat.push(m & 2047); } };
for (let k = 0; k < N; k++) { const fl = FL0 - k; for (const [cx, cy] of chunks) { let any = false; for (let y = cy * K - 1; y <= cy * K + K && !any; y++) for (let x = cx * K - 1; x <= cx * K + K && !any; x++) any = inside(fl, x, y); if (!any) continue; cur = { fl, cx, cy };
  const c = genChunk(floorSeed(base, fl), cx, cy, { base, fl, n: 0, ox: PX, oy: PY }), z = k * FH; put(c.geo, c, fl, !!c.wp); if (c.water) put(c.water, c, fl, !!c.wp);
  const p0 = props.length; for (const p of c.props) props.push({ k: p.k, m: [...p.m.slice(0, 14), p.m[14] + z, 1].map(v => +v.toFixed(5)), g: p.g || 0, room: p.room }); for (const l of c.lights) { const m = { a: [l.a[0], l.a[1], l.a[2] + z], b: l.b, c: l.c, e: l.e, mat: NAME[l.mat], o: l.o || 0, room: l.room ?? -1, prop: l.prop >= 0 ? l.prop + p0 : -1 }; lights.push(m); }
  // the cells each room really has
  for (let y = 0; y < K; y++) for (let x = 0; x < K; x++) for (let t = 0; t < 4; t++) { const R = c.rooms[c.tri[(y * K + x) * 4 + t]]; if (!R || R.type) continue; const i = index.get(R.id + '@' + fl); if (i === undefined) continue; const o = rooms[i], X = (cx - PX) * SIZE + (x + .5) * Q, Y = (cy - PY) * SIZE + (y + .5) * Q; o.sum[0] += X; o.sum[1] += Y; o.sum[2]++; o.bb = [Math.min(o.bb[0], X - Q / 2), Math.min(o.bb[1], Y - Q / 2), Math.max(o.bb[2], X + Q / 2), Math.max(o.bb[3], Y + Q / 2)]; } } }
for (const o of rooms) { if (o.name === undefined) { o.name = 'Hall above'; o.level = 0; o.kind = 'void'; continue; } const n = o.sum[2] || 1; o.area = +(n / 4 * Q * Q).toFixed(1); o.mid = [o.sum[0] / n, o.sum[1] / n]; delete o.sum; }

// ---- writing it down ----
const parts = [], arr = (A, T) => { const b = Buffer.from(new T(A).buffer), at = parts.reduce((s, p) => s + p.length, 0); parts.push(b, Buffer.alloc((4 - b.length % 4) % 4)); return at; }, meshes = [];
for (const s of soups.values()) meshes.push({ room: s.room, cls: s.cls, n: s.mat.length, pos: arr(s.pos, Float32Array), nrm: arr(s.nrm, Float32Array), uv: arr(s.uv, Float32Array), wear: arr(s.wear, Float32Array), mat: arr(s.mat, Uint32Array) });
const used = [...new Set([...soups.values()].flatMap(s => [...new Set(s.mat)]))]; let head = Buffer.from(JSON.stringify({ rooms, meshes, lights, props, names: Object.fromEntries(used.map(i => [i, NAME[i]])), stairs: [...forced.keys()].length }));
head = Buffer.concat([head, Buffer.alloc((4 - head.length % 4) % 4, 32)]); const n = Buffer.alloc(4); n.writeUInt32LE(head.length); writeFileSync(process.argv[3], Buffer.concat([Buffer.from('LIMV'), n, head, ...parts]));
