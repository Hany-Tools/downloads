// "Shut down from my phone" (Hany Auto Shutdown): passes sealed notes between the phone's page (site/off.html) and the PC
// (hany-auto-shutdown: src/Phone.cs). Both sides know a secret that this relay never sees; the id is made from that secret, and
// the notes are encrypted and signed with it. A command is forgotten after a minute, the PC's state after two and a half.
//   GET ?id=...           {cmd, st, age}   age = seconds since the PC last gave its state
//   POST {id, cmd}        the phone's command
//   POST {id, st}         the PC's state; answers {cmd}
import { getCache } from '@vercel/functions';

const CMD_TTL = 60, ST_TTL = 150;
const ID = /^[0-9a-f]{32}$/, B64 = /^[A-Za-z0-9+/=]{20,12000}$/;
const say = (body, status = 200) => Response.json(body, { status, headers: { 'Cache-Control': 'no-store' } });

export function handler(cache, now = () => Date.now()) {
  // the time is checked here too: the cache may give a note back a little after its end
  const get = async (k, ttl) => { const v = await cache.get(k); return v && now() - v.at < ttl * 1000 ? v : null; };
  return async request => {
    if (request.method === 'GET') {
      const id = new URL(request.url).searchParams.get('id') || '';
      if (!ID.test(id)) return say({ error: 'id' }, 400);
      const [c, s] = await Promise.all([get('c-' + id, CMD_TTL), get('s-' + id, ST_TTL)]);
      return say({ cmd: c && c.v, st: s && s.v, age: s ? Math.round((now() - s.at) / 1000) : null });
    }
    if (request.method !== 'POST') return say({ error: 'method' }, 405);
    let b;
    try {
      const text = await request.text();
      if (text.length > 12500) return say({ error: 'size' }, 413);
      b = JSON.parse(text);
    } catch { return say({ error: 'json' }, 400); }
    if (!b || !ID.test(b.id)) return say({ error: 'id' }, 400);
    if (typeof b.cmd === 'string' && b.cmd.length <= 2400 && B64.test(b.cmd)) {
      await cache.set('c-' + b.id, { v: b.cmd, at: now() }, { ttl: CMD_TTL });
      return say({ ok: true });
    }
    if (typeof b.st === 'string' && B64.test(b.st)) {
      await cache.set('s-' + b.id, { v: b.st, at: now() }, { ttl: ST_TTL });
      const c = await get('c-' + b.id, CMD_TTL);
      return say({ cmd: c && c.v });
    }
    return say({ error: 'request' }, 400);
  };
}

export default { fetch: request => handler(getCache({ namespace: 'off' }))(request) };
