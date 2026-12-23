// "Connect this PC" (Library Organizer) <-> "Allow" (Hany Tools Launcher on the PC that shares its library).
// It only passes two sealed notes on and forgets them after 10 minutes: the request is encrypted for the library's PC, the
// answer for the PC that asked (library-organizer: src/pair.py, launcher: src/PairWatch.cs). Nothing here can read either.
//   POST {id, req, own}   a PC asks (own = sha256 of a secret only it knows; the same id again just renews it)
//   GET                   the open requests: {open: [{id, req}]}
//   POST {id, ans}        the library's PC answers
//   GET ?id=...           {open: true|false, ans: [...]}
//   POST {id, secret}     the PC that asked has its answer: both notes are deleted
import { createHash } from 'node:crypto';
import { getCache } from '@vercel/functions';

const TTL = 600, MAX_OPEN = 20, MAX_ANS = 6;
const ID = /^[0-9a-f]{32}$/, B64 = /^[A-Za-z0-9+/=]{20,1400}$/, HEX = /^[0-9a-f]{64}$/;
const say = (body, status = 200) => Response.json(body, { status, headers: { 'Cache-Control': 'no-store' } });

export function handler(cache, now = () => Date.now()) {
  const load = async () => {
    const all = (await cache.get('open')) || {}, t = now();
    return Object.fromEntries(Object.entries(all).filter(([, v]) => t - v.at < TTL * 1000));
  };
  const keep = all => cache.set('open', all, { ttl: TTL });
  return async request => {
    const id = new URL(request.url).searchParams.get('id');
    if (request.method === 'GET') {
      const all = await load();
      if (id === null) return say({ open: Object.entries(all).map(([k, v]) => ({ id: k, req: v.req })) });
      if (!ID.test(id)) return say({ error: 'id' }, 400);
      return say({ open: id in all, ans: (await cache.get('ans-' + id)) || [] });
    }
    if (request.method !== 'POST') return say({ error: 'method' }, 405);
    let b;
    try {
      const text = await request.text();
      if (text.length > 4000) return say({ error: 'size' }, 413);
      b = JSON.parse(text);
    } catch { return say({ error: 'json' }, 400); }
    if (!b || !ID.test(b.id)) return say({ error: 'id' }, 400);
    const all = await load();
    if (b.req !== undefined) {
      if (!B64.test(b.req) || !HEX.test(b.own)) return say({ error: 'request' }, 400);
      if (all[b.id] && all[b.id].own !== b.own) return say({ error: 'taken' }, 409);
      all[b.id] = { req: b.req, own: b.own, at: now() };
      const old = Object.entries(all).sort((x, y) => x[1].at - y[1].at);
      while (old.length > MAX_OPEN) delete all[old.shift()[0]];
      await keep(all);
      return say({ ok: true });
    }
    if (!all[b.id]) return say({ error: 'gone' }, 404);
    if (b.ans !== undefined) {
      if (!B64.test(b.ans)) return say({ error: 'answer' }, 400);
      const ans = (await cache.get('ans-' + b.id)) || [];
      if (ans.length >= MAX_ANS) return say({ error: 'full' }, 409);
      await cache.set('ans-' + b.id, [...ans, b.ans], { ttl: TTL });
      return say({ ok: true });
    }
    if (typeof b.secret === 'string' && createHash('sha256').update(b.secret).digest('hex') === all[b.id].own) {
      delete all[b.id];
      await keep(all);
      await cache.delete('ans-' + b.id);
      return say({ ok: true });
    }
    return say({ error: 'request' }, 400);
  };
}

export default { fetch: request => handler(getCache({ namespace: 'pair' }))(request) };
