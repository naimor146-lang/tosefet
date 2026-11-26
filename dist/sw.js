// network-first: always fresh news, last copy when offline
self.addEventListener('install',e=>self.skipWaiting());self.addEventListener('activate',e=>e.waitUntil(clients.claim()));
self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||!e.request.url.startsWith(self.location.origin))return;e.respondWith(fetch(e.request).then(r=>{const c=r.clone();caches.open('tz1').then(x=>x.put(e.request,c));return r}).catch(()=>caches.match(e.request)))});
