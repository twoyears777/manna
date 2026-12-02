/* Manna – Textformat der Artikel für „Pädagogischer Kram“ (artikel/<Nummer>-<id>.txt, siehe artikel/LIESMICH.md)
   Liest und schreibt das Format und baut daraus js/artikel.js. Wird vom Editor (editor/) und vom
   Bau-Schritt (tools/build-artikel.js) gemeinsam benutzt: Was der Editor durchlässt, besteht auch den Bau.

   FORMAT:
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
(function (root) {
  'use strict';
  const slug = s => s.toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  const FELDER = { 'kachel': 'kachel', 'kacheltitel': 'kachelTitel', 'untertitel': 'untertitel', 'ki-hinweis': 'kiHinweis', 'versteckt': 'versteckt' };
  // Reihenfolge, in der der Editor die Kopfzeilen schreibt
  const KOPF = [['kachel', 'Kachel'], ['kachelTitel', 'Kacheltitel'], ['untertitel', 'Untertitel'], ['kiHinweis', 'KI-Hinweis']];
  const DATEI = /^(\d+)-([a-z0-9-]+)\.txt$/;
  // Ein Absatz allein bleibt Text, mehrere werden eine Liste (so wie die App es erwartet).
  const absaetze = a => a.length === 0 ? undefined : a.length === 1 ? a[0] : a;
  const zeilenVon = txt => String(txt == null ? '' : txt).replace(/^﻿/, '').replace(/\r\n?/g, '\n').split('\n').map(z => z.trim());

  function parse(txt) {
    const fehler = [];
    const zeilen = zeilenVon(txt);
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

  /* Datei -> Formularwerte für den Editor: Titel und Kopfzeilen einzeln, der Rest als Text.
     Notizen (//) aus dem Kopf wandern an den Anfang des Textes, damit sie sichtbar bleiben. */
  function zerlegen(txt) {
    const zeilen = String(txt == null ? '' : txt).replace(/^﻿/, '').replace(/\r\n?/g, '\n').split('\n');
    const w = { titel: '', kachel: '', kachelTitel: '', untertitel: '', kiHinweis: '', versteckt: false, text: '' };
    const notizen = [];
    let i = 0;
    while (i < zeilen.length && (!zeilen[i].trim() || zeilen[i].trim().startsWith('//'))) { if (zeilen[i].trim()) notizen.push(zeilen[i].trim()); i++; }
    const m = /^# (.+)$/.exec((zeilen[i] || '').trim());
    if (!m) { w.text = zeilen.slice(i).join('\n').trim(); return w; }
    w.titel = m[1].trim(); i++;
    for (; i < zeilen.length; i++) {
      const z = zeilen[i].trim();
      if (!z) break;
      if (z.startsWith('//')) { notizen.push(z); continue; }
      const feld = /^([A-Za-z-]+):\s*(.*)$/.exec(z), k = feld && FELDER[feld[1].toLowerCase()];
      if (!k) break;
      if (k === 'versteckt') w.versteckt = /^ja$/i.test(feld[2].trim());
      else w[k] = feld[2].trim();
    }
    const rest = zeilen.slice(i).map(z => z.replace(/\s+$/, '')).join('\n').replace(/^\n+|\n+$/g, '');
    w.text = notizen.concat(notizen.length && rest ? [''] : [], rest ? [rest] : []).join('\n');
    return w;
  }
  const eineZeile = s => String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
  /* Formularwerte -> Datei (immer gleiche Schreibweise) */
  function zusammensetzen(w) {
    const L = ['# ' + eineZeile(w.titel)];
    KOPF.forEach(([k, name]) => { const v = eineZeile(w[k]); if (v) L.push(name + ': ' + v); });
    if (w.versteckt) L.push('Versteckt: ja');
    const text = String(w.text == null ? '' : w.text).replace(/\r\n?/g, '\n').split('\n').map(z => z.replace(/\s+$/, '')).join('\n').replace(/^\n+|\n+$/g, '');
    if (text) { L.push(''); L.push(text); }
    return L.join('\n') + '\n';
  }

  /* Alle Artikeldateien -> Inhalt von js/artikel.js. dateien: [{name, text}]. Ergebnis: {js, fehler, anzahl, versteckt} */
  function bauen(dateien) {
    const files = dateien.slice().sort((a, b) => a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
    const liste = [], fehler = [], ids = new Map();
    for (const f of files) {
      const m = DATEI.exec(f.name);
      if (!m) { fehler.push(f.name + ': Dateiname muss „<Nummer>-<id>.txt“ sein, z. B. 30-kleingruppen.txt'); continue; }
      const id = m[2];
      if (ids.has(id)) fehler.push(f.name + ': id „' + id + '“ gibt es schon in ' + ids.get(id));
      ids.set(id, f.name);
      const r = parse(f.text);
      r.fehler.forEach(x => fehler.push(f.name + ': ' + x));
      if (r.artikel && !r.versteckt) liste.push(Object.assign({ id }, r.artikel));
    }
    if (!liste.length && !fehler.length) fehler.push('keine Artikel gefunden');
    const js = fehler.length ? '' : '/* Manna – Artikel für „Pädagogischer Kram“\n' +
      '   NICHT VON HAND ÄNDERN: Diese Datei wird aus artikel/*.txt gebaut (node tools/build-artikel.js oder Editor).\n' +
      '   Kacheln und Artikelseiten entstehen daraus automatisch. Die Gruppenphasen-Schilder an den Spielen öffnen\n' +
      '   den Artikel \'gruppenphasen\' beim Abschnitt mit derselben id wie die Phase (siehe PHASEN in spielformat.js). */\n' +
      'const ARTIKEL=' + JSON.stringify(liste, null, 1) + ';\n';
    return { js, fehler, anzahl: liste.length, versteckt: files.length - liste.length };
  }

  /* Artikelseite als HTML (für die Vorschau im Editor, gleicher Aufbau wie in der App, js/menues.js) */
  function html(a, esc) {
    const paras = t => {
      let h = '', ul = [];
      const fl = () => { if (ul.length) h += '<ul>' + ul.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>'; ul = []; };
      (Array.isArray(t) ? t : [t]).filter(Boolean).forEach(x => { if (/^- /.test(x)) ul.push(x.slice(2)); else { fl(); h += '<p>' + esc(x) + '</p>'; } });
      fl(); return h;
    };
    return (a.kiHinweis ? '<p class="ki-hinweis"><em>' + esc(a.kiHinweis) + '</em></p>' : '') +
      (a.einleitung ? '<section class="note">' + paras(a.einleitung) + '</section>' : '') +
      (a.abschnitte || []).map(x => '<section class="note"><h3>' + esc(x.titel) + '</h3>' + paras(x.text) +
        (x.teile || []).map(u => '<h4>' + esc(u.titel) + '</h4>' + paras(u.text)).join('') + '</section>').join('');
  }

  const api = { slug, FELDER, DATEI, parse, zerlegen, zusammensetzen, bauen, html };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MannaArtikel = api;
})(typeof self !== 'undefined' ? self : this);
