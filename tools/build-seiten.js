#!/usr/bin/env node
/* Manna – eigene Adressen für Spiele (ab 1.47.0)
   Baut aus spiele/alle.json (vorher tools/build-spiele.js) für jedes veröffentlichte Spiel eine Seite
   spiele/<id>/index.html. Die Seite IST die App (Kopie von index.html), nur mit
     - eigenem Titel, Beschreibung, Canonical, Vorschaudaten (Open Graph) und strukturierten Daten (schema.org),
     - dem Spieltext als fertigem HTML im (zunächst verborgenen) Spielbereich, damit Suchmaschinen ihn ohne
       JavaScript lesen können. Die App baut das Spiel beim Start wie immer selbst auf und ersetzt ihn.
   Dazu: 404.html (die App, für gelöschte Spiele und unbekannte Adressen, „noindex“), sitemap.xml und kleine
   Weiterleitungen für umbenannte Spiele (spiele/<alt>/ -> spiele/<neu>/, Liste „umzuege“ in alle.json).

   Die erzeugten Dateien liegen nicht im Repo (.gitignore), sie entstehen bei jedem Veröffentlichen neu.
   Gelöschte oder zurückgelegte Spiele verlieren ihre Seite damit automatisch.
   Alle Texte aus den Spielen werden escaped: Spieltexte können eingereicht sein.

   node tools/build-seiten.js                         -> aus spiele/alle.json ins Repo
   node tools/build-seiten.js <alle.json> <ziel>      -> anderer Spielestand / anderer Zielordner (Tests) */
'use strict';
const fs = require('fs'), path = require('path');
const F = require(path.join(__dirname, '..', 'js', 'spielformat.js'));

const SITE = 'https://www.manna-games.de';
const MARKE = '<!-- erzeugt von tools/build-seiten.js -->';
const ID = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const SEO = /<!-- SEO-Start -->[\s\S]*?<!-- SEO-Ende -->/;
const TITEL = '<title>Manna</title>';
const SHEET = '<article class="game-sheet" id="gameSheet"></article>';

const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// JSON in <script type="application/ld+json">: nichts darf das Element beenden oder als HTML gelesen werden
const jsonLd = o => JSON.stringify(o).replace(/</g, '\\u003c').replace(/>/g, '\\u003e').replace(/&/g, '\\u0026').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
const ein = s => String(s == null ? '' : s).replace(/\s+/g, ' ').trim();

/* Beschreibung für Suchmaschinen: die Kurzbeschreibung, höchstens 160 Zeichen (an einer Wortgrenze gekürzt) */
function beschreibung(g) {
  const t = ein(g.kurz);
  if (t.length <= 160) return t;
  const k = t.slice(0, 159), p = k.lastIndexOf(' ');
  return (p > 100 ? k.slice(0, p) : k).replace(/[\s,;:.–-]+$/, '') + '…';
}
const titel = g => ein(g.name) + ' – Manna';
const adresse = id => SITE + '/spiele/' + id + '/';

/* Texte wie in der App (js/sammlung.js) */
const personText = g => g.spieler.max >= F.OHNE_MAX ? `ab ${g.spieler.min} Personen` : `${g.spieler.min}–${g.spieler.max} Personen`;
const ortText = g => g.ort.length === 2 ? 'drinnen und draußen' : (g.ort[0] === 'drinnen' ? 'drinnen' : 'draußen');
const dauerText = g => { const d = (g.dauer || '').trim(); if (!d) return ''; const m = d.match(/^(\d+)\s*(?:([-–])\s*(\d+)?)?$/); if (!m) return d; return m[3] ? `${m[1]}–${m[3]} Minuten` : (m[2] ? `ab ${m[1]} Minuten` : `${m[1]} Minuten`); };
const alterText = g => g.alter.map(a => (F.ALTER.find(x => x.id === a) || {}).label).filter(Boolean).join(', ');

