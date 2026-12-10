/* Manna – anonyme Besucherzählung mit GoatCounter (ohne Cookies).
   Eigenes kleines Script statt count.js, damit nichts von fremden Servern nachgeladen wird.
   Zählt nur auf manna-games.de (nicht lokal, nicht in Tests) und nicht im Editor.
   Eigene Besuche ausschließen: mit dem Admin-Konto anmelden (ab 1.44.0, setzt 'skipgc' über js/statistik.js)
   oder einmal manna-games.de/#nicht-zaehlen aufrufen (wieder an: #wieder-zaehlen).
   Läuft per defer nach den App-Skripten: Ist jemand angemeldet und noch nicht geprüft, ob es der Admin ist,
   wartet die Zählung auf diese Prüfung (höchstens 5 Sekunden).
   Ab 1.51.1: Auch jedes Spiel, das danach in der App geöffnet wird, zählt als Aufruf seiner Adresse (/spiele/<id>/).
   Vorher zählte nur der erste Seitenaufruf. Es wird nichts Neues übermittelt, nur öfter: Adresse, Titel, Herkunft.
   Ab 1.55.0: Einmal je Laden geht zusätzlich ein Aufruf mit der festen Adresse /_besuch hinaus. GoatCounter zählt je Besucher
   jede Adresse nur einmal (in 8 Stunden), also steht bei /_besuch die Zahl der Besucher der ganzen Seite, egal wie viele
   Spiele jemand öffnet. Der Editor zeigt sie in der Übersicht. Auf dem Gerät wird dafür nichts gespeichert. */
(function () {
  var zuletzt = '';   // zuletzt gezählte Adresse (damit die Spielseite, auf der man landet, nicht doppelt zählt)
  function zaehlen() {
    try {
      if (localStorage.getItem('skipgc') === 't' || navigator.webdriver) return;
      zuletzt = location.pathname;
      var q = 'p=' + encodeURIComponent(location.pathname) +
        '&r=' + encodeURIComponent(document.referrer) +
        '&t=' + encodeURIComponent(document.title) +
        '&rnd=' + Math.random().toString(36).slice(2);
      new Image().src = 'https://twoyears.goatcounter.com/count?' + q;
    } catch (e) { /* Zählung ist unwichtig, Manna läuft immer weiter */ }
  }
  function besuch() {
    try {
      if (localStorage.getItem('skipgc') === 't' || navigator.webdriver) return;
      new Image().src = 'https://twoyears.goatcounter.com/count?p=' + encodeURIComponent('/_besuch') + '&t=Besuch&rnd=' + Math.random().toString(36).slice(2);
    } catch (e) { /* Zählung ist unwichtig, Manna läuft immer weiter */ }
  }
  try {
    if (!/(^|\.)manna-games\.de$/.test(location.hostname)) return;
    if (location.hash === '#nicht-zaehlen') { localStorage.setItem('skipgc', 't'); return; }
    if (location.hash === '#wieder-zaehlen') localStorage.removeItem('skipgc');
    if (localStorage.getItem('skipgc') === 't') return;
    var fertig = false, los = function () { if (fertig) return; fertig = true; zaehlen(); besuch(); };
    // Spiele, die in der App geöffnet werden (js/teilen.js setzt die Adresse vorher). Erst nach dem ersten Zählen,
    // damit die Admin-Prüfung abgewartet ist. Verlässt man das Spiel, zählt das nächste Öffnen wieder.
    if (typeof APP_HOOKS !== 'undefined' && APP_HOOKS.seite) APP_HOOKS.seite.push(function (n) {
      if (n !== 'game') { zuletzt = ''; return; }
      if (fertig && location.pathname !== zuletzt && /\/spiele\/[a-z0-9-]+\/$/.test(location.pathname)) zaehlen();
    });
    var p = typeof gcPruefung !== 'undefined' ? gcPruefung : null;
    if (!p || typeof p.then !== 'function') { los(); return; }
    p.then(los, los); setTimeout(los, 5000);
  } catch (e) { /* Zählung ist unwichtig, Manna läuft immer weiter */ }
})();
