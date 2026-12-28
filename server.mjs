// Tiny static server for Liminal. Only listens on this computer.
import http from 'node:http'; import { spawn } from 'node:child_process'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const root = path.dirname(fileURLToPath(import.meta.url)), port = +(process.env.PORT || 8140), dev = process.argv.includes('--dev');
const url = `http://localhost:${port}`, openPage = () => { if (process.argv.includes('--open')) spawn('cmd', ['/c', 'start', '', url], { stdio: 'ignore', windowsHide: true }); };
const types = { '.html':'text/html', '.js':'text/javascript', '.mjs':'text/javascript', '.css':'text/css', '.json':'application/json', '.png':'image/png', '.jpg':'image/jpeg', '.svg':'image/svg+xml', '.mp4':'video/mp4', '.webm':'video/webm' };
http.createServer((q, r) => {
  const host = (q.headers.host || '').split(':')[0];
  if (host !== 'localhost' && host !== '127.0.0.1') { r.writeHead(403); return r.end(); }
  let p; try { p = decodeURIComponent(new URL(q.url, 'http://x').pathname); } catch { r.writeHead(400); return r.end(); }
  if (dev && q.method === 'POST' && /^\/__shot\/[\w.-]+$/.test(p)) { // test screenshots, only with --dev
    const b = []; q.on('data', d => b.push(d)); q.on('end', () => { fs.mkdirSync(path.join(root, 'shots'), { recursive: true }); fs.writeFileSync(path.join(root, 'shots', path.basename(p)), Buffer.concat(b)); r.end('ok'); }); return;
  }
  const f = path.join(root, p === '/' ? 'index.html' : p);
  if (!f.startsWith(root + path.sep)) { r.writeHead(403); return r.end(); }
  fs.stat(f, (e, s) => {
    if (e || !s.isFile()) { r.writeHead(404); return r.end('not found'); }
    const h = { 'Content-Type': types[path.extname(f)] || 'application/octet-stream', 'Cache-Control': 'no-store', 'Accept-Ranges': 'bytes' };
    const m = /bytes=(\d+)-(\d*)/.exec(q.headers.range || '');
    if (m) { const a = +m[1], b = m[2] ? +m[2] : s.size - 1; r.writeHead(206, { ...h, 'Content-Range': `bytes ${a}-${b}/${s.size}`, 'Content-Length': b - a + 1 }); fs.createReadStream(f, { start: a, end: b }).pipe(r); }
    else { r.writeHead(200, { ...h, 'Content-Length': s.size }); fs.createReadStream(f).pipe(r); }
  });
}).on('error', e => { // started twice: just show the one that is already running
  if (e.code !== 'EADDRINUSE') throw e;
  console.log(`Liminal is already running at ${url}`); openPage();
}).listen(port, '127.0.0.1', () => { console.log(`Liminal is running at ${url}\nKeep this window open while you play. Close it to stop.`); openPage(); });
