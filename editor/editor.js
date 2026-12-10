/* Manna Editor
   Legt Spiele als Textdateien (spiele/<id>.txt, Format MANNA-SPIEL v1) direkt im
   GitHub-Repo an, ändert und löscht sie. GitHub baut, testet und veröffentlicht danach
   selbst (.github/workflows/tests.yml). Der Zugangsschlüssel bleibt im Browser.
   Dazu die Artikel für „Pädagogischer Kram“ (artikel/<Nummer>-<id>.txt, Format in js/artikelformat.js):
   Beim Speichern wird js/artikel.js im selben Commit mit neu gebaut. */
(function () {
  'use strict';
  const F = window.MannaSpiel, A = window.MannaArtikel;
  F.grenzenSetzen({ fName: 'name', fKurz: 'kurz', fAka: 'aka', fDauer: 'dauer' });   // Höchstlängen stehen zentral in js/spielformat.js
  // Repo aus der Adresse ablesen (<owner>.github.io/<repo>/editor/), so übersteht der Editor ein Umbenennen.
  // Bei einer eigenen Domain oder lokal gelten die festen Werte.
  const GH_PAGES = location.hostname.match(/^([a-z0-9-]+)\.github\.io$/i);
  const OWNER = GH_PAGES ? GH_PAGES[1] : 'twoyears777';
  const REPO = (GH_PAGES && location.pathname.split('/')[1] && location.pathname.split('/')[1] !== 'editor') ? location.pathname.split('/')[1] : 'manna';
  const BRANCH = 'main', DIR = 'spiele';
  // Rohfassungen: liegen nur im Repo, nicht in der App und nicht auf der Website. Erst „Veröffentlichen“ verschiebt sie nach spiele/.
  const ROH = 'rohfassungen';
  // Gelände- und Stadtspiele: aus App und Liste genommen, aber aufgehoben (Filter „Gelände-/Stadtspiele“). „Veröffentlichen“ holt sie zurück.
  const GEL = 'gelaendespiele';
  const API = 'https://api.github.com', R = '/repos/' + OWNER + '/' + REPO;
  const K_TOKEN = 'manna-editor-token', K_EXP = 'manna-editor-ablauf', K_DRAFT = 'manna-editor-entwurf', K_RUNS = 'manna-editor-laeufe', K_CACHE = 'manna-editor-dateien', K_SORT = 'manna-editor-sortierung', K_MODUS = 'manna-editor-modus', K_ACACHE = 'manna-editor-artikel';
  const ADIR = 'artikel', AJS = 'js/artikel.js';

  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } },
    del(k) { try { localStorage.removeItem(k); } catch (e) {} },
    json(k, d) { try { const v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } }
  };

  /* Entwürfe: einer je Spiel (Schlüssel = Spiel-id, '' = neues Spiel, 'einr:<id>' = übernommene Einreichung).
     Früher gab es nur einen Entwurf für alles; der wird beim ersten Lesen übernommen. */
  const drafts = {
    all() {
      let d = store.json(K_DRAFT, {});
      if (!d || typeof d !== 'object' || Array.isArray(d)) d = {};
      if (typeof d.key === 'string' && d.v) d = { [d.key]: { v: d.v, t: d.t } };
      const out = {}, alt = Date.now() - 90 * 864e5;
      Object.keys(d).filter(k => d[k] && d[k].v && Number(d[k].t) > alt).sort((a, b) => d[b].t - d[a].t).slice(0, 30).forEach(k => { out[k] = d[k]; });
      return out;
    },
    write(d) { if (Object.keys(d).length) { if (!store.set(K_DRAFT, JSON.stringify(d))) toast('Entwurf konnte auf diesem Gerät nicht gespeichert werden (Speicher voll).'); } else store.del(K_DRAFT); },
    get(k) { return this.all()[k] || null; },
    set(k, v) { const d = this.all(); d[k] = { v, t: Date.now() }; this.write(d); },
    del(k) { const d = this.all(); delete d[k]; this.write(d); }
  };
  // Der Schlüssel darf auf main veröffentlichen. Wer ihn nicht dauerhaft auf dem Gerät lassen will, merkt ihn nur
  // für diesen Tab (sessionStorage, weg beim Schließen).
  const sess = {
    get(k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { sessionStorage.setItem(k, v); } catch (e) {} },
    del(k) { try { sessionStorage.removeItem(k); } catch (e) {} }
  };
  const tokenWeg = () => { token = ''; store.del(K_TOKEN); sess.del(K_TOKEN); };
  let token = store.get(K_TOKEN) || sess.get(K_TOKEN) || '';
  let games = [];          // {id, path, roh, gel, sha, text, spiel, fehler}
  let arbeit = true;       // Arbeitsmodus: nur Rohfassungen, abgearbeitete Recherchen ausgeblendet. Aus = alle Spiele mit allen Filtern.
  let rech = {};           // Spiel-ID -> Recherche. Kommt nur aus der Datenbank (Admin-Login), steht nie in den Spieldateien.
  let ED = null;           // aktuelles Formular: {orig, sig}
  let arts = [];           // Artikel: {name, id, nr, path, sha, text, werte, artikel, versteckt, fehler}
  let AED = null;          // aktuelles Artikel-Formular: {orig, sig, key}

  /* ---------- Anzeige ---------- */
  function show(id) { if (id !== 'vEdit') uhrStop(); document.querySelectorAll('.view').forEach(v => { v.hidden = v.id !== id; }); window.scrollTo(0, 0); }
  let toastT = 0;
  function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 4200); }
  function dialog(msg, buttons) {
    return new Promise(res => {
      $('#mMsg').textContent = msg;
      const box = $('#mBtns'); box.innerHTML = '';
      buttons.forEach(b => {
        const el = document.createElement('button');
        el.className = b.cls || 'btn'; el.textContent = b.label;
        el.onclick = () => { $('#modal').hidden = true; res(b.value); };
        box.appendChild(el);
      });
      $('#modal').hidden = false;
      box.lastChild.focus();
    });
  }
  const confirmBox = (msg, ok, cls) => dialog(msg, [{ label: 'Abbrechen', value: false }, { label: ok, value: true, cls: cls || 'primary' }]);

  /* ---------- GitHub ---------- */
  function b64encode(str) { const b = new TextEncoder().encode(str); let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); }
  function b64decode(b64) { const s = atob(String(b64).replace(/\s/g, '')); const b = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i); return new TextDecoder().decode(b); }

  async function gh(path, opts) {
    opts = opts || {};
    let r, c = null;
    try { c = new AbortController(); setTimeout(() => c.abort(), 30000); } catch (e) {}
    try {
      r = await fetch(API + path, {
        signal: c ? c.signal : undefined,
        method: opts.method || 'GET', cache: 'no-store',
        headers: Object.assign({ Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' },
          opts.body ? { 'Content-Type': 'application/json' } : {}),
        body: opts.body ? JSON.stringify(opts.body) : undefined
      });
    } catch (e) { const er = new Error('Keine Verbindung zu GitHub. Bist du online?'); er.status = 0; throw er; }
    if (!r.ok) {
      const body = await r.json().catch(() => ({}));
      const er = new Error(body.message || ('Fehler ' + r.status)); er.status = r.status; er.body = body; throw er;
    }
    if (r.status === 204) return null;
    try { return await r.json(); } catch (e) { const er = new Error('Fehler ' + r.status); er.status = 502; throw er; }
  }
  function explain(e) {
    if (e.status === 401) return 'Der Zugangsschlüssel ist ungültig oder abgelaufen. Melde dich ab und trag einen neuen ein.';
    if (e.status === 403 && /rate limit/i.test(e.message)) return 'GitHub bremst gerade (zu viele Anfragen). Versuch es in ein paar Minuten noch einmal.';
    if (e.status === 403) return 'Der Zugangsschlüssel darf das nicht. Er braucht für dieses Repo „Contents: Read and write“ und „Actions: Read-only“.';
    if (e.status === 404) return 'Das Repo wurde nicht gefunden. Hat der Schlüssel Zugriff auf ' + OWNER + '/' + REPO + '?';
    return e.message || 'Unbekannter Fehler.';
  }
  const fileUrl = (p, ref) => R + '/contents/' + p.split('/').map(encodeURIComponent).join('/') + '?ref=' + encodeURIComponent(ref || BRANCH);
  async function fileSha(path, ref) {
    try { return (await gh(fileUrl(path, ref))).sha; } catch (e) { if (e.status === 404) return null; throw e; }
  }

  /* Ein Commit mit mehreren Änderungen. check(head) prüft vorher auf Konflikte. */
  async function commit(changes, message, check) {
    for (let attempt = 0; attempt < 3; attempt++) {
      const head = (await gh(R + '/git/ref/heads/' + BRANCH)).object.sha;
      if (check) await check(head);
      const base = (await gh(R + '/git/commits/' + head)).tree.sha;
      const tree = await gh(R + '/git/trees', { method: 'POST', body: { base_tree: base, tree: changes.map(c => c.del
        ? { path: c.path, mode: '100644', type: 'blob', sha: null }
        : { path: c.path, mode: '100644', type: 'blob', content: c.content }) } });
      const nc = await gh(R + '/git/commits', { method: 'POST', body: { message, tree: tree.sha, parents: [head] } });
      try { await gh(R + '/git/refs/heads/' + BRANCH, { method: 'PATCH', body: { sha: nc.sha, force: false } }); return nc.sha; }
      catch (e) { if (e.status === 422 && attempt < 2) continue; throw e; }
    }
  }

  /* ---------- Anmelden ---------- */
  async function login() {
    const t = $('#inToken').value.trim(), msg = $('#loginMsg');
    if (!t) { msg.textContent = 'Bitte den Zugangsschlüssel einfügen.'; return; }
    msg.textContent = ''; $('#btnLogin').disabled = true;
    token = t;
    try {
      await gh(R);
      if ($('#inMerken').checked) { store.set(K_TOKEN, t); sess.del(K_TOKEN); } else { sess.set(K_TOKEN, t); store.del(K_TOKEN); }
      const exp = $('#inExpiry').value; if (exp) store.set(K_EXP, exp); else store.del(K_EXP);
      $('#inToken').value = '';
      start();
    } catch (e) { token = ''; msg.textContent = explain(e); }
    $('#btnLogin').disabled = false;
  }
  async function logout() {
    if (!(await confirmBox('Abmelden? Der Zugangsschlüssel wird auf diesem Gerät gelöscht.', 'Abmelden'))) return;
    tokenWeg(); store.del(K_EXP); store.del(K_CACHE); store.del(K_ACACHE); games = []; arts = []; sbLogout();
    updateTop(); show('vLogin');
  }
  function updateTop() {
    $('#btnLogout').hidden = !token;
    $('#who').textContent = token ? 'angemeldet' : '';
  }

  /* ---------- Liste ---------- */
  async function loadGames() {
    const liste = dir => gh(fileUrl(dir)).catch(e => { if (e.status === 404) return []; throw e; });
    const [list, roh, gel] = await Promise.all([liste(DIR), liste(ROH), liste(GEL)]);
    const files = list.concat(roh, gel).filter(f => f.type === 'file' && /\.txt$/.test(f.name));
    // Zwischenspeicher auf diesem Gerät: Inhalt je Datei-Fassung (sha). Geladen wird nur, was neu oder geändert ist.
    const cache = store.json(K_CACHE, {}), keep = {};
    const out = new Array(files.length);
    let i = 0;
    async function worker() {
      while (i < files.length) {
        const n = i++, f = files[n];
        let text = typeof cache[f.sha] === 'string' ? cache[f.sha] : null, sha = f.sha;
        if (text === null) { const d = await gh(fileUrl(f.path)); text = b64decode(d.content); sha = d.sha; }
        keep[sha] = text;
        const p = F.parse(text);
        out[n] = { id: f.name.slice(0, -4), path: f.path, roh: f.path.startsWith(ROH + '/'), gel: f.path.startsWith(GEL + '/'), sha, text, spiel: p.spiel, fehler: p.fehler };
      }
    }
    await Promise.all(Array.from({ length: 10 }, worker));
    if (!store.set(K_CACHE, JSON.stringify(keep))) store.del(K_CACHE);
    games = out.sort((a, b) => (a.spiel.name || a.id).localeCompare(b.spiel.name || b.id, 'de'));
  }
  function renderList() {
    renderRech();
    const q = $('#inSearch').value.trim().toLowerCase();
    // Abgelegte Gelände-/Stadtspiele zählen nicht mit und stehen nur unter ihrem eigenen Filter
    $('#inArt').hidden = arbeit; $('#btnModus').textContent = arbeit ? 'Alle Spiele zeigen' : 'Zum Arbeitsmodus'; $('#listTitel').textContent = arbeit ? 'Zu erledigen' : 'Spielesammlung';
    const art = arbeit ? 'roh' : $('#inArt').value, sicht = games.filter(g => !g.gel), nGel = games.length - sicht.length, nRoh = sicht.filter(g => g.roh).length, neu = $('#inSort').value === 'neu';
    const rw = rechWahl();
    const hits = (art === 'gel' ? games.filter(g => g.gel) : sicht).filter(g => (art === 'alle' || art === 'gel' || (art === 'roh') === g.roh) && (!q || (g.spiel.name + ' ' + (g.spiel.aka || []).join(' ') + ' ' + g.spiel.kurz).toLowerCase().includes(q)) &&
      (rw === null || (rw === '' ? !rech[g.id] : rech[g.id] === rw)));
    // „Neueste zuerst“: Rohfassungen nach „Angelegt“, veröffentlichte nach „Veröffentlicht“. Ohne Datum ganz unten, sonst A–Z (wie geladen).
    if (neu) hits.sort((a, b) => sortDatum(b).localeCompare(sortDatum(a)));
    if (arbeit) $('#listCount').textContent = !nRoh ? '' : (nRoh === 1 ? '1 Rohfassung offen' : nRoh + ' Rohfassungen offen') + (q || rw !== null ? ', ' + hits.length + ' angezeigt' : '');
    else $('#listCount').textContent = (sicht.length === 1 ? '1 Spiel' : sicht.length + ' Spiele') + (nRoh ? ', davon ' + nRoh + (nRoh === 1 ? ' Rohfassung' : ' Rohfassungen') : '') +
      (nGel ? ', dazu ' + nGel + (nGel === 1 ? ' Gelände-/Stadtspiel' : ' Gelände-/Stadtspiele') + ' abgelegt' : '') +
      (q || art !== 'alle' || rw !== null ? ', ' + hits.length + ' angezeigt' : '');
    const ul = $('#gameList'); ul.innerHTML = '';
    if (!hits.length) { const li = document.createElement('li'); li.className = 'empty'; li.textContent = arbeit && !nRoh ? 'Nichts mehr zu tun. Alle Rohfassungen sind abgearbeitet.' : q ? 'Nichts gefunden.' : 'Noch keine Spiele.'; ul.appendChild(li); }
    hits.forEach(g => {
      const li = document.createElement('li'), b = document.createElement('button');
      b.className = 'game' + (g.gel ? ' gel' : g.roh ? ' roh' : '');
      b.innerHTML = '<b>' + esc(g.spiel.name || g.id) + (g.gel ? ' <em class="tag">Gelände-/Stadtspiel</em>' : g.roh ? ' <em class="tag">Rohfassung</em>' : '') + '</b><span>' + esc(g.spiel.kurz) + '</span>' +
        (neu && !g.gel && sortDatum(g) ? '<span class="datum">' + (g.roh ? 'angelegt am ' : 'veröffentlicht am ') + esc(datumDe(sortDatum(g))) + '</span>' : '') +
        (rech[g.id] ? '<span class="datum rech">Recherche: ' + esc(rech[g.id]) + '</span>' : '') +
        (g.fehler.length ? '<span class="bad">Datei fehlerhaft: ' + esc(g.fehler[0]) + '</span>' : '');
      b.onclick = () => openEdit(g);
      li.appendChild(b); ul.appendChild(li);
    });
    renderNotices(); renderFortschritt();
  }

  /* ---------- Recherchen: aus welcher Recherche ein Spiel stammt ----------
     Die Zuordnung liegt nur in der Datenbank (Tabelle „recherchen“, supabase/recherchen.sql) und ist nur mit dem Admin-Login lesbar.
     In den Spieldateien und im Repo steht davon nichts. Ohne Anmeldung bleibt die Auswahl ausgeblendet. */
  const RECH_OHNE = ' ';   // kann kein Name sein: Namen sind nie leer und ohne Leerzeichen am Rand
  // null = alle, '' = ohne Angabe, sonst der Name der Recherche
  function rechWahl() { const v = $('#inRech').value; return $('#inRech').hidden || v === '' ? null : v === RECH_OHNE ? '' : v; }
  function renderRech() {
    const sel = $('#inRech'), alt = sel.value, namen = Array.from(new Set(Object.keys(rech).map(k => rech[k]))).sort((a, b) => a.localeCompare(b, 'de'));
    sel.innerHTML = '';
    const opt = (v, t) => { const o = document.createElement('option'); o.value = v; o.textContent = t; sel.appendChild(o); };
    // Stand je Recherche: offen = noch Rohfassung, gesamt = alle Spiele dieser Recherche (auch veröffentlichte und abgelegte)
    const stand = name => {
      const alle = games.filter(g => (rech[g.id] || '') === name), offen = alle.filter(g => g.roh).length;
      return !alle.length ? '' : offen ? ' · ' + offen + ' offen von ' + alle.length : ' · fertig';
    };
    // Reihenfolge: erst alles mit offenen Rohfassungen (A–Z, „Ohne Angabe“ am Ende), darunter das Fertige
    const zeilen = namen.map(n => ({ v: n, t: n + stand(n) })).concat([{ v: RECH_OHNE, t: 'Ohne Angabe' + stand('') }]);
    const fertig = z => !z.t.includes(' offen von ');
    // Arbeitsmodus: Abgearbeitete Recherchen stehen nicht mehr in der Auswahl
    const offen = zeilen.filter(z => !fertig(z)), wahl = arbeit ? offen : offen.concat(zeilen.filter(fertig));
    opt('', arbeit ? 'Alle offenen Recherchen' : 'Alle Recherchen'); wahl.forEach(z => opt(z.v, z.t));
    sel.value = wahl.some(z => z.v === alt) ? alt : '';
    sel.hidden = !namen.length || !wahl.length;
  }
  async function loadRech() {
    let neu = {};
    if (sb) {
      try {
        const d = await sbFetch('/rest/v1/recherchen?select=spiel_id,recherche');
        (Array.isArray(d) ? d : []).forEach(x => { if (x && typeof x.spiel_id === 'string' && typeof x.recherche === 'string' && x.recherche.trim()) neu[x.spiel_id] = x.recherche.trim().slice(0, 80); });
      } catch (e) { neu = {}; }
    }
    rech = neu; renderList();
  }
  // Spiel umbenannt oder gelöscht: Zuordnung mitziehen bzw. entfernen. Klappt das nicht, bleibt nur die Zuordnung liegen.
  async function rechFolgt(altId, neuId) {
    if (!sb || !rech[altId] || altId === neuId) return;
    try {
      if (neuId) { await sbFetch('/rest/v1/recherchen?spiel_id=eq.' + encodeURIComponent(altId), { method: 'PATCH', body: { spiel_id: neuId } }); rech[neuId] = rech[altId]; }
      else await sbFetch('/rest/v1/recherchen?spiel_id=eq.' + encodeURIComponent(altId), { method: 'DELETE' });
      delete rech[altId]; renderRech();
    } catch (e) {}
  }

  const sortDatum = g => (g.roh ? g.spiel.angelegt : g.spiel.veroeffentlicht || (g.gel && g.spiel.angelegt)) || '';
  const datumDe = d => d.split('-').reverse().join('.');

  /* ---------- Fortschritt: neue Spiele heute / diese Woche, Zähler bis zum nächsten Ziel ---------- */
  // Datum als JJJJ-MM-TT in deutscher Zeit (so steht es auch in „Veröffentlicht:“)
  const tag = d => d.toLocaleDateString('sv-SE', { timeZone: 'Europe/Berlin' });
  const heute = () => tag(new Date());
  function wochenStart() {
    const [y, m, d] = heute().split('-').map(Number), t = new Date(Date.UTC(y, m - 1, d));
    t.setUTCDate(t.getUTCDate() - (t.getUTCDay() + 6) % 7);
    return t.toISOString().slice(0, 10);
  }
  const ziel = n => n < 100 ? 100 : n < 500 ? 500 : (Math.floor(n / 500) + 1) * 500;
  function renderFortschritt() {
    const box = $('#fortschritt'); if (!box) return;
    const live = games.filter(g => !g.roh && !g.gel), h = heute(), w = wochenStart();
    const neu = live.filter(g => g.spiel.veroeffentlicht === h).map(g => g.spiel.name || g.id).sort((a, b) => a.localeCompare(b, 'de'));
    const woche = live.filter(g => (g.spiel.veroeffentlicht || '') >= w).length;
    const n = live.length, z = ziel(n);
    box.innerHTML = '<p class="fs-heute">' + (neu.length ? 'Heute neue Spiele auf Manna: <b>' + neu.map(esc).join(', ') + '</b>' : '😢 Wir brauchen Spiiiele') + '</p>' +
      '<p class="fs-zahlen"><span>Diese Woche: ' + woche + '</span><span>' + n + ' / ' + z + ' Spiele</span></p>' +
      '<div class="fs-balken" role="progressbar" aria-label="Spiele bis zum Ziel" aria-valuemin="0" aria-valuemax="' + z + '" aria-valuenow="' + n + '"><i style="width:' + Math.min(100, n / z * 100).toFixed(1) + '%"></i></div>';
    box.hidden = false;
  }
  async function start() {
    updateTop();
    if (!token) { show('vLogin'); return; }
    show('vLoading');
    let artFehler = null;
    const artLaden = loadArts().catch(e => { artFehler = e; });
    try { await loadGames(); }
    catch (e) {
      if (e.status === 401) { tokenWeg(); updateTop(); show('vLogin'); $('#loginMsg').textContent = explain(e); return; }
      await artLaden; show('vList'); games = []; renderList(); renderArtList(); toast(explain(e)); return;
    }
    await artLaden;
    show('vList'); renderList(); renderArtList(); pollRuns(); loadEinr();
    if (artFehler) toast('Artikel nicht geladen: ' + explain(artFehler));
  }

  /* ---------- Hinweise: Ablauf des Schlüssels, Veröffentlichungen ----------
     Der Stand der Veröffentlichungen kommt aus GitHub (Änderungen auf main und ihre Läufe), nicht vom Gerät (ab 1.53.0):
     Jedes Gerät zeigt dasselbe. Auf dem Gerät liegt nur, was dort ausgeblendet wurde, und was eben erst abgeschickt ist. */
  const K_HIDE = 'manna-editor-ausgeblendet';
  const OK_SPIEL = 'ist online. In der App erscheint es beim nächsten Öffnen der Spielesammlung.', OK_WEG = 'ist nicht mehr in der App zu sehen.';
  // Eben auf diesem Gerät abgeschickt: steht hier, bis GitHub die Änderung selbst meldet
  function runs() { return store.json(K_RUNS, []).filter(r => r && r.sha && Date.now() - r.t < 10 * 60e3); }
  function addRun(sha, text, okText) { const a = runs(); a.unshift({ sha, text, okText: okText || '', t: Date.now() }); store.set(K_RUNS, JSON.stringify(a.slice(0, 12))); renderNotices(); pollRuns(); }
  // Aus dem Commit-Text des Editors wird die Zeile. „zeigen“: Änderungen, die in der App ankommen. Alles andere steht nur da, wenn es fehlschlägt.
  function pubName(msg) {
    const z = String(msg || '').split('\n')[0].trim(), m = z.match(/^([^:]+): (.+)$/), art = m ? m[1] : '', name = m ? m[2].split(' → ').pop() : '';
    if (/^(Neues Spiel|Neues Spiel aus Rohfassung|Spiel überarbeitet|Gelände-\/Stadtspiel veröffentlicht)$/.test(art)) return { text: '„' + name + '“', okText: OK_SPIEL, zeigen: true };
    if (art === 'Spiel gelöscht') return { text: '„' + name + '“ gelöscht', okText: OK_WEG, zeigen: true };
    if (art === 'Zu den Gelände-/Stadtspielen gelegt') return { text: '„' + name + '“ abgelegt', okText: OK_WEG, zeigen: true };
    if (/^(Neuer Artikel|Artikel überarbeitet|Artikel veröffentlicht)$/.test(art)) return { text: 'Artikel „' + name + '“', okText: 'ist online. In der App ist er spätestens beim zweiten Öffnen von Manna zu sehen.', zeigen: true };
    if (art === 'Artikel versteckt') return { text: 'Artikel „' + name + '“ versteckt', okText: 'ist nicht mehr in der App.', zeigen: true };
    return { text: z.slice(0, 80) || 'Änderung', okText: 'ist online.', zeigen: false };
  }
  /* Stand je Änderung. commits: neueste zuerst [{sha, msg, t}], laeufe: Läufe von tests.yml auf main.
     Online ist eine Änderung, sobald ihr Lauf oder der einer neueren veröffentlicht hat (jeder Lauf baut den ganzen Stand).
     Veröffentlicht hat ein grüner Lauf nur, wenn bis zu seinem Ende keine neuere Änderung da war. Sonst übernimmt deren Lauf. */
  function pubStand(commits, laeufe, jetzt) {
    const lauf = {};
    laeufe.forEach(x => { if (x.head_sha && (!lauf[x.head_sha] || (x.created_at || '') > (lauf[x.head_sha].created_at || ''))) lauf[x.head_sha] = x; });
    const fertig = x => !!x && x.status === 'completed', gut = x => fertig(x) && x.conclusion === 'success', schlecht = x => fertig(x) && x.conclusion !== 'success' && x.conclusion !== 'cancelled';
    const offen = (c, x) => x ? !fertig(x) : jetzt - c.t < 10 * 60e3;   // läuft noch oder ist noch nicht angelegt
    let online = null, laeuft = false, kaputt = null;
    return commits.map((c, i) => {
      const x = lauf[c.sha];
      if (gut(x) && (i === 0 || commits[i - 1].t > (Date.parse(x.updated_at || x.created_at) || 0))) online = x;
      if (!online) { if (offen(c, x)) laeuft = true; else if (schlecht(x) && !kaputt) kaputt = x; }
      const art = online ? 'ok' : offen(c, x) ? 'run' : laeuft ? (schlecht(x) ? 'neu' : 'wait') : 'err';
      return Object.assign(pubName(c.msg), { sha: c.sha, t: c.t, art, fertig: online ? Date.parse(online.updated_at || online.created_at) || c.t : 0,
        url: art === 'err' ? ((schlecht(x) ? x : kaputt) || {}).html_url || '' : '' });
    });
  }
  let pub = null;   // { liste, unklar } vom letzten Abruf
  const pubWeg = a => a === 'ok' || a === 'unklar';   // nur Erledigtes lässt sich ausblenden. Rot bleibt stehen, bis es online ist.
  function pubZeilen() {
    const h = store.json(K_HIDE, {}), weg = new Set(h.shas || []), bis = h.bis || 0, fern = pub ? pub.liste : [], da = new Set(fern.map(z => z.sha));
    const lokal = runs().filter(r => !da.has(r.sha)).map(r => ({ sha: r.sha, text: r.text, okText: r.okText, t: r.t, art: pub && pub.unklar ? 'unklar' : 'run', zeigen: true }));
    const z = lokal.concat(fern.filter(r => r.art === 'err' || (r.zeigen && (!pubWeg(r.art) || (Date.now() - r.t < 3 * 864e5 && r.t > bis && !weg.has(r.sha))))));
    let frei = Math.max(0, 12 - z.filter(r => !pubWeg(r.art)).length);
    return z.filter(r => !pubWeg(r.art) || frei-- > 0);
  }
  // Uhrzeit für die Liste: heute nur die Uhrzeit, sonst mit Datum
  function pubZeit(ms) {
    const d = new Date(ms), z = n => String(n).padStart(2, '0'), uhr = z(d.getHours()) + ':' + z(d.getMinutes());
    return d.toDateString() === new Date(Date.now()).toDateString() ? uhr : z(d.getDate()) + '.' + z(d.getMonth() + 1) + '. ' + uhr;
  }
  const PUB_TEXT = {
    run: 'wird geprüft und veröffentlicht …',
    wait: 'In der Warteschlange ...',
    unklar: 'ob es online ist, kann der Editor nicht abfragen (dem Schlüssel fehlt „Actions: Read-only“). Bitte in der App nachsehen.',
    err: 'Veröffentlichung fehlgeschlagen. Online bleibt die vorherige Fassung. Mit der nächsten Veröffentlichung wird es automatisch erneut versucht.',
    neu: 'Neuer Versuch läuft …'
  };
  let pubOffen = null; // null = noch nicht entschieden: zu, solange alles online ist
  function renderNotices() {
    const box = $('#notices'); if (!box) return; box.innerHTML = '';
    const exp = store.get(K_EXP);
    if (exp) {
      const days = Math.ceil((new Date(exp + 'T23:59:59') - Date.now()) / 864e5);
      if (days <= 14) box.insertAdjacentHTML('beforeend', '<div class="notice ' + (days < 0 ? 'err' : 'run') + '"><p>' +
        (days < 0 ? 'Dein Zugangsschlüssel ist abgelaufen. Leg bei GitHub einen neuen an, melde dich ab und wieder an.'
          : 'Dein Zugangsschlüssel läuft in ' + (days === 1 ? 'einem Tag' : days + ' Tagen') + ' ab. Leg rechtzeitig einen neuen an.') + '</p></div>');
    }
    const a = pubZeilen(); if (!a.length) return;
    const laeuft = a.filter(r => ['run', 'wait', 'neu'].includes(r.art)).length, kaputt = a.filter(r => r.art === 'err').length;
    const fertig = a.filter(r => r.art === 'ok').map(r => r.fertig || r.t).sort((x, y) => y - x)[0];
    const art = kaputt ? 'err' : laeuft ? 'run' : a.some(r => r.art === 'unklar') ? 'unklar' : 'ok';
    const stand = [kaputt ? kaputt + ' fehlgeschlagen' : '', laeuft ? (laeuft === 1 ? '1 wird veröffentlicht …' : laeuft + ' werden veröffentlicht …') : '',
      !kaputt && !laeuft ? (art === 'ok' ? 'Alles online' : 'Stand unbekannt') : '', !laeuft && fertig ? 'zuletzt ' + pubZeit(fertig) + ' Uhr' : ''].filter(Boolean).join(' · ');
    if (pubOffen === null && art !== 'ok') pubOffen = true;
    const offen = !!pubOffen;
    const el = document.createElement('section');
    el.className = 'pub ' + art;
    el.innerHTML = '<button type="button" class="pub-kopf" aria-expanded="' + offen + '" aria-controls="pubListe"><span class="pub-punkt"></span><b>Veröffentlichungen</b>' +
      '<span class="pub-stand">' + esc(stand) + '</span><span class="pub-n">' + a.length + '</span><span class="pub-pfeil" aria-hidden="true">▾</span></button>' +
      '<div id="pubListe"' + (offen ? '' : ' hidden') + '><ul class="pub-liste">' + a.map(r =>
        '<li class="pub-z ' + r.art + '"><span class="pub-punkt"></span><b>' + esc(r.text) + '</b><span class="pub-t">' + esc(r.art === 'ok' ? r.okText || OK_SPIEL : PUB_TEXT[r.art] || PUB_TEXT.err) +
        (r.art === 'err' && r.url ? ' <a href="' + esc(r.url) + '" target="_blank" rel="noopener">Details</a>' : '') + '</span>' +
        '<time>' + pubZeit(r.art === 'ok' && r.fertig ? r.fertig : r.t) + '</time>' +
        (pubWeg(r.art) ? '<button type="button" class="x" data-sha="' + esc(r.sha) + '" aria-label="Ausblenden">✕</button>' : '<span class="x"></span>') + '</li>').join('') + '</ul>' +
      (a.some(r => pubWeg(r.art)) ? '<button type="button" class="link pub-leeren">Erledigte ausblenden</button>' : '') + '</div>';
    el.querySelector('.pub-kopf').onclick = () => { pubOffen = !offen; renderNotices(); };
    const hide = f => { const h = store.json(K_HIDE, {}); f(h); store.set(K_HIDE, JSON.stringify(h)); renderNotices(); };
    el.querySelectorAll('.pub-z .x[data-sha]').forEach(x => x.onclick = () => hide(h => { h.shas = [x.dataset.sha].concat(h.shas || []).slice(0, 200); }));
    const leer = el.querySelector('.pub-leeren'); if (leer) leer.onclick = () => hide(h => { h.bis = Date.now(); });
    box.appendChild(el);
  }
  let pollT = 0, pollAktiv = false;
  async function pollRuns() {
    clearTimeout(pollT);
    if (!token || pollAktiv) return;
    pollAktiv = true;
    try {
      const cs = await gh(R + '/commits?sha=main&per_page=40');
      const commits = (Array.isArray(cs) ? cs : []).map(c => ({ sha: c.sha, msg: (c.commit || {}).message || '', t: Date.parse(((c.commit || {}).committer || {}).date) || 0 }));
      let laeufe = null;
      try { const d = await gh(R + '/actions/runs?branch=main&event=push&per_page=60'); laeufe = (d.workflow_runs || []).filter(x => /tests\.yml$/.test(x.path || '')); }
      catch (e) { if ((e.status !== 403 && e.status !== 404) || /rate limit/i.test(e.message)) throw e; }   // dem Schlüssel fehlt „Actions: Read-only“
      pub = laeufe ? { liste: pubStand(commits, laeufe, Date.now()) } : { unklar: true, liste: commits.map(c => Object.assign(pubName(c.msg), { sha: c.sha, t: c.t, art: 'unklar' })) };
    } catch (e) {}
    pollAktiv = false;
    renderNotices();
    const z = pubZeilen();
    // Solange etwas läuft, alle 6 Sekunden nachsehen. Steht etwas auf Rot, jede Minute (der nächste Lauf nimmt es mit).
    if (z.some(r => ['run', 'wait', 'neu'].includes(r.art))) pollT = setTimeout(pollRuns, 6000);
    else if (z.some(r => r.art === 'err')) pollT = setTimeout(pollRuns, 60000);
  }

  /* ---------- Arbeitszeit (ab 1.53.0) ----------
     Misst die aktive Zeit im Spiel-Formular vom Öffnen bis zum Speichern oder Veröffentlichen. Gezählt wird nur, solange der Tab
     vorn ist und in den letzten 3 Minuten etwas getan wurde (tippen, klicken, scrollen). Die Zeit bleibt am Spiel hängen, auch wenn
     das Formular zwischendurch geschlossen wird. Beim Speichern geht ein Eintrag in die Supabase-Tabelle „arbeitszeit“ (nur Admin).
     Ohne Admin-Login wartet der Eintrag auf diesem Gerät bis zur nächsten Anmeldung. */
  const K_ZEIT = 'manna-editor-zeit', K_ZEITEN = 'manna-editor-zeiten', ZEIT_PAUSE = 3 * 60e3;
  let uhr = null, uhrGemerkt = 0;   // uhr: { key, ms, start, letzte, ruht }
  function uhrMerken() {
    if (!uhr) return;
    const m = store.json(K_ZEIT, {}); m[uhr.key] = { ms: uhr.ms, start: uhr.start, t: Date.now() };
    Object.keys(m).forEach(k => { if (Date.now() - m[k].t > 7 * 864e5) delete m[k]; });
    store.set(K_ZEIT, JSON.stringify(m)); uhrGemerkt = Date.now();
  }
  function uhrTick() {
    if (!uhr) return;
    const j = Date.now(), d = j - uhr.letzte;
    if (!uhr.ruht && d > 0 && d <= ZEIT_PAUSE) uhr.ms += d;
    uhr.letzte = j; uhr.ruht = document.hidden;
    if (j - uhrGemerkt > 5000) uhrMerken();
  }
  function uhrStart(key) {
    const alt = store.json(K_ZEIT, {})[key], j = Date.now();
    uhr = { key, ms: alt ? alt.ms : 0, start: alt ? alt.start : j, letzte: j, ruht: document.hidden };
    uhrZeigen();
  }
  function uhrStop() { if (!uhr) return; uhrTick(); uhrMerken(); uhr = null; uhrZeigen(); }
  function uhrWeg(key) { const m = store.json(K_ZEIT, {}); delete m[key]; store.set(K_ZEIT, JSON.stringify(m)); if (uhr && uhr.key === key) uhr = null; }
  function zeitBuchen(id, name, art) {
    if (!uhr) return;
    uhrTick();
    const sek = Math.min(86400, Math.round(uhr.ms / 1000)), key = uhr.key, start = uhr.start;
    uhrWeg(key);
    if (sek < 1) return;
    const q = store.json(K_ZEITEN, []);
    q.push({ spiel_id: String(id).slice(0, 120), name: String(name).slice(0, 200), art, sekunden: sek, begonnen_am: new Date(start).toISOString(), beendet_am: new Date().toISOString() });
    store.set(K_ZEITEN, JSON.stringify(q.slice(-500)));
    uhrZeigen(); ladeZeit();
  }
  let zeitenAktiv = false;
  async function zeitenSenden() {
    const q = store.json(K_ZEITEN, []);
    if (!sb || !q.length || zeitenAktiv) return;
    zeitenAktiv = true;
    try {
      await sbFetch('/rest/v1/arbeitszeit', { method: 'POST', body: q });
      // Nur entfernen, was wirklich gesendet wurde (inzwischen kann Neues dazugekommen sein)
      store.set(K_ZEITEN, JSON.stringify(store.json(K_ZEITEN, []).slice(q.length)));
    } catch (e) {}
    zeitenAktiv = false;
  }
  ['keydown', 'pointerdown', 'input', 'scroll', 'visibilitychange'].forEach(ev => document.addEventListener(ev, uhrTick, { capture: true, passive: true }));

  /* ---------- Arbeitszeit anzeigen (ab 1.54.0) ----------
     Oben im Formular läuft die Zeit am offenen Spiel mit. In der Liste steht mit Admin-Login die gemessene Zeit der letzten
     14 Tage aus der Tabelle „arbeitszeit“. Ein Tag beginnt um 5 Uhr (wie im Release-Log), die Woche am Montag. */
  function uhrZeigen() {
    const el = $('#uhrZeile'); if (!el) return;
    el.hidden = !uhr; if (!uhr) return;
    const j = Date.now(), d = j - uhr.letzte, an = !document.hidden && !uhr.ruht && d <= ZEIT_PAUSE;
    const sek = Math.floor((uhr.ms + (an && d > 0 ? d : 0)) / 1000), pad = n => String(n).padStart(2, '0');
    el.textContent = (matchMedia('(max-width:560px)').matches ? 'Zeit: ' : 'Zeit am Spiel: ') + (sek >= 3600 ? Math.floor(sek / 3600) + ':' + pad(Math.floor(sek / 60) % 60) : Math.floor(sek / 60)) + ':' + pad(sek % 60) + (an ? '' : ' · pausiert');
    el.classList.toggle('ruht', !an);
  }
  setInterval(uhrZeigen, 1000);
  const K_AZ = 'manna-editor-az-offen';
  let zeiten = null, azOffen = store.get(K_AZ) === '1';
  const azTag = ms => { const d = new Date(ms - 5 * 36e5); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); };
  const azDauer = sek => { const m = Math.round(sek / 60); return m < 60 ? m + ' Min' : Math.floor(m / 60) + ':' + String(m % 60).padStart(2, '0') + ' h'; };
  async function ladeZeit() {
    let neu = null;
    if (sb) {
      await zeitenSenden();
      try {
        const ab = new Date(azTag(Date.now()) - 13 * 864e5).toISOString();
        const d = await sbFetch('/rest/v1/arbeitszeit?select=spiel_id,name,sekunden,beendet_am&beendet_am=gte.' + encodeURIComponent(ab) + '&order=beendet_am.desc&limit=2000');
        neu = (Array.isArray(d) ? d : []).filter(x => x && typeof x.spiel_id === 'string' && x.sekunden > 0 && !isNaN(Date.parse(x.beendet_am)));
      } catch (e) { neu = null; }
    }
    zeiten = neu; renderZeit();
  }
  function renderZeit() {
    const an = !!sb && !!zeiten, box = $('#azBox');
    $('#azHead').hidden = !an; box.hidden = !an || !azOffen; box.innerHTML = '';
    $('#btnAzKlapp').setAttribute('aria-expanded', String(an && azOffen));
    $('#azStand').textContent = '';
    if (!an) return;
    const mk = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt !== undefined) e.textContent = txt; return e; };
    const heute = azTag(Date.now()), h = new Date(heute), woche = new Date(h.getFullYear(), h.getMonth(), h.getDate() - (h.getDay() + 6) % 7).getTime();
    const tage = new Map(); let sumHeute = 0, sumWoche = 0;
    zeiten.forEach(x => {
      const t = azTag(Date.parse(x.beendet_am)), sek = Math.min(86400, Number(x.sekunden) || 0);
      if (t < heute - 13 * 864e5 - 36e5) return;
      if (t === heute) sumHeute += sek;
      if (t >= woche) sumWoche += sek;
      if (!tage.has(t)) tage.set(t, new Map());
      const sp = tage.get(t), alt = sp.get(x.spiel_id);
      if (alt) alt.sek += sek; else sp.set(x.spiel_id, { name: str(x.name, 200) || x.spiel_id, sek });
    });
    $('#azStand').textContent = 'Heute ' + azDauer(sumHeute) + ' · Woche ' + azDauer(sumWoche);
    box.appendChild(mk('p', 'az-hinweis', 'Gemessen wird die aktive Zeit im Spiel-Formular, vom Öffnen bis zum Speichern. Ein Tag beginnt um 5 Uhr.'));
    if (!tage.size) { box.appendChild(mk('p', 'az-hinweis', 'In den letzten 14 Tagen ist noch nichts gemessen.')); return; }
    const w = mk('div', 'stat-tops');
    Array.from(tage.keys()).sort((a, b) => b - a).forEach(t => {
      const sp = Array.from(tage.get(t).values()), sum = sp.reduce((n, z) => n + z.sek, 0), d = mk('div', 'stat-top az-tag');
      d.appendChild(mk('h3', '', new Date(t).toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit' }) + ' · ' + (sp.length === 1 ? '1 Spiel' : sp.length + ' Spiele') + ' · ' + azDauer(sum)));
      const ol = mk('ul'); sp.forEach(z => { const li = mk('li'); li.append(mk('span', '', z.name), mk('b', '', azDauer(z.sek))); ol.appendChild(li); });
      d.appendChild(ol); w.appendChild(d);
    });
    box.appendChild(w);
  }
  $('#btnAzKlapp').onclick = () => { azOffen = !azOffen; if (azOffen) store.set(K_AZ, '1'); else store.del(K_AZ); renderZeit(); };
  window.addEventListener('pagehide', () => { uhrTick(); uhrMerken(); });

  /* ---------- Formular ---------- */
  const lines = t => String(t || '').split('\n').map(s => s.trim()).filter(Boolean);
  // freie Listen: jede Zeile so, wie sie eingegeben wurde (Zeichen nur, wenn selbst gesetzt)
  const frei = t => lines(t).map(F.zeile).filter(Boolean);
  const items = t => lines(t).map(s => s.replace(/^\s*(?:[-*•–]|\d+[.)])\s+/, '').trim()).filter(Boolean);
  const chipVals = id => [...document.querySelectorAll('#' + id + ' .chip.on')].map(b => b.dataset.v);

  function buildChips(id, opts) {
    const box = $('#' + id); box.innerHTML = '';
    opts.forEach(o => {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'chip'; b.dataset.v = o.id; b.textContent = o.label;
      b.setAttribute('aria-pressed', 'false');
      b.onclick = () => { const on = !b.classList.contains('on'); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); changed(); };
      box.appendChild(b);
    });
  }
  function setChips(id, vals) { document.querySelectorAll('#' + id + ' .chip').forEach(b => { const on = vals.includes(b.dataset.v); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); }); }

  function formValues() {
    return {
      name: $('#fName').value, kurz: $('#fKurz').value, aka: $('#fAka').value, alter: chipVals('fAlter'), min: $('#fMin').value, max: $('#fMax').value,
      ort: chipVals('fOrt'), phasen: chipVals('fPhasen'), erlebnis: chipVals('fErlebnis').length > 0, methode: chipVals('fMethode').length > 0, mini: chipVals('fMini').length > 0, ice: chipVals('fIce').length > 0, dauer: $('#fDauer').value, ablauf: $('#fAblauf').value, material: $('#fMaterial').value,
      varianten: $('#fVarianten').value, paedagogik: $('#fPaed').value, nachgespraech: $('#fNach').value, rollen: $('#fRollen').value, tabelle: $('#fTabelle').value,
      rollenHinweis: $('#fRollenHinweis').value, risiken: $('#fRisiken').value, tipp: $('#fTipp').value,
      downloads: DLS.map(d => ({ titel: d.titel, datei: d.datei }))
    };
  }
  function setForm(v) {
    $('#fName').value = v.name || ''; $('#fKurz').value = v.kurz || ''; $('#fAka').value = v.aka || ''; setChips('fAlter', v.alter || []);
    $('#fMin').value = v.min || ''; $('#fMax').value = v.max || ''; setChips('fOrt', v.ort || []); setChips('fPhasen', v.phasen || []); setChips('fErlebnis', v.erlebnis ? ['ja'] : []); setChips('fMethode', v.methode ? ['ja'] : []); setChips('fMini', v.mini ? ['ja'] : []); setChips('fIce', v.ice ? ['ja'] : []); $('#fDauer').value = v.dauer || '';
    $('#fAblauf').value = v.ablauf || ''; $('#fMaterial').value = v.material || ''; $('#fVarianten').value = v.varianten || ''; $('#fPaed').value = v.paedagogik || ''; $('#fNach').value = v.nachgespraech || '';
    $('#fRollen').value = v.rollen || ''; $('#fTabelle').value = v.tabelle || ''; $('#fRollenHinweis').value = v.rollenHinweis || '';
    $('#fRisiken').value = v.risiken || ''; $('#fTipp').value = v.tipp || '';
    DLS = (Array.isArray(v.downloads) ? v.downloads : []).filter(d => d && F.DL_PFAD.test(d.datei || '')).map(d => ({ titel: String(d.titel || ''), datei: d.datei }));
    dlRender();
  }
  function valuesFromGame(g) {
    const r = g.rollen || {};
    return {
      name: g.name, kurz: g.kurz, aka: (g.aka || []).join(', '), alter: g.alter.slice(), min: String(g.spieler.min), max: g.spieler.max >= F.OHNE_MAX ? '' : String(g.spieler.max),
      ort: g.ort.slice(), phasen: (g.phasen || []).slice(), erlebnis: !!g.erlebnis, methode: !!g.methode, mini: !!g.mini, ice: !!g.ice, dauer: g.dauer || '', ablauf: F.ablaufZeilen(g).join('\n'), material: F.zeilenVon(g, 'material').join('\n'),
      varianten: F.zeilenVon(g, 'varianten').join('\n'), paedagogik: F.zeilenVon(g, 'paedagogik').join('\n'), nachgespraech: F.zeilenVon(g, 'nachgespraech').join('\n'), rollen: (r.liste || []).map(x => x.name + (x.text ? ': ' + x.text : '')).join('\n'),
      tabelle: r.tabelle ? [r.tabelle.kopf].concat(r.tabelle.zeilen).map(z => z.join(' | ')).join('\n') : '',
      rollenHinweis: r.hinweis || '', risiken: F.zeilenVon(g, 'risiken').join('\n'), tipp: g.hinweis || '',
      downloads: (g.downloads || []).map(d => ({ titel: d.titel, datei: d.datei }))
    };
  }
  /* Formular -> Spiel. Texte bleiben, wie sie eingegeben wurden. Aufzählungszeichen nur, wo sie selbst gesetzt sind. */
  function gameFromValues(v) {
    const min = parseInt(v.min, 10), maxRaw = String(v.max).trim(), max = parseInt(maxRaw, 10);
    const g = {
      name: v.name.trim(), kurz: v.kurz.replace(/\s+/g, ' ').trim(), alter: v.alter, ort: v.ort, phasen: v.phasen || [],
      spieler: Number.isFinite(min) && min >= 1 && (!maxRaw || (Number.isFinite(max) && max >= min)) ? { min, max: maxRaw ? max : F.OHNE_MAX } : null,
      material: items(v.material), materialZeilen: frei(v.material), dauer: v.dauer.trim(), ablauf: items(v.ablauf), ablaufZeilen: frei(v.ablauf), risiken: items(v.risiken), risikenZeilen: frei(v.risiken)
    };
    const rl = items(v.rollen).map(l => { const p = l.indexOf(':'); return p > 0 ? { name: l.slice(0, p).trim(), text: l.slice(p + 1).trim() } : { name: l, text: '' }; });
    const tz = lines(v.tabelle).map(l => l.split('|').map(c => c.trim()));
    const rh = v.rollenHinweis.replace(/\s+/g, ' ').trim();
    if (rl.length || tz.length || rh) {
      g.rollen = { liste: rl };
      if (tz.length) g.rollen.tabelle = { kopf: tz[0], zeilen: tz.slice(1) };
      if (rh) g.rollen.hinweis = rh;
    }
    const va = items(v.varianten); if (va.length) { g.varianten = va; g.variantenZeilen = frei(v.varianten); }
    const pg = items(v.paedagogik || ''); if (pg.length) { g.paedagogik = pg; g.paedagogikZeilen = frei(v.paedagogik); }
    const ng = items(v.nachgespraech || ''); if (ng.length) { g.nachgespraech = ng; g.nachgespraechZeilen = frei(v.nachgespraech); }
    const tipp = v.tipp.replace(/\s+/g, ' ').trim(); if (tipp) g.hinweis = tipp;
    const aka = F.akaListe(v.aka, g.name); if (aka.length) g.aka = aka;
    if (v.erlebnis) g.erlebnis = true;
    if (v.methode) g.methode = true;
    if (v.mini) g.mini = true;
    if (v.ice) g.ice = true;
    const dl = (v.downloads || []).filter(d => d && F.DL_PFAD.test(d.datei || '')).map(d => ({ titel: String(d.titel || '').replace(/\s+/g, ' ').trim().slice(0, F.DL.titel), datei: d.datei }));
    if (dl.length) g.downloads = dl;
    return g;
  }
  /* Prüft wie der Bau-Schritt auf GitHub: was hier durchgeht, wird auch veröffentlicht. */
  function validate(v) {
    const g = gameFromValues(v), miss = [];
    if (!g.name) miss.push(['name', 'Name']);
    if (!g.kurz) miss.push(['kurz', 'Kurzbeschreibung']);
    if (!g.alter.length) miss.push(['alter', 'Alter']);
    if (!g.spieler) miss.push(['personen', 'Personen (mindestens 1, höchstens nicht kleiner als mindestens)']);
    if (!g.ort.length) miss.push(['ort', 'Ort']);
    if (!g.ablauf.length) miss.push(['ablauf', 'Ablauf']);
    if ((g.downloads || []).some(d => !d.titel)) miss.push(['downloads', 'einen Titel für jede PDF']);
    const id = F.slug(g.name);
    if (g.name && !id) miss.push(['name', 'ein Name mit Buchstaben oder Zahlen']);
    const other = games.find(x => x.id === id && (!ED.orig || x.id !== ED.orig.id));
    if (id && other) miss.push(['name', 'ein anderer Name – „' + (other.spiel.name || other.id) + '“ gibt es schon']);
    // Veröffentlicht- und Angelegt-Datum bleiben beim Bearbeiten und Umbenennen erhalten
    if (ED.orig && ED.orig.spiel.veroeffentlicht) g.veroeffentlicht = ED.orig.spiel.veroeffentlicht;
    if (ED.orig && ED.orig.spiel.angelegt) g.angelegt = ED.orig.spiel.angelegt;
    let text = '', fehler = [];
    if (!miss.length) {
      text = F.serialize(g);
      fehler = F.parse(text).fehler;
      if (g.rollen && g.rollen.tabelle && fehler.some(f => /Rollen-Tabelle/.test(f))) miss.push(['tabelle', 'eine gültige Verteilungstabelle']);
    }
    return { g, id, text, miss, fehler };
  }
  /* Textfelder wachsen mit dem Text, damit man alles sieht */
  function grow(t) { t.style.height = 'auto'; t.style.height = (t.scrollHeight + 3) + 'px'; }
  const growAll = () => document.querySelectorAll('#form textarea').forEach(grow);
  function changed(ev) {
    if (ev && ev.target && ev.target.tagName === 'TEXTAREA') grow(ev.target);
    if (!ED) return;
    const v = formValues();
    const sig = JSON.stringify(v);
    if (sig !== ED.sig) drafts.set(ED.key, v);
    else drafts.del(ED.key);
    document.querySelectorAll('#form .bad').forEach(el => el.classList.remove('bad'));
    renderPreview(v);
  }
  function renderPreview(v) {
    const g = gameFromValues(v);
    const ph = s => '<span class="ph">' + s + '</span>';
    const list = (a, tag) => '<' + tag + '>' + a.map(x => '<li>' + esc(x) + '</li>').join('') + '</' + tag + '>';
    const age = F.ALTER.filter(a => g.alter.includes(a.id)).map(a => a.label).join(', ');
    const pers = g.spieler ? (g.spieler.max >= F.OHNE_MAX ? 'ab ' + g.spieler.min + ' Personen' : g.spieler.min + '–' + g.spieler.max + ' Personen') : '';
    const ort = g.ort.length === 2 ? 'drinnen und draußen' : g.ort[0] === 'draussen' ? 'draußen' : g.ort[0] ? 'drinnen' : '';
    let h = '<h2>' + (g.name ? esc(g.name) : ph('Name')) + '</h2>' + (g.aka && g.aka.length ? '<p class="aka">Auch bekannt als: ' + esc(g.aka.join(', ')) + '</p>' : '') + '<p class="lead">' + (g.kurz ? esc(g.kurz) : ph('Kurzbeschreibung')) + '</p>' +
      '<ul class="facts"><li><b>Personen</b>' + (pers || ph('fehlt')) + '</li><li><b>Alter</b>' + (age ? esc(age) : ph('fehlt')) + '</li>' +
      '<li><b>Ort</b>' + (ort || ph('fehlt')) + '</li><li><b>Dauer</b>' + esc(g.dauer || 'keine Angabe') + '</li></ul>' +
      (g.phasen.length ? '<p class="phasen"><b>Gruppenphasen:</b> ' + F.PHASEN.filter(x => g.phasen.includes(x.id)).map(x => esc(x.label)).join(', ') + '</p>' : '') +
      (g.erlebnis ? '<p class="phasen"><b>Erlebnispädagogik</b></p>' : '') +
      (g.methode ? '<p class="phasen"><b>Methode</b></p>' : '') +
      (g.mini ? '<p class="phasen"><b>Mini-Spiel</b></p>' : '') +
      (g.ice ? '<p class="phasen"><b>Icebreaker</b></p>' : '');
    h += '<h3>Material</h3>' + (g.material.length ? F.listeHtml(g, 'material', esc) : '<p>Kein Material nötig.</p>');
    if (g.downloads) h += '<h3>Material zum Herunterladen</h3><ul>' + g.downloads.map(d => '<li>' + (d.titel ? esc(d.titel) : ph('Titel fehlt')) + ' (PDF)</li>').join('') + '</ul>';
    if (g.rollen) {
      h += '<h3>Rollen</h3>';
      if (g.rollen.liste.length) h += '<dl>' + g.rollen.liste.map(r => '<dt>' + esc(r.name) + '</dt><dd>' + esc(r.text) + '</dd>').join('') + '</dl>';
      if (g.rollen.tabelle) h += '<table><thead><tr>' + g.rollen.tabelle.kopf.map(k => '<th>' + esc(k) + '</th>').join('') + '</tr></thead><tbody>' +
        g.rollen.tabelle.zeilen.map(z => '<tr>' + z.map(c => '<td>' + esc(c) + '</td>').join('') + '</tr>').join('') + '</tbody></table>';
      if (g.rollen.hinweis) h += '<p>' + esc(g.rollen.hinweis) + '</p>';
    }
    h += '<h3>So geht’s</h3>' + (g.ablauf.length ? F.ablaufHtml(g, esc) : '<p>' + ph('Ablauf fehlt') + '</p>');
    if (g.varianten) h += '<h3>Varianten</h3>' + F.listeHtml(g, 'varianten', esc);
    if (g.paedagogik) h += '<h3>Pädagogische Gedanken</h3>' + F.listeHtml(g, 'paedagogik', esc);
    if (g.nachgespraech) h += '<h3>Fragen zum Nachgespräch</h3>' + F.listeHtml(g, 'nachgespraech', esc);
    if (g.risiken.length) h += '<div class="risk"><h3>Gefahren und Risiken</h3>' + F.listeHtml(g, 'risiken', esc) + '</div>';
    if (g.hinweis) h += '<div class="tip"><h3>Tipp</h3><p>' + esc(g.hinweis) + '</p></div>';
    $('#prevCard').innerHTML = h;
    $('#prevTxt').textContent = F.serialize(Object.assign({}, g, { spieler: g.spieler || { min: 1, max: F.OHNE_MAX } }));
  }
  function setTab(txt) {
    $('#tabPrev').classList.toggle('on', !txt); $('#tabTxt').classList.toggle('on', txt);
    $('#tabPrev').setAttribute('aria-selected', !txt); $('#tabTxt').setAttribute('aria-selected', txt);
    $('#prevCard').hidden = txt; $('#prevTxt').hidden = !txt;
  }

  function openEdit(orig, einreichung) {
    const base = orig ? valuesFromGame(orig.spiel) : einreichung ? werteAus(einreichung) : { alter: ['jugend'], ort: ['drinnen'], min: '6', max: '' };
    ED = { orig, sig: '', key: orig ? orig.id : einreichung ? 'einr:' + einreichung.id : '', einreichung: einreichung || null };
    uhrStart(ED.key || 'neu');
    $('#einrInfo').hidden = true;
    setForm(base); ED.sig = JSON.stringify(formValues());
    $('#editTitle').textContent = orig ? (orig.gel ? 'Gelände-/Stadtspiel bearbeiten' : orig.roh ? 'Rohfassung bearbeiten' : 'Spiel bearbeiten') : 'Neues Spiel';
    $('#btnDelete').hidden = !orig;
    $('#btnRoh').hidden = !!(orig && !orig.roh && !orig.gel);
    $('#rohInfo').hidden = !(orig && orig.roh);
    // Ablegen geht nur mit vorhandenen Spielen. Liegt es schon dort, speichert der Knopf Änderungen an Ort und Stelle.
    $('#btnGel').hidden = !orig;
    $('#btnGel').textContent = orig && orig.gel ? T_GEL_SPEICHERN : T_GEL_ABLEGEN;
    $('#gelInfo').hidden = !(orig && orig.gel);
    const box = $('#draftBox'), d = drafts.get(ED.key);
    box.hidden = true;
    if (d && JSON.stringify(d.v) !== ED.sig) {
      const when = new Date(d.t).toLocaleString('de-DE', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
      box.innerHTML = '<p>Hier gibt es einen nicht veröffentlichten Entwurf vom ' + esc(when) + '.</p><div class="row"><button type="button" class="primary" id="dRestore">Entwurf weiter bearbeiten</button><button type="button" class="btn" id="dDrop">Verwerfen</button></div>';
      box.hidden = false;
      $('#dRestore').onclick = () => { setForm(d.v); box.hidden = true; changed(); growAll(); };
      $('#dDrop').onclick = () => { drafts.del(ED.key); box.hidden = true; };
    }
    if (orig && orig.fehler.length) toast('Die Datei hat Fehler: ' + orig.fehler.join('; '));
    setTab(false); renderPreview(formValues()); show('vEdit'); growAll();
    if (!orig) $('#fName').focus();
  }
  async function leaveEdit() {
    if (ED && JSON.stringify(formValues()) !== ED.sig) {
      const a = await dialog('Deine Änderungen sind noch nicht veröffentlicht. Der Entwurf bleibt auf diesem Gerät gespeichert.', [
        { label: 'Weiter bearbeiten', value: 'stay' }, { label: 'Entwurf verwerfen', value: 'drop' }, { label: 'Zur Liste', value: 'keep', cls: 'primary' }]);
      if (a === 'stay') return;
      if (a === 'drop') { drafts.del(ED.key); uhrWeg(ED.key || 'neu'); }
    }
    ED = null; show('vList'); renderList();
  }
  function markBad(miss) {
    miss.forEach(m => { const el = document.querySelector('[data-f="' + m[0] + '"]'); if (el) el.classList.add('bad'); });
    const first = document.querySelector('[data-f="' + miss[0][0] + '"]');
    if (first) { first.scrollIntoView({ block: 'center', behavior: 'smooth' }); const i = first.querySelector('input,textarea,button'); if (i) setTimeout(() => i.focus({ preventScroll: true }), 300); }
  }

  let busy = false;
  const T_GEL_ABLEGEN = 'Zu Gelände-/Stadtspielen', T_GEL_SPEICHERN = 'Speichern';
  // wohin: false = veröffentlichen (spiele/), true = Rohfassung (rohfassungen/), 'gel' = Gelände-/Stadtspiel (gelaendespiele/)
  async function publish(wohin) {
    if (busy || !ED) return;
    const alsGel = wohin === 'gel', alsRoh = wohin === true, still = alsRoh || alsGel;
    const v = formValues(), res = validate(v);
    if (res.miss.length) { toast('Bitte noch ergänzen: ' + res.miss.map(m => m[1]).join(', ') + '.'); markBad(res.miss); return; }
    if (res.fehler.length) { toast('Das Spiel passt nicht ins Format: ' + res.fehler.join('; ')); return; }
    const orig = ED.orig, path = (alsGel ? GEL : alsRoh ? ROH : DIR) + '/' + res.id + '.txt';
    const warLive = !!(orig && !orig.roh && !orig.gel);
    // Kommt ein Spiel neu in die Spielesammlung (neu oder aus Rohfassung), bekommt es das heutige Datum
    if (!still && !res.g.veroeffentlicht && (!orig || orig.roh || orig.gel)) { res.g.veroeffentlicht = heute(); res.text = F.serialize(res.g); }
    // Rohfassungen merken sich, wann sie angelegt wurden („Neueste zuerst“). In der Spielesammlung zählt nur „Veröffentlicht“.
    if (alsRoh && !res.g.angelegt) { res.g.angelegt = heute(); res.text = F.serialize(res.g); }
    if (!still && res.g.angelegt) { delete res.g.angelegt; res.text = F.serialize(res.g); }
    if (orig && orig.text === res.text && orig.path === path) { toast(still ? 'Keine Änderungen zum Speichern.' : 'Keine Änderungen zum Veröffentlichen.'); return; }
    if (alsGel && warLive && !(await confirmBox('„' + orig.spiel.name + '“ zu den Gelände-/Stadtspielen legen?\n\nEs verschwindet aus der App und aus dieser Liste. Du findest es weiter im Filter „Gelände-/Stadtspiele“ und kannst es dort wieder veröffentlichen.', 'Ablegen'))) return;
    const changes = [{ path, content: res.text }];
    if (orig && orig.path !== path) changes.push({ path: orig.path, del: true });
    const umben = orig && orig.spiel.name !== res.g.name ? orig.spiel.name + ' → ' + res.g.name : res.g.name;
    const label = alsGel ? (orig && orig.gel ? 'Gelände-/Stadtspiel überarbeitet: ' + umben : 'Zu den Gelände-/Stadtspielen gelegt: ' + umben)
      : !alsRoh && orig && orig.gel ? 'Gelände-/Stadtspiel veröffentlicht: ' + umben
      : alsRoh ? (orig ? 'Rohfassung überarbeitet: ' + umben : 'Neue Rohfassung: ' + res.g.name)
      : orig && orig.roh ? 'Neues Spiel aus Rohfassung: ' + umben
      : orig ? 'Spiel überarbeitet: ' + umben : 'Neues Spiel: ' + res.g.name;
    const btn = alsGel ? $('#btnGel') : alsRoh ? $('#btnRoh') : $('#btnPublish'), btnText = btn.textContent;
    busy = true; $('#btnPublish').disabled = true; $('#btnRoh').disabled = true; $('#btnGel').disabled = true; btn.textContent = still ? 'Wird gespeichert …' : 'Wird veröffentlicht …';
    let force = false;
    try {
      const sha = await commitWithChecks(changes, label, orig, path, () => force, f => { force = f; });
      drafts.del(ED.key);
      // PDFs, die bei diesem Spiel nicht mehr vorkommen, jetzt wirklich löschen (erst nach dem Speichern, damit nichts ins Leere zeigt)
      if (orig) { const neu = (res.g.downloads || []).map(d => d.datei); dlLoeschen((orig.spiel.downloads || []).map(d => d.datei).filter(x => !neu.includes(x))); }
      zeitBuchen(res.id, res.g.name, alsGel ? 'abgelegt' : alsRoh ? 'rohfassung' : orig && orig.roh ? 'aus_rohfassung' : orig ? 'ueberarbeitet' : 'neu');
      if (ED.einreichung) await einrErledigt(ED.einreichung);
      if (orig) await rechFolgt(orig.id, res.id);
      if (alsGel) {
        // War das Spiel in der App, baut GitHub die Spielesammlung jetzt ohne es neu
        if (warLive) addRun(sha, '„' + res.g.name + '“ abgelegt', 'ist nicht mehr in der App zu sehen.');
        toast(orig && orig.gel ? 'Gespeichert. Es bleibt bei den Gelände-/Stadtspielen.' : 'Abgelegt. Du findest es im Filter „Gelände-/Stadtspiele“.');
      }
      else if (alsRoh) toast('Als Rohfassung gespeichert. In der App ist sie nicht zu sehen.');
      else { addRun(sha, '„' + res.g.name + '“'); toast('Veröffentlicht. GitHub prüft das Spiel jetzt und stellt es online.'); }
      await refreshAfter();
      ED = null; show('vList'); renderList();
    } catch (e) {
      const nicht = still ? 'Nicht gespeichert' : 'Nicht veröffentlicht';
      if (e.abgebrochen) toast(nicht + '. Dein Entwurf bleibt gespeichert.');
      else toast(nicht + ': ' + explain(e) + ' Dein Entwurf bleibt gespeichert.');
    } finally {
      busy = false; $('#btnPublish').disabled = false; $('#btnRoh').disabled = false; $('#btnGel').disabled = false; btn.textContent = btnText;
    }
  }
  async function commitWithChecks(changes, message, orig, path, getForce, setForce) {
    return commit(changes, message, async head => {
      if (orig) {
        const now = await fileSha(orig.path, head);
        if (now === null && !getForce()) {
          const ok = await confirmBox('„' + orig.spiel.name + '“ wurde inzwischen auf einem anderen Gerät gelöscht. Trotzdem wieder veröffentlichen?', 'Veröffentlichen');
          if (!ok) throw Object.assign(new Error(''), { abgebrochen: true }); setForce(true);
          const di = changes.findIndex(c => c.del); if (di >= 0) changes.splice(di, 1);
        } else if (now !== orig.sha && !getForce()) {
          const ok = await confirmBox('„' + orig.spiel.name + '“ wurde inzwischen auf einem anderen Gerät geändert. Wenn du jetzt veröffentlichst, wird diese Änderung überschrieben.', 'Trotzdem überschreiben', 'danger');
          if (!ok) throw Object.assign(new Error(''), { abgebrochen: true }); setForce(true);
        }
      }
      if (!orig || orig.path !== path) {
        const name = path.split('/').pop();
        for (const p of [DIR + '/' + name, ROH + '/' + name, GEL + '/' + name]) {
          if (orig && orig.path === p) continue;
          if ((await fileSha(p, head)) !== null) throw new Error('Ein Spiel mit diesem Namen gibt es inzwischen schon. Lade die Liste neu und wähle einen anderen Namen.');
        }
      }
    });
  }
  async function remove() {
    if (busy || !ED || !ED.orig) return;
    const orig = ED.orig;
    if (!(await confirmBox('„' + orig.spiel.name + '“ wirklich aus der Spielesammlung entfernen?\n\nIn der GitHub-Historie bleibt jede Fassung erhalten.', 'Löschen', 'danger'))) return;
    busy = true; $('#btnDelete').disabled = true;
    try {
      const sha = await commit([{ path: orig.path, del: true }], 'Spiel gelöscht: ' + orig.spiel.name, async head => {
        const now = await fileSha(orig.path, head);
        if (now === null) throw Object.assign(new Error('schon gelöscht'), { schonWeg: true });
        if (now !== orig.sha && !(await confirmBox('„' + orig.spiel.name + '“ wurde inzwischen auf einem anderen Gerät geändert. Trotzdem löschen?', 'Löschen', 'danger')))
          throw Object.assign(new Error(''), { abgebrochen: true });
      });
      drafts.del(ED.key); uhrWeg(ED.key);
      dlLoeschen((orig.spiel.downloads || []).map(d => d.datei));
      await rechFolgt(orig.id, null);
      addRun(sha, '„' + orig.spiel.name + '“ gelöscht', 'ist nicht mehr in der App zu sehen.');
      toast('Gelöscht. Die Spielesammlung wird jetzt aktualisiert.');
      await refreshAfter(); ED = null; show('vList'); renderList();
    } catch (e) {
      if (e.schonWeg) { toast('Das Spiel war schon gelöscht.'); await refreshAfter(); ED = null; show('vList'); renderList(); }
      else if (!e.abgebrochen) toast('Nicht gelöscht: ' + explain(e));
    } finally { busy = false; $('#btnDelete').disabled = false; }
  }
  async function refreshAfter() { try { await loadGames(); } catch (e) {} }

  /* ---------- Material zum Herunterladen (PDF, ab 1.39.0) ----------
     Die PDFs liegen bei Supabase im öffentlichen Speicherbereich „material“ (supabase/material.sql), nicht im Repo.
     Hochladen und Löschen darf nur der Admin-Login (wie bei „Eingereicht“). Im Spiel steht nur Titel und Pfad.
     Hochgeladen wird sofort; alte Dateien werden erst gelöscht, wenn das Spiel gespeichert ist. */
  let DLS = [];   // [{ titel, datei, neu }] – neu = in dieser Bearbeitung hochgeladen
  const DL_GROSS = 10 * 1024 * 1024, DL_MAX = 20 * 1024 * 1024;
  const dlUrl = datei => F.downloadUrl(DB.url, datei);
  function dlRender() {
    const box = $('#dlListe'); if (!box) return;
    box.innerHTML = DLS.map((d, i) => '<li class="dl-item" data-i="' + i + '"><label class="field"><span>Titel der PDF ' + (i + 1) + '</span><input class="dl-titel" maxlength="' + F.DL.titel + '" value="' + esc(d.titel) + '" placeholder="z. B. Spielkarten zum Ausdrucken"></label>' +
      '<div class="row"><a class="btn" href="' + esc(dlUrl(d.datei)) + '" target="_blank" rel="noopener">Ansehen</a><button type="button" class="btn dl-ersetzen">Ersetzen</button><button type="button" class="btn dl-weg">Entfernen</button></div></li>').join('');
    box.querySelectorAll('.dl-item').forEach(li => {
      const i = +li.dataset.i;
      li.querySelector('.dl-titel').addEventListener('input', ev => { DLS[i].titel = ev.target.value; changed(); });
      li.querySelector('.dl-ersetzen').onclick = () => dlWaehlen(i);
      li.querySelector('.dl-weg').onclick = () => { const d = DLS.splice(i, 1)[0]; if (d && d.neu) dlLoeschen([d.datei]); dlRender(); changed(); };
    });
    const voll = DLS.length >= F.DL.max;
    $('#btnDlAdd').disabled = !sb || voll;
    $('#btnDlAdd').textContent = 'PDF hochladen';
    $('#dlHint').textContent = !sb ? 'Zum Hochladen erst unter „Eingereicht“ (in der Liste) mit dem Supabase-Login anmelden.'
      : voll ? 'Mehr als ' + F.DL.max + ' PDFs pro Spiel gehen nicht.' : 'Nur PDF, höchstens 20 MB. Die Datei ist sofort online, im Spiel erscheint sie nach dem Veröffentlichen.';
  }
  let dlZiel = -1, dlBusy = false;
  function dlWaehlen(i) { if (dlBusy || !sb) return; dlZiel = i; $('#dlFile').value = ''; $('#dlFile').click(); }
  async function dlHochladen(file) {
    const msg = $('#dlMsg'); msg.textContent = '';
    if (!file || !ED) return;
    if (!/\.pdf$/i.test(file.name) && file.type !== 'application/pdf') { msg.textContent = 'Das ist keine PDF.'; return; }
    if (file.size > DL_MAX) { msg.textContent = 'Die PDF ist zu groß (höchstens 20 MB). Am besten verkleinern und noch einmal versuchen.'; return; }
    const kopf = new Uint8Array(await file.slice(0, 5).arrayBuffer());
    if (String.fromCharCode.apply(null, kopf) !== '%PDF-') { msg.textContent = 'Das ist keine PDF.'; return; }
    if (file.size > DL_GROSS && !(await confirmBox('Die PDF ist ' + (file.size / 1048576).toFixed(1).replace('.', ',') + ' MB groß. Kleinere Dateien laden auf dem Handy schneller. Trotzdem hochladen?', 'Hochladen'))) return;
    const ersetzt = dlZiel >= 0 ? DLS[dlZiel] : null;
    const titel = ersetzt ? ersetzt.titel : file.name.replace(/\.pdf$/i, '').replace(/[_]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, F.DL.titel);
    const zufall = Array.from(crypto.getRandomValues(new Uint8Array(4)), b => b.toString(16).padStart(2, '0')).join('');
    const ordner = (F.slug($('#fName').value) || 'spiel').slice(0, 60), name = (F.slug(titel) || 'material').slice(0, 60) + '-' + zufall;
    const datei = ordner + '/' + name + '.pdf';
    dlBusy = true; $('#btnDlAdd').disabled = true; $('#btnDlAdd').textContent = 'Wird hochgeladen …';
    try {
      await dlSenden('POST', '/storage/v1/object/' + F.DL.bucket + '/' + datei, file, { 'Content-Type': 'application/pdf', 'x-upsert': 'false', 'cache-control': '3600' });
      if (ersetzt) { if (ersetzt.neu) dlLoeschen([ersetzt.datei]); ersetzt.datei = datei; ersetzt.neu = true; }
      else DLS.push({ titel, datei, neu: true });
      toast(ersetzt ? 'PDF ersetzt. Zum Übernehmen das Spiel speichern.' : 'PDF hochgeladen. Zum Übernehmen das Spiel speichern.');
      changed();
    } catch (e) { msg.textContent = 'Nicht hochgeladen: ' + e.message; }
    finally { dlBusy = false; dlZiel = -1; dlRender(); }
  }
  async function dlSenden(method, path, body, headers, again) {
    if (!sb) throw Object.assign(new Error('Nicht bei Supabase angemeldet.'), { status: 401 });
    if (sb.exp * 1000 < Date.now() + 60e3) await sbRefresh();
    let r;
    try { r = await fetch(DB.url + path, { method, cache: 'no-store', headers: Object.assign({ apikey: DB.key, Authorization: 'Bearer ' + sb.access }, headers || {}), body }); }
    catch (e) { throw Object.assign(new Error('Keine Verbindung zu Supabase. Bist du online?'), { status: 0 }); }
    if ((r.status === 401 || r.status === 403) && !again) {
      const d = await r.clone().json().catch(() => ({}));
      if (r.status === 401 || /jwt|exp/i.test(d.message || '')) { await sbRefresh(); return dlSenden(method, path, body, headers, true); }
    }
    if (!r.ok) {
      const d = await r.json().catch(() => ({}));
      const m = String(d.message || d.error || '');
      throw Object.assign(new Error(/row-level security|unauthorized/i.test(m) ? 'Dieser Login darf keine PDFs hochladen.' : /exists|duplicate/i.test(m) ? 'Die Datei gibt es schon, bitte noch einmal versuchen.' : /size|too large/i.test(m) ? 'Die PDF ist zu groß.' : (m || 'Fehler ' + r.status)), { status: r.status });
    }
    return r;
  }
  // Löscht Dateien bei Supabase. Klappt das nicht (offline, nicht angemeldet), bleibt die Datei liegen und stört nicht.
  function dlLoeschen(dateien) {
    dateien = (dateien || []).filter(x => F.DL_PFAD.test(x || ''));
    if (!dateien.length || !sb) return Promise.resolve();
    return dlSenden('DELETE', '/storage/v1/object/' + F.DL.bucket, JSON.stringify({ prefixes: dateien }), { 'Content-Type': 'application/json' }).catch(() => {});
  }

  /* ---------- Eingereicht (Supabase) ----------
     Besucher reichen in der App Spiele ein (js/einreichen.js). Sie landen in der Supabase-Tabelle „einreichungen“.
     Lesen, ändern und löschen darf dort nur der Admin-Login (Zugriffsregeln in der Datenbank).
     „Übernehmen“ öffnet die Einreichung im Formular. Gespeichert wird wie immer über GitHub (Rohfassung oder veröffentlichen). */
  const DB = window.MannaDB, K_SB = 'manna-editor-supabase';
  let sb = store.json(K_SB, null);   // {access, refresh, exp}
  let einr = [];
  function sbSave(d) { sb = d ? { access: d.access_token, refresh: d.refresh_token, exp: d.expires_at || Math.floor(Date.now() / 1000) + (d.expires_in || 3600) } : null; if (sb) store.set(K_SB, JSON.stringify(sb)); else store.del(K_SB); }
  async function sbAuth(grant, body) {
    let r;
    try { r = await fetch(DB.url + '/auth/v1/token?grant_type=' + grant, { method: 'POST', cache: 'no-store', headers: { apikey: DB.key, 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); }
    catch (e) { throw Object.assign(new Error('Keine Verbindung zu Supabase. Bist du online?'), { status: 0 }); }
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw Object.assign(new Error(r.status === 400 ? 'E-Mail oder Passwort stimmt nicht.' : (d.msg || d.error_description || ('Fehler ' + r.status))), { status: r.status });
    return d;
  }
  async function sbRefresh() {
    if (!sb) throw Object.assign(new Error('Nicht angemeldet.'), { status: 401 });
    try { sbSave(await sbAuth('refresh_token', { refresh_token: sb.refresh })); }
    // Nur abmelden, wenn Supabase die Sitzung ablehnt (4xx außer 429); bei Störungen angemeldet bleiben (ab 1.34.2)
    catch (e) { if (e.status >= 400 && e.status < 500 && e.status !== 429) { sbSave(null); e.status = 401; } throw e; }
  }
  async function sbFetch(path, opts, again) {
    opts = opts || {};
    if (!sb) throw Object.assign(new Error('Nicht angemeldet.'), { status: 401 });
    if (sb.exp * 1000 < Date.now() + 60e3) await sbRefresh();
    let r;
    try {
      r = await fetch(DB.url + path, { method: opts.method || 'GET', cache: 'no-store',
        headers: Object.assign({ apikey: DB.key, Authorization: 'Bearer ' + sb.access }, opts.body ? { 'Content-Type': 'application/json' } : {}, opts.method && opts.method !== 'GET' && !opts.antwort ? { Prefer: 'return=minimal' } : {}),
        body: opts.body ? JSON.stringify(opts.body) : undefined });
    } catch (e) { throw Object.assign(new Error('Keine Verbindung zu Supabase. Bist du online?'), { status: 0 }); }
    if (r.status === 401 && !again) { await sbRefresh(); return sbFetch(path, opts, true); }
    if (!r.ok) { const d = await r.json().catch(() => ({})); throw Object.assign(new Error(d.message || ('Fehler ' + r.status)), { status: r.status }); }
    const t = await r.text();
    try { return t ? JSON.parse(t) : null; } catch (e) { throw Object.assign(new Error('Fehler ' + r.status), { status: 502 }); }
  }
  async function sbLogin(ev) {
    if (ev) ev.preventDefault();
    const mail = $('#inSbMail').value.trim(), pass = $('#inSbPass').value, msg = $('#sbMsg');
    if (!mail || !pass) { msg.textContent = 'Bitte E-Mail und Passwort eingeben.'; return; }
    msg.textContent = ''; $('#btnSbLogin').disabled = true;
    try { sbSave(await sbAuth('password', { email: mail, password: pass })); $('#inSbPass').value = ''; await loadEinr(); }
    catch (e) { msg.textContent = e.message; }
    $('#btnSbLogin').disabled = false;
  }
  async function sbLogout() {
    const s = sb; sbSave(null); einr = []; renderEinr(); fbs = []; renderFb(); stat = null; statNutzer = null; renderStat(); zeiten = null; renderZeit(); loadRech();
    if (s) fetch(DB.url + '/auth/v1/logout', { method: 'POST', headers: { apikey: DB.key, Authorization: 'Bearer ' + s.access } }).catch(() => {});
  }
  async function loadEinr() { zeitenSenden(); await ladeEinr(); await ladeFb(); await ladeStat(); await loadRech(); await ladeZeit(); }
  /* ---------- Nutzer und Zahlen (ab 1.51.0) ----------
     Dieselbe Übersicht wie auf der Konto-Seite des Admins in der App (js/statistik.js): Zahlen aus admin_statistik(),
     Nutzerliste aus admin_nutzer() (Username, registriert, zuletzt online, keine E-Mail-Adressen). Beide Funktionen prüfen
     in der Datenbank selbst, ob das angemeldete Konto Admin ist. Usernames kommen von Fremden: nur als Text anzeigen. */
  const STAT_ZEILEN = [['nutzer', 'Registrierte Nutzer'], ['bestaetigt', 'davon mit bestätigter E-Mail'], ['mit_username', 'davon mit Username'], ['neu_7_tage', 'Neu in den letzten 7 Tagen'],
    ['aktiv_24h', 'Aktiv in den letzten 24 Stunden'], ['aktiv_7_tage', 'Aktiv in den letzten 7 Tagen'], ['daumen', 'Daumen hoch insgesamt'], ['aufrufe', 'Spiele geöffnet (nur mit Konto)'], ['einreichungen_offen', 'Offene Einreichungen']];
  let stat = null, statNutzer = null, statBesuch = null;
  // Einklappbar (Standard: zu). Der Editor merkt sich den letzten Stand auf diesem Gerät.
  const K_STAT = 'manna-editor-stat-offen';
  let statOffen = store.get(K_STAT) === '1';
  $('#btnStatKlapp').onclick = () => { statOffen = !statOffen; if (statOffen) store.set(K_STAT, '1'); else store.del(K_STAT); renderStat(); };
  const statZahl = n => (Number(n) || 0).toLocaleString('de-DE');
  const statZeit = z => { const d = new Date(z); return z && !isNaN(d) ? d.toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' }) : ''; };
  function statVorher(z) {
    const t = z ? new Date(z).getTime() : NaN, min = Math.round((Date.now() - t) / 60e3);
    if (!isFinite(t)) return 'noch nie';
    if (min < 60) return min <= 1 ? 'gerade eben' : 'vor ' + min + ' Min.';
    const h = Math.round(min / 60); if (h < 24) return 'vor ' + h + ' Std.';
    const tg = Math.round(h / 24); if (tg < 30) return tg === 1 ? 'gestern' : 'vor ' + tg + ' Tagen';
    return statZeit(z).split(',')[0];
  }
  async function ladeStat() {
    stat = null; statNutzer = null; statBesuch = null;
    if (sb) {
      try {
        const d = await sbFetch('/rest/v1/rpc/admin_statistik', { method: 'POST', body: {}, antwort: true });
        if (d && typeof d === 'object' && !Array.isArray(d)) stat = d;
        const n = await sbFetch('/rest/v1/rpc/admin_nutzer', { method: 'POST', body: {}, antwort: true });
        if (Array.isArray(n)) statNutzer = n.filter(x => x && typeof x === 'object');
      } catch (e) { if (e.status !== 401) toast('Zahlen nicht geladen: ' + e.message); }
      // Ab 1.55.0: Besucher aus GoatCounter über die Funktion „besucher“ (nur Admin). Fehlt sie oder antwortet sie nicht, bleibt der Rest stehen.
      if (stat) try {
        const b = await sbFetch('/functions/v1/besucher');
        if (b && typeof b === 'object' && b.besucher && typeof b.besucher === 'object' && b.seiten && typeof b.seiten === 'object') statBesuch = b;
      } catch (e) { /* Besucherzahlen sind eine Zugabe */ }
    }
    renderStat();
  }
  function renderStat() {
    const an = !!sb && !!stat, box = $('#statBox');
    $('#statHead').hidden = !an; box.hidden = !an || !statOffen; box.innerHTML = '';
    $('#btnStatKlapp').setAttribute('aria-expanded', String(an && statOffen));
    $('#statStand').textContent = an && stat.stand ? 'Stand: ' + statZeit(stat.stand) : '';
    if (!an) return;
    const mk = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt !== undefined) e.textContent = txt; return e; };
    const dl = mk('dl', 'stat-zahlen');
    STAT_ZEILEN.forEach(([k, t]) => { const d = mk('div'); d.append(mk('dt', '', t), mk('dd', '', statZahl(stat[k]))); dl.appendChild(d); });
    box.appendChild(dl);
    if (statBesuch) {
      box.appendChild(mk('h3', 'stat-h', 'Besucher'));
      const tab = mk('table', 'stat-tab stat-besuch'), th = mk('tr'); ['', 'Heute', '7 Tage', '30 Tage'].forEach(t => th.appendChild(mk('th', '', t)));
      const head = mk('thead'); head.appendChild(th); tab.appendChild(head);
      const tb = mk('tbody');
      [['Besucher', statBesuch.besucher], ['Geöffnete Seiten', statBesuch.seiten]].forEach(([t, o]) => {
        const tr = mk('tr'); tr.append(mk('td', '', t), mk('td', '', statZahl(o.heute)), mk('td', '', statZahl(o.tage7)), mk('td', '', statZahl(o.tage30))); tb.appendChild(tr);
      });
      tab.appendChild(tb); box.appendChild(tab);
      const seit = /^\d{4}-\d{2}-\d{2}$/.test(statBesuch.seit || '') ? statBesuch.seit.split('-').reverse().join('.') : '';
      box.appendChild(mk('p', 'az-hinweis', seit ? 'Besucher werden seit dem ' + seit + ' gezählt. Wer an mehreren Tagen kommt, zählt an jedem Tag einmal.' : 'Besucher werden ab jetzt gezählt. Die erste Zahl kommt mit dem nächsten Besuch.'));
    }
    const spielName = id => { const g = games.find(x => x.id === id); return g ? g.spiel.name : str(id, 80); };
    const top = (titel, arr) => {
      const w = mk('div', 'stat-top'); w.appendChild(mk('h3', '', titel));
      const z = Array.isArray(arr) ? arr.filter(x => x && typeof x === 'object') : [];
      if (!z.length) { w.appendChild(mk('p', 'hint', 'Noch keine')); return w; }
      const ol = mk('ol'); z.forEach(x => { const li = mk('li'); li.append(mk('span', '', spielName(x.spiel_id)), mk('b', '', statZahl(x.anzahl))); ol.appendChild(li); }); w.appendChild(ol); return w;
    };
    // Ab 1.55.1: die meistgeöffneten Spiele kommen aus GoatCounter (zählt auch ohne Konto), „Meiste Likes“ ist entfallen.
    if (statBesuch && Array.isArray(statBesuch.top)) { const tops = mk('div', 'stat-tops'); tops.appendChild(top('Am häufigsten geöffnet (30 Tage)', statBesuch.top)); box.appendChild(tops); }
    if (statNutzer) {
      box.appendChild(mk('h3', 'stat-h', 'Registrierte Nutzer (' + statZahl(statNutzer.length) + ')'));
      const tab = mk('table', 'stat-tab'), th = mk('tr'); ['Username', 'Registriert', 'Zuletzt online'].forEach(t => th.appendChild(mk('th', '', t)));
      const head = mk('thead'); head.appendChild(th); tab.appendChild(head);
      const tb = mk('tbody');
      statNutzer.forEach(r => {
        const tr = mk('tr'), name = str(r.username, 40).trim(), td = mk('td'); if (name) td.textContent = name; else td.appendChild(mk('i', '', '(noch kein Username)'));
        const zl = mk('td', '', statVorher(r.zuletzt)); zl.title = statZeit(r.zuletzt);
        tr.append(td, mk('td', '', statZeit(r.registriert).split(',')[0]), zl); tb.appendChild(tr);
      });
      tab.appendChild(tb); box.appendChild(tab);
    }
  }
  /* ---------- Feedback (ab 1.50.0) ----------
     Anonymes Feedback aus der App (js/feedback.js, Tabelle „feedback“): Text, Seite, App-Version, Datum. Kein Konto, kein Name.
     Lesen und löschen darf nur der Admin-Login. Alles kommt von Fremden: nur als Text anzeigen, Längen begrenzt. */
  let fbs = [];
  // Die App schickt den internen Namen der Seite mit (bei einem Spiel „game: Name“). Hier lesbar machen, Unbekanntes bleibt, wie es ist.
  const FB_SEITEN = { home: 'Startseite', coll: 'Spielesammlung', game: 'Spiel', submit: 'Spiel einreichen', konto: 'Konto', paed: 'Pädagogik', art: 'Artikel' };
  const fbSeite = s => { const t = str(s, 120).trim(), i = t.indexOf(': '), k = i < 0 ? t : t.slice(0, i); return (FB_SEITEN[k] || k) + (i < 0 ? '' : t.slice(i)); };
  async function ladeFb() {
    if (!sb) { fbs = []; renderFb(); return; }
    try {
      const d = await sbFetch('/rest/v1/feedback?select=id,erstellt_am,text,seite,version&order=erstellt_am.desc&limit=200');
      fbs = Array.isArray(d) ? d.filter(x => x && (typeof x.id === 'number' || typeof x.id === 'string')) : [];
    } catch (e) { if (e.status !== 401) toast('Feedback nicht geladen: ' + e.message); }
    renderFb();
  }
  function renderFb() {
    $('#fbHead').hidden = !sb; $('#fbList').hidden = !sb;
    $('#fbCount').textContent = sb && fbs.length ? String(fbs.length) : '';
    const ul = $('#fbList'); ul.innerHTML = '';
    if (!sb) return;
    if (!fbs.length) { const li = document.createElement('li'); li.className = 'empty'; li.textContent = 'Kein Feedback da.'; ul.appendChild(li); return; }
    fbs.forEach(f => {
      const li = document.createElement('li'), box = document.createElement('div');
      box.className = 'fb-item';
      box.innerHTML = '<span class="fb-text"></span><span class="von"></span><div class="row"><button class="btn">Erledigt (löschen)</button></div>';
      box.querySelector('.fb-text').textContent = str(f.text, 2000);
      box.querySelector('.von').textContent = [datum(f.erstellt_am), str(f.seite, 120).trim() ? 'Seite: ' + fbSeite(f.seite) : '', str(f.version, 20).trim() ? 'Version ' + str(f.version, 20).trim() : ''].filter(Boolean).join(' · ');
      box.querySelector('.btn').onclick = async () => {
        try { await sbFetch('/rest/v1/feedback?id=eq.' + encodeURIComponent(f.id), { method: 'DELETE' }); fbs = fbs.filter(x => x !== f); renderFb(); toast('Feedback gelöscht.'); }
        catch (er) { toast('Nicht gelöscht: ' + er.message); }
      };
      li.appendChild(box); ul.appendChild(li);
    });
  }
  async function ladeEinr() {
    if (!sb) { einr = []; renderEinr(); return; }
    try {
      const d = await sbFetch('/rest/v1/einreichungen?select=*&status=eq.neu&order=erstellt_am.asc');
      einr = Array.isArray(d) ? d.filter(x => x && typeof x.id === 'string') : [];
    } catch (e) {
      if (e.status === 401) { einr = []; renderEinr(); $('#sbMsg').textContent = 'Bitte neu anmelden.'; return; }
      toast('Einreichungen nicht geladen: ' + e.message);
    }
    renderEinr();
  }
  const str = (v, n) => (typeof v === 'string' ? v : '').slice(0, n);
  const zahl = v => { const s = str(v, 4).trim(); return /^\d{1,3}$/.test(s) ? s : ''; };
  /* Eingereichte Werte -> Formularwerte. Alles kommt von Fremden: nur Text, nur bekannte Auswahlwerte, Längen begrenzt. */
  function werteAus(e) {
    const w = (e.spiel && typeof e.spiel === 'object' && e.spiel.werte && typeof e.spiel.werte === 'object') ? e.spiel.werte : {};
    const nur = (a, ids) => Array.isArray(a) ? ids.filter(id => a.includes(id)) : [];
    return {
      name: str(w.name || e.titel, F.MAX.name), kurz: str(w.kurz, F.MAX.kurz), alter: nur(w.alter, F.ALTER.map(a => a.id)), min: zahl(w.min), max: zahl(w.max),
      ort: nur(w.ort, F.ORTE.map(o => o.id)), phasen: [], erlebnis: false, methode: false, mini: false, ice: false, dauer: str(w.dauer, F.MAX.dauer), ablauf: str(w.ablauf, F.MAX.ablauf), material: str(w.material, F.MAX.material),
      varianten: str(w.varianten, F.MAX.varianten), paedagogik: str(w.paedagogik, F.MAX.paedagogik), nachgespraech: str(w.nachgespraech, F.MAX.nachgespraech), rollen: '', tabelle: '', rollenHinweis: '',
      risiken: str(w.risiken, F.MAX.risiken), tipp: str(w.tipp, F.MAX.tipp)
    };
  }
  const datum = t => { const d = new Date(t); return isNaN(d) ? '' : d.toLocaleDateString('de-DE', { day: 'numeric', month: 'long', year: 'numeric' }); };
  // Ab Version 1.32.0 nur mit Konto: „@username“ (von der Datenbank gesetzt). Ältere Einreichungen: freiwilliger Name und E-Mail
  const vonText = e => str(e.username, 20).trim() ? '@' + str(e.username, 20).trim() : [str(e.name, 80).trim(), str(e.email, 200).trim()].filter(Boolean).join(', ');
  function renderEinr() {
    $('#einrLogin').hidden = !!sb; $('#einrList').hidden = !sb;
    $('#btnSbLogout').hidden = !sb; $('#btnEinrReload').hidden = !sb;
    $('#einrCount').textContent = sb && einr.length ? String(einr.length) : '';
    const ul = $('#einrList'); ul.innerHTML = '';
    if (!sb) return;
    if (!einr.length) { const li = document.createElement('li'); li.className = 'empty'; li.textContent = 'Gerade nichts Neues.'; ul.appendChild(li); return; }
    einr.forEach(e => {
      const w = werteAus(e), li = document.createElement('li'), box = document.createElement('div');
      box.className = 'einr-item';
      const von = vonText(e);
      box.innerHTML = '<b></b><span class="kurz"></span><span class="von"></span><div class="row"><button class="primary">Übernehmen</button><button class="btn">Ablehnen</button></div>';
      box.querySelector('b').textContent = w.name || 'Ohne Namen';
      box.querySelector('.kurz').textContent = w.kurz;
      box.querySelector('.von').textContent = 'Eingereicht am ' + datum(e.erstellt_am) + (von ? ' von ' + von : '');
      box.querySelector('.primary').onclick = () => uebernehmen(e);
      box.querySelector('.btn').onclick = () => ablehnen(e);
      li.appendChild(box); ul.appendChild(li);
    });
  }
  function uebernehmen(e) {
    openEdit(null, e);
    $('#editTitle').textContent = 'Einreichung übernehmen';
    const von = vonText(e), info = $('#einrInfo');
    info.innerHTML = '<p></p>';
    info.querySelector('p').textContent = 'Eingereicht am ' + datum(e.erstellt_am) + (von ? ' von ' + von : '') +
      '. Ergänze, was fehlt, und speichere als Rohfassung oder veröffentliche direkt. Danach verschwindet die Einreichung aus der Liste.';
    info.hidden = false;
    renderPreview(formValues()); growAll();
  }
  /* Übernommen = entschieden: Laut Datenschutzerklärung wird die Einreichung (mit Name und E-Mail) dann gelöscht.
     Das Spiel selbst liegt ab jetzt als Datei im Repo. */
  async function einrErledigt(e) {
    try { await sbFetch('/rest/v1/einreichungen?id=eq.' + encodeURIComponent(e.id), { method: 'DELETE' }); drafts.del('einr:' + e.id); }
    catch (er) { toast('Gespeichert, aber die Einreichung ist noch nicht gelöscht: ' + er.message); }
    await loadEinr();
  }
  async function ablehnen(e) {
    if (!(await confirmBox('Einreichung „' + (str(e.titel, 60) || 'Ohne Namen') + '“ ablehnen? Sie wird endgültig gelöscht.', 'Ablehnen', 'danger'))) return;
    try { await sbFetch('/rest/v1/einreichungen?id=eq.' + encodeURIComponent(e.id), { method: 'DELETE' }); drafts.del('einr:' + e.id); toast('Einreichung gelöscht.'); }
    catch (er) { toast('Nicht gelöscht: ' + er.message); }
    await loadEinr();
  }

  /* ---------- Pädagogischer Kram (Artikel) ----------
     Jeder Artikel ist eine Textdatei artikel/<Nummer>-<id>.txt (Format: js/artikelformat.js, artikel/LIESMICH.md).
     Die Nummer legt die Reihenfolge der Kacheln fest, die id wird für Links gebraucht. Beides bleibt beim Bearbeiten
     gleich, auch wenn sich der Titel ändert. Neue Artikel kommen ans Ende (nächste Zehnernummer).
     Gespeichert wird in einem Commit zusammen mit dem neu gebauten js/artikel.js, so wie es der Bau-Schritt auch täte.
     Löschen gibt es nicht, nur Verstecken (Spiele verlinken auf Artikel). */
  async function loadArts() {
    const list = await gh(fileUrl(ADIR)).catch(e => { if (e.status === 404) return []; throw e; });
    const files = list.filter(f => f.type === 'file' && /\.txt$/.test(f.name));
    const cache = store.json(K_ACACHE, {}), keep = {};
    const out = await Promise.all(files.map(async f => {
      let text = typeof cache[f.sha] === 'string' ? cache[f.sha] : null, sha = f.sha;
      if (text === null) { const d = await gh(fileUrl(f.path)); text = b64decode(d.content); sha = d.sha; }
      keep[sha] = text;
      return artAus(f.name, f.path, sha, text);
    }));
    if (!store.set(K_ACACHE, JSON.stringify(keep))) store.del(K_ACACHE);
    arts = out.sort((a, b) => a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
  }
  function artAus(name, path, sha, text) {
    const m = A.DATEI.exec(name), p = A.parse(text);
    return { name, path, sha, text, id: m ? m[2] : name.replace(/\.txt$/, ''), nr: m ? parseInt(m[1], 10) : 0,
      werte: A.zerlegen(text), artikel: p.artikel || null, versteckt: !!p.versteckt,
      fehler: (m ? [] : ['Dateiname muss „<Nummer>-<id>.txt“ sein']).concat(p.fehler) };
  }
  function renderArtList() {
    const ul = $('#artList'); if (!ul) return; ul.innerHTML = '';
    const nV = arts.filter(a => a.versteckt).length;
    $('#artCount').textContent = (arts.length === 1 ? '1 Artikel' : arts.length + ' Artikel') + (nV ? ', davon ' + nV + ' versteckt' : '');
    if (!arts.length) { const li = document.createElement('li'); li.className = 'empty'; li.textContent = 'Noch keine Artikel.'; ul.appendChild(li); }
    arts.forEach(a => {
      const li = document.createElement('li'), b = document.createElement('button');
      b.className = 'game art' + (a.versteckt ? ' roh' : '');
      b.innerHTML = '<b>' + esc(a.werte.titel || a.id) + (a.versteckt ? ' <em class="tag">Versteckt</em>' : '') + '</b><span>' + esc(a.werte.kachel) + '</span>' +
        (a.fehler.length ? '<span class="bad">Datei fehlerhaft: ' + esc(a.fehler[0]) + '</span>' : '');
      b.onclick = () => openArt(a);
      li.appendChild(b); ul.appendChild(li);
    });
  }

  function artWerte() {
    return { titel: $('#aTitel').value, untertitel: $('#aUntertitel').value, kiHinweis: $('#aKi').value,
      kachel: $('#aKachel').value, kachelTitel: $('#aKachelTitel').value, text: $('#aText').value };
  }
  function setArtForm(w) {
    $('#aTitel').value = w.titel || ''; $('#aUntertitel').value = w.untertitel || ''; $('#aKi').value = w.kiHinweis || '';
    $('#aKachel').value = w.kachel || ''; $('#aKachelTitel').value = w.kachelTitel || ''; $('#aText').value = w.text || '';
  }
  const artGrowAll = () => document.querySelectorAll('#artForm textarea').forEach(grow);
  // nächste freie Zehnernummer für neue Artikel (ans Ende der Kacheln)
  const naechsteNr = () => Math.floor(arts.reduce((m, a) => Math.max(m, a.nr), 0) / 10) * 10 + 10;
  const artId = w => AED && AED.orig ? AED.orig.id : A.slug(String(w.titel || '').trim());

  /* Prüft wie der Bau-Schritt: Datei lesbar, alle Artikel zusammen bauen fehlerfrei. */
  function artPruefen(w, versteckt) {
    const miss = [], orig = AED.orig;
    if (!w.titel.trim()) miss.push(['titel', 'Titel']);
    if (!w.kachel.trim()) miss.push(['kachel', 'Text auf der Kachel']);
    const id = artId(w);
    if (!orig && w.titel.trim() && !id) miss.push(['titel', 'ein Titel mit Buchstaben oder Zahlen']);
    const other = !orig && id && arts.find(a => a.id === id);
    if (other) miss.push(['titel', 'ein anderer Titel – „' + (other.werte.titel || other.id) + '“ gibt es schon']);
    const text = A.zusammensetzen(Object.assign({}, w, { versteckt }));
    const name = orig ? orig.name : String(naechsteNr()).padStart(2, '0') + '-' + id + '.txt';
    let fehler = [], js = '';
    if (!miss.length) {
      const p = A.parse(text);
      fehler = p.fehler.slice();
      // Die Gruppenphasen-Schilder an den Spielen springen in diesen Artikel (siehe PHASEN in js/spielformat.js)
      if (id === 'gruppenphasen') {
        const ids = ((p.artikel && p.artikel.abschnitte) || []).map(x => x.id);
        const fehlt = F.PHASEN.filter(x => !ids.includes(x.id)).map(x => '{' + x.id + '}');
        if (fehlt.length) fehler.push('Die Spiele verlinken auf die Abschnitte der Gruppenphasen. Es fehlt: ' + fehlt.join(', '));
        if (versteckt) fehler.push('Die Gruppenphasen können nicht versteckt werden, die Spiele verlinken darauf');
      }
      if (!fehler.length) {
        const r = A.bauen(arts.filter(a => !orig || a.path !== orig.path).map(a => ({ name: a.name, text: a.text })).concat([{ name, text }]));
        if (r.fehler.length) fehler = r.fehler; else js = r.js;
      }
    }
    return { id, name, path: orig ? orig.path : ADIR + '/' + name, text, js, miss, fehler };
  }
  function artChanged(ev) {
    if (ev && ev.target && ev.target.tagName === 'TEXTAREA') grow(ev.target);
    if (!AED) return;
    const w = artWerte();
    if (JSON.stringify(w) !== AED.sig) drafts.set(AED.key, w); else drafts.del(AED.key);
    document.querySelectorAll('#artForm .bad').forEach(el => el.classList.remove('bad'));
    renderArtPreview(w);
  }
  function renderArtPreview(w) {
    const ph = s => '<span class="ph">' + s + '</span>';
    const versteckt = !!(AED && AED.orig && AED.orig.versteckt);
    const p = A.parse(A.zusammensetzen(Object.assign({}, w, { titel: w.titel.trim() || ' ', kachel: w.kachel.trim() || ' ', versteckt })));
    const a = p.artikel || {};
    let h = '<div class="kachel-vorschau"><span class="wbar">' + (w.kachelTitel.trim() || w.titel.trim() ? esc((w.kachelTitel.trim() || w.titel.trim())) : ph('Titel')) + '</span>' +
      '<span class="gbody">' + (w.kachel.trim() ? esc(w.kachel.trim()) : ph('Text auf der Kachel')) + '</span></div>';
    h += '<h2>' + (w.titel.trim() ? esc(w.titel.trim()) : ph('Titel')) + '</h2>' + (a.untertitel ? '<p class="lead">' + esc(a.untertitel) + '</p>' : '');
    h += A.html(a, esc) || '<p>' + ph('Noch kein Text') + '</p>';
    if (p.fehler.length) h = '<p class="bad-box">' + p.fehler.map(esc).join('<br>') + '</p>' + h;
    $('#aPrevCard').innerHTML = h;
    $('#aPrevTxt').textContent = A.zusammensetzen(Object.assign({}, w, { versteckt }));
  }
  function setArtTab(txt) {
    $('#aTabPrev').classList.toggle('on', !txt); $('#aTabTxt').classList.toggle('on', txt);
    $('#aTabPrev').setAttribute('aria-selected', !txt); $('#aTabTxt').setAttribute('aria-selected', txt);
    $('#aPrevCard').hidden = txt; $('#aPrevTxt').hidden = !txt;
  }
  function openArt(orig) {
    AED = { orig: orig || null, sig: '', key: 'art:' + (orig ? orig.id : '') };
    setArtForm(orig ? orig.werte : {}); AED.sig = JSON.stringify(artWerte());
    $('#artEditTitle').textContent = orig ? 'Artikel bearbeiten' : 'Neuer Artikel';
    $('#artHiddenInfo').hidden = !(orig && orig.versteckt);
    const info = $('#artIdInfo');
    info.textContent = orig ? 'Adresse für Links: ' + orig.id + ' (bleibt gleich, auch wenn du den Titel änderst)' : '';
    info.hidden = !orig;
    const box = $('#artDraftBox'), d = drafts.get(AED.key);
    box.hidden = true;
    if (d && JSON.stringify(d.v) !== AED.sig) {
      const when = new Date(d.t).toLocaleString('de-DE', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
      box.innerHTML = '<p>Hier gibt es einen nicht veröffentlichten Entwurf vom ' + esc(when) + '.</p><div class="row"><button type="button" class="primary" id="aRestore">Entwurf weiter bearbeiten</button><button type="button" class="btn" id="aDrop">Verwerfen</button></div>';
      box.hidden = false;
      $('#aRestore').onclick = () => { setArtForm(d.v); box.hidden = true; artChanged(); artGrowAll(); };
      $('#aDrop').onclick = () => { drafts.del(AED.key); box.hidden = true; };
    }
    if (orig && orig.fehler.length) toast('Die Datei hat Fehler: ' + orig.fehler.join('; '));
    setArtTab(false); renderArtPreview(artWerte()); show('vArt'); artGrowAll();
    if (!orig) $('#aTitel').focus();
  }
  async function leaveArt() {
    if (AED && JSON.stringify(artWerte()) !== AED.sig) {
      const a = await dialog('Deine Änderungen sind noch nicht veröffentlicht. Der Entwurf bleibt auf diesem Gerät gespeichert.', [
        { label: 'Weiter bearbeiten', value: 'stay' }, { label: 'Entwurf verwerfen', value: 'drop' }, { label: 'Zur Liste', value: 'keep', cls: 'primary' }]);
      if (a === 'stay') return;
      if (a === 'drop') drafts.del(AED.key);
    }
    AED = null; show('vList'); renderList(); renderArtList();
    const box = $('#artBox'); if (box) box.scrollIntoView({ block: 'start' });
  }
  async function publishArt(versteckt) {
    if (busy || !AED) return;
    versteckt = versteckt === true;
    const w = artWerte(), res = artPruefen(w, versteckt), orig = AED.orig;
    if (res.miss.length) {
      toast('Bitte noch ergänzen: ' + res.miss.map(m => m[1]).join(', ') + '.');
      res.miss.forEach(m => { const el = document.querySelector('[data-a="' + m[0] + '"]'); if (el) el.classList.add('bad'); });
      const first = document.querySelector('[data-a="' + res.miss[0][0] + '"] input, [data-a="' + res.miss[0][0] + '"] textarea'); if (first) first.focus();
      return;
    }
    if (res.fehler.length) { toast('Der Artikel passt nicht ins Format: ' + res.fehler.join('; ')); return; }
    if (orig && A.zusammensetzen(Object.assign({}, orig.werte, { versteckt: orig.versteckt })) === res.text) {
      toast(versteckt ? 'Keine Änderungen zum Speichern.' : 'Keine Änderungen zum Veröffentlichen.'); return;
    }
    const titel = w.titel.replace(/\s+/g, ' ').trim();
    const umben = orig && orig.werte.titel !== titel ? orig.werte.titel + ' → ' + titel : titel;
    const label = versteckt ? (orig ? (orig.versteckt ? 'Versteckter Artikel überarbeitet: ' : 'Artikel versteckt: ') + umben : 'Neuer versteckter Artikel: ' + titel)
      : orig ? (orig.versteckt ? 'Artikel veröffentlicht: ' : 'Artikel überarbeitet: ') + umben : 'Neuer Artikel: ' + titel;
    const btn = versteckt ? $('#btnArtHide') : $('#btnArtPublish'), btnText = btn.textContent;
    busy = true; $('#btnArtPublish').disabled = true; $('#btnArtHide').disabled = true; btn.textContent = versteckt ? 'Wird gespeichert …' : 'Wird veröffentlicht …';
    let force = false;
    try {
      const sha = await commit([{ path: res.path, content: res.text }, { path: AJS, content: res.js }], label, async head => {
        // js/artikel.js wird aus ALLEN Artikeln gebaut: Hat sich inzwischen ein anderer geändert, erst neu laden
        const jetzt = await gh(fileUrl(ADIR, head)).catch(e => { if (e.status === 404) return []; throw e; });
        const shas = {}; jetzt.filter(f => f.type === 'file' && /\.txt$/.test(f.name)).forEach(f => { shas[f.path] = f.sha; });
        const andere = arts.filter(a => !orig || a.path !== orig.path);
        if (andere.some(a => shas[a.path] !== a.sha) || Object.keys(shas).some(p => p !== res.path && !arts.some(a => a.path === p)))
          throw new Error('Ein anderer Artikel wurde inzwischen geändert. Geh zur Liste, lade die Seite neu und versuch es noch einmal.');
        if (!orig && shas[res.path]) throw new Error('Einen Artikel mit dieser Datei gibt es inzwischen schon. Lade die Seite neu.');
        if (orig && !force) {
          if (!shas[orig.path]) {
            if (!(await confirmBox('„' + orig.werte.titel + '“ wurde inzwischen auf einem anderen Gerät gelöscht. Trotzdem wieder speichern?', 'Speichern'))) throw Object.assign(new Error(''), { abgebrochen: true });
            force = true;
          } else if (shas[orig.path] !== orig.sha) {
            if (!(await confirmBox('„' + orig.werte.titel + '“ wurde inzwischen auf einem anderen Gerät geändert. Wenn du jetzt speicherst, wird diese Änderung überschrieben.', 'Trotzdem überschreiben', 'danger'))) throw Object.assign(new Error(''), { abgebrochen: true });
            force = true;
          }
        }
      });
      drafts.del(AED.key);
      if (!versteckt) { addRun(sha, 'Artikel „' + titel + '“', 'ist online. In der App ist er spätestens beim zweiten Öffnen von Manna zu sehen.'); toast('Veröffentlicht. GitHub prüft den Artikel jetzt und stellt ihn online.'); }
      else if (orig && !orig.versteckt) { addRun(sha, 'Artikel „' + titel + '“ versteckt', 'ist nicht mehr in der App.'); toast('Versteckt gespeichert. Der Artikel verschwindet aus der App.'); }
      else toast('Versteckt gespeichert. In der App ist der Artikel nicht zu sehen.');
      try { await loadArts(); } catch (e) {}
      AED = null; show('vList'); renderList(); renderArtList();
    } catch (e) {
      const nicht = versteckt ? 'Nicht gespeichert' : 'Nicht veröffentlicht';
      if (e.abgebrochen) toast(nicht + '. Dein Entwurf bleibt gespeichert.');
      else toast(nicht + ': ' + explain(e) + ' Dein Entwurf bleibt gespeichert.');
    } finally {
      busy = false; $('#btnArtPublish').disabled = false; $('#btnArtHide').disabled = false; btn.textContent = btnText;
    }
  }

  /* ---------- Start ---------- */
  buildChips('fAlter', F.ALTER.map(a => ({ id: a.id, label: a.label })));
  buildChips('fOrt', [{ id: 'drinnen', label: 'Drinnen' }, { id: 'draussen', label: 'Draußen' }]);
  buildChips('fPhasen', F.PHASEN.map(x => ({ id: x.id, label: x.label })));
  buildChips('fErlebnis', [{ id: 'ja', label: 'Erlebnispädagogisches Spiel' }]);
  buildChips('fMethode', [{ id: 'ja', label: 'Ist eine Methode' }]);
  buildChips('fMini', [{ id: 'ja', label: 'Ist ein Mini-Spiel' }]);
  buildChips('fIce', [{ id: 'ja', label: 'Ist ein Icebreaker' }]);
  $('#form').addEventListener('input', changed);
  $('#form').addEventListener('submit', e => e.preventDefault());
  $('#btnLogin').onclick = login;
  $('#btnDlAdd').addEventListener('click', () => dlWaehlen(-1));
  $('#dlFile').addEventListener('change', ev => { const f = ev.target.files && ev.target.files[0]; if (f) dlHochladen(f); });
  $('#inToken').addEventListener('keydown', e => { if (e.key === 'Enter') login(); });
  $('#btnLogout').onclick = logout;
  $('#btnNew').onclick = () => openEdit(null);
  $('#inSearch').addEventListener('input', renderList);
  $('#btnBack').onclick = leaveEdit;
  $('#btnPublish').onclick = () => publish(false);
  $('#btnRoh').onclick = () => publish(true);
  $('#btnGel').onclick = () => publish('gel');
  $('#inArt').addEventListener('change', renderList);
  $('#inRech').addEventListener('change', renderList);
  arbeit = store.get(K_MODUS) !== 'alle';
  $('#btnModus').onclick = () => { arbeit = !arbeit; if (arbeit) store.del(K_MODUS); else store.set(K_MODUS, 'alle'); renderList(); };
  if (store.get(K_SORT) === 'neu') $('#inSort').value = 'neu';
  $('#inSort').addEventListener('change', () => { if ($('#inSort').value === 'neu') store.set(K_SORT, 'neu'); else store.del(K_SORT); renderList(); });
  $('#btnDelete').onclick = remove;
  $('#einrLogin').addEventListener('submit', sbLogin);
  $('#btnSbLogout').onclick = sbLogout;
  $('#btnEinrReload').onclick = loadEinr;
  $('#tabPrev').onclick = () => setTab(false);
  $('#tabTxt').onclick = () => setTab(true);
  $('#artForm').addEventListener('input', artChanged);
  $('#artForm').addEventListener('submit', e => e.preventDefault());
  $('#btnArtNew').onclick = () => openArt(null);
  $('#btnArtBack').onclick = leaveArt;
  $('#btnArtPublish').onclick = () => publishArt(false);
  $('#btnArtHide').onclick = () => publishArt(true);
  $('#aTabPrev').onclick = () => setArtTab(false);
  $('#aTabTxt').onclick = () => setArtTab(true);
  window.addEventListener('beforeunload', e => { if ((ED && JSON.stringify(formValues()) !== ED.sig) || (AED && JSON.stringify(artWerte()) !== AED.sig)) { e.preventDefault(); e.returnValue = ''; } });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) pollRuns(); });
  start();
})();
