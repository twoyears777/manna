#!/usr/bin/env node
/* Baut aus allen artikel/*.txt die Datei js/artikel.js, die die App lädt.
   Bricht mit Fehlercode ab, wenn eine Datei nicht ins Format passt.

   node tools/build-artikel.js                 -> artikel/ nach js/artikel.js
   node tools/build-artikel.js <ordner> <ziel> -> anderer Ordner / andere Zieldatei

   Das Format (siehe artikel/LIESMICH.md) steht in js/artikelformat.js. Der Editor benutzt dieselbe Datei
   und baut js/artikel.js beim Veröffentlichen genauso. */
const fs = require('fs'), path = require('path');
const A = require(path.join(__dirname, '..', 'js', 'artikelformat.js'));

const root = path.join(__dirname, '..');
const dir = path.resolve(process.argv[2] || path.join(root, 'artikel'));
const out = path.resolve(process.argv[3] || path.join(root, 'js', 'artikel.js'));

function build() {
  const dateien = fs.readdirSync(dir).filter(f => f.endsWith('.txt')).map(f => ({ name: f, text: fs.readFileSync(path.join(dir, f), 'utf8') }));
  const r = A.bauen(dateien);
  if (r.fehler.length) { console.error('Artikel fehlerhaft:\n  ' + r.fehler.join('\n  ')); process.exit(1); }
  fs.writeFileSync(out, r.js);
  console.log(r.anzahl + ' Artikel -> ' + path.relative(root, out) + (r.versteckt ? ' (' + r.versteckt + ' versteckt)' : ''));
}

if (require.main === module) build();
module.exports = { parse: A.parse, slug: A.slug };