/* Spieltext als HTML (gleiche Abschnitte wie die App, ohne Knöpfe). Nicht enthalten: Methode, Mini-Spiel, Likes, Klicks. */
function spielHtml(g) {
  const sec = (t, h, k) => h ? `<section class="note${k ? ' ' + k : ''}"><h3>${t}</h3>${h}</section>` : '';
  const hat = k => Array.isArray(g[k]) && g[k].length;
  let rollen = '';
  if (g.rollen) {
    const r = g.rollen;
    if (r.liste && r.liste.length) rollen += '<dl class="roles">' + r.liste.map(x => `<dt>${esc(x.name)}</dt><dd>${esc(x.text)}</dd>`).join('') + '</dl>';
    if (r.tabelle) rollen += '<table class="role-table"><thead><tr>' + r.tabelle.kopf.map(k => `<th scope="col">${esc(k)}</th>`).join('') + '</tr></thead><tbody>' +
      r.tabelle.zeilen.map(z => '<tr>' + z.map((c, i) => i ? `<td>${esc(c)}</td>` : `<th scope="row">${esc(c)}</th>`).join('') + '</tr>').join('') + '</tbody></table>';
    if (r.hinweis) rollen += `<p>${esc(r.hinweis)}</p>`;
  }
  const aka = Array.isArray(g.aka) && g.aka.length ? `\n    <p class="game-aka">Auch bekannt als: ${esc(g.aka.join(', '))}</p>` : '';
  return `<h1 class="menu-title">${esc(g.name)}</h1>${aka}
    <p class="game-lead">${esc(g.kurz)}</p>
    <ul class="game-facts">
      <li><b>Personen</b>${esc(personText(g))}</li>
      <li><b>Alter</b>${esc(alterText(g))}</li>
      <li><b>Ort</b>${esc(ortText(g))}</li>
      <li><b>Dauer</b>${esc(dauerText(g) || 'keine Angabe')}</li>
    </ul>
    <div class="game-notes">
      ${sec('Material', hat('material') ? F.listeHtml(g, 'material', esc) : '<p>Kein Material nötig.</p>')}
      ${sec('Rollen', rollen)}
      ${sec('So geht’s', F.ablaufHtml(g, esc))}
      ${hat('varianten') ? sec('Varianten', F.listeHtml(g, 'varianten', esc)) : ''}
      ${hat('paedagogik') ? sec('Pädagogische Gedanken', F.listeHtml(g, 'paedagogik', esc), 'paed') : ''}
      ${hat('nachgespraech') ? sec('Fragen zum Nachgespräch', F.listeHtml(g, 'nachgespraech', esc), 'paed') : ''}
      ${hat('risiken') ? sec('Gefahren und Risiken', F.listeHtml(g, 'risiken', esc), 'risk') : ''}
      ${g.hinweis ? sec('Tipp', `<p>${esc(g.hinweis)}</p>`, 'tip') : ''}
    </div>`;
}

function kopf(g) {
  const url = adresse(g.id), d = beschreibung(g), bild = SITE + '/icon-512.png';
  const spiel = { '@type': 'Game', '@id': url + '#spiel', name: ein(g.name), description: ein(g.kurz), url, inLanguage: 'de',
    isPartOf: { '@type': 'WebSite', name: 'Manna', url: SITE + '/' } };
  if (Array.isArray(g.aka) && g.aka.length) spiel.alternateName = g.aka.map(ein);
  if (g.spieler && g.spieler.min) {
    spiel.numberOfPlayers = { '@type': 'QuantitativeValue', minValue: g.spieler.min };
    if (g.spieler.max < F.OHNE_MAX) spiel.numberOfPlayers.maxValue = g.spieler.max;
  }
  const alter = alterText(g); if (alter) spiel.audience = { '@type': 'PeopleAudience', audienceType: alter };
  const pfad = { '@type': 'BreadcrumbList', itemListElement: [
    { '@type': 'ListItem', position: 1, name: 'Manna', item: SITE + '/' },
    { '@type': 'ListItem', position: 2, name: ein(g.name), item: url }] };
  return `<!-- SEO-Start -->
<meta name="description" content="${esc(d)}">
<link rel="canonical" href="${esc(url)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Manna">
<meta property="og:locale" content="de_DE">
<meta property="og:title" content="${esc(ein(g.name))}">
<meta property="og:description" content="${esc(d)}">
<meta property="og:url" content="${esc(url)}">
<meta property="og:image" content="${esc(bild)}">
<meta name="twitter:card" content="summary">
<script type="application/ld+json">${jsonLd({ '@context': 'https://schema.org', '@graph': [spiel, pfad] })}</script>
<!-- SEO-Ende -->`;
}

/* index.html -> Seite eines Spiels */
function spielSeite(vorlage, g) {
  return vorlage
    .replace(SEO, () => kopf(g))
    .replace(TITEL, () => `<title>${esc(titel(g))}</title>`)
    .replace(SHEET, () => `<article class="game-sheet" id="gameSheet">${spielHtml(g)}</article>`)
    .replace('<script src="js/teilen.js"></script>', () => '<script src="js/teilen.js"></script>\n<script src="js/spielseite.js"></script>')
    .replace(/<\/html>\s*$/, () => MARKE + '\n</html>\n');
}
/* index.html -> 404-Seite: die App selbst. Sie zeigt gelöschte Spiele wie bisher („Dieses Spiel gibt es nicht mehr.“). */
function fehlerSeite(vorlage) {
  return vorlage.replace(SEO, () => '<!-- SEO-Start -->\n<meta name="robots" content="noindex">\n<!-- SEO-Ende -->')
    .replace(/<\/html>\s*$/, () => MARKE + '\n</html>\n');
}
/* Weiterleitung für ein umbenanntes Spiel (ohne Skript, Suchmaschinen werten sie als dauerhaften Umzug) */
function umzugSeite(neu) {
  const u = adresse(neu);
  return `<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="robots" content="noindex">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#2b303c">
<meta http-equiv="refresh" content="0; url=/spiele/${esc(neu)}/">
<link rel="canonical" href="${esc(u)}">
<title>Manna</title>
<style>html,body{background:#2b303c;margin:0}</style>
</head>
<body></body>
${MARKE}
</html>
`;
}

