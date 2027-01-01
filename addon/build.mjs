// Puts the add-on together: node addon/build.mjs -> addon/out/liminal, a folder Blender can install. The zip is made from it by Blender itself (addon/pack.sh)
import { cpSync, rmSync, mkdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs'; import { dirname, join } from 'node:path'; import { fileURLToPath } from 'node:url';
import { gameMaterials } from '../src/game/mats.js'; import { MAT } from '../src/game/worldgen.js'; import { THEMES, GLOWS } from '../src/game/themes.js'; import { SHINE, LIT, DEAD, LAMPKIT } from '../src/game/lights.js'; import { SIZES } from '../src/game/sizes.js';
const here = dirname(fileURLToPath(import.meta.url)), root = join(here, '..'), out = process.env.LIMINAL_OUT || join(here, 'out', 'liminal'), data = join(out, 'data'); for (const d of ['engine', 'ai']) rmSync(join(out, d), { recursive: true, force: true }); mkdirSync(join(out, 'engine'), { recursive: true }); mkdirSync(join(data, 'pics'), { recursive: true });
cpSync(join(here, 'liminal'), out, { recursive: true, filter: s => !/__pycache__/.test(s) });
// only the parts of the game the generator needs, found by following its imports
const done = new Set(), take = (file, to) => { if (done.has(file)) return; done.add(file); const s = readFileSync(file, 'utf8'); mkdirSync(dirname(to), { recursive: true }); cpSync(file, to); for (const m of s.matchAll(/(?:from|import)\s*['"](\.{1,2}\/[^'"]+)['"]/g)) take(join(dirname(file), m[1]), join(dirname(to), m[1])); };
for (const f of ['gen.mjs', 'models.mjs']) { cpSync(join(here, 'engine', f), join(out, 'engine', f)); for (const m of readFileSync(join(here, 'engine', f), 'utf8').matchAll(/from '\.\/src\/([^']+)'/g)) take(join(root, 'src', m[1]), join(out, 'engine', 'src', m[1])); }
writeFileSync(join(out, 'engine', 'package.json'), '{"type":"module"}\n');
// the materials as graphs, without where their nodes stood on a screen
const kinds = ['arches', 'cubicles', 'aisles', 'tunnel', 'stairsup', 'zigzag', 'rotunda', 'nested', 'forest', 'stalls', 'lowwalls', 'slats', 'maze', 'windows', 'ceiling', 'pile'];
const mats = gameMaterials().filter(Boolean).map(m => ({ name: m.name, graph: { nodes: m.graph.nodes.map(({ id, type, in: i, prop }) => ({ id, type, in: i, ...(prop && Object.keys(prop).length ? { prop } : {}) })), links: m.graph.links } }));
writeFileSync(join(data, 'materials.json'), JSON.stringify({ mats, themes: THEMES.map(t => ({ id: t.id, n: t.n, w: t.w, f: t.f, c: t.c })), kinds, shine: SHINE, lit: LIT, dead: DEAD, lamps: Object.fromEntries(Object.entries(LAMPKIT).map(([k, v]) => [k, v.on])), objects: Object.keys(SIZES) }));
for (const f of ['props.bin']) cpSync(join(root, 'assets', f), join(data, f)); cpSync(join(here, 'human'), data, { recursive: true }); // the people: made by blender/human, see the README there
 cpSync(join(here, 'pics'), join(data, 'pics'), { recursive: true });
const tex = new Set(mats.flatMap(m => m.graph.nodes.map(n => n.prop?.tex).filter(Boolean))); mkdirSync(join(data, 'tex'), { recursive: true }); for (const t of tex) for (const s of ['c', 'n']) { const f = join(root, 'assets', 'tex', `${t}_${s}.webp`); if (existsSync(f)) cpSync(f, join(data, 'tex', `${t}_${s}.webp`)); }
cpSync(join(here, 'tex'), join(data, 'tex'), { recursive: true }); // surfaces made from CC0 scans (polyhaven.com): the insides of things, and the concrete
console.log('engine files', done.size, 'materials', mats.length, 'pictures', tex.size);
