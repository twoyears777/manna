/* Manna – anonyme Besucherzählung mit GoatCounter (ohne Cookies).
   Eigenes kleines Script statt count.js, damit nichts von fremden Servern nachgeladen wird.
   Zählt nur auf manna-games.de (nicht lokal, nicht in Tests) und nicht im Editor.
   Eigene Besuche ausschließen: mit dem Admin-Konto anmelden (ab 1.44.0, setzt 'skipgc' über js/statistik.js)
   oder einmal manna-games.de/#nicht-zaehlen aufrufen (wieder an: #wieder-zaehlen).
   Läuft per defer nach den App-Skripten: Ist jemand angemeldet und noch nicht geprüft, ob es der Admin ist,
   wartet die Zählung auf diese Prüfung (höchstens 5 Sekunden). */
(function () {
  function zaehlen() {
    try {
      if (localStorage.getItem('skipgc') === 't' || navigator.webdriver) return;
      var q = 'p=' + encodeURIComponent(location.pathname) +
        '&r=' + encodeURIComponent(document.referrer) +
        '&t=' + encodeURIComponent(document.title) +
        '&rnd=' + Math.random().toString(36).slice(2);
      new Image().src = 'https://twoyears.goatcounter.com/count?' + q;
    } catch (e) { /* Zählung ist unwichtig, Manna läuft immer weiter */ }
  }
  try {
    if (!/(^|\.)manna-games\.de$/.test(location.hostname)) return;
    if (location.hash === '#nicht-zaehlen') { localStorage.setItem('skipgc', 't'); return; }
    if (location.hash === '#wieder-zaehlen') localStorage.removeItem('skipgc');
    if (localStorage.getItem('skipgc') === 't') return;
    var p = typeof gcPruefung !== 'undefined' ? gcPruefung : null;
    if (!p || typeof p.then !== 'function') { zaehlen(); return; }
    var fertig = false, los = function () { if (fertig) return; fertig = true; zaehlen(); };
    p.then(los, los); setTimeout(los, 5000);
  } catch (e) { /* Zählung ist unwichtig, Manna läuft immer weiter */ }
})();
