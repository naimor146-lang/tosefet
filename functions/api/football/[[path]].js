// תוספת זמן – שרת התוצאות בזמן אמת (Cloudflare Pages Function)
// כתובת: /api/football/<endpoint>  ←  https://v3.football.api-sports.io/<endpoint>
// המפתח נשמר בסוד בהגדרות הפרויקט ב-Cloudflare (משתנה API_KEY), הגולשים לא רואים אותו.
// כל תשובה נשמרת 15 שניות, כך שאלף גולשים = בקשה אחת לשירות הנתונים.

const API = 'https://v3.football.api-sports.io/';
const TTL = 15;
const memory = new Map();

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });

export async function onRequestGet({ request, env, params }) {
  const url = new URL(request.url);

  // only our own site may use this (stops other sites from spending our quota)
  const from = request.headers.get('Origin') || request.headers.get('Referer') || '';
  if (from && !from.startsWith(url.origin)) return json({ error: 'forbidden' }, 403);

  if (!env.API_KEY) return json({ error: 'not_configured' }, 503);

  const path = (params.path || []).join('/');
  if (!/^[a-z/]*$/i.test(path)) return json({ error: 'bad path' }, 400);
  const target = API + path + url.search;

  const hit = memory.get(target);
  if (hit && Date.now() - hit.t < TTL * 1000) {
    return new Response(hit.body, { headers: { 'Content-Type': 'application/json', 'X-Cache': 'HIT', 'Cache-Control': `public, max-age=${TTL}` } });
  }

  const upstream = await fetch(target, { headers: { 'x-apisports-key': env.API_KEY }, cf: { cacheTtl: TTL, cacheEverything: true } });
  const body = await upstream.text();
  if (upstream.ok) {
    memory.set(target, { t: Date.now(), body });
    if (memory.size > 300) memory.delete(memory.keys().next().value);
  }
  return new Response(body, {
    status: upstream.status,
    headers: { 'Content-Type': 'application/json', 'X-Cache': 'MISS', 'Cache-Control': `public, max-age=${TTL}` }
  });
}
