/* Manna – Brücke für ältere App-Fassungen (ab 1.47.0)
   Wird nur auf den Spielseiten geladen (spiele/<id>/index.html, gebaut von tools/build-seiten.js), nach js/teilen.js.
   Hat jemand noch eine App-Fassung bis 1.46.0 im Offline-Speicher, kommen deren Skripte aus diesem Speicher und kennen
   nur Links mit #spiel/<id>. Dann das Spiel hier über diese Adresse öffnen. Die aktuelle App (SPIEL_PFAD in js/teilen.js)
   liest die Adresse selbst und braucht das nicht. */
(function () {
  try {
    if (typeof SPIEL_PFAD !== 'undefined') return;
    var m = /\/spiele\/([a-z0-9-]+)\/?(?:index\.html)?$/.exec(location.pathname);
    if (m && !location.hash) location.hash = 'spiel/' + m[1];
  } catch (e) { /* nichts zu tun */ }
})();
