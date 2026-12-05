/* Manna – umbenannte Spiele finden (ab 1.47.0)
   Benennt der Editor ein Spiel um, bekommt es eine neue Datei (= neue Adresse), die alte wird gelöscht.
   Damit alte Links (…/spiele/<alt>/ und #spiel/<alt>) weiter zum Spiel führen, liest dieses Modul die
   Umbenennungen aus der Git-Geschichte des Ordners und liefert { alt: neu }.

   - Nur Umbenennungen innerhalb des Ordners zählen (spiele/a.txt -> spiele/b.txt). Rohfassungen und
     Gelände-/Stadtspiele hatten nie eine öffentliche Adresse.
   - Ketten (a -> b -> c) werden aufgelöst, Ziele müssen heute existieren, alte Namen, die heute wieder
     ein eigenes Spiel sind, fallen weg.
   - Gibt es kein Git (oder keine Geschichte), kommt {} zurück. Das darf das Veröffentlichen nie stoppen. */
const { execFileSync } = require('child_process');

const ID = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const idVon = p => { const m = /^([^/]+)\.txt$/.exec(String(p || '').trim()); return m && ID.test(m[1]) ? m[1] : null; };

/* Ausgabe von „git log --name-status“ -> Liste von [alt, neu] in zeitlicher Reihenfolge (älteste zuerst) */
function ausLog(text) {
  const commits = [];
  let cur = null;
  String(text || '').split('\n').forEach(z => {
    if (z.startsWith('@@')) { cur = { betreff: z.slice(2), r: [], a: [], d: [] }; commits.push(cur); return; }
    if (!cur || !z.trim()) return;
    const t = z.split('\t');
    if (/^R\d*$/.test(t[0]) && t.length === 3) { const a = idVon(t[1]), n = idVon(t[2]); if (a && n && a !== n) cur.r.push([a, n]); }
    else if (t[0] === 'A' && t.length === 2) { const n = idVon(t[1]); if (n) cur.a.push(n); }
    else if (t[0] === 'D' && t.length === 2) { const a = idVon(t[1]); if (a) cur.d.push(a); }
  });
  const paare = [];
  commits.reverse().forEach(c => {
    c.r.forEach(p => paare.push(p));
    // Hat Git die Umbenennung nicht erkannt (Text stark geändert): Editor-Commit „Spiel überarbeitet: Alt → Neu“
    // mit genau einer gelöschten und einer neuen Datei
    if (!c.r.length && c.a.length === 1 && c.d.length === 1 && /^Spiel überarbeitet: .+ → .+/.test(c.betreff)) paare.push([c.d[0], c.a[0]]);
  });
  return paare;
}

/* [alt, neu]-Paare + heutige Spiele -> { alt: neu } */
function aufloesen(paare, heute) {
  const da = new Set(heute), weiter = {};
  paare.forEach(([a, n]) => { weiter[a] = n; });
  const out = {};
  Object.keys(weiter).sort().forEach(a => {
    if (da.has(a)) return;                    // heißt heute wieder so: eigenes Spiel
    let z = weiter[a]; const gesehen = new Set([a]);
    while (weiter[z] && !da.has(z) && !gesehen.has(z)) { gesehen.add(z); z = weiter[z]; }
    if (da.has(z)) out[a] = z;                // Ziel gelöscht oder Kreis: keine Weiterleitung
  });
  return out;
}

/* Ordner (z. B. spiele/) + heutige Spiel-IDs -> { alt: neu } */
function umzuege(dir, heute) {
  let log = '';
  try {
    log = execFileSync('git', ['-C', dir, 'log', '--relative', '--no-color', '-M', '--name-status', '--format=@@%s', '--', '.'],
      { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], maxBuffer: 64 * 1024 * 1024 });
  } catch (e) { return {}; }
  return aufloesen(ausLog(log), heute);
}

module.exports = { umzuege, ausLog, aufloesen };