function sitemap(spiele, daten) {
  const z = [{ loc: SITE + '/' }].concat(spiele.map(g => ({ loc: adresse(g.id), lastmod: daten[g.id] })));
  return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    z.map(u => '  <url><loc>' + esc(u.loc) + '</loc>' + (u.lastmod ? '<lastmod>' + u.lastmod + '</lastmod>' : '') + '</url>').join('\n') + '\n</urlset>\n';
}

/* Letzte Änderung jeder Spieldatei aus Git (für die Sitemap). Ohne Git: keine Angabe. */
function aenderungen(dir) {
  const out = {};
  try {
    const log = require('child_process').execFileSync('git', ['-C', dir, 'log', '--relative', '--no-color', '--format=@@%cs', '--name-only', '--', '.'],
      { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], maxBuffer: 64 * 1024 * 1024 });
    let tag = '';
    log.split('\n').forEach(z => {
      if (z.startsWith('@@')) { tag = z.slice(2).trim(); return; }
      const m = /^([a-z0-9-]+)\.txt$/.exec(z.trim());
      if (m && !out[m[1]] && /^\d{4}-\d{2}-\d{2}$/.test(tag)) out[m[1]] = tag;
    });
  } catch (e) {}
  return out;
}

/* Früher erzeugte Seiten wegräumen (nur Ordner, deren index.html von hier stammt) */
function aufraeumen(spieleDir) {
  if (!fs.existsSync(spieleDir)) return;
  fs.readdirSync(spieleDir, { withFileTypes: true }).filter(e => e.isDirectory()).forEach(e => {
    const d = path.join(spieleDir, e.name), f = path.join(d, 'index.html');
    if (fs.readdirSync(d).length === 1 && fs.existsSync(f) && fs.readFileSync(f, 'utf8').includes(MARKE)) fs.rmSync(d, { recursive: true });
  });
}

function bauen(alleJson, ziel, vorlagePfad) {
  const fehler = [];
  const vorlage = fs.readFileSync(vorlagePfad, 'utf8');
  if (!SEO.test(vorlage)) fehler.push('index.html: Bereich <!-- SEO-Start --> … <!-- SEO-Ende --> fehlt');
  [TITEL, SHEET, '<script src="js/teilen.js"></script>', '<base href="/">'].forEach(s => { if (vorlage.split(s).length !== 2) fehler.push('index.html: „' + s + '“ muss genau einmal vorkommen'); });
  const d = JSON.parse(fs.readFileSync(alleJson, 'utf8'));
  const spiele = Array.isArray(d.spiele) ? d.spiele : [];
  const ids = new Set();
  spiele.forEach(g => {
    if (!g || !ID.test(g.id || '')) fehler.push('Spiel mit ungültiger Adresse: ' + JSON.stringify(g && g.id));
    else if (ids.has(g.id)) fehler.push('Adresse doppelt: ' + g.id);
    else ids.add(g.id);
    if (g && !ein(g.name)) fehler.push('Spiel ohne Namen: ' + (g && g.id));
  });
  const umz = d.umzuege && typeof d.umzuege === 'object' ? d.umzuege : {};
  Object.keys(umz).forEach(a => {
    if (!ID.test(a) || !ID.test(String(umz[a])) || ids.has(a) || !ids.has(umz[a])) fehler.push('Umzug ungültig: ' + a + ' -> ' + umz[a]);
  });
  if (!spiele.length) fehler.push('Keine Spiele gefunden');
  if (fehler.length) { console.error('Spielseiten nicht gebaut:\n  ' + fehler.join('\n  ')); process.exit(1); }

  const spieleDir = path.join(ziel, 'spiele');
  fs.mkdirSync(spieleDir, { recursive: true });
  aufraeumen(spieleDir);
  const schreiben = (id, html) => {
    const dir = path.join(spieleDir, id);
    if (fs.existsSync(dir) && fs.readdirSync(dir).length) { console.error('Spielseiten nicht gebaut: Ordner spiele/' + id + '/ ist schon belegt'); process.exit(1); }
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, 'index.html'), html);
  };
  spiele.forEach(g => schreiben(g.id, spielSeite(vorlage, g)));
  Object.keys(umz).forEach(a => schreiben(a, umzugSeite(umz[a])));
  fs.writeFileSync(path.join(ziel, '404.html'), fehlerSeite(vorlage));
  fs.writeFileSync(path.join(ziel, 'sitemap.xml'), sitemap(spiele, aenderungen(path.dirname(alleJson))));
  return { spiele: spiele.length, umzuege: Object.keys(umz).length };
}

if (require.main === module) {
  const root = path.join(__dirname, '..');
  const alle = path.resolve(process.argv[2] || path.join(root, 'spiele', 'alle.json'));
  const ziel = path.resolve(process.argv[3] || root);
  const r = bauen(alle, ziel, path.join(root, 'index.html'));
  console.log(r.spiele + ' Spielseiten, ' + r.umzuege + ' Weiterleitungen, 404.html und sitemap.xml -> ' + (path.relative(root, ziel) || '.'));
}
module.exports = { bauen, spielHtml, beschreibung, titel, umzugSeite, SITE, MARKE };
