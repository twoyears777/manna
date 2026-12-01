/* Manna – Schutz gegen Einbetten in fremde Seiten (Clickjacking)
   GitHub Pages erlaubt keine eigenen Sicherheits-Header (X-Frame-Options), deshalb dieser kleine Ersatz:
   Läuft Manna in einem Rahmen (iframe) einer anderen Seite, wird die Seite nicht angezeigt und
   stattdessen direkt geöffnet. Die Zuschaueransicht ist ein eigenes Fenster, kein Rahmen, und ist nicht betroffen. */
(function () {
  try {
    if (window.top === window.self) return;
    document.documentElement.style.display = 'none';
    window.top.location = window.location.href;
  } catch (e) { /* fremde Seite blockiert das Umleiten: dann bleibt Manna dort einfach unsichtbar */ }
})();
