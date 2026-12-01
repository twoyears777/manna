#!/usr/bin/env node
/* Baut aus allen artikel/*.txt die Datei js/artikel.js, die die App lädt.
   Bricht mit Fehlercode ab, wenn eine Datei nicht ins Format passt.

   node tools/build-artikel.js                 -> artikel/ nach js/artikel.js
   node tools/build-artikel.js <ordner> <ziel> -> anderer Ordner / andere Zieldatei

   FORMAT (eine Datei pro Artikel, siehe artikel/LIESMICH.md):
     Dateiname:  <Nummer>-<id>.txt, z. B. 30-kleingruppen.txt. Die Nummer legt die Reihenfolge der Kacheln fest,
                 die id (ohne Nummer) wird für Links gebraucht.
     # Titel                 erste Zeile, Pflicht
     Kachel: …               Text auf der Kachel, Pflicht
     Kacheltitel: …          Titel auf der Kachel, wenn er anders sein soll als der Titel
     Untertitel: …           kleine Zeile unter dem Titel auf der Artikelseite
     KI-Hinweis: …           kursiver Hinweis ganz oben im Artikel
     Versteckt: ja           Artikel bleibt als Datei liegen, erscheint aber nicht in der App
     Danach: Einleitung (jede Zeile ein Absatz, Zeilen mit „- “ werden Aufzählungspunkte)
     ## Abschnitt {id}       Abschnitt. {id} ist optional (Sprungmarke), sonst wird sie aus dem Titel gebildet.
     ### Unterpunkt          kleine Überschrift innerhalb eines Abschnitts
     // …                    Notiz, erscheint nicht in der App */
const fs = require('fs'), path = require('path');

const root = path.join(__dirname, '..');
const dir = path.resolve(process.argv[2] || path.join(root, 'artikel'));
const out = path.resolve(process.argv[3] || path.join(root, 'js', 'artikel.js'));

const slug = s => s.toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
  .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const FELDER = { 'kachel': 'kachel', 'kacheltitel': 'kachelTitel', 'untertitel': 'untertitel', 'ki-hinweis': 'kiHinweis', 'versteckt': 'versteckt' };
// Ein Absatz allein bleibt Text, mehrere werden eine Liste (so wie die App es erwartet).
const absaetze = a => a.length === 0 ? undefined : a.length === 1 ? a[0] : a;

function parse(txt, datei) {
  const fehler = [];
  const zeilen = txt.replace(/^﻿/, '').replace(/\r\n?/g, '\n').split('\n').map(z => z.trim());
  const art = {}, einleitung = [], abschnitte = [];
  let i = 0;
  while (i < zeilen.length && (!zeilen[i] || zeilen[i].startsWith('//'))) i++;
  const m = /^# (.+)$/.exec(zeilen[i] || '');
  if (!m) { fehler.push('erste Zeile muss „# Titel“ sein'); return { fehler }; }
  art.titel = m[1].trim(); i++;
  let abschnitt = null, teil = null, kopf = true;
  for (; i < zeilen.length; i++) {
    const z = zeilen[i], nr = i + 1;
    if (!z || z.startsWith('//')) { if (!z) kopf = false; continue; }
    const feld = kopf && /^([A-Za-z-]+):\s*(.*)$/.exec(z);
    if (feld && FELDER[feld[1].toLowerCase()]) { art[FELDER[feld[1].toLowerCase()]] = feld[2].trim(); continue; }
    kopf = false;
    let h;
    if ((h = /^## (.+?)(?:\s*\{([a-z0-9-]+)\})?$/.exec(z))) {
      abschnitt = { id: h[2] || slug(h[1]), titel: h[1].trim(), text: [], teile: [] }; teil = null; abschnitte.push(abschnitt); continue;
    }
    if ((h = /^### (.+)$/.exec(z))) {
      if (!abschnitt) { fehler.push('Zeile ' + nr + ': „###“ geht nur innerhalb eines Abschnitts (##)'); continue; }
      teil = { titel: h[1].trim(), text: [] }; abschnitt.teile.push(teil); continue;
    }
    if (/^#/.test(z)) { fehler.push('Zeile ' + nr + ': unbekannte Überschrift „' + z.slice(0, 20) + '“ (erlaubt: ## und ###)'); continue; }
    (teil ? teil.text : abschnitt ? abschnitt.text : einleitung).push(z);
  }
  if (!art.kachel) fehler.push('„Kachel:“ fehlt');
  if (art.versteckt !== undefined && !/^(ja|nein)$/i.test(art.versteckt)) fehler.push('„Versteckt:“ muss „ja“ oder „nein“ sein');
  const ids = new Set();
  abschnitte.forEach(a => { if (ids.has(a.id)) fehler.push('Sprungmarke {' + a.id + '} kommt doppelt vor'); ids.add(a.id); });
  const e = absaetze(einleitung);
  const fertig = { titel: art.titel };
  if (art.untertitel) fertig.untertitel = art.untertitel;
  fertig.kachelTitel = art.kachelTitel || art.titel;
  fertig.kachel = art.kachel;
  if (art.kiHinweis) fertig.kiHinweis = art.kiHinweis;
  if (e) fertig.einleitung = e;
  if (abschnitte.length) fertig.abschnitte = abschnitte.map(a => {
    const x = { id: a.id, titel: a.titel, text: absaetze(a.text) || '' };
    if (a.teile.length) x.teile = a.teile.map(t => ({ titel: t.titel, text: absaetze(t.text) || '' }));
    return x;
  });
  return { artikel: fertig, versteckt: /^ja$/i.test(art.versteckt || ''), fehler };
}

function build() {
  const files = fs.readdirSync(dir).filter(f => f.endsWith('.txt')).sort();
  const liste = [], fehler = [], ids = new Map();
  for (const f of files) {
    const m = /^\d+-([a-z0-9-]+)\.txt$/.exec(f);
    if (!m) { fehler.push(f + ': Dateiname muss „<Nummer>-<id>.txt“ sein, z. B. 30-kleingruppen.txt'); continue; }
    const id = m[1];
    if (ids.has(id)) fehler.push(f + ': id „' + id + '“ gibt es schon in ' + ids.get(id));
    ids.set(id, f);
    const r = parse(fs.readFileSync(path.join(dir, f), 'utf8'), f);
    r.fehler.forEach(x => fehler.push(f + ': ' + x));
    if (r.artikel && !r.versteckt) liste.push(Object.assign({ id }, r.artikel));
  }
  if (!liste.length && !fehler.length) fehler.push('keine Artikel gefunden');
  if (fehler.length) { console.error('Artikel fehlerhaft:\n  ' + fehler.join('\n  ')); process.exit(1); }
  const js = '/* Manna – Artikel für „Pädagogischer Kram“\n' +
    '   NICHT VON HAND ÄNDERN: Diese Datei wird aus artikel/*.txt gebaut (node tools/build-artikel.js).\n' +
    '   Kacheln und Artikelseiten entstehen daraus automatisch. Die Gruppenphasen-Schilder an den Spielen öffnen\n' +
    '   den Artikel \'gruppenphasen\' beim Abschnitt mit derselben id wie die Phase (siehe PHASEN in spielformat.js). */\n' +
    'const ARTIKEL=' + JSON.stringify(liste, null, 1) + ';\n';
  fs.writeFileSync(out, js);
  console.log(liste.length + ' Artikel -> ' + path.relative(root, out) + (files.length > liste.length ? ' (' + (files.length - liste.length) + ' versteckt)' : ''));
}

if (require.main === module) build();
module.exports = { parse, slug };
