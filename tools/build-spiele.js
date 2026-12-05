#!/usr/bin/env node
/* Baut aus allen spiele/*.txt die Datei spiele/alle.json, die die App lädt.
   Bricht mit Fehlercode ab, wenn eine Datei nicht ins Format MANNA-SPIEL v1 passt.

   node tools/build-spiele.js                 -> spiele/ nach spiele/alle.json
   node tools/build-spiele.js <ordner> <ziel> -> anderer Ordner / andere Zieldatei */
const fs = require('fs'), path = require('path');
const F = require(path.join(__dirname, '..', 'js', 'spielformat.js'));

const root = path.join(__dirname, '..');
const dir = path.resolve(process.argv[2] || path.join(root, 'spiele'));
const out = path.resolve(process.argv[3] || path.join(dir, 'alle.json'));

const files = fs.readdirSync(dir).filter(f => f.endsWith('.txt')).sort();
const spiele = [], fehler = [], namen = new Map();
for (const f of files) {
  const id = f.slice(0, -4);
  const txt = fs.readFileSync(path.join(dir, f), 'utf8');
  const { spiel, fehler: fe } = F.parse(txt);
  fe.forEach(m => fehler.push(f + ': ' + m));
  if (spiel.name && F.slug(spiel.name) !== id) fehler.push(f + ': Dateiname passt nicht zum Namen, erwartet ' + F.slug(spiel.name) + '.txt');
  const key = spiel.name.toLowerCase();
  if (spiel.name && namen.has(key)) fehler.push(f + ': Name „' + spiel.name + '“ gibt es schon in ' + namen.get(key));
  namen.set(key, f);
  if (!fe.length && F.serialize(spiel) !== txt.replace(/^﻿/, '').replace(/\r\n?/g, '\n').replace(/\n*$/, '\n'))
    console.warn('Hinweis: ' + f + ' ist nicht in der Standard-Schreibweise (wird trotzdem verwendet).');
  spiele.push(Object.assign({ id }, spiel));
}
if (fehler.length) {
  console.error('Spiele fehlerhaft:\n  ' + fehler.join('\n  '));
  process.exit(1);
}
spiele.sort((a, b) => a.name.localeCompare(b.name, 'de'));
// Umbenannte Spiele aus der Git-Geschichte (ab 1.47.0): alte Adressen führen zum neuen Namen (tools/umzuege.js)
const umzuege = require(path.join(__dirname, 'umzuege.js')).umzuege(dir, spiele.map(g => g.id));
const daten = { format: F.HEADER, spiele };
if (Object.keys(umzuege).length) daten.umzuege = umzuege;
fs.writeFileSync(out, JSON.stringify(daten) + '\n');
console.log(spiele.length + ' Spiele' + (daten.umzuege ? ', ' + Object.keys(daten.umzuege).length + ' umbenannt' : '') + ' -> ' + path.relative(root, out));
