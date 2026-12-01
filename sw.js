/* Manna – Service Worker
   Macht die App offline-fähig und lädt Updates automatisch.
   WICHTIG: Bei jedem Update VERSION hochzählen (gleiche Nummer wie APP_VERSION in js/data.js).
   Die Spiele (spiele/alle.json) brauchen kein Update: Sie werden immer zuerst frisch geladen. */
const VERSION = '1.36.0';
const CACHE = 'grosser-preis-' + VERSION;
const GAMES_CACHE = 'manna-spiele';
const GAMES_FILE = './spiele/alle.json';
const FILES = [
  './',
  './index.html',
  './rechtliches.html',
  './css/farben.css',
  './css/app.css',
  './js/spielformat.js',
  './js/artikel.js',
  './js/data.js',
  './js/gameshows/vorlagen.js',
  './js/kern.js',
  './js/gameshows/preis.js',
  './js/system.js',
  './js/menues.js',
  './js/zuschauer.js',
  './js/sammlung.js',
  './js/supabase.js',
  './js/einreichen.js',
  './js/gameshows/countdown.js',
  './js/eigenes-spiel.js',
  './js/konto.js',
  './js/sync.js',
  './js/konto-seite.js',
  './js/daumen.js',
  './js/klicks.js',
  './js/statistik.js',
  './js/zaehler.js',
  './js/schutz.js',
  './img/manna-mark.svg',
  './img/manna-wordmark.svg',
  './manifest.webmanifest',
  './icon-192.png',
  './icon-512.png',
  './apple-touch-icon.png'
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE)
      // Fehlt eine Datei (404/500), scheitert das ganze Update: Dann bleibt die alte, vollständige Fassung aktiv,
      // statt offline mit einer Lücke dazustehen. „?v=VERSION“ umgeht Zwischenspeicher von GitHub, damit keine
      // Mischung aus alten und neuen Dateien unter der neuen Versionsnummer landet.
      .then(cache => Promise.all(FILES.map(f =>
        fetch(new Request(f + (f.includes('?') ? '&' : '?') + 'v=' + VERSION, { cache: 'reload' })).then(r => {
          if (!r.ok) throw new Error('Datei fehlt: ' + f);
          return cache.put(f, r);
        })
      )))
      .then(() => caches.open(GAMES_CACHE).then(c => fetch(new Request(GAMES_FILE, { cache: 'no-cache' }))
        .then(r => { if (r.ok) return c.put(GAMES_FILE, r); }).catch(() => {})))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys
        .filter(k => k.startsWith('grosser-preis-') && k !== CACHE)
        .map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  if (url.origin !== location.origin) return;

  // Der Editor (editor/) läuft ohne Service Worker, immer direkt aus dem Netz
  const scope = new URL(self.registration.scope);
  if (url.pathname.startsWith(scope.pathname + 'editor/') || url.pathname === scope.pathname + 'editor') return;
  // Auch alles, was die Editor-Seite nachlädt (z. B. js/spielformat.js), kommt frisch aus dem Netz,
  // damit der Editor nie mit einer älteren Fassung aus dem Offline-Speicher speichert.
  try { if (req.referrer && new URL(req.referrer).pathname.startsWith(scope.pathname + 'editor')) return; } catch (e) {}

  // Spiele: zuerst frisch aus dem Netz, offline die zuletzt geladene Fassung.
  // Braucht das Netz länger als 4 Sekunden (schlechtes WLAN), kommt sofort die gespeicherte Fassung;
  // die frische wird im Hintergrund trotzdem noch gespeichert und ist beim nächsten Öffnen da.
  if (url.pathname === scope.pathname + 'spiele/alle.json') {
    event.respondWith(caches.open(GAMES_CACHE).then(cache => {
      const netz = fetch(new Request(GAMES_FILE, { cache: 'no-cache' })).then(r => {
        if (r.ok) cache.put(GAMES_FILE, r.clone()).catch(() => {});
        return r;
      });
      event.waitUntil(netz.catch(() => {}));
      const langsam = new Promise(res => setTimeout(res, 4000)).then(() => cache.match(GAMES_FILE)).then(hit => hit || netz);
      return Promise.race([netz, langsam])
        .then(r => r.ok ? r : cache.match(GAMES_FILE).then(hit => hit || r))
        .catch(() => cache.match(GAMES_FILE).then(hit => hit || Response.error()));
    }));
    return;
  }

  // App-Dateien: zuerst aus dem Cache (funktioniert offline), sonst Netz
  // Nur die App selbst (Startadresse, index.html) kommt aus dem gespeicherten index.html,
  // andere Seiten wie rechtliches.html werden als sie selbst ausgeliefert.
  const isApp = url.pathname === scope.pathname || url.pathname === scope.pathname + 'index.html';
  if (req.mode === 'navigate' && isApp) {
    event.respondWith(
      caches.match('./index.html', { cacheName: CACHE })
        .then(hit => hit || fetch(req))
        .catch(() => caches.match('./index.html'))
    );
    return;
  }
  event.respondWith(
    caches.match(req, { ignoreSearch: true }).then(hit => hit || fetch(req).then(r => {
      // Nur vollständige Antworten speichern (Teilantworten 206 lassen sich nicht speichern und würden einen Fehler werfen)
      if (r.ok && r.status === 200 && r.type === 'basic') { const copy = r.clone(); caches.open(CACHE).then(c => c.put(req, copy)).catch(() => {}); }
      return r;
    }))
  );
});
