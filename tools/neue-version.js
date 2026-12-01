#!/usr/bin/env node
/* Manna – neue Version in EINEM Schritt
   Aufruf:  node tools/neue-version.js 1.36.0 "Stabilität verbessert" "Technische Optimierung"
   Ändert alle Stellen, die zur Versionsnummer gehören:
     - APP_VERSION und Changelog-Liste in js/data.js
     - VERSION in sw.js (sonst bekommen die Nutzer das Update nicht)
     - CHANGELOG.md
   Die Zeilen im Changelog sind öffentlich: nur kurze Sätze ohne Funktionen zu nennen (siehe CLAUDE.md).
   Das Release-Plan-Doc in Google Drive bleibt Handarbeit. */
const fs = require('fs'), path = require('path');
const ROOT = path.join(__dirname, '..');
const [version, ...zeilen] = process.argv.slice(2);
if (!/^\d+\.\d+\.\d+$/.test(version || '') || !zeilen.length) {
  console.error('Aufruf: node tools/neue-version.js 1.36.0 "Zeile 1" ["Zeile 2" …]');
  process.exit(1);
}
const d = new Date(), datum = [d.getDate(), d.getMonth() + 1].map(n => String(n).padStart(2, '0')).join('.') + '.' + d.getFullYear();
const datei = f => path.join(ROOT, f);
const lies = f => fs.readFileSync(datei(f), 'utf8');
const ersetze = (f, re, neu) => {
  const alt = lies(f);
  if (!re.test(alt)) { console.error('Nicht gefunden in ' + f + ': ' + re); process.exit(1); }
  fs.writeFileSync(datei(f), alt.replace(re, neu));
};
const js = s => "'" + s.replace(/\\/g, '\\\\').replace(/'/g, "\\'") + "'";

if (lies('js/data.js').includes("{v:'" + version + "'")) { console.error('Version ' + version + ' steht schon in js/data.js.'); process.exit(1); }
ersetze('js/data.js', /const APP_VERSION='[\d.]+';/, "const APP_VERSION='" + version + "';");
ersetze('js/data.js', /const CHANGELOG=\[\n/, "const CHANGELOG=[\n  {v:'" + version + "',d:'" + datum + "',items:[\n" + zeilen.map(z => '    ' + js(z)).join(',\n') + "\n  ]},\n");
ersetze('sw.js', /const VERSION = '[\d.]+';/, "const VERSION = '" + version + "';");
ersetze('CHANGELOG.md', /^(# Changelog – Manna\n\n)/, '$1## ' + version + ' – ' + datum + '\n' + zeilen.map(z => '- ' + z).join('\n') + '\n\n');
console.log('Version ' + version + ' eingetragen (js/data.js, sw.js, CHANGELOG.md). Jetzt noch das Release-Plan-Doc.');
