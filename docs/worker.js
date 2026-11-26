// "המתווך" של תוספת זמן – Cloudflare Worker
// מה הוא עושה:
// 1. שומר את מפתח ה-API בסוד (הגולשים לא רואים אותו).
// 2. זוכר כל תשובה ל-20 שניות, כך שאלף גולשים = בקשה אחת ל-API ולא אלף.
// 3. עונה רק לאתר שלך (ALLOWED_ORIGIN), כדי שאחרים לא ישתמשו בחשבון שלך.
//
// משתנים שצריך להגדיר ב-Cloudflare (Settings > Variables and Secrets):
//   API_KEY        (Secret)  – המפתח מ-dashboard.api-football.com
//   ALLOWED_ORIGIN (Text)    – למשל https://tosefet.netlify.app

const API_HOST = 'https://v3.football.api-sports.io';
const TTL_SECONDS = 20;
const memory = new Map(); // זיכרון קצר בתוך ה-Worker

export default {
  async fetch(request, env, ctx) {
    const origin = request.headers.get('Origin') || '';
    const allowed = (env.ALLOWED_ORIGIN || '').split(',').map(s => s.trim()).filter(Boolean);
    const okOrigin = allowed.length === 0 || allowed.includes(origin);

    const cors = {
      'Access-Control-Allow-Origin': okOrigin && origin ? origin : (allowed[0] || '*'),
      'Access-Control-Allow-Methods': 'GET, OPTIONS',
      'Access-Control-Allow-Headers': '*',
      'Vary': 'Origin'
    };

    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
    if (request.method !== 'GET') return new Response('Method not allowed', { status: 405, headers: cors });
    if (!okOrigin) return new Response('Forbidden', { status: 403, headers: cors });
    if (!env.API_KEY) return new Response('API_KEY is not set', { status: 500, headers: cors });

    const url = new URL(request.url);
    const target = API_HOST + url.pathname + url.search;

    // 1) זיכרון מהיר
    const hit = memory.get(target);
    if (hit && Date.now() - hit.t < TTL_SECONDS * 1000) {
      return new Response(hit.body, { status: 200, headers: { ...cors, 'Content-Type': 'application/json', 'X-Cache': 'HIT' } });
    }

    // 2) פנייה ל-API עם המפתח הסודי
    const upstream = await fetch(target, {
      headers: { 'x-apisports-key': env.API_KEY },
      cf: { cacheTtl: TTL_SECONDS, cacheEverything: true }
    });
    const body = await upstream.text();

    if (upstream.ok) {
      memory.set(target, { t: Date.now(), body });
      if (memory.size > 500) memory.delete(memory.keys().next().value);
    }

    return new Response(body, {
      status: upstream.status,
      headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': `public, max-age=${TTL_SECONDS}`, 'X-Cache': 'MISS' }
    });
  }
};
