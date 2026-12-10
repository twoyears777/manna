"""Automatische Tests für Manna („Der große Preis“ und Werkzeuge).

Startet einen lokalen Webserver, öffnet die App in Chromium und spielt die
wichtigsten Abläufe durch. Beendet sich mit Fehlercode, wenn etwas nicht stimmt.

Die Spielesammlung wird mit festen Testspielen geprüft (tests/testspiele/), nicht mit
den echten Spielen. So bricht kein Test, wenn im Editor ein Spiel dazukommt oder wegfällt.
Der Editor wird gegen ein nachgebautes GitHub geprüft, es wird nichts veröffentlicht.

Lokal ausführen:   pip install playwright && python -m playwright install chromium
                   python tests/run_tests.py          (braucht Node.js für den Bau der Spiele)
"""
import base64, functools, hashlib, http.server, json, os, re, socketserver, subprocess, sys, time, tempfile, threading, traceback
from urllib.parse import urlparse, parse_qs, unquote
from playwright.sync_api import sync_playwright

# Prüfungen für die ausgeblendeten Gameshows nur auf Wunsch: python3 tests/run_tests.py --gameshows
GAMESHOW_TESTS = '--gameshows' in sys.argv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8799
URL = f'http://localhost:{PORT}/index.html'
EDITOR = f'http://localhost:{PORT}/editor/'
FIXTURE = {'json': b'', 'artikel': None}   # was der Testserver als spiele/alle.json (und auf Wunsch als js/artikel.js) ausliefert
# Ab 1.47.0: Spielseiten (spiele/<id>/index.html) und 404.html, gebaut aus den Testspielen (tools/build-seiten.js).
# Der Testserver verhält sich dabei wie GitHub Pages: Ordner ohne Schrägstrich -> Weiterleitung, Unbekanntes -> 404.html mit Status 404.
SEITEN = {'dir': os.path.join(ROOT, 'tests', '.seiten')}
CHROME = os.environ.get('CHROME_PATH')  # optional: eigener Browser

results = []
def tiny_png(w=40, h=30):
    import zlib, struct
    raw = b''.join(b'\x00' + bytes([90, 140, 120]) * w for _ in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')

def check(name, cond, info=''):
    results.append((name, bool(cond), info))
    print(('  ok   ' if cond else '  FAIL ') + name + (f'  ({info})' if info and not cond else ''))

def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            if self.path.split('?')[0] == '/spiele/alle.json':
                self.send_response(200); self.send_header('Content-Type', 'application/json')
                self.send_header('Cache-Control', 'no-cache'); self.end_headers(); self.wfile.write(FIXTURE['json']); return
            if self.path.split('?')[0] == '/js/artikel.js' and FIXTURE['artikel'] is not None:
                self.send_response(200); self.send_header('Content-Type', 'text/javascript; charset=utf-8')
                self.send_header('Cache-Control', 'no-cache'); self.end_headers(); self.wfile.write(FIXTURE['artikel']); return
            pfad = unquote(self.path.split('?')[0].split('#')[0])
            m = re.match(r'^/spiele/([a-z0-9-]+)(/|/index\.html)?$', pfad)
            if m:
                seite = os.path.join(SEITEN['dir'], 'spiele', m.group(1), 'index.html')
                if not os.path.isfile(seite): return self.send_error(404)
                if not m.group(2):
                    self.send_response(301); self.send_header('Location', '/spiele/' + m.group(1) + '/'); self.end_headers(); return
                return self.html(200, open(seite, 'rb').read())
            return super().do_GET()
        def html(self, code, body):
            self.send_response(code); self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        def send_error(self, code, message=None, explain=None):
            f = os.path.join(SEITEN['dir'], '404.html')
            if code == 404 and os.path.isfile(f): return self.html(404, open(f, 'rb').read())
            return super().send_error(code, message, explain)
    handler = functools.partial(Quiet, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(('localhost', PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd

# Die Gameshows sind in der App ausgeblendet (GAMESHOWS_AN in js/data.js). Für ihre Tests werden sie
# pro Browser-Kontext über den Test-Schalter im localStorage eingeschaltet.
def gameshows_an(ctx):
    ctx.add_init_script("try{localStorage.setItem('manna_gameshows','1')}catch(e){}")
    return ctx

def go(m, card):
    # Der große Preis, Eigenes Spiel und Countdown liegen unter „Gameshows“
    if m.locator('#home.show').count(): m.click('#gcShows'); m.wait_for_timeout(150)
    m.click(card)

def app_skripte():
    # Die eine Liste aller App-Skripte steht in index.html (<script src=…>). Tests und Werkzeuge lesen sie von dort.
    idx = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    return re.findall(r'<script src="([^"]+)"', idx)

def static_checks():
    print('Statische Prüfungen')
    JS = app_skripte()
    emoji = re.compile('[\U0001F000-\U0001FAFF☀-⛿✀-➿️]')
    allowed = set('✕✓★')
    for f in ['index.html', 'rechtliches.html', 'css/farben.css', 'css/app.css'] + JS + ['editor/index.html', 'editor/editor.js', 'editor/editor.css']:
        txt = open(os.path.join(ROOT, f), encoding='utf-8').read()
        # Ausnahme: der traurige Smiley im Fortschritt des Editors („Wir brauchen Spiiiele“), auf Lukas' Wunsch
        # Ausnahme: das Herz im Dank nach dem Feedback („Danke für dein Feedback“), ebenfalls auf Lukas' Wunsch
        found = sorted(set(c for c in emoji.findall(txt) if c not in allowed and not (f == 'editor/editor.js' and c == '😢') and not (f == 'js/feedback.js' and c in '❤️')))
        check(f'keine Emojis in {f}', not found, ''.join(found))
        check(f'keine Schreibmaschinen-/Handschrift in {f}', not re.search('Courier|Typewriter|Marker Felt|Comic Sans', txt))
    idx = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    check('keine offenen Text-Platzhalter in index.html', '[[' not in idx, ', '.join(re.findall(r'\[\[([^\]]+)\]\]', idx)))
    appjs = ''.join(open(os.path.join(ROOT, f), encoding='utf-8').read() for f in JS)
    check('keine offenen Text-Platzhalter im JavaScript', not re.search(r'\[\[[A-ZÄÖÜ][^\]\[]*\]\]', appjs), ', '.join(re.findall(r'\[\[([^\]]+)\]\]', appjs)))
    legal = open(os.path.join(ROOT, 'rechtliches.html'), encoding='utf-8').read()
    offen = len(re.findall(r'class="ph"|\[\[', legal))
    check('Rechtliches: alle Angaben eingetragen (kein „folgt“ mehr)', offen == 0, f'{offen} Stellen offen')
    check('Rechtliches: Name und Anschrift im Impressum', 'Lukas Harder' in legal and 'c/o Online-Impressum' in legal and '53757 Sankt Augustin' in legal)
    check('Rechtliches: Impressum nach § 5 DDG', '§ 5 DDG' in legal and 'id="impressum"' in legal)
    check('Rechtliches: Datenschutz und weitere Hinweise', 'id="datenschutz"' in legal and 'id="hinweise"' in legal)
    data = open(os.path.join(ROOT, 'js/data.js'), encoding='utf-8').read()
    sw = open(os.path.join(ROOT, 'sw.js'), encoding='utf-8').read()
    v1 = re.search(r"APP_VERSION='([\d.]+)'", data).group(1)
    v2 = re.search(r"const VERSION = '([\d.]+)'", sw).group(1)
    check('Version in data.js und sw.js gleich', v1 == v2, f'{v1} / {v2}')
    # Der Editor läuft ohne Service Worker: Ohne Versionskennung zeigt der Browser nach einem Update bis zu 10 Minuten die alte Fassung
    edh = open(os.path.join(ROOT, 'editor/index.html'), encoding='utf-8').read()
    edq = re.findall(r'<(?:script src|link rel="stylesheet" href)="([^"]+\.(?:js|css))(\?v=[\d.]+)?"', edh)
    check('Editor: Skripte und Styles tragen die aktuelle Versionskennung', len(edq) >= 7 and all(q == '?v=' + v1 for _, q in edq), str([f + q for f, q in edq if q != '?v=' + v1]))
    md = open(os.path.join(ROOT, 'CHANGELOG.md'), encoding='utf-8').read()
    check('CHANGELOG.md enthält aktuelle Version', f'## {v1}' in md)
    for f in ['rechtliches.html', 'css/farben.css', 'css/app.css'] + JS:
        check(f'Service Worker cached {f}', f"'./{f}'" in sw)
        check(f'Datei vorhanden: {f}', os.path.exists(os.path.join(ROOT, f)))


def texte_liste():
    # TEXTE.md (alle sichtbaren Texte zum Nachlesen) wird bei jedem Testlauf neu erzeugt, damit sie nie veraltet
    print('Texte-Liste')
    r = subprocess.run(['node', os.path.join(ROOT, 'tools', 'texte-liste.js')], capture_output=True, text=True)
    check('TEXTE.md neu erzeugt (node tools/texte-liste.js)', r.returncode == 0, (r.stdout + r.stderr).strip())

def build(src, out):
    return subprocess.run(['node', os.path.join(ROOT, 'tools', 'build-spiele.js'), src, out], capture_output=True, text=True)

def artikel_checks():
    print('Artikel (Textdateien)')
    alt = open(os.path.join(ROOT, 'js', 'artikel.js'), encoding='utf-8').read()
    with tempfile.TemporaryDirectory() as t:
        out = os.path.join(t, 'artikel.js')
        r = subprocess.run(['node', os.path.join(ROOT, 'tools', 'build-artikel.js'), os.path.join(ROOT, 'artikel'), out], capture_output=True, text=True)
        check('echte Artikel bauen fehlerfrei', r.returncode == 0, (r.stdout + r.stderr).strip())
        check('js/artikel.js ist aus artikel/*.txt gebaut (node tools/build-artikel.js)', r.returncode == 0 and open(out, encoding='utf-8').read() == alt)
        js = ("const ARTIKEL=require(process.argv[1]).A,P=require(process.argv[2]).PHASEN;"
              "const g=ARTIKEL.find(a=>a.id==='gruppenphasen');"
              "console.log(JSON.stringify({ok:ARTIKEL.every(a=>a.titel&&a.kachel),phasen:!!g&&P.every(p=>g.abschnitte.some(x=>x.id===p.id))}))")
        mod = os.path.join(t, 'a.js')
        open(mod, 'w', encoding='utf-8').write(alt + '\nmodule.exports={A:ARTIKEL};\n')
        r2 = subprocess.run(['node', '-e', js, mod, os.path.join(ROOT, 'js', 'spielformat.js')], capture_output=True, text=True)
        d = json.loads(r2.stdout or '{}')
        check('Artikel: Titel und Kachel-Text vorhanden', d.get('ok') is True, r2.stderr)
        check('Artikel: jede Gruppenphase hat ihre Sprungmarke', d.get('phasen') is True, r2.stderr)
        os.makedirs(os.path.join(t, 'k'))
        open(os.path.join(t, 'k', '10-kaputt.txt'), 'w', encoding='utf-8').write('# Kaputt\n\n#### zu tief\n')
        r = subprocess.run(['node', os.path.join(ROOT, 'tools', 'build-artikel.js'), os.path.join(t, 'k'), os.path.join(t, 'k.js')], capture_output=True, text=True)
        open(os.path.join(t, 'k', '20-weg.txt'), 'w', encoding='utf-8').write('# Weg\nKachel: x\nVersteckt: ja\n')
        open(os.path.join(t, 'k', '30-da.txt'), 'w', encoding='utf-8').write('# Da\nKachel: y\n')
        check('fehlerhafter Artikel stoppt den Bau', r.returncode == 1 and 'Kachel' in r.stderr and 'Zeile 3' in r.stderr and not os.path.exists(os.path.join(t, 'k.js')), r.stderr)
        os.remove(os.path.join(t, 'k', '10-kaputt.txt'))
        r = subprocess.run(['node', os.path.join(ROOT, 'tools', 'build-artikel.js'), os.path.join(t, 'k'), os.path.join(t, 'k.js')], capture_output=True, text=True)
        gebaut = open(os.path.join(t, 'k.js'), encoding='utf-8').read() if r.returncode == 0 else ''
        check('versteckter Artikel kommt nicht in die App', r.returncode == 0 and '"Da"' in gebaut and '"Weg"' not in gebaut, r.stderr)

def spiele_checks():
    print('Spiele (Textdateien)')
    r = build(os.path.join(ROOT, 'spiele'), os.path.join(ROOT, 'spiele', 'alle.json'))
    check('echte Spiele bauen fehlerfrei', r.returncode == 0, (r.stdout + r.stderr).strip())
    if r.returncode == 0:
        d = json.load(open(os.path.join(ROOT, 'spiele', 'alle.json'), encoding='utf-8'))
        check('echte Spiele: mindestens eins', len(d['spiele']) > 0)
        check('echte Spiele: Pflichtangaben', all(g['name'] and g['kurz'] and g['alter'] and g['ort'] and g['ablauf'] for g in d['spiele']))
    out = os.path.join(ROOT, 'tests', '.testspiele.json')
    r = build(os.path.join(ROOT, 'tests', 'testspiele'), out)
    check('Testspiele bauen', r.returncode == 0, r.stderr)
    FIXTURE['json'] = open(out, 'rb').read()
    import shutil
    shutil.rmtree(SEITEN['dir'], ignore_errors=True)
    r = subprocess.run(['node', os.path.join(ROOT, 'tools', 'build-seiten.js'), out, SEITEN['dir']], capture_output=True, text=True)
    check('Spielseiten der Testspiele bauen', r.returncode == 0, r.stderr)
    if r.returncode == 0:
        pal = open(os.path.join(SEITEN['dir'], 'spiele', 'nachts-in-palermo', 'index.html'), encoding='utf-8').read()
        check('Spielseite: „Auch bekannt als“ unter dem Titel und als alternateName', '<p class="game-aka">Auch bekannt als: Werwolf, Mafia</p>' in pal and '"alternateName":["Werwolf","Mafia"]' in pal)
    with tempfile.TemporaryDirectory() as t:
        open(os.path.join(t, 'kaputt.txt'), 'w', encoding='utf-8').write('MANNA-SPIEL v1\nName: Kaputt\nAlter: Senioren\n')
        r = build(t, os.path.join(t, 'alle.json'))
        check('fehlerhafte Spieldatei stoppt den Bau', r.returncode == 1 and 'Kurzbeschreibung' in r.stderr and 'Senioren' in r.stderr and not os.path.exists(os.path.join(t, 'alle.json')), r.stderr)
        open(os.path.join(t, 'kaputt.txt'), 'w', encoding='utf-8').write(open(os.path.join(ROOT, 'tests', 'testspiele', 'simon-says.txt'), encoding='utf-8').read())
        r = build(t, os.path.join(t, 'alle.json'))
        check('Dateiname muss zum Namen passen', r.returncode == 1 and 'simon-says.txt' in r.stderr, r.stderr)
    rd = os.path.join(ROOT, 'rohfassungen')
    if os.path.isdir(rd):
        with tempfile.TemporaryDirectory() as t:
            r = build(rd, os.path.join(t, 'alle.json'))
            check('Rohfassungen passen ins Spieleformat', r.returncode == 0, (r.stdout + r.stderr).strip()[:2000])
            roh = {x['name'].lower() for x in json.load(open(os.path.join(t, 'alle.json'), encoding='utf-8'))['spiele']} if r.returncode == 0 else set()
        live = {x['name'].lower() for x in json.load(open(os.path.join(ROOT, 'spiele', 'alle.json'), encoding='utf-8'))['spiele']}
        check('Rohfassungen nicht in der App', not (roh & live), sorted(roh & live))
        check('Rohfassung und Spiel haben nie denselben Dateinamen', not (set(os.listdir(rd)) & set(os.listdir(os.path.join(ROOT, 'spiele')))))
    gd = os.path.join(ROOT, 'gelaendespiele')
    if os.path.isdir(gd):
        with tempfile.TemporaryDirectory() as t:
            r = build(gd, os.path.join(t, 'alle.json'))
            check('Gelände-/Stadtspiele passen ins Spieleformat', r.returncode == 0, (r.stdout + r.stderr).strip()[:2000])
        andere = set(os.listdir(os.path.join(ROOT, 'spiele'))) | (set(os.listdir(rd)) if os.path.isdir(rd) else set())
        check('Abgelegtes Gelände-/Stadtspiel hat nie denselben Dateinamen wie ein Spiel oder eine Rohfassung', not (set(os.listdir(gd)) & andere), sorted(set(os.listdir(gd)) & andere))
    wf = open(os.path.join(ROOT, '.github/workflows/tests.yml'), encoding='utf-8').read()
    check('Rohfassungen kommen nicht auf die Website', "--exclude 'rohfassungen'" in wf)
    check('Gelände-/Stadtspiele kommen nicht auf die Website', "--exclude 'gelaendespiele'" in wf)
    # Schnelltest im GitHub-Lauf: nur wenn sich gegenüber einem grün geprüften Stand allein Inhalte geändert haben (tools/lauf-umfang.sh)
    check('GitHub-Lauf: entscheidet per tools/lauf-umfang.sh zwischen komplett und Schnelltest',
          'bash tools/lauf-umfang.sh' in wf and "if: steps.umfang.outputs.umfang != 'schnell'\n        run: python tests/run_tests.py\n" in wf
          and "if: steps.umfang.outputs.umfang == 'schnell'\n        run: python tests/run_tests.py --schnell\n" in wf)
    lu = open(os.path.join(ROOT, 'tools', 'lauf-umfang.sh'), encoding='utf-8').read()
    muster = re.search(r"^INHALT=.*$", lu, re.M)
    pfade = ['spiele/a.txt', 'rohfassungen/b.txt', 'gelaendespiele/c.txt', 'artikel/d.txt', 'spiele/alle.json', 'spiele/a/index.html', 'artikel/LIESMICH.md',
             'js/data.js', 'tests/testspiele/x.txt', 'tools/lauf-umfang.sh', '.github/workflows/tests.yml', 'editor/editor.js', 'sw.js']
    r = subprocess.run(['bash', '-c', (muster.group(0) if muster else 'INHALT=x') + '\nprintf "m\\t%s\\n" "$@" | grep -vE "$INHALT" | cut -f2', '_'] + pfade, capture_output=True, text=True)
    check('GitHub-Lauf: als Inhalt zählen nur Spiele, Rohfassungen, abgelegte Spiele und Artikel-Texte', r.stdout.split() == pfade[4:], r.stdout + r.stderr)
    check('GitHub-Lauf: im Zweifel komplett (ohne Antwort von GitHub, bei Start von Hand)', lu.rstrip().endswith('echo voll') and 'workflow_dispatch' in lu and '|| gruen=""' in lu)

def seiten(alle, ziel):
    return subprocess.run(['node', os.path.join(ROOT, 'tools', 'build-seiten.js'), alle, ziel], capture_output=True, text=True)

SITE = 'https://www.manna-games.de'
def ld_json(html):
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    return json.loads(m.group(1)) if m else None

def seiten_checks():
    """Ab 1.47.0: eigene Adressen für Spiele (spiele/<id>/), 404.html, sitemap.xml, robots.txt, umbenannte Spiele."""
    print('Spielseiten (eigene Adressen, Suchmaschinen)')
    import shutil, xml.etree.ElementTree as ET
    idx = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    check('index.html: <base href="/"> (Spielseiten finden die App-Dateien)', idx.count('<base href="/">') == 1 and idx.index('<base href="/">') < idx.index('<link rel="manifest"'))
    check('index.html: Beschreibung, Canonical und Vorschau der Startseite', all(x in idx for x in ['<meta name="description" content="', '<link rel="canonical" href="' + SITE + '/">', '<meta property="og:title"', '<meta property="og:image"']))
    check('index.html: keine Entwurfs-Texte', 'ENTWURF' not in idx)
    check('Spielseiten-Skript nur auf Spielseiten, nicht in der App', 'js/spielseite.js' not in idx and os.path.exists(os.path.join(ROOT, 'js', 'spielseite.js')))

    # Echte Spiele: jede Seite entsteht, keine Adresse doppelt, Inhalt und Kopfdaten stimmen
    d = json.load(open(os.path.join(ROOT, 'spiele', 'alle.json'), encoding='utf-8'))
    with tempfile.TemporaryDirectory() as t:
        r = seiten(os.path.join(ROOT, 'spiele', 'alle.json'), t)
        check('echte Spiele: Spielseiten bauen fehlerfrei', r.returncode == 0, (r.stdout + r.stderr).strip())
        ids = [g['id'] for g in d['spiele']]
        da = sorted(x for x in os.listdir(os.path.join(t, 'spiele')) if os.path.isfile(os.path.join(t, 'spiele', x, 'index.html')))
        umz = d.get('umzuege', {})
        check('echte Spiele: jede Seite erzeugt, keine doppelte Adresse', len(ids) == len(set(ids)) and sorted(ids + list(umz)) == da, (len(ids), len(da)))
        fehler = []
        for g in d['spiele']:
            h = open(os.path.join(t, 'spiele', g['id'], 'index.html'), encoding='utf-8').read()
            ld = ld_json(h)
            esc = lambda x: x.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#39;')
            ok = (f'<link rel="canonical" href="{SITE}/spiele/{g["id"]}/">' in h and h.count('<title>') == 1
                  and f'<title>{esc(g["name"])} – Manna</title>' in h and '<meta name="description" content="' in h
                  and f'<h1 class="menu-title">{esc(g["name"])}</h1>' in h and esc(g['ablauf'][0]) in h
                  and ld and ld['@graph'][0]['name'] == g['name'] and ld['@graph'][0]['url'] == f'{SITE}/spiele/{g["id"]}/'
                  and h.count('<!-- SEO-Start -->') == 1 and 'rel="canonical" href="' + SITE + '/"' not in h
                  and '<script src="js/spielseite.js"></script>' in h and h.count('<base href="/">') == 1)
            if not ok: fehler.append(g['id'])
        check('echte Spiele: Titel, Beschreibung, Canonical, Spieltext und schema.org auf jeder Seite', not fehler, fehler[:5])
        sm = open(os.path.join(t, 'sitemap.xml'), encoding='utf-8').read()
        try:
            locs = [e.text for e in ET.fromstring(sm).iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
        except Exception as e:
            locs = []; check('sitemap.xml ist gültiges XML', False, str(e))
        check('sitemap.xml: Startseite und alle Spiele, sonst nichts', locs == [SITE + '/'] + [f'{SITE}/spiele/{i}/' for i in ids], len(locs))
        f404 = open(os.path.join(t, '404.html'), encoding='utf-8').read()
        check('404.html: die App, nicht im Index', '<meta name="robots" content="noindex">' in f404 and 'rel="canonical"' not in f404 and '<script src="js/teilen.js"></script>' in f404)
        for a, n in umz.items():
            h = open(os.path.join(t, 'spiele', a, 'index.html'), encoding='utf-8').read()
            check(f'umbenanntes Spiel: {a} leitet weiter auf {n}', f'url=/spiele/{n}/' in h and 'noindex' in h and '<script' not in h)
        # Nochmal in denselben Ordner bauen: alte Seiten werden ersetzt, nichts anderes wird gelöscht
        open(os.path.join(t, 'spiele', 'eigene-datei.txt'), 'w').write('bleibt')
        os.makedirs(os.path.join(t, 'spiele', 'fremder-ordner')); open(os.path.join(t, 'spiele', 'fremder-ordner', 'index.html'), 'w').write('fremd')
        r = seiten(os.path.join(ROOT, 'spiele', 'alle.json'), t)
        check('Spielseiten zweimal bauen: klappt, Fremdes bleibt', r.returncode == 0 and os.path.exists(os.path.join(t, 'spiele', 'eigene-datei.txt')) and os.path.exists(os.path.join(t, 'spiele', 'fremder-ordner', 'index.html')), r.stderr)

    # Sicherheit: eingereichte Spieltexte dürfen nichts ausführen und die Seite nicht verbiegen
    with tempfile.TemporaryDirectory() as t:
        boese = '<script>alert(1)</script>"><img src=x onerror=alert(2)></script><!--'
        dt = json.loads(FIXTURE['json'])
        g = dt['spiele'][0]
        g.update(name='Böse ' + boese, kurz='Kurz ' + boese + '   & </script>', ablauf=['Ablauf ' + boese], ablaufZeilen=['1. Ablauf ' + boese],
                 hinweis='Tipp ' + boese, methode=True, material=['Seil ' + boese], materialZeilen=['- Seil ' + boese])
        g['rollen'] = {'liste': [{'name': 'R' + boese, 'text': 'T' + boese}], 'tabelle': {'kopf': ['A' + boese, 'B'], 'zeilen': [['x' + boese, 'y']]}, 'hinweis': 'H' + boese}
        open(os.path.join(t, 'alle.json'), 'w', encoding='utf-8').write(json.dumps(dt))
        r = seiten(os.path.join(t, 'alle.json'), t)
        h = open(os.path.join(t, 'spiele', g['id'], 'index.html'), encoding='utf-8').read() if r.returncode == 0 else ''
        roh = h.replace(idx.split('<!-- SEO-Start -->')[0], '')
        check('Sicherheit: Spieltexte werden escaped (kein Skript, kein Bild, kein Kommentar aus dem Text)',
              r.returncode == 0 and '<script>alert' not in h and h.count('<img') == idx.count('<img') and h.count('<script') == idx.count('<script') + 2
              and h.count('<!--') == idx.count('<!--') + 1 and h.count('-->') == idx.count('-->') + 1, r.stderr[:300])
        ld = ld_json(h)
        check('Sicherheit: schema.org-Daten bleiben gültig und enthalten den Text unverändert', ld is not None and ld['@graph'][0]['name'] == g['name'] and '</script>' not in h.split('application/ld+json">')[1].split('</script>')[0], '')
        check('Methode erscheint nicht auf der Spielseite', 'Methode' not in roh.split('<!-- SEO-Ende -->')[1].split('</article>')[0] if r.returncode == 0 else False)
        dt['spiele'].append(dict(dt['spiele'][1], id='../boese'))
        open(os.path.join(t, 'alle2.json'), 'w', encoding='utf-8').write(json.dumps(dt))
        r = seiten(os.path.join(t, 'alle2.json'), os.path.join(t, 'z'))
        check('Sicherheit: ungültige Adresse stoppt den Bau (nichts außerhalb von spiele/)', r.returncode == 1 and 'ungültig' in r.stderr and not os.path.exists(os.path.join(t, 'boese')), r.stderr)
        dt['spiele'][-1]['id'] = dt['spiele'][1]['id']
        open(os.path.join(t, 'alle3.json'), 'w', encoding='utf-8').write(json.dumps(dt))
        r = seiten(os.path.join(t, 'alle3.json'), os.path.join(t, 'z'))
        check('doppelte Adresse stoppt den Bau', r.returncode == 1 and 'doppelt' in r.stderr, r.stderr)

    # robots.txt und Veröffentlichen
    rb = open(os.path.join(ROOT, 'robots.txt'), encoding='utf-8').read()
    check('robots.txt: Editor ausgeschlossen, Sitemap angegeben', 'Disallow: /editor/' in rb and f'Sitemap: {SITE}/sitemap.xml' in rb and 'Disallow: /\n' not in rb and 'Disallow: /spiele/\n' not in rb)
    ed = open(os.path.join(ROOT, 'editor', 'index.html'), encoding='utf-8').read()
    check('Editor: noindex', '<meta name="robots" content="noindex, nofollow">' in ed)
    # Aus welcher Recherche ein Spiel stammt, steht nur in der Datenbank (supabase/recherchen.sql), nie in den Spieldateien
    mit_quelle = [f'{d}/{f}' for d in ('spiele', 'rohfassungen', 'gelaendespiele') if os.path.isdir(os.path.join(ROOT, d)) for f in sorted(os.listdir(os.path.join(ROOT, d)))
                  if f.endswith('.txt') and re.search(r'^(Recherche|Quelle|Herkunft)\s*:', open(os.path.join(ROOT, d, f), encoding='utf-8').read(), re.M | re.I)]
    check('Spieldateien: keine Zeile zur Recherche oder Quelle', not mit_quelle, ', '.join(mit_quelle[:5]))
    wf = open(os.path.join(ROOT, '.github/workflows/tests.yml'), encoding='utf-8').read()
    check('GitHub-Lauf baut die Spielseiten vor den Tests', 0 < wf.index('node tools/build-spiele.js') < wf.index('node tools/build-seiten.js') < wf.index('python tests/run_tests.py') and 'fetch-depth: 0' in wf)
    gi = open(os.path.join(ROOT, '.gitignore'), encoding='utf-8').read()
    check('Erzeugte Seiten liegen nicht im Repo', all(x in gi.split('\n') for x in ['spiele/*/', '404.html', 'sitemap.xml']))

    # Umbenennungen erkennen (tools/umzuege.js)
    js = r"""
const U=require(process.argv[1]);
// Wie git log: das Neueste zuerst. a->b->c->d (b->c ohne erkannte Umbenennung), e->f->e zurück, g->h, h gibt es nicht mehr
const umz=U.aufloesen(U.ausLog(['@@Spiel überarbeitet: F → E','R080\tf.txt\te.txt','@@Spiel überarbeitet: E → F','R080\te.txt\tf.txt','@@Neues Spiel: E','A\te.txt','@@Spiel überarbeitet: C → D','R090\tc.txt\td.txt','@@Spiel gelöscht: X','D\tx.txt','@@Spiel überarbeitet: B → C','D\tb.txt','A\tc.txt','@@Spiel überarbeitet: A → B','R100\ta.txt\tb.txt','@@Neues Spiel: G','A\tg.txt','@@Spiel überarbeitet: G → H','R090\tg.txt\th.txt'].join('\n')),['d','e']);
console.log(JSON.stringify(umz));
"""
    r = subprocess.run(['node', '-e', js, os.path.join(ROOT, 'tools', 'umzuege.js')], capture_output=True, text=True)
    try: umz = json.loads(r.stdout)
    except Exception: umz = None
    check('Umbenennungen: Ketten aufgelöst, Rückbenennung und gelöschte Ziele ohne Weiterleitung', umz == {'a': 'd', 'b': 'd', 'c': 'd', 'f': 'e'}, r.stdout + r.stderr)

    # Ablauf wie im Editor, in einem eigenen Test-Repo: veröffentlichen, ändern, umbenennen, löschen, auf Entwurf zurücksetzen
    with tempfile.TemporaryDirectory() as t:
        rp = os.path.join(t, 'repo'); sp = os.path.join(rp, 'spiele'); os.makedirs(sp); os.makedirs(os.path.join(rp, 'rohfassungen'))
        git = lambda *a: subprocess.run(['git', '-C', rp, '-c', 'user.name=Test', '-c', 'user.email=test@example.org', '-c', 'commit.gpgsign=false'] + list(a), capture_output=True, text=True)
        git('init', '-q')
        tdir = os.path.join(ROOT, 'tests', 'testspiele')
        simon = open(os.path.join(tdir, 'simon-says.txt'), encoding='utf-8').read()
        zeitung = open(os.path.join(tdir, 'zeitungsschlagen.txt'), encoding='utf-8').read()
        out = os.path.join(t, 'site')
        def lauf(msg):
            git('add', '-A'); git('commit', '-q', '-m', msg)
            r1 = build(sp, os.path.join(sp, 'alle.json')); r2 = seiten(os.path.join(sp, 'alle.json'), out)
            if r1.returncode or r2.returncode: return None
            return sorted(x for x in os.listdir(os.path.join(out, 'spiele')) if os.path.isdir(os.path.join(out, 'spiele', x)))
        open(os.path.join(sp, 'simon-says.txt'), 'w', encoding='utf-8').write(simon)
        open(os.path.join(sp, 'zeitungsschlagen.txt'), 'w', encoding='utf-8').write(zeitung)
        check('Ablauf: veröffentlichte Spiele bekommen eine Seite', lauf('Neues Spiel: Simon Says') == ['simon-says', 'zeitungsschlagen'])
        open(os.path.join(sp, 'simon-says.txt'), 'w', encoding='utf-8').write(simon.replace('Kurzbeschreibung: ', 'Kurzbeschreibung: GEÄNDERT '))
        lauf('Spiel überarbeitet: Simon Says')
        check('Ablauf: geändertes Spiel, Seite zeigt den neuen Text', 'GEÄNDERT' in open(os.path.join(out, 'spiele', 'simon-says', 'index.html'), encoding='utf-8').read())
        os.remove(os.path.join(sp, 'simon-says.txt'))
        open(os.path.join(sp, 'simon-sagt.txt'), 'w', encoding='utf-8').write(simon.replace('Name: Simon Says', 'Name: Simon sagt'))
        check('Ablauf: umbenanntes Spiel, neue Seite und Weiterleitung von der alten', lauf('Spiel überarbeitet: Simon Says → Simon sagt') == ['simon-sagt', 'simon-says', 'zeitungsschlagen']
              and 'url=/spiele/simon-sagt/' in open(os.path.join(out, 'spiele', 'simon-says', 'index.html'), encoding='utf-8').read())
        os.remove(os.path.join(sp, 'zeitungsschlagen.txt'))
        check('Ablauf: gelöschtes Spiel verliert seine Seite', lauf('Spiel gelöscht: Zeitungsschlagen') == ['simon-sagt', 'simon-says'])
        os.rename(os.path.join(sp, 'simon-sagt.txt'), os.path.join(rp, 'rohfassungen', 'simon-sagt.txt'))
        open(os.path.join(sp, 'nachts-in-palermo.txt'), 'w', encoding='utf-8').write(open(os.path.join(tdir, 'nachts-in-palermo.txt'), encoding='utf-8').read())
        check('Ablauf: Spiel zurück auf Entwurf verliert Seite und Weiterleitung', lauf('Zur Rohfassung: Simon sagt') == ['nachts-in-palermo'])
        sm = open(os.path.join(out, 'sitemap.xml'), encoding='utf-8').read()
        check('Ablauf: Sitemap nur mit veröffentlichten Spielen', 'nachts-in-palermo' in sm and 'simon' not in sm and 'zeitung' not in sm and '<lastmod>' in sm)

def format_checks(m):
    print('Textformat')
    res = m.evaluate(r"""(()=>{const F=MannaSpiel;
      const t='MANNA-SPIEL v1\nName: Ochs am Berg\nKurzbeschreibung: Anschleichen , solange keiner schaut.\nAlter: Kinder, Jugendliche\nPersonen: ab 5\nOrt: draußen\nDauer: -\n\nMaterial:\n- keins\n\nAblauf:\n1. Eine Person steht an der Wand.\n- Die anderen schleichen.\nWer sich bewegt, muss zurück.\n\nGefahren und Risiken:\n- Nicht rennen.\n';
      const p=F.parse(t);
      return {aka:(()=>{const q=F.parse(t.replace('\nAlter:','\nAuch bekannt als: Ochs vorm Berg,  Red Light Green Light , ochs vorm berg, Ochs am Berg\nAlter:'));const z=F.parse(t.replace('\nAlter:','\nAuch bekannt als: '+'x'.repeat(201)+'\nAlter:'));
          return {f:q.fehler,aka:q.spiel.aka,txt:F.serialize(q.spiel),ohne:'aka' in p.spiel||F.serialize(p.spiel).includes('Auch bekannt'),lang:z.fehler.length};})(),
        fehler:p.fehler,g:p.spiel,again:F.serialize(p.spiel),slug:F.slug('Ächz Übung – Groß!'),
        bad:F.parse('Name: X').fehler.length,pers:F.parse(t.replace('ab 5','8 bis 15')).spiel.spieler,
        palermo:F.parse(F.serialize(F.parse(t+'\nRollen-Tabelle:\nA | B\n1 | 2\n').spiel)).spiel.rollen,
        html:F.ablaufHtml(p.spiel,x=>x),alt:F.ablaufHtml({ablauf:['A','B']},x=>x),
        frei:(()=>{const q=F.serialize(F.parse(t.replace('Material:\n- keins','Material:\nEin Ball')).spiel);return q.slice(q.indexOf('Material:'),q.indexOf('Ablauf:')-1);})(),
        ph:F.parse(t.replace('Dauer: -','Dauer: -\nGruppenphasen: Ablösungsphase, Rollenfindungsphase')).spiel.phasen,
        phErr:F.parse(t.replace('Dauer: -','Dauer: -\nGruppenphasen: Chaosphase')).fehler,
        ep:(()=>{const q=F.parse(t.replace('Dauer: -','Dauer: -\nErlebnispädagogik: ja'));return {f:q.fehler,ja:q.spiel.erlebnis===true,txt:F.serialize(q.spiel)};})(),
        epNein:'erlebnis' in p.spiel||'erlebnis' in F.parse(t.replace('Dauer: -','Dauer: -\nErlebnispädagogik: nein')).spiel,
        epErr:F.parse(t.replace('Dauer: -','Dauer: -\nErlebnispädagogik: vielleicht')).fehler,
        me:(()=>{const q=F.parse(t.replace('Dauer: -','Dauer: -\nMethode: ja'));return {f:q.fehler,ja:q.spiel.methode===true,txt:F.serialize(q.spiel)};})(),
        meNein:'methode' in p.spiel||'methode' in F.parse(t.replace('Dauer: -','Dauer: -\nMethode: nein')).spiel,
        mi:(()=>{const q=F.parse(t.replace('Dauer: -','Dauer: -\nMini-Spiel: ja'));return {f:q.fehler,ja:q.spiel.mini===true,txt:F.serialize(q.spiel)};})(),
        miNein:'mini' in p.spiel||'mini' in F.parse(t.replace('Dauer: -','Dauer: -\nMini-Spiel: nein')).spiel,
        miErr:F.parse(t.replace('Dauer: -','Dauer: -\nMini-Spiel: vielleicht')).fehler,
        ice:(()=>{const q=F.parse(t.replace('Dauer: -','Dauer: -\nMini-Spiel: ja\nIcebreaker: ja'));return {f:q.fehler,ja:q.spiel.ice===true,txt:F.serialize(q.spiel)};})(),
        iceNein:'ice' in p.spiel||'ice' in F.parse(t.replace('Dauer: -','Dauer: -\nIcebreaker: nein')).spiel,
        iceErr:F.parse(t.replace('Dauer: -','Dauer: -\nIcebreaker: vielleicht')).fehler,
        vd:(()=>{const q=F.parse(t.replace('Dauer: -','Dauer: -\nVeröffentlicht: 2026-11-27'));return {f:q.fehler,d:q.spiel.veroeffentlicht,txt:F.serialize(q.spiel)};})(),
        vdOhne:'veroeffentlicht' in p.spiel,
        vdErr:F.parse(t.replace('Dauer: -','Dauer: -\nVeröffentlicht: gestern')).fehler,
        ad:(()=>{const q=F.parse(t.replace('Dauer: -','Dauer: -\nAngelegt: 2026-12-01'));return {f:q.fehler,d:q.spiel.angelegt,txt:F.serialize(q.spiel)};})(),
        adErr:F.parse(t.replace('Dauer: -','Dauer: -\nAngelegt: heute')).fehler,
        freiRisk:F.serialize(F.parse(t.replace('- Nicht rennen.','Nicht rennen.')).spiel).includes('Gefahren und Risiken:\nNicht rennen.\n')}})()""")
    g = res['g']
    check('Format: lesen ohne Fehler', res['fehler'] == [], res['fehler'])
    check('Format: Angaben übernommen', g['alter'] == ['kinder', 'jugend'] and g['spieler'] == {'min': 5, 'max': 9999} and g['ort'] == ['draussen'] and g['dauer'] == '' and g['material'] == [], g)
    check('Format: Wortlaut bleibt, nur Aufzählungszeichen weg', g['ablauf'] == ['Eine Person steht an der Wand.', 'Die anderen schleichen.', 'Wer sich bewegt, muss zurück.'] and g['kurz'] == 'Anschleichen , solange keiner schaut.', g['ablauf'])
    check('Format: Ablauf-Zeilen behalten ihr eigenes Zeichen', g['ablaufZeilen'] == ['1. Eine Person steht an der Wand.', '- Die anderen schleichen.', 'Wer sich bewegt, muss zurück.'], g.get('ablaufZeilen'))
    a = res['aka']
    check('Format: „Auch bekannt als“ lesen (ohne Doppelte und ohne eigenen Namen) und schreiben', a['f'] == [] and a['aka'] == ['Ochs vorm Berg', 'Red Light Green Light']
          and 'Kurzbeschreibung: Anschleichen , solange keiner schaut.\nAuch bekannt als: Ochs vorm Berg, Red Light Green Light\nAlter:' in a['txt'] and not a['ohne'] and a['lang'] == 1, a)
    check('Format: schreiben ohne automatische Nummern', 'Ablauf:\n1. Eine Person steht an der Wand.\n- Die anderen schleichen.\nWer sich bewegt, muss zurück.\n' in res['again'], res['again'])
    check('Format: Ablauf als Absatz, Punkt und Nummer', res['html'] == '<ol><li value="1">Eine Person steht an der Wand.</li></ol><ul><li>Die anderen schleichen.</li></ul><p>Wer sich bewegt, muss zurück.</p>', res['html'])
    check('Format: Material und Gefahren ohne automatische Punkte', res['frei'] == 'Material:\nEin Ball\n' and res['freiRisk'], res['frei'])
    check('Format: ältere Spiele ohne Zeilen weiter nummeriert', res['alt'] == '<ol><li value="1">A</li><li value="2">B</li></ol>', res['alt'])
    check('Format: Personen „8 bis 15“', res['pers'] == {'min': 8, 'max': 15})
    check('Format: Gruppenphasen lesen', res['ph'] == ['rollen', 'abloesung'], res['ph'])
    check('Format: unbekannte Gruppenphase meldet Fehler', any('Gruppenphasen' in f for f in res['phErr']), res['phErr'])
    check('Format: Erlebnispädagogik lesen und schreiben', res['ep']['f'] == [] and res['ep']['ja'] and 'Dauer: -\nErlebnispädagogik: ja\n' in res['ep']['txt'], res['ep'])
    check('Format: ohne Angabe oder „nein“ kein Erlebnispädagogik', not res['epNein'])
    check('Format: unklare Angabe bei Erlebnispädagogik meldet Fehler', any('Erlebnispädagogik' in f for f in res['epErr']), res['epErr'])
    check('Format: Methode lesen und schreiben', res['me']['f'] == [] and res['me']['ja'] and 'Dauer: -\nMethode: ja\n' in res['me']['txt'], res['me'])
    check('Format: ohne Angabe oder „nein“ keine Methode', not res['meNein'])
    check('Format: Mini-Spiel lesen und schreiben', res['mi']['f'] == [] and res['mi']['ja'] and 'Dauer: -\nMini-Spiel: ja\n' in res['mi']['txt'], res['mi'])
    check('Format: ohne Angabe oder „nein“ kein Mini-Spiel', not res['miNein'])
    check('Format: unklare Angabe bei Mini-Spiel meldet Fehler', any('Mini-Spiel' in f for f in res['miErr']), res['miErr'])
    check('Format: Icebreaker lesen und schreiben', res['ice']['f'] == [] and res['ice']['ja'] and 'Mini-Spiel: ja\nIcebreaker: ja\n' in res['ice']['txt'], res['ice'])
    check('Format: ohne Angabe oder „nein“ kein Icebreaker', not res['iceNein'])
    check('Format: unklare Angabe bei Icebreaker meldet Fehler', any('Icebreaker' in f for f in res['iceErr']), res['iceErr'])
    check('Format: Veröffentlicht-Datum lesen und schreiben', res['vd']['f'] == [] and res['vd']['d'] == '2026-11-27' and 'Dauer: -\nVeröffentlicht: 2026-11-27\n\n' in res['vd']['txt'], res['vd'])
    check('Format: ohne Veröffentlicht-Datum kein Feld', not res['vdOhne'])
    check('Format: falsches Veröffentlicht-Datum meldet Fehler', any('Veröffentlicht' in f for f in res['vdErr']), res['vdErr'])
    check('Format: Angelegt-Datum lesen und schreiben', res['ad']['f'] == [] and res['ad']['d'] == '2026-12-01' and 'Dauer: -\nAngelegt: 2026-12-01\n' in res['ad']['txt'], res['ad'])
    check('Format: falsches Angelegt-Datum meldet Fehler', any('Angelegt' in f for f in res['adErr']), res['adErr'])
    check('Format: Rollen-Tabelle', res['palermo'] == {'liste': [], 'tabelle': {'kopf': ['A', 'B'], 'zeilen': [['1', '2']]}}, res['palermo'])
    check('Format: Dateiname aus Namen', res['slug'] == 'aechz-uebung-gross', res['slug'])
    check('Format: Pflichtangaben werden geprüft', res['bad'] >= 5)

def browser_checks(p):
    errs = []
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    ctx = gameshows_an(b.new_context(viewport={'width': 1280, 'height': 800}, accept_downloads=True))
    m = ctx.new_page(); m.on('pageerror', lambda e: errs.append('Moderator: ' + str(e))); m.on('console', (lambda c: errs.append('CSP: ' + c.text) if 'Content Security Policy' in c.text else None))
    store = lambda: m.evaluate("JSON.parse(localStorage.grosserPreis_v1)")
    scores = lambda: [t['score'] for t in store()['teams']]

    print('Startseite & Menüs')
    m.goto(URL); m.wait_for_timeout(400)
    format_checks(m)
    check('Startseite sichtbar', m.locator('#home.show').count() == 1)
    check('Minuspunkte entfernt', m.locator('#sMinus').count() == 0)
    check('Startseite: Kacheln Gameshows und Spielesammlung', m.locator('#home .gcard .wbar').all_inner_texts() == ['Spielesammlung', 'Pädagogik', 'Gameshows'], m.locator('#home .gcard .wbar').all_inner_texts())
    m.click('#gcShows'); m.wait_for_timeout(200)
    check('Gameshows: drei Kacheln', m.locator('#showsScreen.show').count() == 1 and m.locator('#showsScreen .gcard .wbar').all_inner_texts() == ['Der große Preis', 'Eigenes Spiel', 'Countdown'], m.locator('#showsScreen .gcard .wbar').all_inner_texts())
    m.click('#btnShowsBack'); m.wait_for_timeout(150)
    check('Gameshows: zurück zur Startseite', m.locator('#home.show').count() == 1)
    m.click('#gcPaed'); m.wait_for_timeout(200)
    check('Pädagogischer Kram: Seite mit Artikel Gruppenphasen', m.locator('#paedScreen.show').count() == 1 and m.locator('#paedScreen .gcard .wbar').all_inner_texts() == m.evaluate("ARTIKEL.map(a=>a.kachelTitel||a.titel)") and m.locator('#paedScreen .gcard .wbar').first.inner_text() == 'Gruppenphasen', m.locator('#paedScreen .gcard .wbar').all_inner_texts())
    kia = m.evaluate("(ARTIKEL.find(a=>a.kiHinweis)||{}).id||''")
    if kia:
        m.click('#artTiles [data-art="' + kia + '"]'); m.wait_for_timeout(200)
        check('Artikel mit KI-Hinweis zeigt den Hinweis', m.locator('#artScreen.show').count() == 1 and m.locator('#artBody .ki-hinweis').count() == 1)
        m.click('#btnArtBack'); m.wait_for_timeout(150)
    m.click('#artTiles [data-art="vier-ohren"]'); m.wait_for_timeout(200)
    check('Artikel Vier-Ohren-Modell: vier Ebenen', m.locator('#artScreen.show').count() == 1 and m.locator('#artBody .note h3').all_inner_texts() == ['Sachinhalt', 'Selbstoffenbarung', 'Beziehung', 'Appell'], m.locator('#artBody .note h3').all_inner_texts())
    m.click('#artScreen .back-top'); m.wait_for_timeout(150)
    check('Vier-Ohren-Modell: zurück zu Pädagogischer Kram', m.locator('#paedScreen.show').count() == 1)
    ut = m.evaluate("(()=>{for(const a of ARTIKEL)for(const x of a.abschnitte||[])if(x.teile&&x.teile.length)return {a:a.id,x:x.id,n:x.teile.length,l:x.teile.some(t=>[].concat(t.text).some(z=>/^- /.test(z)))};return null})()")
    check('Es gibt einen Artikel mit Unterpunkten', ut is not None)
    if ut:
        m.click('#artTiles [data-art="' + ut['a'] + '"]'); m.wait_for_timeout(200)
        sec = '#art-' + ut['a'] + '-' + ut['x']
        check('Artikel: Unterpunkte als kleine Überschriften', m.locator(sec + ' h4').count() == ut['n'], m.locator(sec + ' h4').all_inner_texts())
        if ut['l']:
            check('Artikel: Zeilen mit „- “ werden Aufzählung', m.locator(sec + ' ul li').count() > 0)
        m.click('#btnArtBack'); m.wait_for_timeout(150)
    m.click('#artTiles [data-art="gruppenphasen"]'); m.wait_for_timeout(200)
    check('Artikel Gruppenphasen: fünf Phasen', m.locator('#artBody .note h3').all_inner_texts() == ['Anfangsphase', 'Rollenfindungsphase', 'Vertrautheitsphase', 'Differenzierungsphase', 'Ablösungsphase'], m.locator('#artBody .note h3').all_inner_texts())
    check('Artikel: zurück zu Pädagogischer Kram', m.inner_text('#btnArtBack') == '← Pädagogik')
    m.click('#btnArtBack'); m.wait_for_timeout(150); m.click('#paedScreen .back-top'); m.wait_for_timeout(150)
    check('Zurück-Knopf oben auf Unterseiten', m.locator('#home.show').count() == 1)
    check('Marke „Manna“ auf der Startseite', m.get_attribute('#homeBrand', 'aria-label') == 'Manna' and m.evaluate("document.querySelector('#homeBrand img').naturalWidth>0") and m.title() == 'Manna')
    m.locator('#gameCount').scroll_into_view_if_needed(); m.wait_for_timeout(1700)
    n_games = m.evaluate('GAMES.length')
    check('Zähler zeigt Anzahl der Spiele', n_games > 0 and m.inner_text('#gameCountNum') == str(n_games) and m.locator('#gameCount.leer').count() == 0, (m.inner_text('#gameCountNum'), n_games))
    # Handy: zählt schon, wenn die Karte erst angeschnitten im Bild ist (keine stehende „0“)
    h = m.context.new_page(); h.set_viewport_size({'width': 390, 'height': 664}); h.goto(URL); h.wait_for_timeout(600)
    h.evaluate("(()=>{const g=document.getElementById('gameCount');let e=g;while(e&&e.scrollHeight<=e.clientHeight+1)e=e.parentElement;const sc=e||document.scrollingElement;sc.scrollTop+=g.getBoundingClientRect().top-(innerHeight-g.offsetHeight*.3);})()")
    h.wait_for_timeout(1700)
    check('Zähler: zählt schon, wenn er angeschnitten im Bild ist', h.inner_text('#gameCountNum') == str(n_games), h.inner_text('#gameCountNum'))
    lz = h.evaluate("(()=>{const l=document.querySelector('.gcount-label'),r=document.createRange();r.selectNodeContents(l);const z=[...r.getClientRects()];const zeilen={};z.forEach(x=>{const k=Math.round(x.top);zeilen[k]=(zeilen[k]||0)+x.width;});return Object.values(zeilen);})()")
    check('Zähler: Unterzeile bricht ausgewogen um (kein einzelnes Wort allein)', len(lz) == 1 or min(lz) > 0.45 * max(lz), lz)
    h.close()
    m.evaluate('scrollTo(0,0)')
    heads = m.locator('#home .hblock h2').all_inner_texts()
    check('Bereiche auf der Startseite', heads == ['Was wollen wir?'] and m.locator('#needTitle, .perks').count() == 0, heads)
    intro = m.inner_text('#homeIntro') if m.locator('#homeIntro').count() else ''
    check('Kurze Erklärung unter dem Titel', m.locator('#homeBrand + #homeIntro + .gamegrid').count() == 1 and 'Jugendarbeit' in intro, intro)
    m.click('#lnkVision'); m.wait_for_timeout(900)
    check('Link springt zur Vision', m.evaluate("(()=>{const r=document.querySelector('#vision').getBoundingClientRect();return r.top<innerHeight&&r.bottom>0})()") and '#' not in m.url)
    m.evaluate('scrollTo(0,0)')
    check('Startseite verlinkt Impressum und Datenschutz', m.get_attribute('#lnkLegal', 'href') == 'rechtliches.html')
    check('Laptop/PC: Beamer-Spiele nicht gesperrt', not m.evaluate('isHandyOderTablet()'))
    m.click('#homeVer'); m.wait_for_timeout(200)
    check('Changelog öffnet', m.locator('#clDialog.show').count() == 1)
    check('Changelog ohne Datum', not re.search(r'\d{1,2}\.\d{1,2}\.\d{4}', m.inner_text('#clBody')))
    m.click('#clX')
    go(m, '#gcPreis'); m.wait_for_timeout(200)
    labels = m.locator('#gmList .mbtn').all_inner_texts()
    check('Spielmenü-Einträge', labels == ['Neues Spiel mit aktuellem Spielbrett', 'Neues Spiel mit leerem Spielbrett', 'Vorlagen', 'Erklärung', 'Einstellungen'], labels)
    m.locator('.mbtn', has_text='Erklärung').click(); m.wait_for_timeout(200)
    check('Erklärung öffnet', m.locator('#helpScreen.show').count() == 1 and 'Sonderregeln' in m.inner_text('#helpScreen'))
    m.click('#btnHelpBack')
    m.locator('.mbtn', has_text='Vorlagen').click(); m.wait_for_timeout(200)
    names = [n.strip() for n in m.locator('#tplList .trow .mbtn').all_inner_texts()]
    check('drei Standard-Vorlagen', names == ['Gemischtes Quiz', 'Bibel-Quiz', 'Weihnachtsquiz'], names)
    check('Teilen-Tipp bei Vorlagen', 'Tipp:' in m.inner_text('#tplList'))
    m.click('#btnTplBack')

    print('Spielesammlung')
    m.click('#btnGmBack'); m.click('#btnShowsBack'); m.click('#gcColl'); m.wait_for_timeout(200)
    check('Spielesammlung öffnet', m.locator('#collScreen.show').count() == 1)
    check('Dauer mit Minuten', m.evaluate("['10','10-15','10-','ca. 10 Minuten'].map(d=>dauerText({dauer:d}))") == ['10 Minuten', '10–15 Minuten', 'ab 10 Minuten', 'ca. 10 Minuten'], m.evaluate("['10','10-15','10-','ca. 10 Minuten'].map(d=>dauerText({dauer:d}))"))
    check('kein Knopf „Spiel erstellen“', m.locator('#btnGameNew').count() == 0 and m.locator('#geScreen').count() == 0)
    check('Filtergruppen', m.locator('.flabel').all_inner_texts() == ['Alter', 'Personen', 'Schnellauswahl', 'Gruppenphase', 'Ort', 'Material'], m.locator('.flabel').all_inner_texts())
    check('Schnellauswahl: vier Knöpfe', m.locator('.f-schnell .fchip').all_inner_texts() == ['Icebreaker', 'Erlebnispädagogik', 'Mini-Spiele in Teams', 'Favoriten'], m.locator('.f-schnell .fchip').all_inner_texts())
    check('Weitere Filter: eingeklappt', m.locator('#filterMehr').is_hidden() and m.get_attribute('#btnFilterMehr', 'aria-expanded') == 'false' and m.inner_text('#btnFilterMehr') == 'Weitere Filter', m.inner_text('#btnFilterMehr'))
    m.click('#btnFilterMehr'); m.wait_for_timeout(80)
    check('Weitere Filter: aufklappen', m.locator('#filterMehr').is_visible() and m.get_attribute('#btnFilterMehr', 'aria-expanded') == 'true')
    m.locator('.f-schnell .fchip[data-f=erlebnis]').click(); m.wait_for_timeout(80)
    check('Filter Erlebnispädagogik: nur passende Spiele', m.locator('.game-row .gname').all_inner_texts() == ['Nachts in Palermo'], m.locator('.game-row .gname').all_inner_texts())
    check('Spielübersicht: Label Erlebnispädagogik', m.locator('.game-row .gtag-ep').count() == 1 and m.inner_text('.game-row .gtag-ep') == 'Erlebnispädagogik')
    m.click('#btnFilterReset'); m.wait_for_timeout(80)
    m.evaluate("GAMES.find(g=>g.id==='zeitungsschlagen').mini=true;renderColl()")
    m.locator('.f-schnell .fchip[data-f=mini]').click(); m.wait_for_timeout(80)
    check('Filter Mini-Spiele in Teams: nur Mini-Spiele', m.locator('.game-row .gname').all_inner_texts() == ['Zeitungsschlagen'], m.locator('.game-row .gname').all_inner_texts())
    check('Filter Mini-Spiele in Teams: bleibt gespeichert', m.evaluate("JSON.parse(localStorage.getItem('grosserPreis_filter')).mini") == ['nur'])
    m.locator('.f-schnell .fchip[data-f=erlebnis]').click(); m.wait_for_timeout(80)
    check('Filter Mini-Spiele + Erlebnispädagogik: beides muss passen', m.locator('.game-row .gname').count() == 0)
    m.click('#btnFilterReset'); m.evaluate("delete GAMES.find(g=>g.id==='zeitungsschlagen').mini;renderColl()"); m.wait_for_timeout(80)
    m.evaluate("GAMES.find(g=>g.id==='simon-says').ice=true;renderColl()")
    m.locator('.f-schnell .fchip[data-f=ice]').click(); m.wait_for_timeout(80)
    check('Filter Icebreaker: nur Icebreaker', m.locator('.game-row .gname').all_inner_texts() == ['Simon Says'], m.locator('.game-row .gname').all_inner_texts())
    check('Filter Icebreaker: bleibt gespeichert', m.evaluate("JSON.parse(localStorage.getItem('grosserPreis_filter')).ice") == ['nur'])
    check('Filter Icebreaker: Knopf gedrückt', m.get_attribute('.f-schnell .fchip[data-f=ice]', 'aria-pressed') == 'true')
    m.locator('.f-schnell .fchip[data-f=ice]').click(); m.wait_for_timeout(80)
    check('Filter Icebreaker: zweiter Klick nimmt ihn heraus', m.locator('.game-row .gname').count() == 3 and m.evaluate("JSON.parse(localStorage.getItem('grosserPreis_filter')).ice") == [])
    m.evaluate("delete GAMES.find(g=>g.id==='simon-says').ice;renderColl()"); m.wait_for_timeout(80)
    check('Label Erlebnispädagogik nur bei passenden Spielen', m.locator('.game-row .gtag-ep').count() == 1)
    check('Gruppenphasen-Filter mit kurzen Namen', m.locator('.f-phase .fchip').all_inner_texts() == ['Anfang', 'Rollenfindung', 'Vertrautheit', 'Differenzierung', 'Ablösung'], m.locator('.f-phase .fchip').all_inner_texts())
    m.locator('.f-phase .fchip', has_text='Rollenfindung').click(); m.wait_for_timeout(80)
    check('Filter Rollenfindung: nur Spiele mit dieser Phase', m.locator('.game-row .gname').all_inner_texts() == ['Simon Says'], m.locator('.game-row .gname').all_inner_texts())
    check('Weitere Filter: zeigt die Zahl aktiver Filter', m.inner_text('#btnFilterMehr') == 'Weitere Filter ausblenden (1 aktiv)', m.inner_text('#btnFilterMehr'))
    m.click('#btnFilterMehr'); m.wait_for_timeout(80)
    check('Weitere Filter: eingeklappt bleibt der Filter aktiv', m.locator('#filterMehr').is_hidden() and m.inner_text('#btnFilterMehr') == 'Weitere Filter (1 aktiv)' and m.locator('.game-row .gname').all_inner_texts() == ['Simon Says'], m.inner_text('#btnFilterMehr'))
    m.click('#btnFilterMehr'); m.wait_for_timeout(80)
    m.locator('.f-phase .fchip', has_text='Anfang').click(); m.wait_for_timeout(80)
    check('Zwei Phasen: Spiele, die zu einer davon passen', m.locator('.game-row .gname').all_inner_texts() == ['Simon Says', 'Zeitungsschlagen'], m.locator('.game-row .gname').all_inner_texts())
    m.click('#btnFilterReset'); m.wait_for_timeout(80)
    box = m.evaluate("(()=>{const o=document.querySelector('.f-ort').getBoundingClientRect(),t=document.querySelector('.f-material').getBoundingClientRect();return [Math.round(o.top),Math.round(t.top)]})()")
    check('PC: Ort und Material teilen sich eine Zeile', abs(box[0] - box[1]) <= 8, box)
    check('Personen-Filter 3–9, 10–19, 20–39, 40+', m.locator('.fgroup').nth(1).locator('.fchip').all_inner_texts() == ['3–9', '10–19', '20–39', '40 und mehr'])
    rows = m.locator('.game-row .gname').all_inner_texts()
    check('Spiele gelistet', rows == ['Nachts in Palermo', 'Simon Says', 'Zeitungsschlagen'], rows)
    m.locator('.fchip', has_text='40 und mehr').click()
    check('Filter 40+: nur Simon Says', m.locator('.game-row .gname').all_inner_texts() == ['Simon Says'])
    m.click('#btnFilterReset'); m.locator('.fchip', has_text='Ohne Material').click()
    check('Filter „Ohne Material“: nur Simon Says', m.locator('.game-row .gname').all_inner_texts() == ['Simon Says'])
    m.click('#btnFilterReset'); m.locator('.fchip', has_text='Kinder (6–12)').click()
    check('Kein Treffer: Hinweis statt Liste', m.locator('.game-row').count() == m.evaluate("GAMES.filter(g=>g.alter.includes('kinder')).length") and (m.locator('.game-row').count() > 0 or m.locator('.games-empty').count() == 1))
    m.click('#btnFilterReset'); m.locator('.fchip', has_text='Erwachsene').click()
    check('Filter Erwachsene: nur Palermo', m.locator('.game-row .gname').all_inner_texts() == ['Nachts in Palermo'])
    m.click('#btnFilterReset')
    for chip in ['Jugendliche (13–17)', '10–19', 'Drinnen', 'Mit Material']: m.locator('.fchip', has_text=chip).click()
    check('Kombinierte Filter finden beide', m.locator('.game-row').count() == 2)
    m.reload(); m.wait_for_timeout(400); m.click('#gcColl'); m.wait_for_timeout(200)
    check('Filter bleiben gespeichert', m.locator('.fchip.on').count() == 4)
    m.click('#btnFilterReset')
    m.locator('.game-row', has_text='Zeitungsschlagen').click(); m.wait_for_timeout(300)
    sheet = m.inner_text('#gameSheet')
    check('Spiel-Detailseite', m.locator('#gameScreen.show').count() == 1 and 'So geht' in sheet)
    steps = m.locator('#gameScreen .game-notes ol li').all_inner_texts()
    check('Detailseite: Schritte ohne doppelte Nummern', len(steps) > 0 and not any(re.match(r'\d+[.)] ', x) for x in steps), steps[:2])
    check('Bereich „Gefahren und Risiken“', m.locator('.note.risk').count() == 1 and 'Oberschenkel' in m.inner_text('.note.risk'))
    check('Detailseite: „Pädagogische Gedanken“ und „Fragen zum Nachgespräch“', m.locator('#gameSheet .note.paed').count() == 2 and 'Aufmerksamkeit' in m.inner_text('#gameSheet') and 'spannendsten' in m.inner_text('#gameSheet'))
    check('Detailseite: Gruppenphasen eingeklappt mit Anzahl', m.inner_text('#btnPhasen') == 'Passende Gruppenphasen (2)' and m.locator('#gpListe').is_hidden() and m.get_attribute('#btnPhasen', 'aria-expanded') == 'false')
    check('Detailseite: ohne Icebreaker kein Schild', m.locator('#btnIce').count() == 0)
    m.click('#btnPhasen'); m.wait_for_timeout(100)
    check('Detailseite: Klick zeigt die passenden Gruppenphasen', m.locator('#gpListe').is_visible() and m.locator('#gpListe .phase-chip').all_inner_texts() == ['Anfangsphase', 'Vertrautheitsphase'] and m.get_attribute('#btnPhasen', 'aria-expanded') == 'true', m.locator('#gpListe .phase-chip').all_inner_texts())
    m.click('#btnPhasen'); m.wait_for_timeout(100)
    check('Detailseite: zweiter Klick klappt die Gruppenphasen wieder ein', m.locator('#gpListe').is_hidden())
    m.click('#btnPhasen'); m.wait_for_timeout(100)
    m.locator('#gameSheet .phase-chip', has_text='Vertrautheitsphase').click(); m.wait_for_timeout(500)
    check('Gruppenphase führt zum Artikel', m.locator('#artScreen.show').count() == 1 and m.evaluate("(()=>{const r=document.querySelector('#art-gruppenphasen-vertraut').getBoundingClientRect();return r.top>=0&&r.top<innerHeight})()"))
    check('Artikel: zurück zum Spiel', m.inner_text('#btnArtBack') == '← Zurück zum Spiel' and m.inner_text('#artScreen .back-top') == '← Zurück zum Spiel')
    m.click('#artScreen .back-top'); m.wait_for_timeout(200)
    check('Zurück-Knopf oben führt zurück zum Spiel', m.locator('#gameScreen.show').count() == 1)
    m.click('#btnGameBack'); m.locator('.game-row', has_text='Simon Says').click(); m.wait_for_timeout(300)
    check('Alle fünf Phasen: ein Schild „Alle Gruppenphasen“, nichts zum Aufklappen', m.locator('#gameSheet .phase-chip').all_inner_texts() == ['Alle Gruppenphasen'] and m.locator('#btnPhasen').count() == 0, m.locator('#gameSheet .phase-chip').all_inner_texts())
    m.evaluate("GAMES.find(g=>g.id==='simon-says').ice=true;openGame('simon-says')"); m.wait_for_timeout(100)
    check('Detailseite: Schild Icebreaker vor den Gruppenphasen', m.locator('#gameSheet .phase-chip').all_inner_texts() == ['Icebreaker', 'Alle Gruppenphasen'], m.locator('#gameSheet .phase-chip').all_inner_texts())
    m.evaluate("document.querySelector('#collSearch').value='zeitung';collQuery='zeitung';filter.ort=['drinnen']")
    m.click('#btnIce'); m.wait_for_timeout(200)
    check('Schild Icebreaker: Spielesammlung nur mit Icebreakern', m.locator('#collScreen.show').count() == 1 and m.locator('.game-row .gname').all_inner_texts() == ['Simon Says'] and m.get_attribute('.f-schnell .fchip[data-f=ice]', 'aria-pressed') == 'true' and m.input_value('#collSearch') == '' and m.locator('.fchip.on').count() == 1, m.locator('.game-row .gname').all_inner_texts())
    m.evaluate("delete GAMES.find(g=>g.id==='simon-says').ice"); m.click('#btnFilterReset'); m.wait_for_timeout(100)
    m.locator('.game-row', has_text='Simon Says').click(); m.wait_for_timeout(300)
    m.click('#btnGameBack'); m.locator('.game-row', has_text='Zeitungsschlagen').click(); m.wait_for_timeout(300)
    m.click('#btnGameBack'); m.locator('.game-row', has_text='Palermo').click(); m.wait_for_timeout(300)
    check('Palermo: Rollen mit Verteilungstabelle', m.locator('.role-table tbody tr').count() == 4 and 'Kommissar' in m.inner_text('#gameSheet'))
    check('Detailseite: Schild Erlebnispädagogik', m.locator('#gameSheet .ep-chip').all_inner_texts() == ['Erlebnispädagogik'], m.locator('#gameSheet .phase-chip').all_inner_texts())
    m.click('#gameSheet .ep-chip'); m.wait_for_timeout(300)
    if m.evaluate("ARTIKEL.some(a=>a.id==='erlebnispaedagogik')"):
        check('Schild Erlebnispädagogik führt zum Artikel', m.locator('#artScreen.show').count() == 1 and m.locator('#artBody h3, #artBody p').count() > 0 and m.inner_text('#btnArtBack') == '← Zurück zum Spiel')
        m.click('#btnArtBack'); m.wait_for_timeout(200)
    else:
        check('Artikel Erlebnispädagogik versteckt: Schild ist kein Link', m.locator('#gameSheet #btnEp').count() == 0 and m.locator('#gameScreen.show').count() == 1)
    check('Spiel zeigt „Auch bekannt als“ unter dem Titel', m.evaluate("(()=>{openGame('nachts-in-palermo');const a=document.querySelector('#gameSheet .game-aka');return a&&a.textContent})()") == 'Auch bekannt als: Werwolf, Mafia')
    check('Vom Artikel zurück zu Palermo', m.locator('#gameScreen.show').count() == 1 and 'Kommissar' in m.inner_text('#gameSheet'))
    check('Ohne Erlebnispädagogik kein Schild', m.evaluate("(()=>{openGame('simon-says');return document.querySelectorAll('#gameSheet .ep-chip').length})()") == 0)
    m.click('#btnGameBack'); m.wait_for_timeout(200)

    print('Suche')
    def suche(q):
        m.fill('#collSearch', q); m.wait_for_timeout(250)   # die Suche wartet 120 ms, bis man aufhört zu tippen
        return m.locator('.game-row .gname').all_inner_texts()
    check('Suche: Feld vorhanden, Filter bleiben', m.locator('#collSearch').count() == 1 and m.locator('#filters .fchip').count() > 5)
    r = [suche('zeitung'), suche('Zeitung schlagen'), suche('simon-says')]
    check('Suche: Name, getrennt geschrieben, mit Bindestrich', r == [['Zeitungsschlagen']] * 2 + [['Simon Says']], r)
    check('Suche: Umlaute egal (ae, ö, o)', suche('Muelleimer') == ['Zeitungsschlagen'] and suche('Mulleimer') == ['Zeitungsschlagen'])
    check('Suche: Tippfehler findet ähnliche Spiele', suche('Palermmo') == ['Nachts in Palermo'] and 'ähnlich' in m.inner_text('#collCount'))
    r = suche('Klebeband')
    check('Suche: im Material gefunden, Fundstelle angezeigt und markiert', r == ['Zeitungsschlagen'] and 'Gefunden in Material' in m.inner_text('.gfund') and m.locator('.gfund mark').count() >= 1, m.locator('.gfund').all_inner_texts())
    r = suche('Nachts')
    check('Suche: Treffer im Namen stehen oben', r and r[0] == 'Nachts in Palermo' and m.locator('.game-row').first.locator('mark').count() >= 1, r)
    r = suche('Werwolf')
    check('Suche: findet Spiele unter anderen Namen („Auch bekannt als“)', r == ['Nachts in Palermo'] and 'Auch bekannt als' in m.inner_text('.gfund'), (r, m.locator('.gfund').all_inner_texts()))
    check('Suche: mehrere Wörter müssen alle passen', suche('Zeitung Mafia') == [])
    check('Suche: kein Treffer mit Hinweis', suche('xyzzy') == [] and 'Kein Spiel gefunden' in m.inner_text('#gameList'))
    m.keyboard.press('Escape'); m.wait_for_timeout(80)
    check('Suche: Esc leert das Feld und bleibt in der Spielesammlung', m.locator('#collScreen.show').count() == 1 and m.input_value('#collSearch') == '' and m.locator('.game-row').count() == len(m.evaluate('GAMES')))
    m.locator('.fchip', has_text='Ohne Material').click(); m.wait_for_timeout(80)
    suche('Mafia')
    check('Suche: von Filtern versteckte Treffer werden angeboten', m.locator('.games-hidden').count() == 1 and '1 weiterer Treffer' in m.inner_text('.games-hidden'), m.inner_text('#gameList'))
    m.locator('.games-hidden button').click(); m.wait_for_timeout(80)
    check('Suche: Filter zurücksetzen zeigt den Treffer', m.locator('.game-row .gname').all_inner_texts() == ['Nachts in Palermo'])
    m.click('#collSearchClear'); m.wait_for_timeout(80)
    check('Suche: ×-Knopf leert und behält den Fokus', m.input_value('#collSearch') == '' and m.evaluate("document.activeElement.id") == 'collSearch')
    m.evaluate("document.activeElement.blur()"); m.keyboard.press('/'); m.wait_for_timeout(50)
    check('Suche: „/“ springt ins Suchfeld', m.evaluate("document.activeElement.id") == 'collSearch' and m.input_value('#collSearch') == '')
    m.evaluate("document.activeElement.blur()")

    print('Favoriten, Zufall, Speicher')
    m.locator('.game-row', has_text='Palermo').click(); m.wait_for_timeout(300)
    check('Detailseite: Knopf „Favorit“ als Herz', m.locator('#btnFav .herz-ico').count() == 1 and m.inner_text('#btnFav').strip() == '' and m.get_attribute('#btnFav', 'aria-label') == 'Favorit' and m.get_attribute('#btnFav', 'aria-pressed') == 'false')
    check('Detailseite: „Gefällt mir“ nur als Daumen', m.locator('#btnDaumen .daumen-ico').count() == 1 and m.locator('#btnDaumen span').count() == 0 and m.get_attribute('#btnDaumen', 'aria-label') == 'Gefällt mir')
    m.click('#btnFav')
    check('Favorit: Knopf zeigt gemerkt (Farbe, aria-pressed)', m.locator('#btnFav.on').count() == 1 and m.get_attribute('#btnFav', 'aria-pressed') == 'true')
    m.click('#btnGameBack'); m.wait_for_timeout(200)
    check('Liste: Stern beim Favoriten', m.locator('.game-row', has_text='Palermo').locator('.gfav').count() == 1 and m.locator('.gfav').count() == 1)
    m.locator('.f-schnell .fchip[data-f=fav]').click(); m.wait_for_timeout(150)
    check('Filter „Nur Favoriten“', m.locator('.game-row .gname').all_inner_texts() == ['★ Nachts in Palermo'], m.locator('.game-row .gname').all_inner_texts())
    m.reload(); m.wait_for_timeout(400); m.click('#gcColl'); m.wait_for_timeout(200)
    check('Favoriten bleiben gespeichert', m.locator('.game-row').count() == 1 and m.locator('.gfav').count() == 1)
    m.click('#btnRandom'); m.wait_for_timeout(300)
    check('Zufälliges Spiel öffnet ein passendes Spiel', m.locator('#gameScreen.show').count() == 1 and 'Mafia' in m.inner_text('#gameSheet .game-lead'))
    m.click('#btnFav'); m.click('#btnGameBack'); m.wait_for_timeout(200)
    check('Kein Treffer: kein Zufallsknopf', m.locator('.game-row').count() == 0 and not m.locator('#btnRandom').is_visible())
    m.click('#btnFilterReset'); m.wait_for_timeout(150)
    check('Zufallsknopf bei Treffern sichtbar', m.locator('#btnRandom').is_visible())
    seen = set()
    for _ in range(12):
        m.click('#btnRandom'); m.wait_for_timeout(120); seen.add(m.inner_text('#gameTitle')); m.click('#btnGameBack'); m.wait_for_timeout(80)
    check('Zufall wählt verschiedene Spiele', len(seen) >= 2, seen)
    check('Dauerhafter Speicher wird angefragt', m.evaluate("typeof askPersist==='function'") and 'askPersist' in open(os.path.join(ROOT, 'js/sammlung.js'), encoding='utf-8').read())

    print('Spielesammlung ohne App-Update')
    d = json.loads(FIXTURE['json']); orig = FIXTURE['json']
    d['spiele'].append(dict(d['spiele'][0], id='neues-testspiel', name='Neues Testspiel'))
    # Der Service Worker läuft sonst nur unter https (GitHub Pages), hier für den Test von Hand starten
    m.click('#btnCollBack')
    m.evaluate("navigator.serviceWorker.register('sw.js').then(()=>navigator.serviceWorker.ready)"); m.reload(); m.wait_for_timeout(800)
    check('Service Worker aktiv', m.evaluate("!!navigator.serviceWorker.controller"))
    m.click('#gcColl'); m.wait_for_timeout(300); m.click('#btnCollBack')
    FIXTURE['json'] = json.dumps(d).encode()
    m.reload(); m.wait_for_timeout(800); m.click('#gcColl'); m.wait_for_timeout(300)
    check('neues Spiel erscheint ohne neue Version', 'Neues Testspiel' in m.locator('.game-row .gname').all_inner_texts(), m.locator('.game-row .gname').all_inner_texts())
    d2 = json.loads(FIXTURE['json']); d2['spiele'].append(dict(d2['spiele'][0], id='noch-ein-spiel', name='Noch ein Spiel'))
    FIXTURE['json'] = json.dumps(d2).encode()
    m.click('#btnCollBack'); m.wait_for_timeout(150); m.click('#gcColl'); m.wait_for_timeout(500)
    check('neues Spiel erscheint beim Öffnen der Sammlung, ohne Neuladen', 'Noch ein Spiel' in m.locator('.game-row .gname').all_inner_texts())
    check('Spiele für offline zwischengespeichert', m.evaluate("caches.open('manna-spiele').then(c=>c.match('spiele/alle.json')).then(r=>r?r.json():null).then(j=>!!j&&j.spiele.some(g=>g.name==='Neues Testspiel'))"))
    FIXTURE['json'] = orig
    # Artikel: im Editor geändert, kommen ohne neue Version an (gespeicherte Fassung sofort, frische im Hintergrund)
    alt_art = open(os.path.join(ROOT, 'js', 'artikel.js'), encoding='utf-8').read()
    FIXTURE['artikel'] = alt_art.replace('"kachel": "Die klassischen Gruppenphasen.', '"kachel": "NEU IM EDITOR Die klassischen Gruppenphasen.').encode()
    m.reload(); m.wait_for_timeout(800)   # beim Öffnen holt der Service Worker die frische Fassung im Hintergrund
    # Neu öffnen (neuer Tab): Beim Neuladen im selben Tab nimmt Chromium das Skript teils aus dem eigenen Speicher
    n2 = ctx.new_page(); n2.goto(URL); n2.wait_for_timeout(800)
    check('Artikel: geänderter Artikel erscheint beim nächsten Öffnen ohne neue Version', 'NEU IM EDITOR' in n2.evaluate("ARTIKEL[0].kachel"), n2.evaluate("ARTIKEL[0].kachel"))
    n2.close(); FIXTURE['artikel'] = None
    n2 = ctx.new_page(); n2.goto(URL); n2.wait_for_timeout(600); n2.close()
    ed = ctx.new_page(); ed.goto(EDITOR); ed.wait_for_timeout(400)
    check('Editor öffnet trotz Service Worker (nicht die App)', ed.title() == 'Manna Editor', ed.title())
    check('Editor lädt das aktuelle Spieleformat (nicht aus dem Offline-Speicher)', ed.evaluate("typeof MannaSpiel.zeilenVon") == 'function'); ed.close()
    lg = ctx.new_page(); lg.goto(URL.replace('index.html', '') + 'rechtliches.html'); lg.wait_for_timeout(400)
    check('Rechtliches öffnet trotz Service Worker (nicht die App)', lg.locator('#impressum').count() == 1, lg.title()); lg.close()
    ctx.set_offline(True)
    lg = ctx.new_page()
    try:
        lg.goto(URL.replace('index.html', '') + 'rechtliches.html'); lg.wait_for_timeout(400)
        check('Rechtliches auch offline', lg.locator('#datenschutz').count() == 1)
    except Exception as e:
        check('Rechtliches auch offline', False, str(e)[:80])
    lg.close(); ctx.set_offline(False)
    m.evaluate("navigator.serviceWorker.getRegistrations().then(rs=>Promise.all(rs.map(r=>r.unregister())))"); m.reload(); m.wait_for_timeout(600)
    m.click('#gcColl'); m.wait_for_timeout(300)
    m.click('#btnCollBack'); m.wait_for_timeout(200)
    # Gameshows sind ausgeblendet: Diese Prüfungen laufen nur mit --gameshows (z. B. wenn die Gameshows wieder eingeschaltet werden).
    if GAMESHOW_TESTS:
        go(m, '#gcPreis'); m.wait_for_timeout(200)

        print('Spielablauf')
        m.locator('.mbtn', has_text='aktuellem Spielbrett').click(); m.wait_for_timeout(300)
        if m.locator('#dialog.show').count(): m.click('#dYes')
        check('Spielbrett mit 25 Feldern', m.locator('.tile').count() == 25)
        m.locator('.tile').nth(0).click(); m.wait_for_timeout(400)
        check('Lösung zunächst verdeckt', not m.locator('#qAnswer').is_visible())
        m.click('#btnShowAnswer'); check('Lösung zeigen', m.locator('#qAnswer').is_visible())
        m.click('#btnOk'); m.wait_for_timeout(300)
        check('Punkte für Gruppe A', scores()[:2] == [10, 0], scores())
        # Multiple Choice (Allgemeinwissen 20 -> Feld 5), Gruppe B am Zug
        m.locator('.tile').nth(5).click(); m.wait_for_timeout(400)
        m.locator('.mcopt').nth(1).click(); m.locator('.mcopt').nth(0).click()
        check('MC: genau eine Antwort eingeloggt', m.locator('.mcopt.locked').count() == 1)
        check('MC: Auslosen erst nach falscher Antwort', not m.locator('#btnSecond').is_visible())
        m.click('#btnShowAnswer'); m.wait_for_timeout(1700)
        check('MC: falsch, richtige Antwort bleibt verdeckt', m.locator('.mcopt.wrong').count() == 1 and m.locator('.mcopt.right').count() == 0 and m.locator('#btnSecond').is_visible())
        m.evaluate('window.__r=Math.random;Math.random=()=>0.99')   # Auslosen vorhersagbar machen: letzte andere Gruppe
        m.click('#btnSecond'); m.wait_for_timeout(200)
        drawn = m.evaluate("S.teams.find(t=>t.id===cur.second).name")
        m.evaluate('Math.random=window.__r')
        check('MC: andere Gruppe ausgelost', drawn and drawn != 'Gruppe B' and drawn in m.inner_text('#qTurn'), drawn)
        m.evaluate("document.querySelectorAll('#qExtra .mcopt')[0].click()")
        check('MC: falsche Antwort nicht noch einmal wählbar', m.locator('.mcopt.locked').count() == 0)
        m.locator('.mcopt').nth(1).click(); m.click('#btnShowAnswer'); m.wait_for_timeout(1700)
        check('MC: zweite Chance richtig aufgedeckt', m.locator('.mcopt.right').count() == 1)
        before = scores()
        m.click('#btnOk'); m.wait_for_timeout(300)
        gained = [b - a for a, b in zip(before, scores())]
        check('MC: halbe Punktzahl für ausgeloste Gruppe', sorted(gained, reverse=True)[:2] == [10, 0] and gained.count(10) == 1, gained)
        # Schätzfrage (Schätzen 10 -> Feld 3)
        m.locator('.tile').nth(3).click(); m.wait_for_timeout(400)
        ins = m.locator('.estrow input'); ins.nth(0).fill('1.500'); ins.nth(1).fill('1440')
        m.click('#btnOk'); m.wait_for_timeout(300)
        check('Schätzfrage: nächster Wert markiert', m.locator('.estrow.sel').count() == 1 and 'Gruppe B' in m.inner_text('.estrow.sel'))
        m.click('#btnOk'); m.wait_for_timeout(300)
        check('Schätzfrage: Punkte vergeben', scores()[1] == 10, scores())
        # Rückgängig
        m.click('#btnUndo'); m.click('#dYes'); m.wait_for_timeout(300)
        check('Rückgängig', scores()[1] == 0, scores())

        print('Zuschaueransicht & ACTION')
        m.click('#btnSettings'); m.wait_for_timeout(200)
        m.locator('.item').nth(4).locator('.seg button.action').click()   # Allgemeinwissen 100
        m.locator('.item').nth(4).locator('.tx').fill('Alle Gruppen: lautester Jubel!')
        m.click('#btnBack'); m.wait_for_timeout(300)
        with m.expect_popup() as pi: m.click('#btnViewer')
        v = pi.value; v.on('pageerror', lambda e: errs.append('Zuschauer: ' + str(e))); v.on('console', (lambda c: errs.append('CSP: ' + c.text) if 'Content Security Policy' in c.text else None)); v.wait_for_timeout(1300)
        check('Zuschaueransicht verbunden', m.evaluate("document.body.classList.contains('mod')"))
        m.locator('.tile').nth(20).click(); m.wait_for_timeout(500)
        check('ACTION-Animation auf beiden Bildschirmen', m.locator('#actionFx.show').count() == 1 and v.locator('#actionFx.show').count() == 1)
        m.wait_for_timeout(1700)
        check('Beamer zeigt Frage nach Animation', v.locator('#qOverlay.show').count() == 1)
        turn_name = m.evaluate("S.teams[S.turn].name"); before = scores()
        m.locator('#halfPick .chip', has_text=turn_name).click(); m.click('#btnOk'); m.wait_for_timeout(500)
        check('ACTION: ziehende Gruppe bekommt doppelte Punkte', max(b - a for a, b in zip(before, scores())) == 200, [b - a for a, b in zip(before, scores())])
        check('Ergebnis-Animation auf beiden Bildschirmen', m.locator('#doneFx.show').count() == 1 and v.locator('#doneFx.show').count() == 1)
        m.wait_for_timeout(2800)
        m.locator('.tile').nth(1).click(); m.wait_for_timeout(400)
        check('Moderator sieht Lösung vorab', m.locator('#qAnswer').is_visible())
        check('Beamer sieht Lösung nicht', not v.locator('#qAnswer').is_visible())
        m.click('#btnShowAnswer'); m.wait_for_timeout(300)
        check('Beamer sieht Lösung nach Freigabe', v.locator('#qAnswer').is_visible())
        check('Frage: Auslosen sofort möglich', m.locator('#btnSecond').is_visible())
        m.click('#btnSecond'); m.wait_for_timeout(400)
        sec = m.evaluate("S.teams.find(t=>t.id===cur.second).name"); turn_now = m.evaluate("S.teams[S.turn].name")
        check('Frage: andere Gruppe ausgelost, auf beiden Bildschirmen', sec != turn_now and sec in m.inner_text('#qTurn') and sec in v.inner_text('#qTurn') and not m.locator('#btnSecond').is_visible(), (sec, turn_now))
        half_txt = m.inner_text('#btnOk')
        check('Frage: Geschafft-Knopf für die halbe Punktzahl', sec in half_txt and '+' in half_txt, half_txt)
        m.click('#qX'); m.wait_for_timeout(200)

        print('Siegerehrung')
        m.click('#btnFinish'); m.click('#dYes'); m.wait_for_timeout(500)
        check('Moderator: nur Knopf', m.locator('#endScreen.mod-only').count() == 1 and not m.locator('#ceremony').is_visible())
        v.wait_for_timeout(6000)
        check('Beamer: Sieger enthüllt', v.locator('#endTitle.on').count() == 1)
        m.click('#btnEndMenu'); m.wait_for_timeout(600)
        check('zurück zu den Gameshows', m.locator('#showsScreen.show').count() == 1)
        check('Beamer wieder im Startbild', v.locator('#vSplash.show').count() == 1)

        print('Countdown')
        go(m, '#gcTimer'); m.wait_for_timeout(400)
        check('Countdown öffnet', m.locator('#timerScreen.show').count() == 1)
        check('Zuschauer: nur Hintergrund', v.locator('#vTimer.show').count() == 1 and v.inner_text('#vtmStage').strip() == '')
        m.locator('#tmPresets .fchip', has_text='30 Sek').click()
        for _ in range(5): m.click('.tm-step button[data-d="-5"]')
        check('Zeit einstellen (0:05)', m.inner_text('#tmMin') == '0' and m.inner_text('#tmSec') == '05')
        m.click('#tmStart'); m.wait_for_timeout(1300)
        check('Zuschauer sieht laufenden Countdown', re.fullmatch(r'0:0[34]', v.inner_text('#vtmStage').strip()) is not None, v.inner_text('#vtmStage'))
        m.click('#tmPause'); t1 = v.inner_text('#vtmStage'); m.wait_for_timeout(1200)
        check('Pause hält die Zeit an', v.inner_text('#vtmStage') == t1)
        m.click('#tmPause'); m.wait_for_timeout(4500)
        check('„Zeit vorbei!“ beim Zuschauer', v.get_attribute('#vtmStage .ransom, #vtmStage [aria-label]', 'aria-label') == 'Zeit vorbei!' or 'Zeit vorbei' in (v.inner_text('#vtmStage') or '').replace('\n', ''))
        m.wait_for_timeout(4500)
        check('danach wieder nur Hintergrund', v.inner_text('#vtmStage').strip() == '')
        check('Moderator zeigt wieder eingestellte Zeit', '0:05' in m.inner_text('#tmStage'))
        m.click('#btnTimerBack'); m.wait_for_timeout(400)
        check('zurück zu den Gameshows, Beamer im Startbild', m.locator('#showsScreen.show').count() == 1 and v.locator('#vSplash.show').count() == 1)

        print('Eigenes Spiel')
        go(m, '#gcOwn'); m.wait_for_timeout(300)
        check('Übersicht „Eigenes Spiel“', m.locator('#ownScreen.show').count() == 1)
        m.locator('#ownList .mbtn', has_text='Neues eigenes Spiel').click(); m.wait_for_timeout(300)
        check('Einrichten öffnet mit 5 Runden', m.locator('#ownEdit.show').count() == 1 and m.locator('.oe-round').count() == 5)
        m.locator('.oe-sec').nth(0).locator('input').fill('Testolympiade')
        m.locator('.oe .fchip', has_text='Jede Runde einen mehr').click()
        for _ in range(3): m.locator('.oe-step', has_text='Anzahl Runden').locator('button').nth(0).click()
        check('Anzahl Runden einstellen', m.locator('.oe-round').count() == 2)
        check('Wertung steigend erklärt', 'Runde 2: 2 Punkte' in m.inner_text('.oe-ex'), m.inner_text('.oe-ex'))
        rd = m.locator('.oe-round')
        rd.nth(0).locator('input').fill('Teebeutel-Weitwurf'); rd.nth(0).locator('textarea').fill('Wer am weitesten wirft, gewinnt.')
        rd.nth(0).locator('button', has_text='+ Weitere Folie').click()
        rd.nth(0).locator('.oe-slide textarea').fill('Nur auf dem Rasen werfen.')
        rd.nth(0).locator('.oe-slide button', has_text='Bild hinzufügen').click()
        img = os.path.join(ROOT, 'tests', '.bild.png'); open(img, 'wb').write(tiny_png())
        m.set_input_files('#oeImgFile', img); m.wait_for_timeout(800)
        check('Bild hochladen', m.evaluate("(()=>{const i=document.querySelector('.oe-slide .oe-img img');return !!i&&i.naturalWidth>0})()"))
        rd.nth(1).locator('input').fill('Schuhe-Stapeln')
        m.click('#btnOeSave'); m.wait_for_timeout(300)
        check('Spiel gespeichert', m.evaluate("JSON.parse(localStorage.grosserPreis_own).length") == 1)
        m.click('#btnOeStart'); m.wait_for_timeout(1200)
        check('Spielansicht startet', m.locator('#ownPlay.show').count() == 1 and m.locator('#opScores .team').count() == 4)
        check('Beamer zeigt Titelfolie', v.locator('#ownPlay.show').count() == 1 and v.get_attribute('#opStage .os-big', 'aria-label') == 'Teebeutel-Weitwurf')
        check('Beamer ohne Moderator-Knöpfe', not v.locator('#opNav').is_visible() and not v.locator('.team .adj').first.is_visible())
        m.click('#btnOpNext'); m.wait_for_timeout(500)
        check('Erklärungsfolie', 'Wer am weitesten wirft' in v.inner_text('#opStage'))
        m.click('#btnOpNext'); m.wait_for_timeout(900)
        check('Weitere Folie mit Bild auf dem Beamer', v.evaluate("(()=>{const i=document.querySelector('#opStage .os-img img');return !!i&&i.naturalWidth>0})()"))
        check('Letzte Folie: „Runde werten“', m.inner_text('#btnOpNext') == 'Runde werten')
        m.click('#btnOpNext'); m.wait_for_timeout(300)
        check('Wertung öffnet (nur Moderator)', m.locator('#opAward.show').count() == 1 and not v.locator('#opAward').is_visible())
        m.locator('#opAward .fchip', has_text='Gruppe B').click(); m.click('#opGive'); m.wait_for_timeout(600)
        own_scores = lambda: m.evaluate("JSON.parse(localStorage.grosserPreis_ownRun).teams.map(t=>t.score)")
        check('Runde 1: 1 Punkt für Gruppe B', own_scores() == [0, 1, 0, 0], own_scores())
        check('Punkte auf dem Beamer', v.locator('#opScores .team').nth(1).locator('.pts').inner_text() == '1')
        m.wait_for_timeout(2800)
        m.click('#btnOpUndo'); m.click('#dYes'); m.wait_for_timeout(300)
        check('Rückgängig: Punkte weg, Wertung offen', own_scores() == [0, 0, 0, 0] and m.locator('#opAward.show').count() == 1)
        check('Auswahl bleibt nach Rückgängig erhalten', m.locator('#opAward .fchip.on', has_text='Gruppe B').count() == 1)
        m.click('#opGive'); m.wait_for_timeout(3000)
        m.locator('#opScores .team').nth(2).locator('.adj button').nth(1).click(); m.wait_for_timeout(200)
        check('Punkte von Hand anpassen', own_scores() == [0, 1, 1, 0], own_scores())
        m.locator('#opScores .team').nth(2).locator('.adj button').nth(0).click()
        check('Runde 2: Titelfolie', v.get_attribute('#opStage .os-big', 'aria-label') == 'Schuhe-Stapeln' and 'bekommt 2 Punkte' in v.inner_text('#opStage'))
        m.keyboard.press('ArrowRight'); m.wait_for_timeout(300)
        check('Pfeiltaste öffnet Wertung', m.locator('#opAward.show').count() == 1)
        m.locator('#opAward .fchip', has_text='Gruppe A').click(); m.click('#opGive'); m.wait_for_timeout(400)
        check('Runde 2: 2 Punkte für Gruppe A', own_scores() == [2, 1, 0, 0], own_scores())
        m.wait_for_timeout(3200)
        check('Siegerehrung nach der letzten Runde', m.locator('#endScreen.show.mod-only').count() == 1 and v.locator('#endScreen.show').count() == 1)
        v.wait_for_timeout(6000)
        check('Beamer: Sieger Gruppe A', v.get_attribute('#endTitle', 'aria-label') == 'Gruppe A')
        m.click('#btnEndMenu'); m.wait_for_timeout(500)
        check('Danach Gameshows, Spielstand gelöscht', m.locator('#showsScreen.show').count() == 1 and m.evaluate("localStorage.grosserPreis_ownRun===undefined"))
        go(m, '#gcOwn'); m.wait_for_timeout(200)
        m.locator('#ownList .trow .mbtn', has_text='Testolympiade').click(); m.wait_for_timeout(300)
        with m.expect_download() as di: m.click('#btnOeExport')
        path_own = os.path.join(ROOT, 'tests', '.eigenes.json'); di.value.save_as(path_own)
        exp = json.load(open(path_own, encoding='utf-8'))
        check('Export mit Bild', exp.get('typ') == 'eigenes-spiel' and len(exp['spiele']) == 1 and len(exp['bilder']) == 1)
        m.click('#btnOeBack'); m.wait_for_timeout(200)
        m.locator('#ownList .trow', has_text='Testolympiade').locator('.tdel').click(); m.click('#dYes'); m.wait_for_timeout(200)
        check('Spiel löschen', m.locator('#ownList .trow').count() == 0)
        m.set_input_files('#ownFile', path_own); m.wait_for_timeout(500)
        check('Spiel importieren', m.locator('#ownList .trow', has_text='Testolympiade').count() == 1)
        os.remove(path_own); os.remove(img)
        m.click('#btnOwnBack'); m.wait_for_timeout(200)
        v.close(); m.wait_for_timeout(500)

        print('Vorlagen & Sicherung')
        go(m, '#gcPreis')
        check('Sicherungs-Hinweis nach Änderung', m.locator('#gmList .backup-note').count() == 1)
        with m.expect_download() as di: m.locator('#gmList .backup-note .primary').click()
        path = os.path.join(ROOT, 'tests', '.sicherung.json'); di.value.save_as(path)
        backup = json.load(open(path, encoding='utf-8'))
        check('Sicherung enthält Spielbrett', backup.get('typ') == 'sicherung' and len(backup['spielbrett']['categories']) == 5)
        check('Sicherung enthält eigene Spiele mit Bild', len(backup.get('eigeneSpiele', [])) == 1 and len(backup.get('bilder', {})) == 1)
        m.wait_for_timeout(200)
        check('Sicherung ohne selbst erstellte Sammlungsspiele', 'sammlung' not in backup)
        backup['sammlung'] = [{'name': 'Altes eigenes Spiel', 'kurz': 'x', 'alter': ['jugend'], 'ort': ['drinnen'], 'ablauf': ['x']}]
        json.dump(backup, open(path, 'w', encoding='utf-8'))
        check('Hinweis nach Sicherung weg', m.locator('#gmList .backup-note').count() == 0)
        m.locator('.mbtn', has_text='Vorlagen').click()
        m.locator('.ttools .btn', has_text='als Vorlage').click(); m.fill('#dInput', 'Testquiz'); m.click('#dYes'); m.wait_for_timeout(400)
        check('Nach Speichern wird Sicherung angeboten', 'Datei sichern' in m.inner_text('#dYes'))
        m.click('#dNo')
        check('eigene Vorlage gelistet', m.locator('.trow', has_text='Testquiz').count() == 1)
        m.locator('.trow', has_text='Testquiz').locator('.tdel').click(); m.click('#dYes'); m.wait_for_timeout(200)
        m.locator('.trow', has_text='Weihnachtsquiz').locator('.tdel').click(); m.click('#dYes'); m.wait_for_timeout(200)
        check('Löschen', m.locator('.trow', has_text='Testquiz').count() == 0 and m.locator('.trow', has_text='Weihnachtsquiz').count() == 0)
        m.set_input_files('#tplFile', path); m.wait_for_timeout(400)
        check('Sicherung einspielen (auch alte mit Sammlungsspielen)', m.locator('.trow', has_text='Gesichertes Spielbrett').count() == 1)
        m.locator('.ttools .btn', has_text='wiederherstellen').click(); m.wait_for_timeout(200)
        check('Standard-Vorlagen wiederherstellen', m.locator('.trow', has_text='Weihnachtsquiz').count() == 1)
        m.locator('.trow', has_text='Weihnachtsquiz').locator('.mbtn').click(); m.click('#dYes'); m.wait_for_timeout(400)
        check('Weihnachtsquiz laden', 'Weihnachtsgeschichte' in m.inner_text('#board'))
        os.remove(path)
    else:
        print('Gameshows: übersprungen (mit --gameshows prüfen)')

    print('Update-Hinweis')
    m.evaluate("localStorage.setItem('grosserPreis_seenVersion','1.0.0')"); m.reload(); m.wait_for_timeout(1100)
    check('Nach einem Update geht kein Changelog-Fenster von selbst auf', m.locator('#clDialog.show').count() == 0)
    check('Alter Merker für „Was ist neu“ wird weggeräumt', m.evaluate("localStorage.getItem('grosserPreis_seenVersion')") is None)

    # Sicherheit: präparierte Gruppenfarbe beim Import wird verworfen
    m.evaluate(r"""(()=>{window.__xss=0;const d={categories:[{name:'K',items:[]}],points:[10],teams:[{name:'A',color:'#123456\\"><img src=x onerror=window.__xss=1>'},{name:'B',color:'#00ff00'}]};
      const n=normalize(d);window.__cols=n.teams.map(t=>t.color);})()""")
    cols = m.evaluate('window.__cols')
    check('Sicherheit: ungültige Gruppenfarbe wird ersetzt', cols[0].startswith('#') and len(cols[0]) == 7 and cols[1] == '#00ff00', cols)
    # Robustheit: kaputte oder übergroße Dateien
    r = m.evaluate("""(()=>{const out={};
      try{const n=normalize({categories:[null,{name:'K',items:[null,{type:'mc'}]}],points:[10,20],teams:Array.from({length:30},(_,i)=>({name:'T'+i+'x'.repeat(99)}))});
        out.ok=true;out.cats=n.categories.length;out.items=n.categories[0].items.length;out.teams=n.teams.length;out.name=n.teams[0].name.length;}catch(e){out.ok=false;out.err=String(e);}
      return out;})()""")
    check('Import: null-Einträge stürzen nicht ab', r.get('ok') and r.get('cats') == 1 and r.get('items') == 2, r)
    check('Import: Obergrenzen (8 Gruppen, Namenslänge)', r.get('teams') == 8 and r.get('name') == 30, r)
    m.evaluate("document.querySelectorAll('#dialog.show').forEach(d=>d.classList.remove('show'))")
    m.evaluate("doImport(JSON.stringify({categories:[null,{name:'Kaputt',items:[null]}]}))"); m.wait_for_timeout(200)
    check('Import: kaputte Datei fragt normal nach', m.locator('#dialog.show').count() == 1)
    m.evaluate("document.querySelector('#dialog').classList.remove('show')")
    t = m.evaluate("""(()=>{const t=S.teams.slice(),tu=S.turn;S.teams=[{id:'a',name:'A',color:'#111111',score:0},{id:'b',name:'B',color:'#222222',score:0},{id:'c',name:'C',color:'#333333',score:0}];S.turn=2;
      renderTeams();document.querySelectorAll('#sTeams .danger')[0].click();document.querySelector('#dYes').click();const r=S.teams[S.turn].name;S.teams=t;S.turn=tu;save();return r;})()""")
    check('Gruppe löschen: Zug bleibt bei derselben Gruppe', t == 'C', t)
    wf0 = open(os.path.join(ROOT, '.github/workflows/tests.yml'), encoding='utf-8').read()
    check('Stabilität: Playwright-Version fest', re.search(r'pip install playwright==\d', wf0) is not None)
    sw = open(os.path.join(ROOT, 'sw.js'), encoding='utf-8').read()
    check('Update: Version in sw.js passt zu APP_VERSION', f"VERSION = '{m.evaluate('APP_VERSION')}'" in sw)
    wf = open(os.path.join(ROOT, '.github/workflows/tests.yml'), encoding='utf-8').read()
    check('Sicherheit: Workflow standardmäßig nur lesen', 'permissions:\n  contents: read' in wf)
    check('Sicherheit: Content-Security-Policy gesetzt', 'Content-Security-Policy' in open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read())
    check('keine JavaScript-Fehler (auch keine CSP-Verstöße)', not errs, '; '.join(errs))
    b.close()

class FakeSupabase:
    """Nachgebautes Supabase (nur was App und Editor brauchen). Spielt die Zugriffsregeln der Datenbank nach:
    einreichen nur mit Konto und Username (die Datenbank setzt user_id und username selbst), mit Admin-Login lesen, ändern, löschen."""
    KEY = 'sb_publishable_XVvHrzG_pDKErkF37hsN4A_NYzt-Dc-'
    def __init__(self):
        self.rows = []; self.n = 0; self.voll = False; self.offline = False; self.posts = []
        self.rech = {}   # Tabelle recherchen: Spiel-ID -> Recherche, nur mit Admin-Login
        self.zeiten = []   # Tabelle arbeitszeit: nur mit Admin-Login anlegen und lesen
        self.rpc = []   # Aufrufe von admin_statistik und admin_nutzer (nur mit Admin-Login)
        self.fb = []; self.fb_posts = []   # Tabelle feedback: anonym einfügen, nur mit Admin-Login lesen und löschen
        self.nutzer = {'Bearer user-1': {'id': 'u-1', 'username': 'anna_jugend'}, 'Bearer user-noname': {'id': 'u-2', 'username': None}}
    def handle(self, route, request):
        u = urlparse(request.url); path = u.path; q = parse_qs(u.query)
        cors = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'}
        js = lambda code, body: route.fulfill(status=code, content_type='application/json', body=json.dumps(body) if body is not None else '', headers=cors)
        if request.method == 'OPTIONS': return route.fulfill(status=204, headers=cors)
        if self.offline: return route.abort()
        h = request.headers
        if h.get('apikey') != self.KEY: return js(401, {'message': 'Invalid API key'})
        admin = h.get('authorization') in ('Bearer admin-1', 'Bearer admin-2')
        body = json.loads(request.post_data) if request.post_data else {}
        if path == '/auth/v1/token':
            g = q.get('grant_type', [''])[0]
            if g == 'password' and body.get('email') == 'kontakt@manna-games.de' and body.get('password') == 'Pw-7xQ!test':
                return js(200, {'access_token': 'admin-1', 'refresh_token': 'r1', 'expires_in': 3600})
            if g == 'refresh_token' and body.get('refresh_token') == 'r1':
                return js(200, {'access_token': 'admin-2', 'refresh_token': 'r1', 'expires_in': 3600})
            return js(400, {'error_description': 'Invalid login credentials'})
        if path == '/auth/v1/logout': return js(204, None)
        nutzer = self.nutzer.get(h.get('authorization'))
        if path == '/rest/v1/rpc/daumen_zahlen': return js(200, [])
        if path == '/rest/v1/daumen': return js(200, [])
        if path == '/rest/v1/profile':
            if request.method == 'POST' and nutzer:
                nutzer['username'] = body.get('username'); return js(201, [{'username': nutzer['username']}])
            return js(200, [{'username': nutzer['username']}] if nutzer and nutzer['username'] else [])
        if path == '/rest/v1/arbeitszeit':
            if not admin: return js(200, []) if request.method == 'GET' else js(401, {'message': 'JWT invalid'})
            if request.method == 'POST': self.zeiten += body if isinstance(body, list) else [body]; return js(201, None)
            return js(200, self.zeiten)
        if path == '/rest/v1/recherchen':
            if not admin: return js(200, []) if request.method == 'GET' else js(401, {'message': 'JWT invalid'})
            sid = (q.get('spiel_id', [''])[0]).replace('eq.', '')
            if request.method == 'GET': return js(200, [{'spiel_id': k, 'recherche': v} for k, v in self.rech.items()])
            if request.method == 'PATCH':
                if sid in self.rech: self.rech[body.get('spiel_id')] = self.rech.pop(sid)
                return js(204, None)
            if request.method == 'DELETE': self.rech.pop(sid, None); return js(204, None)
            return js(405, {'message': 'nope'})
        if path in ('/rest/v1/rpc/admin_statistik', '/rest/v1/rpc/admin_nutzer'):
            if not admin: return js(403, {'code': '42501', 'message': 'kein_admin'})
            self.rpc.append((path, h.get('prefer')))
            if path.endswith('statistik'):
                return js(200, {'stand': '2026-12-09T15:00:00Z', 'nutzer': 1234, 'bestaetigt': 3, 'mit_username': 2, 'neu_7_tage': 1, 'aktiv_24h': 1, 'aktiv_7_tage': 2, 'daumen': 5, 'aufrufe': 40, 'einreichungen_offen': 1,
                                'top_daumen': [{'spiel_id': 'simon-says', 'anzahl': 4}, {'spiel_id': '<img src=x onerror=window.__xss=1>', 'anzahl': 1}], 'top_aufrufe': []})
            return js(200, [{'username': '<img src=x onerror=window.__xss=1>', 'registriert': '2026-11-26T10:00:00Z', 'zuletzt': None}, {'username': None, 'registriert': '2026-11-27T10:00:00Z', 'zuletzt': '2026-11-28T10:00:00Z'}])
        if path == '/functions/v1/besucher':
            self.besuch_fragen = getattr(self, 'besuch_fragen', 0) + 1
            if not admin: return js(403, {'message': 'kein_admin'})
            if getattr(self, 'besuch_aus', False): return js(502, {'message': 'GoatCounter nicht erreichbar'})
            return js(200, {'stand': '2026-12-10T12:00:00Z', 'seit': '2026-12-10', 'besucher': {'heute': 7, 'tage7': 7, 'tage30': 7}, 'seiten': {'heute': 12, 'tage7': 1041, 'tage30': 2300},
                            'top': [{'spiel_id': 'simon-says', 'anzahl': 1234}, {'spiel_id': '<img src=x onerror=window.__xss=1>', 'anzahl': 1}]})
        if path == '/rest/v1/feedback':
            if request.method == 'POST':
                self.fb_posts.append({'headers': dict(h), 'body': body})
                if set(body) - {'text', 'seite', 'version'} or not str(body.get('text', '')).strip() or len(body.get('text', '')) > 2000: return js(403, {'message': 'permission denied'})
                if self.voll: return js(400, {'code': 'P0001', 'message': 'limit_erreicht'})
                self.n += 1; self.fb.append(dict(body, id=self.n, erstellt_am='2026-12-09T14:00:00Z')); return js(201, None)
            if not admin: return js(200, []) if request.method == 'GET' else js(401, {'message': 'JWT invalid'})
            if request.method == 'GET': return js(200, list(self.fb))
            if request.method == 'DELETE':
                fid = (q.get('id', [''])[0]).replace('eq.', ''); self.fb = [r for r in self.fb if str(r['id']) != fid]; return js(204, None)
            return js(405, {'message': 'nope'})
        if path != '/rest/v1/einreichungen': return js(404, {'message': 'not found'})
        if request.method == 'POST':
            self.posts.append({'headers': dict(h), 'body': body})
            erlaubt = {'titel', 'spiel', 'rechte_bestaetigt'}
            if not nutzer: return js(401, {'message': 'permission denied'})
            if set(body) - erlaubt or body.get('rechte_bestaetigt') is not True: return js(403, {'message': 'permission denied'})
            if self.voll: return js(400, {'code': 'P0001', 'message': 'limit_erreicht'})
            if not nutzer['username']: return js(400, {'code': 'P0001', 'message': 'kein_username'})
            self.n += 1
            self.rows.append(dict(body, id=f'00000000-0000-0000-0000-{self.n:012d}', erstellt_am='2026-11-25T14:00:00Z', status='neu', user_id=nutzer['id'], username=nutzer['username'], name=None, email=None))
            return js(201, None)
        if not admin: return js(200, []) if request.method == 'GET' else js(401, {'message': 'JWT invalid'})
        rid = (q.get('id', [''])[0]).replace('eq.', '')
        if request.method == 'GET':
            return js(200, [r for r in self.rows if r['status'] == 'neu'])
        if request.method == 'PATCH':
            for r in self.rows:
                if r['id'] == rid: r.update(body)
            return js(204, None)
        if request.method == 'DELETE':
            self.rows = [r for r in self.rows if r['id'] != rid]; return js(204, None)
        return js(405, {'message': 'nope'})

def v_app():
    return re.search(r"APP_VERSION='([\d.]+)'", open(os.path.join(ROOT, 'js/data.js'), encoding='utf-8').read()).group(1)

def einreichen_checks(p):
    print('Spiel einreichen')
    errs = []
    sb = FakeSupabase()
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', sb.handle)
    m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e))); m.on('console', (lambda c: errs.append('CSP: ' + c.text) if 'Content Security Policy' in c.text else None))
    m.goto(URL); m.wait_for_timeout(400)
    if m.locator('#clDialog.show').count(): m.click('#clX')
    # Feedback (ab 1.50.0): Lasche auf jeder Seite, Zettel, anonym abschicken
    check('Feedback: Lasche auf der Startseite', m.locator('#fbTab:visible').count() == 1 and m.inner_text('#fbTab') == 'Feedback' and m.locator('#fbDim[hidden]').count() == 1)
    m.click('#fbTab'); m.wait_for_timeout(200)
    check('Feedback: Zettel mit Überschrift, Text, Platzhalter und Hinweis', m.locator('#fbSheet:visible').count() == 1 and m.inner_text('#fbTitel') == 'Danke für dein Feedback!' and 'Wunsch oder den Fehler' in m.inner_text('#fbSheet') and
          m.get_attribute('#fbText', 'placeholder').startswith('Mir ist aufgefallen, dass') and 'Dieses Feedback ist anonym' in m.inner_text('#fbSheet') and m.inner_text('#fbSend') == 'Abschicken' and m.locator('#fbTab:visible').count() == 0)
    m.click('#fbSend'); m.wait_for_timeout(200)
    check('Feedback: leeres Feld wird nicht abgeschickt', m.inner_text('#fbMsg') == 'Bitte gib ein Text ein!' and not sb.fb_posts)
    m.fill('#fbText', 'Der Filter springt zurück'); m.click('#fbSend'); m.wait_for_timeout(300)
    check('Feedback: in Sekunden abgeschickt (Bot) kommt nicht an', not sb.fb_posts and m.locator('#fbDim[hidden]').count() == 1)
    m.click('#fbTab'); m.fill('#fbText', '  Der Filter springt zurück  '); m.wait_for_timeout(2700)
    sb.voll = True; m.click('#fbSend'); m.wait_for_timeout(400)
    check('Feedback: Notbremse zeigt den Hinweis, Text bleibt stehen', m.inner_text('#fbMsg').startswith('Crazy.') and m.input_value('#fbText').strip() == 'Der Filter springt zurück' and not sb.fb)
    sb.voll = False; sb.offline = True; m.click('#fbSend'); m.wait_for_timeout(400)
    check('Feedback: offline zeigt den Offline-Hinweis', m.inner_text('#fbMsg').startswith('Du bist gerade offline. Dein Feedback ist noch hier'), m.inner_text('#fbMsg'))
    sb.offline = False; m.click('#fbSend'); m.wait_for_timeout(500)
    po = sb.fb_posts[-1] if sb.fb_posts else {'headers': {}, 'body': {}}
    check('Feedback: abgeschickt mit Text, Seite und Version', len(sb.fb) == 1 and po['body'] == {'text': 'Der Filter springt zurück', 'seite': 'home', 'version': v_app()} , po['body'])
    check('Feedback: anonym, kein Login in der Anfrage', 'authorization' not in po['headers'] and po['headers'].get('apikey') == sb.KEY)
    check('Feedback: Dank und Zettel zu, Feld leer', m.locator('#fbDim[hidden]').count() == 1 and m.inner_text('#toast') == 'Danke für dein Feedback ❤️' and m.input_value('#fbText') == '' and m.locator('#fbTab:visible').count() == 1)
    m.click('#fbTab'); m.keyboard.press('Escape'); m.wait_for_timeout(150)
    check('Feedback: Escape schließt den Zettel', m.locator('#fbDim[hidden]').count() == 1)
    m.click('#gcColl'); m.wait_for_timeout(300)
    check('Feedback: Lasche auch in der Spielesammlung', m.locator('#fbTab:visible').count() == 1)
    check('Einreichen: Knopf in der Spielesammlung', m.inner_text('#btnSubmitOpen') == 'Selbst ein Spiel einreichen')
    m.click('#btnSubmitOpen'); m.wait_for_timeout(300)
    check('Einreichen ohne Konto: Hinweis statt Formular', m.locator('#subGate:not([hidden])').count() == 1 and m.locator('#subForm[hidden]').count() == 1 and 'Konto' in m.inner_text('#subGateText'))
    m.click('#btnSubGate'); m.wait_for_timeout(300)
    check('Einreichen ohne Konto: „Anmelden“ führt zum Konto', m.locator('#kontoScreen.show').count() == 1)
    m.click('#btnKontoBack'); m.wait_for_timeout(300)
    check('Einreichen ohne Konto: zurück landet wieder beim Einreichen', m.locator('#submitScreen.show').count() == 1)
    konto = lambda token, uid: m.evaluate("([t,u])=>{localStorage.setItem('manna_konto',JSON.stringify({access:t,refresh:'rr',exp:Math.floor(Date.now()/1000)+3600,id:u,email:u+'@example.org'}));}", [token, uid])
    konto('user-noname', 'u-2'); m.reload(); m.wait_for_timeout(500)
    if m.locator('#clDialog.show').count(): m.click('#clX')
    check('Username Pflicht: Konto ohne Username bekommt das Fenster', m.locator('#nameZwang:not([hidden])').count() == 1 and 'Username' in m.inner_text('#nzText'))
    m.keyboard.press('Escape'); m.wait_for_timeout(100)
    check('Username Pflicht: Escape schließt das Fenster nicht', m.locator('#nameZwang:not([hidden])').count() == 1)
    m.click('#nzOk'); m.wait_for_timeout(150)
    check('Username Pflicht: leer speichern geht nicht', m.locator('#nameZwang:not([hidden])').count() == 1 and m.inner_text('#nzMsg') != '')
    m.fill('#nzName', 'a'); m.click('#nzOk'); m.wait_for_timeout(150)
    check('Username Pflicht: ungültiger Name wird abgelehnt', m.locator('#nameZwang:not([hidden])').count() == 1 and '3 bis 20' in m.inner_text('#nzMsg'))
    # Für die folgenden Prüfungen (Einreichen ohne Username) das Fenster ausblenden, wie es ein Trickser tun könnte
    m.evaluate("document.querySelector('#nameZwang').hidden=true")
    m.click('#gcColl'); m.wait_for_timeout(200); m.click('#btnSubmitOpen'); m.wait_for_timeout(300)
    check('Einreichen ohne Username: Formular da, kein „Du reichst ein als“', m.locator('#subForm:not([hidden])').count() == 1 and m.inner_text('#subVon') == '')
    m.fill('#sName', 'X'); m.fill('#sKurz', 'Y'); m.fill('#sAblauf', 'Z'); m.check('#sRechte'); m.evaluate('subOpened=Date.now()-10000')
    m.click('#btnSubmitSend'); m.wait_for_timeout(300)
    check('Einreichen ohne Username: Bitte, erst einen festzulegen, nichts geschickt', m.locator('#dialog.show').count() == 1 and 'Username' in m.inner_text('#dMsg') and not sb.posts)
    m.click('#dYes'); m.wait_for_timeout(300)
    check('Einreichen ohne Username: führt zum Konto', m.locator('#kontoScreen.show').count() == 1)
    m.evaluate("nameZwang('')"); m.wait_for_timeout(100)
    m.click('#nzAbmelden'); m.wait_for_timeout(400)
    check('Username Pflicht: „Abmelden“ meldet ab und schließt das Fenster', m.locator('#nameZwang[hidden]').count() == 1 and m.evaluate('!konto'))
    konto('user-noname', 'u-2'); m.reload(); m.wait_for_timeout(500)
    m.fill('#nzName', 'neu_hier'); m.click('#nzOk'); m.wait_for_timeout(400)
    check('Username Pflicht: Speichern legt den Username an und schließt das Fenster', m.locator('#nameZwang[hidden]').count() == 1 and sb.nutzer['Bearer user-noname']['username'] == 'neu_hier')
    sb.nutzer['Bearer user-noname']['username'] = None
    konto('user-1', 'u-1'); m.reload(); m.wait_for_timeout(500)
    if m.locator('#clDialog.show').count(): m.click('#clX')
    m.click('#gcColl'); m.wait_for_timeout(200); m.click('#btnSubmitOpen'); m.wait_for_timeout(300)
    check('Einreichen: Formular öffnet sich', m.locator('#submitScreen.show').count() == 1 and m.get_attribute('#submitTitle', 'aria-label') == 'Hilf uns beim Content!')
    check('Einreichen: zeigt „Du reichst ein als @anna_jugend“', '@anna_jugend' in m.inner_text('#subVon') and m.locator('#subGate[hidden]').count() == 1)
    check('Einreichen: keine Felder mehr für Name und E-Mail', m.locator('#sVon, #sMail').count() == 0)
    m.click('#btnSubmitSend'); m.wait_for_timeout(200)
    check('Einreichen: Pflichtfelder und Häkchen werden verlangt', 'Name' in m.inner_text('#subMsg') and 'Häkchen' in m.inner_text('#subMsg') and not sb.posts)
    m.fill('#sName', 'Wäscheklammern klauen'); m.fill('#sKurz', 'Alle  jagen\nKlammern.'); m.fill('#sAblauf', '- Jeder bekommt Klammern\n- Los geht’s')
    m.fill('#sMin', '8'); m.click('#sAlter .fchip >> nth=1'); m.click('#sOrt .fchip >> nth=0'); m.fill('#sRisiken', 'Nicht an Haaren ziehen')
    m.check('#sRechte')
    m.evaluate('subOpened=Date.now()'); m.click('#btnSubmitSend'); m.wait_for_timeout(300)
    check('Einreichen: zu schnelles Absenden gilt als Bot, nichts wird geschickt', not sb.posts and m.locator('#subDone:not([hidden])').count() == 1)
    m.click('#btnSubmitBack'); m.click('#btnSubmitOpen'); m.wait_for_timeout(200)
    check('Einreichen: Formular nach dem Absenden wieder leer', m.input_value('#sName') == '' and not m.is_checked('#sRechte'))
    def ausfuellen():
        m.fill('#sName', 'Wäscheklammern klauen'); m.fill('#sKurz', 'Alle jagen Klammern.'); m.fill('#sAblauf', '- Jeder bekommt Klammern\n- Los geht’s')
        m.fill('#sMin', '8'); m.click('#sAlter .fchip >> nth=1'); m.click('#sOrt .fchip >> nth=0'); m.fill('#sRisiken', 'Nicht an Haaren ziehen')
        m.check('#sRechte'); m.evaluate('subOpened=Date.now()-10000')
    ausfuellen(); m.fill('#sWebsite', 'http://spam.example'); m.click('#btnSubmitSend'); m.wait_for_timeout(300)
    check('Einreichen: verstecktes Bot-Feld ausgefüllt, nichts wird geschickt', not sb.posts)
    m.click('#btnSubmitBack'); m.click('#btnSubmitOpen'); m.wait_for_timeout(200)
    sb.voll = True; ausfuellen(); m.click('#btnSubmitSend'); m.wait_for_timeout(400)
    check('Einreichen: Fehlermeldung, wenn die Datenbank bremst', 'später erneut' in m.inner_text('#subMsg') and m.input_value('#sName') == 'Wäscheklammern klauen')
    sb.voll = False; m.click('#btnSubmitSend'); m.wait_for_timeout(400)
    post = sb.posts[-1] if sb.posts else {'headers': {}, 'body': {}}
    check('Einreichen: landet in der Datenbank', len(sb.rows) == 1 and m.locator('#subDone:not([hidden])').count() == 1)
    check('Einreichen: mit Anmeldung, ohne Konto/Username im Inhalt (setzt die Datenbank)', post['headers'].get('apikey') == sb.KEY and post['headers'].get('authorization') == 'Bearer user-1' and not {'user_id', 'username', 'name', 'email'} & set(post['body']))
    check('Einreichen: merkt sich „eingereicht von“', sb.rows and sb.rows[-1].get('username') == 'anna_jugend' and sb.rows[-1].get('user_id') == 'u-1')
    w = post['body'].get('spiel', {}).get('werte', {})
    check('Einreichen: Werte im Editor-Format', post['body'].get('titel') == 'Wäscheklammern klauen' and w.get('alter') == ['jugend'] and w.get('ort') == ['drinnen'] and w.get('min') == '8', post['body'])
    check('Einreichen: Danke-Text', 'Liebe geht raus! <3' in m.inner_text('#subDone'))
    sb.offline = True; m.click('#btnSubmitBack'); m.click('#btnSubmitOpen'); ausfuellen(); m.click('#btnSubmitSend'); m.wait_for_timeout(400)
    check('Einreichen: eigene Meldung ohne Internet', 'offline' in m.inner_text('#subMsg') and 'zu viele' not in m.inner_text('#subMsg') and m.input_value('#sName') != '')
    sb.offline = False
    m.set_viewport_size({'width': 390, 'height': 844}); m.wait_for_timeout(200)
    check('Einreichen: Handy ohne seitliches Scrollen', not m.evaluate('document.documentElement.scrollWidth > innerWidth'))
    check('Einreichen: keine JavaScript-Fehler (auch keine CSP-Verstöße)', not errs, '; '.join(errs))
    ctx.close()

    print('Editor: Eingereicht')
    errs = []
    sb.rows.append({'id': '00000000-0000-0000-0000-000000000099', 'erstellt_am': '2026-11-25T15:00:00Z', 'status': 'neu', 'titel': '<img src=x onerror=window.__xss=1>', 'name': '<b>Böse</b>', 'email': None, 'rechte_bestaetigt': True,
                    'spiel': {'format': 'manna-einreichung-1', 'werte': {'name': '<img src=x onerror=window.__xss=1>', 'kurz': '<script>window.__xss=1</script>', 'alter': ['jugend', 'hacker'], 'ort': 'drinnen', 'min': '1e9', 'ablauf': 'x' * 9000}}})
    d = os.path.join(ROOT, 'tests', 'testspiele')
    gh = FakeGitHub({'spiele/' + f: open(os.path.join(d, f), encoding='utf-8').read() for f in os.listdir(d) if f.endswith('.txt')})
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    ctx.route('https://api.github.com/**', gh.handle); ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', sb.handle)
    ctx.add_init_script("try{if(!localStorage.getItem('test-modus-frei'))localStorage.setItem('manna-editor-modus','alle')}catch(e){}")   # Editor startet sonst im Arbeitsmodus
    e = ctx.new_page(); e.on('pageerror', lambda x: errs.append(str(x))); e.on('console', (lambda c: errs.append('CSP: ' + c.text) if 'Content Security Policy' in c.text else None))
    sb.rech = {'simon-says': 'Recherche A <b>x</b>', 'zeitungsschlagen': 'Recherche B'}
    e.goto(EDITOR); e.wait_for_timeout(300); e.fill('#inToken', 'testtoken'); e.click('#btnLogin'); e.wait_for_timeout(700)
    check('Eingereicht: Anmeldung bei Supabase wird angeboten', e.locator('#einrLogin:not([hidden])').count() == 1)
    check('Recherchen: ohne Admin-Login keine Auswahl und kein Hinweis', e.locator('#inRech[hidden]').count() == 1 and e.locator('.game .rech').count() == 0)
    e.fill('#inSbMail', 'kontakt@manna-games.de'); e.fill('#inSbPass', 'falsch'); e.click('#btnSbLogin'); e.wait_for_timeout(300)
    check('Eingereicht: falsches Passwort abgelehnt', 'stimmt nicht' in e.inner_text('#sbMsg') and e.evaluate("localStorage.getItem('manna-editor-supabase')") is None)
    e.fill('#inSbPass', 'Pw-7xQ!test'); e.click('#btnSbLogin'); e.wait_for_timeout(500)
    check('Arbeitszeit: ohne wartende Einträge geht nichts an die Datenbank', sb.zeiten == [])
    e.evaluate("localStorage.setItem('manna-editor-zeiten', JSON.stringify([{spiel_id:'simon-says', name:'Simon Says', art:'ueberarbeitet', sekunden:95, begonnen_am:'2026-12-10T08:00:00.000Z', beendet_am:'2026-12-10T08:02:00.000Z'}]))")
    e.click('#btnEinrReload'); e.wait_for_timeout(500)
    check('Arbeitszeit: mit Admin-Login gehen wartende Einträge an die Datenbank und sind dann vom Gerät weg', len(sb.zeiten) == 1 and sb.zeiten[0]['spiel_id'] == 'simon-says' and sb.zeiten[0]['sekunden'] == 95
          and e.evaluate("localStorage.getItem('manna-editor-zeiten')") == '[]', sb.zeiten)
    check('Arbeitszeit: mit Admin-Login steht die Zeile „Arbeitszeit“ in der Liste, zugeklappt mit Summen', e.locator('#azHead').is_visible() and not e.locator('#azBox').is_visible()
          and 'Heute' in e.inner_text('#azStand') and 'Woche' in e.inner_text('#azStand'), e.inner_text('#azStand'))
    sb.zeiten += [{'spiel_id': 'simon-says', 'name': 'Simon Says', 'sekunden': 265, 'beendet_am': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())},
                  {'spiel_id': 'ochs', 'name': 'Ochs am Berg', 'sekunden': 3900, 'beendet_am': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}]
    e.click('#btnEinrReload'); e.wait_for_timeout(500); e.click('#btnAzKlapp'); e.wait_for_timeout(100)
    az = e.inner_text('#azBox')
    check('Arbeitszeit: aufgeklappt stehen die Tage mit Spielen, gleiche Spiele eines Tages zusammengezählt', e.locator('#azBox .az-tag').count() >= 1 and 'Ochs am Berg' in az and '1:05 h' in az
          and e.locator('#azBox .az-tag li', has_text='Simon Says').count() <= 2, az)
    check('Arbeitszeit: Summe heute zählt alles seit 5 Uhr', ('Heute 1:09 h' in e.inner_text('#azStand') or 'Heute 1:11 h' in e.inner_text('#azStand')), e.inner_text('#azStand'))
    e.click('#btnAzKlapp'); e.wait_for_timeout(100)
    titel = e.locator('.einr-item b').all_inner_texts()
    check('Eingereicht: Liste nach Anmeldung', titel[0] == 'Wäscheklammern klauen' and len(titel) == 2 and e.inner_text('#einrCount') == '2', titel)
    check('Eingereicht: Passwort wird nicht gespeichert', 'Pw-7xQ!test' not in (e.evaluate("JSON.stringify(localStorage)") or ''))
    sb.fb.append({'id': 77, 'erstellt_am': '2026-12-09T15:00:00Z', 'text': '<img src=x onerror=window.__xss=1>', 'seite': 'game: <b>x</b>', 'version': '1.50.0'})
    e.click('#btnEinrReload'); e.wait_for_timeout(500)
    fbt = e.locator('#fbList .fb-text').all_inner_texts()
    check('Editor-Feedback: Liste nach Anmeldung, alles nur als Text', len(fbt) == 2 and '<img src=x onerror=window.__xss=1>' in fbt and e.inner_text('#fbCount') == '2' and 'Seite: Spiel: <b>x</b>' in e.inner_text('#fbList') and e.evaluate('window.__xss') is None, fbt)
    e.locator('#fbList .fb-item', has_text='<img').locator('.btn').click(); e.wait_for_timeout(400)
    check('Editor-Feedback: Erledigt löscht den Eintrag', [r['id'] for r in sb.fb] == [1] and e.locator('#fbList .fb-item').count() == 1 and e.inner_text('#fbCount') == '1', [r['id'] for r in sb.fb])
    check('Editor-Zahlen: Bereich ist zuerst eingeklappt', e.locator('#statHead:not([hidden])').count() == 1 and e.locator('#statBox[hidden]').count() == 1 and e.get_attribute('#btnStatKlapp', 'aria-expanded') == 'false')
    e.click('#btnStatKlapp'); e.wait_for_timeout(150)
    check('Editor-Zahlen: Tipp auf die Überschrift klappt auf und merkt es sich', e.locator('#statBox:not([hidden])').count() == 1 and e.get_attribute('#btnStatKlapp', 'aria-expanded') == 'true' and e.evaluate("localStorage.getItem('manna-editor-stat-offen')") == '1')
    st = e.inner_text('#statBox')
    check('Editor-Zahlen: Übersicht nach Anmeldung (Zahlen, Stand)', e.locator('#statBox:not([hidden])').count() == 1 and 'Registrierte Nutzer' in st and '1.234' in st and e.inner_text('#statStand').startswith('Stand: 09.12.'), st[:300])
    tl = e.locator('#statBox .stat-top').all_inner_texts()
    check('Editor-Zahlen: „Am häufigsten geöffnet“ kommt aus der Besucherzählung, „Meiste Likes“ gibt es nicht mehr', len(tl) == 1 and tl[0].startswith('Am häufigsten geöffnet (30 Tage)') and 'Simon Says' in tl[0] and '1.234' in tl[0] and '<img src=x onerror=window.__xss=1>' in tl[0] and 'Meiste Likes' not in st and e.evaluate('window.__xss') is None, tl)
    bz = e.locator('#statBox .stat-besuch tbody tr').all_inner_texts()
    check('Editor-Zahlen: Besucher und geöffnete Seiten für heute, 7 und 30 Tage', len(bz) == 2 and bz[0].split() == ['Besucher', '7', '7', '7'] and bz[1].split() == ['Geöffnete', 'Seiten', '12', '1.041', '2.300'] and 'seit dem 10.12.2026 gezählt' in st, bz)
    zeilen = e.locator('#statBox .stat-tab:not(.stat-besuch) tbody tr').all_inner_texts()
    check('Editor-Zahlen: Nutzerliste nur als Text, ohne E-Mail', len(zeilen) == 2 and '<img src=x onerror=window.__xss=1>' in zeilen[0] and 'noch nie' in zeilen[0] and '(noch kein Username)' in zeilen[1] and '@' not in ''.join(zeilen) and e.evaluate('window.__xss') is None, zeilen)
    check('Editor-Zahlen: Antwort der Datenbank wird angefordert (kein „return=minimal“)', len(sb.rpc) >= 2 and all(p is None for _, p in sb.rpc), sb.rpc)
    opts = e.locator('#inRech option').all_inner_texts()
    check('Recherchen: Auswahl nach Admin-Login', e.locator('#inRech:not([hidden])').count() == 1 and opts == ['Alle Recherchen', 'Recherche A <b>x</b> · fertig', 'Recherche B · fertig', 'Ohne Angabe · fertig'], opts)
    check('Recherchen: Hinweis am Spiel, nur als Text', e.locator('.game', has_text='Simon Says').locator('.rech').inner_text() == 'Recherche: Recherche A <b>x</b>' and e.locator('.game .rech b').count() == 0)
    e.select_option('#inRech', 'Recherche B'); e.wait_for_timeout(150)
    namen = e.locator('#gameList .game b').all_inner_texts()
    check('Recherchen: Auswahl zeigt nur die Spiele dieser Recherche', len(namen) == 1 and namen[0].startswith('Zeitungsschlagen') and '1 angezeigt' in e.inner_text('#listCount'), namen)
    e.select_option('#inRech', ' '); e.wait_for_timeout(150)
    namen = e.locator('#gameList .game b').all_inner_texts()
    check('Recherchen: „Ohne Angabe“ zeigt den Rest', len(namen) == 1 and namen[0].startswith('Nachts in Palermo'), namen)
    e.select_option('#inRech', ''); e.wait_for_timeout(150)
    check('Recherchen: „Alle Recherchen“ zeigt wieder alles', e.locator('#gameList .game').count() == 3)
    check('Sicherheit: Einreichungen werden nur als Text angezeigt', e.evaluate('window.__xss') is None and e.locator('.einr-item img, .einr-item script, .einr-item .von b').count() == 0)
    e.locator('.einr-item').nth(1).locator('.primary').click(); e.wait_for_timeout(300)
    check('Sicherheit: fremde Werte begrenzt und gefiltert', e.evaluate('window.__xss') is None and len(e.input_value('#fAblauf')) <= 4000 and e.input_value('#fMin') == '' and
          e.locator('#fAlter .chip.on').count() == 1 and e.locator('#fOrt .chip.on').count() == 0 and e.locator('#prevCard img').count() == 0)
    e.click('#btnBack'); e.wait_for_timeout(200)
    e.locator('.einr-item').nth(0).locator('.primary').click(); e.wait_for_timeout(300)
    check('Übernehmen: Formular mit den eingereichten Werten', e.input_value('#fName') == 'Wäscheklammern klauen' and e.input_value('#fMin') == '8' and e.inner_text('#editTitle') == 'Einreichung übernehmen')
    check('Übernehmen: zeigt, von wem es kommt', 'von @anna_jugend' in e.inner_text('#einrInfo'))
    e.fill('#fTipp', 'Klammern vorher zählen.'); e.click('#btnBack'); e.wait_for_timeout(200)
    e.locator('#mBtns button', has_text='Zur Liste').click(); e.wait_for_timeout(200)
    e.locator('.einr-item').nth(0).locator('.primary').click(); e.wait_for_timeout(300)
    check('Übernehmen: Entwurf gehört zur Einreichung', e.locator('#draftBox:not([hidden])').count() == 1 and 'anna_jugend' in e.inner_text('#einrInfo'))
    e.click('#dRestore'); e.wait_for_timeout(200)
    check('Übernehmen: Entwurf wiederhergestellt', e.input_value('#fTipp') == 'Klammern vorher zählen.')
    e.click('#btnRoh'); e.wait_for_timeout(800)
    check('Übernehmen: als Rohfassung gespeichert', 'rohfassungen/waescheklammern-klauen.txt' in gh.files and 'Nicht an Haaren ziehen' in gh.files.get('rohfassungen/waescheklammern-klauen.txt', ''))
    check('Übernehmen: Einreichung gelöscht (Datenschutz) und aus der Liste', not [r for r in sb.rows if r['titel'] == 'Wäscheklammern klauen'] and e.locator('.einr-item').count() == 1)
    check('Übernehmen: Entwurf der Einreichung danach weg', 'Klammern vorher' not in (e.evaluate("localStorage.getItem('manna-editor-entwurf')") or ''))
    sb.rech['waescheklammern-klauen'] = 'Recherche B'
    e.evaluate("(()=>{const s=JSON.parse(localStorage.getItem('manna-editor-supabase'));s.exp=1;localStorage.setItem('manna-editor-supabase',JSON.stringify(s));})()")
    sb.besuch_aus = True
    e.reload(); e.wait_for_timeout(800)
    sb.besuch_aus = False
    check('Editor-Zahlen: antwortet die Besucherzählung nicht, steht der Rest trotzdem da', e.locator('#statBox .stat-besuch').count() == 0 and e.locator('#statBox .stat-top').count() == 0 and 'Registrierte Nutzer' in e.inner_text('#statBox') and e.locator('#statBox .stat-tab tbody tr').count() == 2)
    check('Editor-Zahlen: nach dem Neuladen noch aufgeklappt, zweiter Tipp klappt zu', e.locator('#statBox:not([hidden])').count() == 1 and (e.click('#btnStatKlapp') or True) and e.locator('#statBox[hidden]').count() == 1 and e.evaluate("localStorage.getItem('manna-editor-stat-offen')") is None)
    opts = e.locator('#inRech option').all_inner_texts()
    check('Recherchen: Stand je Recherche, fertige stehen unten', opts == ['Alle Recherchen', 'Recherche B · 1 offen von 2', 'Recherche A <b>x</b> · fertig', 'Ohne Angabe · fertig'], opts)
    e.click('#btnModus'); e.wait_for_timeout(150)
    opts = e.locator('#inRech option').all_inner_texts(); namen = e.locator('#gameList .game b').all_inner_texts()
    check('Arbeitsmodus: nur Recherchen mit offenen Rohfassungen in der Auswahl', opts == ['Alle offenen Recherchen', 'Recherche B · 1 offen von 2'], opts)
    check('Arbeitsmodus: Liste zeigt nur Rohfassungen', len(namen) == 1 and namen[0].startswith('Wäscheklammern klauen') and e.inner_text('#listCount') == '1 Rohfassung offen', namen)
    e.click('#btnModus'); e.wait_for_timeout(150)
    check('Eingereicht: abgelaufene Anmeldung wird erneuert', e.locator('.einr-item').count() == 1 and 'admin-2' in e.evaluate("localStorage.getItem('manna-editor-supabase')"))
    e.locator('.einr-item').nth(0).locator('.btn').click(); e.wait_for_timeout(200); e.click('#mBtns .danger'); e.wait_for_timeout(500)
    check('Ablehnen: Einreichung gelöscht', not any(r['id'].endswith('99') for r in sb.rows) and 'Gerade nichts Neues' in e.inner_text('#einrList'))
    e.click('#btnSbLogout'); e.wait_for_timeout(200)
    check('Eingereicht: Abmelden löscht die Anmeldung', e.evaluate("localStorage.getItem('manna-editor-supabase')") is None and e.locator('#einrLogin:not([hidden])').count() == 1)
    check('Recherchen: nach dem Abmelden wieder ausgeblendet', e.locator('#inRech[hidden]').count() == 1 and e.locator('.game .rech').count() == 0)
    check('Eingereicht: keine JavaScript-Fehler (auch keine CSP-Verstöße)', not errs, '; '.join(errs))
    b.close()

class FakeGitHub:
    """Nachgebautes GitHub (nur was der Editor braucht). Hält die Dateien im Speicher."""
    TOKEN = 'testtoken'
    def __init__(self, files):
        self.files = dict(files); self.commits = {}; self.trees = {}; self.n = 0
        self.laeufe = {}; self.keine_actions = False   # Läufe: ohne Eintrag ist der Lauf eines Commits grün. None = noch kein Lauf.
        self.head = self.new_commit(dict(self.files), None, 'Start')
        self.log = []; self.reads = 0
    @staticmethod
    def iso(plus=0): return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() + plus))
    def new_commit(self, files, parent, msg):
        self.n += 1; sha = hashlib.sha1(f'commit{self.n}'.encode()).hexdigest()
        # Jede Änderung liegt mindestens eine Sekunde nach der vorigen (GitHub-Zeiten haben nur Sekunden)
        self.uhr = max(time.time(), getattr(self, 'uhr', 0) + 1)
        self.commits[sha] = {'files': files, 'parent': parent, 'msg': msg, 'zeit': self.iso(self.uhr - time.time())}; return sha
    def kette(self):
        sha, l = self.head, []
        while sha: l.append(sha); sha = self.commits[sha]['parent']
        return l
    def extern(self, msg):
        """Eine Änderung von einem anderen Gerät: neuer Commit auf main, Dateien unverändert."""
        self.head = self.new_commit(dict(self.files), self.head, msg); return self.head
    @staticmethod
    def blob(txt): return hashlib.sha1(txt.encode()).hexdigest()
    def handle(self, route, request):
        u = urlparse(request.url); path = unquote(u.path); q = parse_qs(u.query)
        js = lambda code, body: route.fulfill(status=code, content_type='application/json', body=json.dumps(body),
                                              headers={'Access-Control-Allow-Origin': '*'})
        if request.method == 'OPTIONS':
            return route.fulfill(status=204, headers={'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'})
        if request.headers.get('authorization') != 'Bearer ' + self.TOKEN: return js(401, {'message': 'Bad credentials'})
        base = '/repos/twoyears777/manna'
        if path == base: return js(200, {'full_name': 'twoyears777/manna'})
        rest = path[len(base):]
        ref = (q.get('ref') or ['main'])[0]
        files = self.commits[self.head if ref == 'main' else ref]['files'] if (ref == 'main' or ref in self.commits) else self.files
        if rest in ('/contents/spiele', '/contents/rohfassungen', '/contents/gelaendespiele', '/contents/artikel'):
            d = rest[len('/contents/'):] + '/'
            hits = [{'name': k.split('/')[-1], 'path': k, 'sha': self.blob(v), 'type': 'file'} for k, v in sorted(files.items()) if k.startswith(d)]
            return js(200, hits) if hits else js(404, {'message': 'Not Found'})
        if rest.startswith('/contents/'):
            k = rest[len('/contents/'):]
            if k not in files: return js(404, {'message': 'Not Found'})
            self.reads += 1
            return js(200, {'path': k, 'sha': self.blob(files[k]), 'content': base64.b64encode(files[k].encode()).decode()})
        if rest == '/git/ref/heads/main': return js(200, {'object': {'sha': self.head}})
        if rest.startswith('/git/commits/') and request.method == 'GET': return js(200, {'tree': {'sha': 'tree-' + rest.split('/')[-1]}})
        body = json.loads(request.post_data or '{}')
        if rest == '/git/trees':
            f = dict(self.commits[body['base_tree'][5:]]['files'])
            for e in body['tree']:
                if e.get('sha', '') is None:
                    if e['path'] not in f: return js(422, {'message': 'path not found'})
                    del f[e['path']]
                else: f[e['path']] = e['content']
            t = 't' + str(len(self.trees)); self.trees[t] = f; return js(201, {'sha': t})
        if rest == '/git/commits':
            sha = self.new_commit(self.trees[body['tree']], body['parents'][0], body['message']); return js(201, {'sha': sha})
        if rest == '/git/refs/heads/main':
            c = self.commits[body['sha']]
            if c['parent'] != self.head: return js(422, {'message': 'Update is not a fast forward'})
            self.head = body['sha']; self.files = c['files']; self.log.append(c['msg']); return js(200, {})
        if rest == '/commits':
            return js(200, [{'sha': x, 'commit': {'message': self.commits[x]['msg'], 'committer': {'date': self.commits[x]['zeit']}}} for x in self.kette()[:40]])
        if rest == '/actions/runs':
            if self.keine_actions: return js(404, {'message': 'Not Found'})
            l = [{'status': 'in_progress', 'path': 'dynamic/pages/pages-build-deployment', 'head_sha': self.head}]
            for x in self.kette():
                z = self.commits[x]['zeit']
                r = self.laeufe.get(x, {'status': 'completed', 'conclusion': 'success'})
                if r is not None: l.append(dict({'head_sha': x, 'created_at': z, 'updated_at': z, 'html_url': 'https://example.org/lauf/' + x[:7], 'path': '.github/workflows/tests.yml'}, **r))
            return js(200, {'workflow_runs': l})
        return js(404, {'message': 'Not Found: ' + rest})
    def change_elsewhere(self, k, txt):
        f = dict(self.files); f[k] = txt; self.head = self.new_commit(f, self.head, 'anderes Gerät'); self.files = f

def editor_checks(p):
    print('Editor')
    errs = []
    d = os.path.join(ROOT, 'tests', 'testspiele')
    gh = FakeGitHub({'spiele/' + f: open(os.path.join(d, f), encoding='utf-8').read() for f in os.listdir(d) if f.endswith('.txt')})
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    ctx.route('https://api.github.com/**', gh.handle)
    ctx.add_init_script("try{if(!localStorage.getItem('test-modus-frei'))localStorage.setItem('manna-editor-modus','alle')}catch(e){}")   # Editor startet sonst im Arbeitsmodus
    ctx.add_init_script("try{const p=+localStorage.getItem('test-zeit-plus');if(p){const o=Date.now.bind(Date);Date.now=()=>o()+p}}catch(e){}")   # Tage später nachsehen
    e = ctx.new_page(); e.on('pageerror', lambda x: errs.append(str(x))); e.on('console', (lambda c: errs.append('CSP: ' + c.text) if 'Content Security Policy' in c.text else None))
    toast = lambda: e.inner_text('#toast')
    e.goto(EDITOR); e.wait_for_timeout(300)
    check('Editor: Anmeldung', e.locator('#vLogin:not([hidden])').count() == 1)
    e.fill('#inToken', 'falsch'); e.click('#btnLogin'); e.wait_for_timeout(300)
    check('Editor: falscher Schlüssel abgelehnt', 'ungültig' in e.inner_text('#loginMsg') and e.evaluate("localStorage.getItem('manna-editor-token')") is None)
    e.fill('#inToken', 'testtoken'); e.click('#btnLogin'); e.wait_for_timeout(600)
    heute = e.evaluate("new Date().toLocaleDateString('sv-SE',{timeZone:'Europe/Berlin'})")
    fs = lambda: e.inner_text('#fortschritt')
    names = e.locator('.game b').all_inner_texts()
    check('Editor: Fortschritt ohne neue Spiele heute', 'Wir brauchen Spiiiele' in fs() and 'Diese Woche: 0' in fs() and '3 / 100 Spiele' in fs(), fs())
    check('Editor: Spiele gelistet', names == ['Nachts in Palermo', 'Simon Says', 'Zeitungsschlagen'], names)
    e.click('#btnModus'); e.wait_for_timeout(150)
    check('Arbeitsmodus: ohne Rohfassungen steht da, dass nichts zu tun ist', e.locator('#gameList .game').count() == 0 and 'Nichts mehr zu tun' in e.inner_text('#gameList') and e.inner_text('#listCount') == ''
          and e.inner_text('#listTitel') == 'Zu erledigen' and e.locator('#inArt[hidden]').count() == 1 and e.evaluate("localStorage.getItem('manna-editor-modus')") is None, e.inner_text('#gameList'))
    e.click('#btnModus'); e.wait_for_timeout(150)
    check('Arbeitsmodus: Knopf zeigt wieder alle Spiele', e.locator('#gameList .game').count() == 3 and e.inner_text('#listTitel') == 'Spielesammlung' and e.locator('#inArt:not([hidden])').count() == 1
          and e.evaluate("localStorage.getItem('manna-editor-modus')") == 'alle')
    e.reload(); e.wait_for_timeout(600)
    check('Editor: Schlüssel bleibt gespeichert', e.locator('#vList:not([hidden])').count() == 1)
    check('Editor: lädt beim zweiten Öffnen nichts neu, was sich nicht geändert hat', gh.reads == 3, gh.reads)
    alt = gh.files['spiele/simon-says.txt']
    gh.change_elsewhere('spiele/simon-says.txt', alt.replace('Kurzbeschreibung: ', 'Kurzbeschreibung: GEÄNDERT '))
    e.reload(); e.wait_for_timeout(600)
    check('Editor: geänderte Datei wird neu geladen', gh.reads == 4 and 'GEÄNDERT' in e.inner_text('#gameList'), gh.reads)
    gh.change_elsewhere('spiele/simon-says.txt', alt); e.reload(); e.wait_for_timeout(600)

    e.locator('.game', has_text='Palermo').click(); e.wait_for_timeout(200)
    check('Editor: Palermo vollständig im Formular', 'Kommissar' in e.input_value('#fRollen') and '8–10 | 2 | 1 | –' in e.input_value('#fTabelle') and e.input_value('#fMax') == '25')
    check('Editor: Erlebnispädagogik ist ausgewählt', e.locator('#fErlebnis .chip.on').count() == 1 and 'Erlebnispädagogik' in e.inner_text('#prevCard'))
    e.click('#btnPublish'); e.wait_for_timeout(300)
    check('Editor: unverändert ergibt dieselbe Datei', 'Keine Änderungen' in toast() and gh.log == [], toast())
    e.click('#btnBack'); e.wait_for_timeout(200)

    e.click('#btnNew'); e.wait_for_timeout(200)
    e.fill('#fName', 'Ochs am Berg'); e.click('#btnPublish'); e.wait_for_timeout(300)
    check('Editor: Pflichtfelder fehlen', 'Kurzbeschreibung' in toast() and 'Ablauf' in toast() and gh.log == [] and e.locator('[data-f="kurz"].bad').count() == 1)
    e.fill('#fKurz', 'Anschleichen,solange niemand hinschaut .')
    e.fill('#fAblauf', '- Eine Person steht an der Wand.\n2. Die anderen schleichen sich an.\n\nwer sich bewegt muss zurück')
    e.locator('#fOrt .chip', has_text='Draußen').click()
    e.locator('#fPhasen .chip', has_text='Anfangsphase').click()
    e.locator('#fErlebnis .chip').click()
    e.locator('#fMethode .chip').click()
    check('Editor: Methode in der Vorschau', 'Methode' in e.inner_text('#prevCard'))
    e.locator('#fMini .chip').click()
    check('Editor: Mini-Spiel in der Vorschau', 'Mini-Spiel' in e.inner_text('#prevCard'))
    e.locator('#fIce .chip').click()
    check('Editor: Icebreaker in der Vorschau', 'Icebreaker' in e.inner_text('#prevCard'))
    e.fill('#fRisiken', 'Nicht rennen, wenn der Boden rutschig ist.')
    check('Editor: Vorschau', 'Die anderen schleichen sich an.' in e.inner_text('#prevCard'))
    check('Editor: Felder „Pädagogische Gedanken“ und „Fragen zum Nachgespräch“', e.locator('#fPaed').count() == 1 and e.locator('#fNach').count() == 1)
    check('Editor: Vorschau setzt nur eigene Zeichen', e.locator('#prevCard ul li', has_text='Eine Person steht').count() == 1 and e.locator('#prevCard ol li', has_text='schleichen').count() == 1 and e.locator('#prevCard p', has_text='wer sich bewegt').count() == 1)
    e.click('#tabTxt'); check('Editor: Textdatei-Ansicht', e.inner_text('#prevTxt').startswith('MANNA-SPIEL v1')); e.click('#tabPrev')
    check('Editor: Entwurf gespeichert', 'Ochs am Berg' in (e.evaluate("localStorage.getItem('manna-editor-entwurf')") or ''))
    e.wait_for_timeout(1100); e.keyboard.press('Shift'); e.wait_for_timeout(1100)
    check('Arbeitszeit: im Formular läuft oben die Zeit am Spiel mit', e.locator('#uhrZeile').is_visible() and re.search(r'Zeit am Spiel: 0:0[1-9]', e.inner_text('#uhrZeile')), e.inner_text('#uhrZeile'))
    e.click('#btnPublish'); e.wait_for_timeout(800)
    check('Arbeitszeit: nach dem Veröffentlichen ist die Uhr weg', not e.locator('#uhrZeile').is_visible())
    zt = json.loads(e.evaluate("localStorage.getItem('manna-editor-zeiten')") or '[]')
    check('Arbeitszeit: Veröffentlichen merkt die aktive Zeit am Spiel (wartet ohne Admin-Login auf dem Gerät)', len(zt) == 1 and zt[0]['spiel_id'] == 'ochs-am-berg' and zt[0]['name'] == 'Ochs am Berg'
          and zt[0]['art'] == 'neu' and 1 <= zt[0]['sekunden'] < 120 and zt[0]['begonnen_am'] < zt[0]['beendet_am'], zt)
    e.evaluate("localStorage.removeItem('manna-editor-zeiten')")
    txt = gh.files.get('spiele/ochs-am-berg.txt', '')
    check('Editor: neues Spiel als Textdatei veröffentlicht', gh.log == ['Neues Spiel: Ochs am Berg'] and txt == (
        'MANNA-SPIEL v1\nName: Ochs am Berg\nKurzbeschreibung: Anschleichen,solange niemand hinschaut .\nAlter: Jugendliche (13–17)\n'
        'Personen: ab 6\nOrt: drinnen, draußen\nDauer: -\nGruppenphasen: Anfangsphase\nErlebnispädagogik: ja\nMethode: ja\nMini-Spiel: ja\nIcebreaker: ja\nVeröffentlicht: ' + heute + '\n\nMaterial:\n- keins\n\nAblauf:\n- Eine Person steht an der Wand.\n'
        '2. Die anderen schleichen sich an.\nwer sich bewegt muss zurück\n\nGefahren und Risiken:\nNicht rennen, wenn der Boden rutschig ist.\n'), txt)
    check('Editor: keine automatischen Aufzählungszeichen bei Gefahren', '\n- Nicht rennen' not in txt)
    check('Editor: Wortlaut unverändert (keine Korrekturen)', 'wer sich bewegt muss zurück' in txt and 'Anschleichen,solange' in txt)
    check('Editor: zurück in der Liste, Spiel ist online', e.locator('.game b', has_text='Ochs am Berg').count() == 1 and 'ist online' in e.text_content('#notices'))
    check('Editor: Veröffentlichungen in einem Feld mit Statuszeile, Name, Stand und Uhrzeit', e.locator('#notices .pub.ok').count() == 1 and e.locator('#notices .pub-z').count() == 1
          and 'Alles online · zuletzt' in e.inner_text('#notices .pub-kopf') and e.locator('#pubListe').is_visible() and e.locator('.pub-z.ok b', has_text='Ochs am Berg').count() == 1
          and re.fullmatch(r'\d\d:\d\d', e.inner_text('.pub-z.ok time')) is not None, e.inner_text('#notices'))
    e.click('#notices .pub-kopf')
    check('Editor: Feld lässt sich zuklappen, die Statuszeile bleibt', not e.locator('#pubListe').is_visible() and 'Alles online' in e.inner_text('#notices .pub-kopf'))
    e.click('#notices .pub-kopf')
    check('Editor: Fortschritt zeigt das neue Spiel', 'Heute neue Spiele auf Manna: Ochs am Berg' in fs() and 'Diese Woche: 1' in fs() and '4 / 100 Spiele' in fs(), fs())
    check('Editor: Entwurf nach Veröffentlichen gelöscht', e.evaluate("localStorage.getItem('manna-editor-entwurf')") is None)
    r = build_text(txt)
    check('Editor: Datei besteht den Bau-Schritt', r.returncode == 0, r.stderr)

    # Der Stand kommt aus GitHub, nicht vom Gerät: Eine Änderung von einem anderen Gerät steht genauso da
    kopf = lambda: e.inner_text('#notices .pub-kopf')
    zeile = lambda art, name: e.locator('#notices .pub-z.' + art, has=e.locator('b', has_text=re.compile('^' + re.escape(name) + '$')))
    s1 = gh.extern('Neues Spiel: Testlauf'); gh.laeufe[s1] = {'status': 'in_progress'}
    e.reload(); e.wait_for_timeout(900)
    check('Veröffentlichungen: Änderung von einem anderen Gerät steht da und läuft', zeile('run', '„Testlauf“').count() == 1 and '1 wird veröffentlicht' in kopf() and e.locator('#pubListe').is_visible(), e.inner_text('#notices'))
    # Kommt eine neuere Änderung, bevor der Lauf durch ist, veröffentlicht erst deren Lauf: bis dahin „In der Warteschlange ...“
    s2 = gh.extern('Neues Spiel aus Rohfassung: Testlauf 2')
    gh.laeufe[s1] = {'status': 'completed', 'conclusion': 'success', 'updated_at': gh.iso(60)}; gh.laeufe[s2] = {'status': 'in_progress'}
    e.wait_for_timeout(6800)
    check('Veröffentlichungen: eigener Lauf grün, neuerer läuft noch: „In der Warteschlange ...“ statt „online“', zeile('wait', '„Testlauf“').locator('.pub-t', has_text='In der Warteschlange ...').count() == 1
          and zeile('run', '„Testlauf 2“').count() == 1 and '2 werden veröffentlicht' in kopf(), e.inner_text('#notices'))
    del gh.laeufe[s2]
    e.wait_for_timeout(6800)
    check('Veröffentlichungen: ist der neueste Lauf durch, sind beide online', zeile('ok', '„Testlauf“').locator('.pub-t', has_text='ist online').count() == 1 and zeile('ok', '„Testlauf 2“').count() == 1
          and 'Alles online · zuletzt' in kopf(), e.inner_text('#notices'))
    check('Veröffentlichungen: Zeile „online“ hat einen grünen Punkt', e.evaluate("getComputedStyle(document.querySelector('#notices .pub-z.ok .pub-punkt')).backgroundColor") == 'rgb(60, 140, 90)')
    n = e.locator('#notices .pub-z').count()
    e.locator('#notices .pub-z.ok .x').first.click(); e.reload(); e.wait_for_timeout(900); e.click('#notices .pub-kopf')
    check('Veröffentlichungen: Erledigtes lässt sich einzeln ausblenden und bleibt weg', e.locator('#notices .pub-z').count() == n - 1 and zeile('ok', '„Testlauf 2“').count() == 0, e.inner_text('#notices'))
    # Fehlgeschlagen: rot, nicht ausblendbar, bleibt auch Tage später stehen
    s3 = gh.extern('Spiel überarbeitet: Alter Name → Testlauf 3'); gh.laeufe[s3] = {'status': 'completed', 'conclusion': 'failure'}
    e.reload(); e.wait_for_timeout(900)
    rot = zeile('err', '„Testlauf 3“')
    check('Veröffentlichungen: gescheiterter Lauf steht rot da und sagt, wie es weitergeht', rot.count() == 1 and 'Mit der nächsten Veröffentlichung' in rot.inner_text() and rot.locator('a', has_text='Details').count() == 1
          and '1 fehlgeschlagen' in kopf() and e.locator('#pubListe').is_visible(), e.inner_text('#notices'))
    check('Veröffentlichungen: Rot hat kein Kreuz zum Ausblenden', rot.locator('button.x').count() == 0 and e.locator('#notices .pub-z.ok button.x').count() >= 1)
    e.click('#notices .pub-leeren')
    check('Veröffentlichungen: „Erledigte ausblenden“ lässt Rot stehen', e.locator('#notices .pub-z').count() == 1 and rot.count() == 1 and e.locator('#notices .pub-leeren').count() == 0, e.inner_text('#notices'))
    e.evaluate("localStorage.removeItem('manna-editor-ausgeblendet'); localStorage.setItem('test-zeit-plus', String(10 * 864e5))"); e.reload(); e.wait_for_timeout(900)
    check('Veröffentlichungen: Rot steht auch zehn Tage später noch da, Erledigtes ist dann weg', e.locator('#notices .pub-z').count() == 1 and rot.count() == 1
          and re.fullmatch(r'\d\d\.\d\d\. \d\d:\d\d', rot.locator('time').inner_text()) is not None, e.inner_text('#notices'))
    e.evaluate("localStorage.removeItem('test-zeit-plus')")
    # Der nächste Lauf nimmt den Stand mit: „Neuer Versuch läuft“, danach online. Eine Rohfassung selbst steht nicht in der Liste.
    s4 = gh.extern('Neue Rohfassung: Egal'); gh.laeufe[s4] = {'status': 'in_progress'}
    e.reload(); e.wait_for_timeout(900)
    check('Veröffentlichungen: läuft nach dem Fehler ein neuer Lauf, steht „Neuer Versuch läuft“', zeile('neu', '„Testlauf 3“').locator('.pub-t', has_text='Neuer Versuch läuft').count() == 1
          and e.locator('#notices .pub-z.err').count() == 0 and '1 wird veröffentlicht' in kopf() and 'Egal' not in e.text_content('#notices'), e.inner_text('#notices'))
    del gh.laeufe[s4]
    e.wait_for_timeout(6800)
    check('Veröffentlichungen: klappt der neue Lauf, wird aus Rot „online“', zeile('ok', '„Testlauf 3“').count() == 1 and e.locator('#notices .pub-z.err').count() == 0 and 'Alles online' in kopf(), e.inner_text('#notices'))
    # Scheitert eine Änderung, die nicht in der Liste steht (z. B. eine Rohfassung), steht sie trotzdem rot da
    s5 = gh.extern('Rohfassung überarbeitet: Egal'); gh.laeufe[s5] = {'status': 'completed', 'conclusion': 'failure'}
    e.reload(); e.wait_for_timeout(900)
    check('Veröffentlichungen: auch eine gescheiterte Rohfassung steht rot da', zeile('err', 'Rohfassung überarbeitet: Egal').count() == 1 and '1 fehlgeschlagen' in kopf(), e.inner_text('#notices'))
    del gh.laeufe[s5]
    gh.keine_actions = True; e.reload(); e.wait_for_timeout(900)
    check('Veröffentlichungen: ohne „Actions: Read-only“ steht „Stand unbekannt“', 'Stand unbekannt' in kopf() and e.locator('#notices .pub-z.unklar').count() >= 1 and e.locator('#notices .pub-z.ok').count() == 0, e.inner_text('#notices'))
    gh.keine_actions = False
    e.evaluate("localStorage.removeItem('manna-editor-laeufe')"); e.reload(); e.wait_for_timeout(600)

    e.click('#btnNew'); e.fill('#fName', 'simon says'); e.fill('#fKurz', 'x'); e.fill('#fAblauf', 'x'); e.click('#btnPublish'); e.wait_for_timeout(300)
    check('Editor: doppelter Name abgelehnt', 'gibt es schon' in toast() and len(gh.log) == 1, toast())
    e.click('#btnBack'); e.wait_for_timeout(200)
    check('Editor: Rückfrage bei ungespeicherten Änderungen', e.locator('#modal:not([hidden])').count() == 1)
    e.locator('#mBtns button', has_text='Entwurf verwerfen').click(); e.wait_for_timeout(200)

    e.locator('.game', has_text='Ochs am Berg').click(); e.wait_for_timeout(200)
    e.fill('#fName', 'Ochs am Berg (Variante)'); e.click('#btnPublish'); e.wait_for_timeout(800)
    check('Editor: umbenennen in einem Commit', len(gh.log) == 2 and 'spiele/ochs-am-berg-variante.txt' in gh.files and 'spiele/ochs-am-berg.txt' not in gh.files, gh.log)
    gh.change_elsewhere('spiele/ochs-am-berg-variante.txt', gh.files['spiele/ochs-am-berg-variante.txt'].replace('Veröffentlicht: ' + heute, 'Veröffentlicht: 2026-01-05'))
    e.reload(); e.wait_for_timeout(700)
    e.locator('.game', has_text='Variante').click(); e.wait_for_timeout(200)
    e.fill('#fTipp', 'Alter Termin bleibt.'); e.click('#btnPublish'); e.wait_for_timeout(800)
    check('Editor: Bearbeiten behält das Veröffentlicht-Datum', 'Veröffentlicht: 2026-01-05\n' in gh.files['spiele/ochs-am-berg-variante.txt'] and 'Alter Termin bleibt.' in gh.files['spiele/ochs-am-berg-variante.txt'], gh.files['spiele/ochs-am-berg-variante.txt'][:300])
    check('Editor: älteres Spiel zählt nicht als heute neu', 'Wir brauchen Spiiiele' in fs() and '4 / 100 Spiele' in fs(), fs())

    e.locator('.game', has_text='Zeitungsschlagen').click(); e.wait_for_timeout(200)
    gh.change_elsewhere('spiele/zeitungsschlagen.txt', gh.files['spiele/zeitungsschlagen.txt'].replace('ca. 10 Minuten', 'ca. 12 Minuten'))
    e.fill('#fDauer', 'ca. 15 Minuten'); e.click('#btnPublish'); e.wait_for_timeout(500)
    check('Editor: Warnung bei Änderung auf anderem Gerät', 'anderen Gerät geändert' in e.inner_text('#mMsg'))
    e.locator('#mBtns button', has_text='Abbrechen').click(); e.wait_for_timeout(300)
    check('Editor: abgebrochen, nichts überschrieben', 'ca. 12 Minuten' in gh.files['spiele/zeitungsschlagen.txt'] and len(gh.log) == 3)
    check('Editor: Entwurf bleibt', 'ca. 15 Minuten' in (e.evaluate("localStorage.getItem('manna-editor-entwurf')") or ''))
    e.click('#btnBack'); e.wait_for_timeout(200); e.locator('#mBtns button', has_text='Zur Liste').click(); e.wait_for_timeout(200)
    e.locator('.game', has_text='Simon').click(); e.wait_for_timeout(200)
    e.fill('#fDauer', 'ca. 3 Minuten'); e.click('#btnBack'); e.wait_for_timeout(200); e.locator('#mBtns button', has_text='Zur Liste').click(); e.wait_for_timeout(200)
    d = e.evaluate("localStorage.getItem('manna-editor-entwurf')") or ''
    check('Editor: Entwürfe je Spiel getrennt (kein Überschreiben)', 'ca. 15 Minuten' in d and 'ca. 3 Minuten' in d, d[:200])
    e.locator('.game', has_text='Zeitungsschlagen').click(); e.wait_for_timeout(200)
    check('Editor: Entwurf beim richtigen Spiel angeboten', e.locator('#draftBox:not([hidden])').count() == 1)
    e.click('#dRestore'); e.wait_for_timeout(200)
    e.click('#btnPublish'); e.wait_for_timeout(500)
    e.locator('#mBtns button', has_text='Trotzdem überschreiben').click(); e.wait_for_timeout(800)
    check('Editor: bewusst überschreiben', 'ca. 15 Minuten' in gh.files['spiele/zeitungsschlagen.txt'] and gh.log[-1] == 'Spiel überarbeitet: Zeitungsschlagen')

    e.locator('.game', has_text='Variante').click(); e.wait_for_timeout(200)
    e.click('#btnDelete'); e.wait_for_timeout(200)
    check('Editor: Löschen fragt nach', 'wirklich' in e.inner_text('#mMsg'))
    e.locator('#mBtns button', has_text='Löschen').click(); e.wait_for_timeout(800)
    check('Editor: Spiel gelöscht', 'spiele/ochs-am-berg-variante.txt' not in gh.files and gh.log[-1] == 'Spiel gelöscht: Ochs am Berg (Variante)' and e.locator('.game b', has_text='Variante').count() == 0)

    # Rohfassungen: nur im Editor, erst „Veröffentlichen“ bringt sie in die App
    roh = open(os.path.join(ROOT, 'tests', 'testspiele', 'simon-says.txt'), encoding='utf-8').read().replace('Name: Simon Says', 'Name: Rohes Spiel')
    gh.change_elsewhere('rohfassungen/rohes-spiel.txt', roh)
    e.reload(); e.wait_for_timeout(700)
    check('Editor: Rohfassung markiert in der Liste', e.locator('.game.roh b', has_text='Rohes Spiel').count() == 1 and e.locator('.game.roh .tag').count() == 1)
    check('Editor: Zähler nennt Rohfassungen', '1 Rohfassung' in e.inner_text('#listCount'), e.inner_text('#listCount'))
    e.evaluate("localStorage.setItem('test-modus-frei','1');localStorage.removeItem('manna-editor-modus')"); e.reload(); e.wait_for_timeout(700)
    namen = e.locator('#gameList .game b').all_inner_texts()
    check('Arbeitsmodus: Editor startet damit und zeigt nur Rohfassungen', len(namen) == 1 and namen[0].startswith('Rohes Spiel') and e.inner_text('#btnModus') == 'Alle Spiele zeigen' and e.inner_text('#listCount') == '1 Rohfassung offen', namen)
    e.click('#btnModus'); e.wait_for_timeout(150)
    check('Arbeitsmodus: alle Spiele bleiben über den Knopf erreichbar', e.locator('#gameList .game').count() >= 3 and e.inner_text('#btnModus') == 'Zum Arbeitsmodus')
    e.evaluate("localStorage.removeItem('test-modus-frei')")
    e.select_option('#inArt', 'roh'); e.wait_for_timeout(100)
    check('Editor: Filter „Nur Rohfassungen“', e.locator('.game').count() == 1 and e.locator('.game.roh', has_text='Rohes Spiel').count() == 1, e.locator('.game b').all_inner_texts())
    e.select_option('#inArt', 'live'); e.wait_for_timeout(100)
    check('Editor: Filter „Nur veröffentlichte“', e.locator('.game.roh').count() == 0 and e.locator('.game').count() >= 2)
    e.select_option('#inArt', 'alle'); e.wait_for_timeout(100)
    e.locator('.game', has_text='Rohes Spiel').click(); e.wait_for_timeout(200)
    check('Editor: Rohfassung zeigt Hinweis und beide Knöpfe', e.is_visible('#rohInfo') and e.is_visible('#btnRoh') and e.is_visible('#btnPublish'))
    n = len(gh.log)
    e.fill('#fTipp', 'Geht auch zu zweit.'); e.click('#btnRoh'); e.wait_for_timeout(800)
    check('Editor: Rohfassung speichern bleibt im Ordner rohfassungen', len(gh.log) == n + 1 and gh.log[-1] == 'Rohfassung überarbeitet: Rohes Spiel'
          and 'Geht auch zu zweit.' in gh.files['rohfassungen/rohes-spiel.txt'] and 'spiele/rohes-spiel.txt' not in gh.files, gh.log)
    check('Editor: Rohfassung bekommt kein Veröffentlicht-Datum', 'Veröffentlicht:' not in gh.files['rohfassungen/rohes-spiel.txt'])
    check('Editor: Rohfassung bekommt ein Angelegt-Datum', 'Angelegt: ' + heute + '\n' in gh.files['rohfassungen/rohes-spiel.txt'])
    check('Editor: Rohfassung speichern meldet nichts als veröffentlicht', 'Rohfassung' in toast() and 'Rohes Spiel' not in e.text_content('#notices'), toast())
    e.locator('.game', has_text='Rohes Spiel').click(); e.wait_for_timeout(200)
    e.click('#btnPublish'); e.wait_for_timeout(800)
    check('Editor: Rohfassung veröffentlichen verschiebt nach spiele/ in einem Commit', len(gh.log) == n + 2 and gh.log[-1] == 'Neues Spiel aus Rohfassung: Rohes Spiel'
          and 'spiele/rohes-spiel.txt' in gh.files and 'rohfassungen/rohes-spiel.txt' not in gh.files, gh.log)
    check('Editor: Rohfassung veröffentlichen setzt das heutige Datum', 'Veröffentlicht: ' + heute + '\n' in gh.files['spiele/rohes-spiel.txt'])
    check('Editor: veröffentlichtes Spiel ohne Angelegt-Datum', 'Angelegt:' not in gh.files['spiele/rohes-spiel.txt'])
    check('Editor: Fortschritt zählt nur veröffentlichte Spiele', 'Heute neue Spiele auf Manna: Rohes Spiel' in fs() and '4 / 100 Spiele' in fs(), fs())
    check('Editor: veröffentlichtes Spiel ohne Rohfassungs-Knopf', (e.locator('.game', has_text='Rohes Spiel').click() or e.wait_for_timeout(200) or True) and not e.is_visible('#btnRoh') and not e.is_visible('#rohInfo'))
    e.click('#btnBack'); e.wait_for_timeout(200)
    e.click('#btnNew'); e.wait_for_timeout(200)
    e.fill('#fName', 'Simon Says'); e.click('#btnRoh'); e.wait_for_timeout(300)
    check('Editor: neue Rohfassung mit vorhandenem Namen abgelehnt', len(gh.log) == n + 2)
    e.fill('#fName', 'Ganz neu'); e.fill('#fKurz', 'Kurz.'); e.fill('#fAblauf', 'Los geht es.'); e.click('#btnRoh'); e.wait_for_timeout(800)
    check('Editor: neues Spiel direkt als Rohfassung', gh.log[-1] == 'Neue Rohfassung: Ganz neu' and 'rohfassungen/ganz-neu.txt' in gh.files, gh.log)
    gh.change_elsewhere('rohfassungen/nachts-in-palermo.txt', gh.files['spiele/simon-says.txt'].replace('Simon Says', 'Nachts in Palermo'))
    e.locator('.game', has_text='Ganz neu').click(); e.wait_for_timeout(200)
    e.fill('#fName', 'Nachts in Palermo'); e.click('#btnRoh'); e.wait_for_timeout(500)
    check('Editor: Namensprüfung beim Speichern über beide Ordner', 'gibt es' in toast() and 'rohfassungen/ganz-neu.txt' in gh.files, toast())
    e.click('#btnBack'); e.locator('#mBtns button', has_text='Entwurf verwerfen').click(); e.wait_for_timeout(200)
    # Gelände-/Stadtspiele: ablegen statt löschen. Raus aus App, Liste und Zähler, über den Filter wieder abrufbar
    e.locator('.game', has_text='Rohes Spiel').click(); e.wait_for_timeout(200)
    check('Editor: veröffentlichtes Spiel hat den Ablege-Knopf', e.is_visible('#btnGel') and e.inner_text('#btnGel') == 'Zu Gelände-/Stadtspielen' and not e.is_visible('#gelInfo'))
    n = len(gh.log)
    e.click('#btnGel'); e.wait_for_timeout(200)
    check('Editor: Ablegen fragt bei veröffentlichten Spielen nach', 'Gelände-/Stadtspielen legen' in e.inner_text('#mMsg') and len(gh.log) == n)
    e.locator('#mBtns button', has_text='Ablegen').click(); e.wait_for_timeout(800)
    check('Editor: Ablegen verschiebt nach gelaendespiele/ in einem Commit', len(gh.log) == n + 1 and gh.log[-1] == 'Zu den Gelände-/Stadtspielen gelegt: Rohes Spiel'
          and 'gelaendespiele/rohes-spiel.txt' in gh.files and 'spiele/rohes-spiel.txt' not in gh.files, gh.log)
    check('Editor: abgelegtes Spiel behält sein Veröffentlicht-Datum', 'Veröffentlicht: ' + heute + '\n' in gh.files.get('gelaendespiele/rohes-spiel.txt', ''))
    check('Editor: abgelegtes Spiel fehlt in Liste und Fortschritt', e.locator('.game b', has_text='Rohes Spiel').count() == 0 and '3 / 100 Spiele' in fs(), fs())
    check('Editor: Zähler nennt abgelegte Gelände-/Stadtspiele', 'dazu 1 Gelände-/Stadtspiel abgelegt' in e.inner_text('#listCount'), e.inner_text('#listCount'))
    check('Editor: Ablegen meldet, dass das Spiel aus der App geht', 'Rohes Spiel“ abgelegt' in e.text_content('#notices'), e.text_content('#notices'))
    e.select_option('#inArt', 'gel'); e.wait_for_timeout(100)
    check('Editor: Filter „Gelände-/Stadtspiele“', e.locator('.game').count() == 1 and e.locator('.game.gel .tag', has_text='Gelände-/Stadtspiel').count() == 1, e.locator('.game b').all_inner_texts())
    e.locator('.game', has_text='Rohes Spiel').click(); e.wait_for_timeout(200)
    check('Editor: abgelegtes Spiel zeigt Hinweis und alle Knöpfe', e.is_visible('#gelInfo') and e.inner_text('#btnGel') == 'Speichern' and e.is_visible('#btnRoh') and e.is_visible('#btnPublish') and e.is_visible('#btnDelete'))
    e.fill('#fTipp', 'Im Wald spielen.'); e.click('#btnGel'); e.wait_for_timeout(800)
    check('Editor: abgelegtes Spiel speichern bleibt in gelaendespiele/', len(gh.log) == n + 2 and gh.log[-1] == 'Gelände-/Stadtspiel überarbeitet: Rohes Spiel'
          and 'Im Wald spielen.' in gh.files.get('gelaendespiele/rohes-spiel.txt', '') and 'spiele/rohes-spiel.txt' not in gh.files, gh.log)
    e.locator('.game', has_text='Rohes Spiel').click(); e.wait_for_timeout(200)
    e.click('#btnPublish'); e.wait_for_timeout(800)
    check('Editor: abgelegtes Spiel wieder veröffentlichen', len(gh.log) == n + 3 and gh.log[-1] == 'Gelände-/Stadtspiel veröffentlicht: Rohes Spiel'
          and 'spiele/rohes-spiel.txt' in gh.files and 'gelaendespiele/rohes-spiel.txt' not in gh.files, gh.log)
    check('Editor: Filter „Gelände-/Stadtspiele“ ist danach leer', e.locator('.game').count() == 0)
    e.select_option('#inArt', 'alle'); e.wait_for_timeout(100)
    check('Editor: zurückgeholtes Spiel zählt wieder', e.locator('.game b', has_text='Rohes Spiel').count() == 1 and '4 / 100 Spiele' in fs() and 'abgelegt' not in e.inner_text('#listCount'), fs())
    e.locator('.game', has_text='Ganz neu').click(); e.wait_for_timeout(200)
    e.click('#btnGel'); e.wait_for_timeout(800)
    check('Editor: Rohfassung ablegen ohne Nachfrage', gh.log[-1] == 'Zu den Gelände-/Stadtspielen gelegt: Ganz neu' and 'gelaendespiele/ganz-neu.txt' in gh.files
          and 'rohfassungen/ganz-neu.txt' not in gh.files and 'Angelegt: ' + heute + '\n' in gh.files.get('gelaendespiele/ganz-neu.txt', ''), gh.log)
    e.click('#btnNew'); e.wait_for_timeout(200)
    check('Editor: neues Spiel ohne Ablege-Knopf', not e.is_visible('#btnGel'))
    m = len(gh.log)
    e.fill('#fName', 'Ganz neu'); e.fill('#fKurz', 'Kurz.'); e.fill('#fAblauf', 'Los.'); e.click('#btnPublish'); e.wait_for_timeout(300)
    check('Editor: Name eines abgelegten Spiels bleibt vergeben', len(gh.log) == m)
    e.click('#btnBack'); e.locator('#mBtns button', has_text='Entwurf verwerfen').click(); e.wait_for_timeout(200)
    e.select_option('#inArt', 'gel'); e.wait_for_timeout(100)
    e.locator('.game', has_text='Ganz neu').click(); e.wait_for_timeout(200)
    e.click('#btnRoh'); e.wait_for_timeout(800)
    check('Editor: abgelegtes Spiel zurück zu den Rohfassungen', 'rohfassungen/ganz-neu.txt' in gh.files and 'gelaendespiele/ganz-neu.txt' not in gh.files, gh.log)
    e.select_option('#inArt', 'alle'); e.wait_for_timeout(100)
    # Sortierung „Neueste zuerst“: Rohfassungen nach Angelegt, veröffentlichte nach Veröffentlicht, ohne Datum unten
    alt = roh.replace('Name: Rohes Spiel', 'Name: Aaa Alte Rohfassung').replace('\n\n', '\nAngelegt: 2020-01-02\n\n', 1)
    gh.change_elsewhere('rohfassungen/aaa-alte-rohfassung.txt', alt)
    e.reload(); e.wait_for_timeout(700)
    namen = lambda: e.locator('.game b').all_inner_texts()
    check('Editor: Sortierung A–Z ist voreingestellt', e.input_value('#inSort') == 'az' and namen()[0].startswith('Aaa Alte Rohfassung'), namen())
    e.select_option('#inSort', 'neu'); e.wait_for_timeout(100)
    nn = e.eval_on_selector_all('.game b', 'els => els.map(x => x.firstChild.textContent.trim())')
    check('Editor: „Neueste zuerst“ sortiert nach Datum', nn.index('Ganz neu') < nn.index('Aaa Alte Rohfassung') and nn.index('Rohes Spiel') < nn.index('Aaa Alte Rohfassung')
          and nn.index('Aaa Alte Rohfassung') < nn.index('Simon Says'), nn)
    check('Editor: „Neueste zuerst“ zeigt das Datum', 'angelegt am 02.01.2020' in e.inner_text('.game:has-text("Aaa Alte")'), e.inner_text('.game:has-text("Aaa Alte")'))
    e.reload(); e.wait_for_timeout(700)
    check('Editor: Sortierung bleibt nach Neuladen', e.input_value('#inSort') == 'neu')
    e.select_option('#inSort', 'az'); e.wait_for_timeout(100)

    e.set_viewport_size({'width': 390, 'height': 844}); e.click('#btnNew'); e.wait_for_timeout(200)
    check('Editor: Handy ohne seitliches Scrollen', e.evaluate("document.documentElement.scrollWidth<=window.innerWidth"))
    e.click('#btnBack'); e.wait_for_timeout(200)
    e.click('#btnLogout'); e.locator('#mBtns button', has_text='Abmelden').click(); e.wait_for_timeout(200)
    check('Editor: Abmelden löscht den Schlüssel', e.evaluate("localStorage.getItem('manna-editor-token')") is None and e.locator('#vLogin:not([hidden])').count() == 1)
    check('Editor: keine JavaScript-Fehler (auch keine CSP-Verstöße)', not errs, '; '.join(errs))
    b.close()

def editor_artikel_checks(p):
    print('Editor: Pädagogischer Kram')
    errs = []
    d = os.path.join(ROOT, 'artikel')
    start = {'artikel/' + f: open(os.path.join(d, f), encoding='utf-8').read() for f in os.listdir(d) if f.endswith('.txt')}
    start['js/artikel.js'] = open(os.path.join(ROOT, 'js', 'artikel.js'), encoding='utf-8').read()
    start['spiele/simon-says.txt'] = open(os.path.join(ROOT, 'tests', 'testspiele', 'simon-says.txt'), encoding='utf-8').read()
    gh = FakeGitHub(start)
    def gebaut():
        # js/artikel.js muss genau das sein, was der Bau-Schritt aus den Artikeln im (nachgebauten) Repo macht
        with tempfile.TemporaryDirectory() as t:
            for k, v in gh.files.items():
                if k.startswith('artikel/'): open(os.path.join(t, k.split('/')[-1]), 'w', encoding='utf-8').write(v)
            r = subprocess.run(['node', os.path.join(ROOT, 'tools', 'build-artikel.js'), t, os.path.join(t, 'a.js')], capture_output=True, text=True)
            return r.returncode == 0 and open(os.path.join(t, 'a.js'), encoding='utf-8').read() == gh.files.get('js/artikel.js')
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    ctx.route('https://api.github.com/**', gh.handle)
    ctx.add_init_script("try{localStorage.setItem('manna-editor-token','testtoken')}catch(e){}")
    ctx.add_init_script("try{localStorage.setItem('manna-editor-modus','alle')}catch(e){}")   # Editor startet sonst im Arbeitsmodus
    e = ctx.new_page(); e.on('pageerror', lambda x: errs.append(str(x))); e.on('console', (lambda c: errs.append('CSP: ' + c.text) if 'Content Security Policy' in c.text else None))
    toast = lambda: e.inner_text('#toast')
    art = lambda t: e.locator('#artList .game', has_text=t)
    e.goto(EDITOR); e.wait_for_timeout(700)
    titel = e.locator('#artList .game b').all_inner_texts()
    check('Artikel: Liste in der Reihenfolge der Kacheln', [t.replace('VERSTECKT', '').strip() for t in titel] == ['Gruppenphasen', 'Vier-Ohren-Modell', 'Kleingruppen leiten', 'Sicherheit', 'Erlebnispädagogik'], titel)
    check('Artikel: versteckte markiert und gezählt', e.locator('#artList .game.roh').count() == 2 and '2 versteckt' in e.inner_text('#artCount'), e.inner_text('#artCount'))

    art('Gruppenphasen').click(); e.wait_for_timeout(200)
    check('Artikel: Formular gefüllt', e.input_value('#aTitel') == 'Gruppenphasen' and 'Grundwissen' in e.input_value('#aKachel') and '## Anfangsphase {anfang}' in e.input_value('#aText'))
    check('Artikel: Notiz aus dem Kopf bleibt sichtbar', e.input_value('#aText').startswith('// Die Sprungmarken'))
    check('Artikel: Vorschau zeigt Kachel und Abschnitte', 'Grundwissen' in e.inner_text('#aPrevCard .kachel-vorschau') and e.locator('#aPrevCard h3', has_text='Anfangsphase').count() == 1)
    check('Artikel: Adresse für Links wird angezeigt', 'gruppenphasen' in e.inner_text('#artIdInfo'))
    e.click('#btnArtPublish'); e.wait_for_timeout(300)
    check('Artikel: unverändert, nichts gespeichert', 'Keine Änderungen' in toast() and gh.log == [], toast())
    e.fill('#aText', e.input_value('#aText').replace(' {anfang}', '')); e.click('#btnArtPublish'); e.wait_for_timeout(300)
    check('Artikel: Gruppenphasen behalten ihre Sprungmarken', '{anfang}' in toast() and gh.log == [], toast())
    e.fill('#aText', e.input_value('#aText').replace('## Anfangsphase', '## Anfangsphase {anfang}')); e.click('#btnArtHide'); e.wait_for_timeout(300)
    check('Artikel: Gruppenphasen lassen sich nicht verstecken', 'nicht versteckt' in toast() and gh.log == [], toast())
    e.click('#btnArtBack'); e.wait_for_timeout(200)
    if e.locator('#modal:not([hidden])').count(): e.locator('#mBtns button', has_text='Entwurf verwerfen').click(); e.wait_for_timeout(200)

    art('Kleingruppen').click(); e.wait_for_timeout(200)
    e.fill('#aKachel', 'Tipps für deine Kleingruppe.'); e.fill('#aTitel', 'Kleingruppen gut leiten')
    e.click('#btnArtPublish'); e.wait_for_timeout(800)
    k = gh.files.get('artikel/30-kleingruppen.txt', '')
    check('Artikel: bearbeitet, Datei und Platz bleiben', gh.log == ['Artikel überarbeitet: Kleingruppen leiten → Kleingruppen gut leiten'] and k.startswith('# Kleingruppen gut leiten\nKachel: Tipps für deine Kleingruppe.\n'), gh.log)
    check('Artikel: js/artikel.js im selben Commit neu gebaut (wie der Bau-Schritt)', gebaut() and '"Tipps für deine Kleingruppe."' in gh.files['js/artikel.js'])
    check('Artikel: zurück in der Liste, Hinweis „ist online“', art('Kleingruppen gut leiten').count() == 1 and e.locator('#notices .pub-z.ok', has_text='Artikel „Kleingruppen gut leiten“').locator('.pub-t', has_text='ist online').count() == 1, e.text_content('#notices'))

    e.click('#btnArtNew'); e.wait_for_timeout(200)
    e.fill('#aTitel', 'Andachten vorbereiten'); e.click('#btnArtPublish'); e.wait_for_timeout(300)
    check('Artikel: Pflichtfeld Kachel fehlt', 'Text auf der Kachel' in toast() and len(gh.log) == 1 and e.locator('[data-a="kachel"].bad').count() == 1, toast())
    e.fill('#aKachel', 'So wird eine Andacht lebendig.')
    e.fill('#aText', 'Eine Andacht muss nicht lang sein.\n\n## Vorbereitung\n- Bibeltext aussuchen\n- Frage überlegen\n### Zeit\nFünf Minuten reichen.\n// Notiz nur für mich')
    check('Artikel: Vorschau mit Abschnitt, Aufzählung und Unterpunkt', e.locator('#aPrevCard h3', has_text='Vorbereitung').count() == 1 and e.locator('#aPrevCard li', has_text='Frage').count() == 1 and e.locator('#aPrevCard h4', has_text='Zeit').count() == 1 and 'Notiz nur für mich' not in e.inner_text('#aPrevCard'))
    e.click('#aTabTxt'); check('Artikel: Textdatei-Ansicht', e.inner_text('#aPrevTxt').startswith('# Andachten vorbereiten\nKachel: So wird')); e.click('#aTabPrev')
    check('Artikel: Entwurf gespeichert', 'Andachten vorbereiten' in (e.evaluate("localStorage.getItem('manna-editor-entwurf')") or ''))
    e.fill('#aText', e.input_value('#aText') + '\n#### zu tief'); e.click('#btnArtPublish'); e.wait_for_timeout(300)
    check('Artikel: Formatfehler wird gemeldet, nichts gespeichert', 'unbekannte Überschrift' in toast() and len(gh.log) == 1, toast())
    e.fill('#aText', e.input_value('#aText').replace('\n#### zu tief', '')); e.click('#btnArtPublish'); e.wait_for_timeout(800)
    n = gh.files.get('artikel/60-andachten-vorbereiten.txt', '')
    check('Artikel: neuer Artikel ans Ende (nächste Zehnernummer)', gh.log[-1] == 'Neuer Artikel: Andachten vorbereiten' and n.startswith('# Andachten vorbereiten\nKachel: So wird eine Andacht lebendig.\n\nEine Andacht'), (gh.log, n[:80]))
    check('Artikel: neuer Artikel ist in js/artikel.js', gebaut() and '"id": "andachten-vorbereiten"' in gh.files['js/artikel.js'])
    check('Artikel: Entwurf nach Veröffentlichen gelöscht', 'Andachten' not in (e.evaluate("localStorage.getItem('manna-editor-entwurf')") or ''))
    e.click('#btnArtNew'); e.fill('#aTitel', 'Kleingruppen'); e.fill('#aKachel', 'x'); e.click('#btnArtPublish'); e.wait_for_timeout(300)
    check('Artikel: vorhandene Adresse abgelehnt', 'gibt es schon' in toast() and len(gh.log) == 2, toast())
    e.fill('#aTitel', 'Geheim'); e.click('#btnArtHide'); e.wait_for_timeout(800)
    check('Artikel: neuer Artikel direkt versteckt', gh.log[-1] == 'Neuer versteckter Artikel: Geheim' and 'Versteckt: ja' in gh.files.get('artikel/70-geheim.txt', '') and '"Geheim"' not in gh.files['js/artikel.js'] and gebaut(), gh.log)

    art('Sicherheit').click(); e.wait_for_timeout(200)
    check('Artikel: versteckter Artikel zeigt Hinweis', e.is_visible('#artHiddenInfo'))
    e.click('#btnArtPublish'); e.wait_for_timeout(800)
    s2 = gh.files['artikel/40-sicherheit.txt']
    check('Artikel: versteckten Artikel veröffentlichen', gh.log[-1] == 'Artikel veröffentlicht: Sicherheit' and 'Versteckt: ja' not in s2 and '// ENTWURF' in s2 and '"id": "sicherheit"' in gh.files['js/artikel.js'] and gebaut(), gh.log)
    art('Sicherheit').click(); e.wait_for_timeout(200); e.click('#btnArtHide'); e.wait_for_timeout(800)
    check('Artikel: wieder verstecken nimmt ihn aus der App', gh.log[-1] == 'Artikel versteckt: Sicherheit' and '"id": "sicherheit"' not in gh.files['js/artikel.js'] and gebaut(), gh.log)

    art('Vier-Ohren').click(); e.wait_for_timeout(200)
    nlog = len(gh.log)
    gh.change_elsewhere('artikel/20-vier-ohren.txt', gh.files['artikel/20-vier-ohren.txt'].replace('Missverständnisse', 'Viele Missverständnisse'))
    e.fill('#aUntertitel', 'Vier Seiten einer Nachricht'); e.click('#btnArtPublish'); e.wait_for_timeout(500)
    check('Artikel: Warnung bei Änderung auf anderem Gerät', 'anderen Gerät geändert' in e.inner_text('#mMsg'))
    e.locator('#mBtns button', has_text='Abbrechen').click(); e.wait_for_timeout(300)
    check('Artikel: abgebrochen, nichts überschrieben', 'Viele Missverständnisse' in gh.files['artikel/20-vier-ohren.txt'] and len(gh.log) == nlog)
    e.click('#btnArtBack'); e.wait_for_timeout(200); e.locator('#mBtns button', has_text='Zur Liste').click(); e.wait_for_timeout(200)
    art('Erlebnis').click(); e.wait_for_timeout(200)
    e.fill('#aKachel', 'Gemeinsam erleben'); e.click('#btnArtHide'); e.wait_for_timeout(500)
    check('Artikel: anderer Artikel geändert, erst neu laden (js/artikel.js bliebe sonst veraltet)', 'anderer Artikel' in toast() and len(gh.log) == nlog, toast())
    e.click('#btnArtBack'); e.wait_for_timeout(200); e.locator('#mBtns button', has_text='Zur Liste').click(); e.wait_for_timeout(200)
    e.reload(); e.wait_for_timeout(700)
    art('Erlebnis').click(); e.wait_for_timeout(200)
    check('Artikel: Entwurf je Artikel wird angeboten', e.is_visible('#artDraftBox'))
    e.click('#aRestore'); e.click('#btnArtHide'); e.wait_for_timeout(800)
    check('Artikel: nach Neuladen gespeichert', gh.log[-1] == 'Versteckter Artikel überarbeitet: Erlebnispädagogik' and 'Kachel: Gemeinsam erleben' in gh.files['artikel/50-erlebnispaedagogik.txt'] and 'Viele Missverständnisse' in gh.files['js/artikel.js'] and gebaut(), gh.log)
    check('Artikel: Spiele bleiben unberührt', e.locator('#gameList .game').count() == 1)

    e.set_viewport_size({'width': 390, 'height': 844}); e.click('#btnArtNew'); e.wait_for_timeout(200)
    check('Artikel: Handy ohne seitliches Scrollen', e.evaluate("document.documentElement.scrollWidth<=window.innerWidth"))
    check('Artikel: Handy, beide Knöpfe sichtbar', e.is_visible('#btnArtHide') and e.is_visible('#btnArtPublish'))
    check('Artikel: keine JavaScript-Fehler (auch keine CSP-Verstöße)', not errs, '; '.join(errs))
    b.close()

def build_text(txt):
    with tempfile.TemporaryDirectory() as t:
        name = re.search(r'^Name: (.+)$', txt, re.M).group(1)
        slug = re.sub(r'[^a-z0-9]+', '-', name.lower().replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue').replace('ß', 'ss')).strip('-')
        open(os.path.join(t, slug + '.txt'), 'w', encoding='utf-8').write(txt)
        return build(t, os.path.join(t, 'alle.json'))

def gameshows_aus_checks(p):
    print('Gameshows ausgeblendet')
    errs = []
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': 1280, 'height': 800}, service_workers='block')
    m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
    m.goto(URL); m.wait_for_timeout(400)
    if m.locator('#clDialog.show').count(): m.click('#clX')
    check('Aus: Startseite nur Spielesammlung und Pädagogischer Kram', [t for t, v in zip(m.locator('#home .gcard .wbar').all_inner_texts(), [m.locator('#home .gcard').nth(i).is_visible() for i in range(m.locator('#home .gcard').count())]) if v] == ['Spielesammlung', 'Pädagogik'])
    check('Aus: kein Hinweis auf Gameshows auf der Startseite', m.locator('#perkShows').count() == 0 and 'Gameshows' not in m.inner_text('#info'))
    check('Aus: Code ist noch da (Seiten vorhanden)', m.locator('#showsScreen').count() == 1 and m.locator('#gmenu').count() == 1 and m.locator('#timerScreen').count() == 1 and m.locator('#ownScreen').count() == 1)
    for n in ['shows', 'gmenu', 'board', 'timer', 'own', 'ownplay']:
        m.evaluate(f"showScreen('{n}')"); m.wait_for_timeout(50)
        check(f'Aus: Seite „{n}“ führt zur Startseite', m.locator('#home.show').count() == 1 and m.evaluate('screenName') == 'home')
    m.click('#gcColl'); m.wait_for_timeout(300)
    check('Aus: Spielesammlung geht', m.locator('#collScreen.show').count() == 1)
    m.click('#btnCollBack'); m.wait_for_timeout(150); m.click('#gcPaed'); m.wait_for_timeout(200)
    check('Aus: Pädagogischer Kram geht', m.locator('#paedScreen.show').count() == 1)
    m.evaluate("localStorage.setItem('manna_gameshows','1')"); m.reload(); m.wait_for_timeout(400)
    if m.locator('#clDialog.show').count(): m.click('#clX')
    check('Test-Schalter: Gameshows wieder sichtbar', m.locator('#gcShows').is_visible())
    check('Gameshows aus: keine JavaScript-Fehler', not errs, errs)
    b.close()

def mobile_checks(p):
    print('Handy und Tablet')
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    msg = 'Diese Funktion ist aktuell nur auf einem Laptop oder PC verfügbar.'
    geraete = {
        'iPhone': dict(p.devices['iPhone 13']),
        'iPad (meldet sich als Mac)': dict(viewport={'width': 1024, 'height': 1366}, has_touch=True, is_mobile=False,
            user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15'),
        'Android-Tablet': dict(viewport={'width': 1280, 'height': 800}, has_touch=True,
            user_agent='Mozilla/5.0 (Linux; Android 14; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'),
    }
    for name, opts in geraete.items():
        opts.pop('default_browser_type', None)
        ctx = gameshows_an(b.new_context(**opts)); m = ctx.new_page(); m.goto(URL); m.wait_for_timeout(400)
        if m.locator('#clDialog.show').count(): m.click('#clX')
        for card, screen in [('#gcShows', '#showsScreen')]:
            m.click(card); m.wait_for_timeout(200)
            ok = m.locator('#dialog.show').count() == 1 and m.inner_text('#dMsg') == msg and not m.locator('#dNo').is_visible()
            check(f'{name}: {card} zeigt Hinweis statt Start', ok and m.locator('#home.show').count() == 1 and m.locator(screen + '.show').count() == 0)
            m.click('#dYes'); m.wait_for_timeout(150)
        m.click('#gcColl'); m.wait_for_timeout(300)
        check(f'{name}: Spielesammlung bleibt nutzbar', m.locator('#collScreen.show').count() == 1)
        m.wait_for_timeout(300)
        box = m.evaluate("(()=>{const r=document.querySelector('#collTitle').getBoundingClientRect();return [r.left,r.right,innerWidth]})()")
        check(f'{name}: Überschrift „Spielesammlung“ passt in die Breite', box[0] >= 0 and box[1] <= box[2], box)
        if name == 'iPhone':
            check('iPhone: Filter eingeklappt, Suchfeld oben', not m.locator('#filters').is_visible() and m.locator('#btnFilterToggle').is_visible() and m.locator('#collSearch').is_visible())
            m.fill('#collSearch', 'Mafia'); m.wait_for_timeout(250)
            top = m.evaluate("document.querySelector('.game-row').getBoundingClientRect().top")
            check('iPhone: Treffer direkt unter dem Suchfeld sichtbar', top < 500, top)
            m.click('#btnFilterToggle'); m.wait_for_timeout(100)
            check('iPhone: Knopf „Filter“ klappt die Filter auf', m.locator('#filters').is_visible())
            check('iPhone: kurzer Platzhalter im Suchfeld', m.get_attribute('#collSearch', 'placeholder') == 'Spiel suchen')
        ctx.close()
    b.close()

class FakeSupabaseKonten:
    """Nachgebautes Supabase für Konten & Sync. Spielt die Zugriffsregeln nach: Jeder sieht nur seine eigenen Zeilen.
    Zugangsschlüssel sind 'tok-<nutzer>-<n>', abgelaufene Schlüssel werden mit 401 abgelehnt."""
    KEY = 'sb_publishable_XVvHrzG_pDKErkF37hsN4A_NYzt-Dc-'
    def __init__(self):
        self.users = {}; self.tokens = {}; self.refresh = {}; self.n = 0; self.t = 0
        self.eintraege = {}; self.bilder = {}; self.profile = {}; self.daumen = set(); self.klicks = {}; self.aktiv = {}; self.admins = set(); self.offline = False; self.log = []; self.abgelaufen = set(); self.mails = []
        self.codes = {}; self.code_n = 0   # (mail, typ) -> zuletzt verschickter Code
    def neuer_code(self, mail, typ):
        self.code_n += 1; c = f'{123450 + self.code_n}'; self.codes[(mail, typ)] = c; return c
    def nutzer(self, mail, pw, bestaetigt=True):
        uid = f'00000000-0000-4000-8000-{len(self.users) + 1:012d}'
        self.users[mail] = {'id': uid, 'pw': pw, 'ok': bestaetigt, 'meta': {}}; return uid
    def zeit(self):
        self.t += 1; return f'2026-11-26T12:{self.t // 60:02d}:{self.t % 60:02d}.{self.t:06d}+00:00'
    def sitzung(self, mail):
        self.n += 1; u = self.users[mail]
        tok = f'tok-{u["id"][-4:]}-{self.n}'; ref = f'ref-{u["id"][-4:]}-{self.n}'
        self.tokens[tok] = u['id']; self.refresh[ref] = mail
        return {'access_token': tok, 'refresh_token': ref, 'expires_in': 3600, 'user': {'id': u['id'], 'email': mail, 'user_metadata': u['meta']}}
    def handle(self, route, request):
        u = urlparse(request.url); path = u.path; q = parse_qs(u.query)
        cors = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'}
        js = lambda code, body: route.fulfill(status=code, content_type='application/json', body=json.dumps(body) if body is not None else '', headers=cors)
        if request.method == 'OPTIONS': return route.fulfill(status=204, headers=cors)
        if self.offline: return route.abort()
        h = request.headers
        if h.get('apikey') != self.KEY: return js(401, {'message': 'Invalid API key'})
        body = json.loads(request.post_data) if request.post_data else {}
        tok = (h.get('authorization') or '').replace('Bearer ', '')
        me = None if tok in self.abgelaufen else self.tokens.get(tok)
        self.log.append((request.method, path, u.query))
        if path == '/auth/v1/token':
            g = q.get('grant_type', [''])[0]
            if g == 'password':
                usr = self.users.get(body.get('email'))
                if not usr or usr['pw'] != body.get('password'): return js(400, {'error_code': 'invalid_credentials', 'msg': 'Invalid login credentials'})
                if not usr['ok']: return js(400, {'error_code': 'email_not_confirmed'})
                return js(200, self.sitzung(body['email']))
            if g == 'refresh_token':
                mail = self.refresh.pop(body.get('refresh_token'), None)
                if not mail: return js(400, {'error_code': 'refresh_token_not_found'})
                return js(200, self.sitzung(mail))
            return js(400, {'error_code': 'unsupported_grant_type'})
        if path == '/auth/v1/signup':
            self.mails.append(('signup', body.get('email'), q.get('redirect_to', [''])[0]))
            if body.get('email') not in self.users:
                self.nutzer(body.get('email'), body.get('password'), bestaetigt=False)
                self.users[body['email']]['meta'] = body.get('data') or {}
                self.neuer_code(body['email'], 'signup')
            return js(200, {'id': 'x', 'email': body.get('email'), 'identities': []})
        if path == '/auth/v1/recover':
            self.mails.append(('recover', body.get('email'), q.get('redirect_to', [''])[0]))
            if body.get('email') in self.users: self.neuer_code(body['email'], 'recovery')
            return js(200, {})
        if path == '/auth/v1/resend':
            self.mails.append(('resend', body.get('email'), q.get('redirect_to', [''])[0]))
            usr = self.users.get(body.get('email'))
            if usr and not usr['ok'] and body.get('type') == 'signup': self.neuer_code(body['email'], 'signup')
            return js(200, {})
        if path == '/auth/v1/verify':
            key = (body.get('email'), body.get('type'))
            if not body.get('token') or self.codes.get(key) != body.get('token'): return js(403, {'error_code': 'otp_expired', 'msg': 'Token has expired or is invalid'})
            del self.codes[key]; self.users[key[0]]['ok'] = True
            return js(200, self.sitzung(key[0]))
        if path == '/rest/v1/rpc/username_frei':   # für alle; gibt nur den Status heraus
            w = (body.get('wunsch') or '').strip()
            if not re.match(r'^[A-Za-z0-9ÄÖÜäöüß][A-Za-z0-9ÄÖÜäöüß_.-]{1,18}[A-Za-z0-9ÄÖÜäöüß]$', w): return js(200, 'ungueltig')
            if w.lower() in ('admin', 'manna'): return js(200, 'gesperrt')
            return js(200, 'vergeben' if any(n.lower() == w.lower() for n in self.profile.values()) else 'frei')
        if path == '/auth/v1/logout': return js(204, None)
        if path == '/rest/v1/rpc/daumen_zahlen':   # für alle, auch ohne Login; gibt nur Zahlen heraus
            z = {}
            for _, sid in self.daumen: z[sid] = z.get(sid, 0) + 1
            return js(200, [{'spiel_id': k, 'anzahl': v} for k, v in z.items()])
        if not me: return js(401, {'message': 'JWT expired'})
        mail = next(m for m, x in self.users.items() if x['id'] == me)
        if path == '/auth/v1/user':
            if request.method == 'PUT':
                if len(body.get('password', '')) < 8: return js(422, {'error_code': 'weak_password'})
                self.users[mail]['pw'] = body['password']
            return js(200, {'id': me, 'email': mail, 'user_metadata': self.users[mail]['meta']})
        if path == '/rest/v1/rpc/konto_loeschen':
            del self.users[mail]
            self.eintraege = {k: v for k, v in self.eintraege.items() if k[0] != me}
            self.bilder = {k: v for k, v in self.bilder.items() if k[0] != me}
            self.profile.pop(me, None); self.aktiv.pop(me, None); self.daumen = {d for d in self.daumen if d[0] != me}; self.klicks = {k: v for k, v in self.klicks.items() if k[0] != me}
            self.tokens = {t: i for t, i in self.tokens.items() if i != me}
            return js(204, None)
        if path == '/rest/v1/profile':
            if request.method == 'GET': return js(200, [{'username': self.profile[me]}] if me in self.profile else [])
            if request.method == 'POST':
                if body.get('user_id') != me: return js(403, {'code': '42501', 'message': 'rls'})
                name = body.get('username', '').strip()
                if not re.match(r'^[A-Za-z0-9ÄÖÜäöüß][A-Za-z0-9ÄÖÜäöüß_.-]{1,18}[A-Za-z0-9ÄÖÜäöüß]$', name): return js(400, {'code': '23514', 'message': 'check'})
                if name.lower() in ('admin', 'manna'): return js(400, {'code': 'P0001', 'message': 'Dieser Username ist leider nicht möglich.'})
                if any(n.lower() == name.lower() for u, n in self.profile.items() if u != me): return js(409, {'code': '23505', 'message': 'duplicate key'})
                self.profile[me] = name; return js(201, [{'username': name}])
        if path == '/rest/v1/klicks':   # nur lesen, nur eigene
            if request.method != 'GET': return js(403, {'code': '42501', 'message': 'rls'})
            return js(200, [{'spiel_id': k[1], 'anzahl': v} for k, v in self.klicks.items() if k[0] == me])
        if path == '/rest/v1/rpc/klick_zaehlen':   # Konto kommt aus dem Login, nicht aus der Anfrage
            sid = body.get('spiel') or ''
            if not re.match(r'^[a-z0-9-]{1,60}$', sid): return js(400, {'code': 'P0001', 'message': 'ungueltig'})
            self.klicks[(me, sid)] = self.klicks.get((me, sid), 0) + 1; return js(200, self.klicks[(me, sid)])
        if path == '/rest/v1/rpc/bin_aktiv':   # Konto aus dem Login, Zeit setzt die Datenbank
            self.aktiv[me] = self.aktiv.get(me, 0) + 1; return js(204, None)
        if path == '/rest/v1/rpc/admin_nutzer':   # Admin prüft die Datenbank; keine E-Mail-Adressen
            if me not in self.admins: return js(403, {'code': '42501', 'message': 'kein_admin'})
            return js(200, [{'username': self.profile.get(x['id']), 'registriert': '2026-11-26T10:00:00+00:00',
                             'zuletzt': '2026-11-27T08:00:00+00:00' if x['id'] in self.aktiv else None} for x in self.users.values()])
        if path == '/rest/v1/rpc/admin_statistik':   # Admin prüft die Datenbank, nicht die App
            if me not in self.admins: return js(403, {'code': '42501', 'message': 'kein_admin'})
            z = {}
            for _, sid in self.daumen: z[sid] = z.get(sid, 0) + 1
            return js(200, {'stand': '2026-11-27T08:00:00+00:00', 'nutzer': len(self.users), 'bestaetigt': sum(1 for x in self.users.values() if x['ok']),
                            'mit_username': len(self.profile), 'neu_7_tage': len(self.users), 'aktiv_24h': len(self.aktiv), 'aktiv_7_tage': len(self.aktiv),
                            'daumen': len(self.daumen), 'aufrufe': sum(self.klicks.values()), 'einreichungen_offen': 0,
                            'top_daumen': [{'spiel_id': k, 'anzahl': v} for k, v in sorted(z.items(), key=lambda x: -x[1])[:5]], 'top_aufrufe': []})
        if path == '/rest/v1/daumen':
            if request.method == 'GET': return js(200, [{'spiel_id': s} for u, s in self.daumen if u == me])
            if request.method == 'POST':
                if me not in self.profile: return js(409, {'code': '23503', 'message': 'foreign key'})
                if (me, body['spiel_id']) in self.daumen: return js(409, {'code': '23505', 'message': 'duplicate key'})
                self.daumen.add((me, body['spiel_id'])); return js(201, None)
            if request.method == 'DELETE':
                self.daumen.discard((me, q.get('spiel_id', [''])[0][3:])); return js(204, None)
        inliste = lambda key: [x for x in (q.get(key, [''])[0])[4:-1].split(',') if x]
        if path == '/rest/v1/sync_eintraege':
            if request.method == 'GET':
                sel = q.get('select', [''])[0].split(','); nur = [k.strip('"') for k in inliste('schluessel')] if 'schluessel' in q else None
                rows = [dict(v, schluessel=k[1]) for k, v in self.eintraege.items() if k[0] == me and (nur is None or k[1] in nur)]
                return js(200, [{c: r[c] for c in sel} for r in rows])
            if request.method == 'POST':
                antw = []
                for r in (body if isinstance(body, list) else [body]):
                    if r.get('user_id') != me: return js(403, {'code': '42501', 'message': 'new row violates row-level security policy'})
                    if not re.match(r'^(brett|favoriten|ausgeblendet|(vorlage|spiel):[A-Za-z0-9_-]{1,60})$', r['schluessel']): return js(400, {'code': '23514', 'message': 'check'})
                    t = self.zeit()
                    self.eintraege[(me, r['schluessel'])] = {'daten': None if r.get('geloescht') else r.get('daten'), 'geloescht': bool(r.get('geloescht')), 'geaendert_am': t}
                    antw.append({'schluessel': r['schluessel'], 'geaendert_am': t})
                return js(201, antw)
        if path == '/rest/v1/sync_bilder':
            if request.method == 'GET':
                sel = q.get('select', [''])[0]; ids = inliste('bild_id') if 'bild_id' in q else None
                rows = [{'bild_id': k[1], 'erstellt_am': v['erstellt_am'], 'daten': v['daten']} for k, v in self.bilder.items() if k[0] == me and (ids is None or k[1] in ids)]
                return js(200, [{c: r[c] for c in sel.split(',')} for r in rows])
            if request.method == 'POST':
                if body.get('user_id') != me: return js(403, {'code': '42501', 'message': 'rls'})
                self.bilder.setdefault((me, body['bild_id']), {'daten': body['daten'], 'erstellt_am': '2026-11-26T12:00:00Z'})
                return js(201, None)
            if request.method == 'DELETE':
                for i in inliste('bild_id'): self.bilder.pop((me, i), None)
                return js(204, None)
        return js(404, {'message': 'not found'})

def konto_checks(p):
    print('Konto & Sync')
    errs = []
    sb = FakeSupabaseKonten()
    sb.nutzer('anna@example.org', 'Geheim-123'); sb.nutzer('ben@example.org', 'Geheim-456')
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    sbjs = open(os.path.join(ROOT, 'js', 'supabase.js'), encoding='utf-8').read()
    check('Registrierung: Konten sind für alle freigeschaltet', 'kontenFuerAlle: true' in sbjs)
    alle = lambda route, request: route.fulfill(status=200, content_type='application/javascript', body=sbjs)
    testphase = lambda route, request: route.fulfill(status=200, content_type='application/javascript', body=sbjs.replace('kontenFuerAlle: true', 'kontenFuerAlle: false'))
    # Testphase (falls wieder zurückgeschaltet wird): anmelden ja, registrieren nein
    t = gameshows_an(b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')); t.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', sb.handle); t.route('**/js/supabase.js', testphase)
    tp = t.new_page(); tp.on('pageerror', lambda e: errs.append('Testphase: ' + str(e))); tp.goto(URL); tp.wait_for_timeout(400)
    if tp.locator('#clDialog.show').count(): tp.click('#clX')
    tp.click('#btnKonto'); tp.wait_for_timeout(200)
    check('Testphase: Anmelden möglich, „Konto erstellen“ ausgeblendet', tp.locator('#kForm').is_visible() and tp.locator('#btnKLogin').is_visible() and not tp.locator('#btnKReg').is_visible())
    t.close()
    def geraet():
        ctx = gameshows_an(b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block'))
        ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', sb.handle); ctx.route('**/js/supabase.js', alle)
        # Viele Prüfungen hier nutzen Konten ohne Username. Das Pflicht-Fenster (geprüft unter „Spiel einreichen“)
        # wird deshalb nur unsichtbar gemacht; ob es aufgeht, prüfen wir hier am hidden-Attribut.
        ctx.add_init_script("document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='#nameZwang{display:none!important}';document.head.appendChild(s);});")
        m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e))); m.on('console', (lambda c: errs.append('CSP: ' + c.text) if 'Content Security Policy' in c.text else None))
        m.goto(URL); m.wait_for_timeout(400)
        if m.locator('#clDialog.show').count(): m.click('#clX')
        return ctx, m
    def sync(m):
        m.evaluate("kontoSync('test')"); m.wait_for_function("!syncLaeuft"); m.wait_for_timeout(500); m.wait_for_function("!syncLaeuft")
    def anmelden(m, mail, pw):
        if not m.locator('#kontoScreen.show').count(): m.click('#btnKonto'); m.wait_for_timeout(150)
        m.fill('#kMail', mail); m.fill('#kPass', pw); m.click('#btnKLogin'); m.wait_for_timeout(600); m.wait_for_function("!syncLaeuft")
    bild = 'data:image/png;base64,' + base64.b64encode(tiny_png()).decode()
    ctxA, A = geraet()
    check('Konto: Knopf „Anmelden“ auf der Startseite', A.inner_text('#btnKonto') == 'Anmelden')
    check('Konto: ohne Login keine Anfrage an Supabase', not sb.log)
    A.click('#btnKonto'); A.wait_for_timeout(200)
    check('Konto: Seite mit Anmeldeformular', A.locator('#kontoScreen.show').count() == 1 and A.locator('#kForm').is_visible() and not A.locator('#kontoAn').is_visible())
    A.click('#btnKLogin'); A.wait_for_timeout(100)
    check('Konto: leere Felder werden bemängelt', 'E-Mail und Passwort' in A.inner_text('#kMsg') and not sb.log)
    A.fill('#kMail', 'anna@example.org'); A.fill('#kPass', 'falsch'); A.click('#btnKLogin'); A.wait_for_timeout(300)
    check('Konto: falsches Passwort abgelehnt', 'stimmt nicht' in A.inner_text('#kMsg') and A.evaluate("localStorage.getItem('manna_konto')") is None)
    # Registrieren
    A.fill('#kMail', 'neu@example.org'); A.click('#btnKReg'); A.wait_for_timeout(200)
    check('Registrierung: eigene Ansicht, E-Mail wird übernommen', A.locator('#kRegForm').is_visible() and not A.locator('#kForm').is_visible() and A.input_value('#kRMail') == 'neu@example.org')
    A.click('#btnKRegLos'); A.wait_for_timeout(100)
    check('Registrierung: leere Felder werden bemängelt', 'Username' in A.inner_text('#kRegMsg') and not any(x[0] == 'signup' for x in sb.mails))
    A.fill('#kRName', 'ab'); A.fill('#kRPass', 'Lang-genug-1'); A.click('#btnKRegLos'); A.wait_for_timeout(100)
    check('Registrierung: ungültiger Username abgelehnt', '3 bis 20' in A.inner_text('#kRegMsg') and not any(x[0] == 'signup' for x in sb.mails))
    A.fill('#kRName', 'Neuling'); A.fill('#kRPass', 'kurz'); A.click('#btnKRegLos'); A.wait_for_timeout(100)
    check('Registrierung: verlangt 8 Zeichen', '8 Zeichen' in A.inner_text('#kRegMsg') and not any(x[0] == 'signup' for x in sb.mails))
    sb.profile['00000000-0000-4000-8000-000000000099'] = 'Vergeben'
    A.fill('#kRName', 'vergeben'); A.fill('#kRPass', 'Lang-genug-1'); A.click('#btnKRegLos'); A.wait_for_timeout(300)
    check('Registrierung: vergebener Username wird vorher erkannt', 'gibt es schon' in A.inner_text('#kRegMsg') and not any(x[0] == 'signup' for x in sb.mails))
    A.fill('#kRName', 'Admin'); A.click('#btnKRegLos'); A.wait_for_timeout(300)
    check('Registrierung: gesperrter Username abgelehnt', 'nicht möglich' in A.inner_text('#kRegMsg') and not any(x[0] == 'signup' for x in sb.mails))
    del sb.profile['00000000-0000-4000-8000-000000000099']
    A.fill('#kRName', 'Neuling'); A.fill('#kRPass', 'Lang-genug-1'); A.click('#btnKRegLos'); A.wait_for_timeout(400)
    check('Registrierung: Mail mit Rücksprung zur App, danach Code-Eingabe', sb.mails[-1][0] == 'signup' and sb.mails[-1][2].startswith('http://localhost') and A.locator('#kCodeForm').is_visible() and 'neu@example.org' in A.inner_text('#kCodeInfo') and A.input_value('#kRPass') == '')
    check('Registrierung: Username wird beim Nutzer mitgeschickt', sb.users['neu@example.org']['meta'] == {'username': 'Neuling'})
    A.fill('#kCode', '999999'); A.click('#btnKCode'); A.wait_for_timeout(300)
    check('Code: falscher Code abgelehnt', 'stimmt nicht' in A.inner_text('#kCodeMsg') and A.evaluate("localStorage.getItem('manna_konto')") is None)
    alt = sb.codes[('neu@example.org', 'signup')]
    A.click('#btnKCodeNeu'); A.wait_for_timeout(300)
    check('Code: „nochmal schicken“ schickt neuen Code', sb.mails[-1][:2] == ('resend', 'neu@example.org') and sb.codes[('neu@example.org', 'signup')] != alt and 'neuen Code' in A.inner_text('#kCodeMsg'))
    A.click('#btnKCodeZurueck'); A.wait_for_timeout(150)
    A.fill('#kPass', 'Lang-genug-1'); A.click('#btnKLogin'); A.wait_for_timeout(300)
    check('Code: unbestätigtes Konto beim Anmelden führt zur Code-Eingabe', A.locator('#kCodeForm').is_visible() and 'noch nicht bestätigt' in A.inner_text('#kCodeInfo') and A.evaluate("localStorage.getItem('manna_konto')") is None)
    A.fill('#kCode', alt); A.click('#btnKCode'); A.wait_for_timeout(300)
    check('Code: alter Code gilt nicht mehr', 'stimmt nicht' in A.inner_text('#kCodeMsg'))
    A.fill('#kCode', ' ' + sb.codes[('neu@example.org', 'signup')] + ' '); A.click('#btnKCode'); A.wait_for_timeout(800); A.wait_for_function("!syncLaeuft")
    check('Code: richtiger Code bestätigt und meldet an', A.locator('#kontoAn').is_visible() and A.inner_text('#kWer') == 'neu@example.org' and sb.users['neu@example.org']['ok'])
    A.wait_for_timeout(300)
    check('Registrierung: Username wird beim ersten Login angelegt', '00000000-0000-4000-8000-000000000003' in sb.profile and sb.profile['00000000-0000-4000-8000-000000000003'] == 'Neuling' and A.input_value('#kName') == 'Neuling')
    check('Konto: „Angemeldet als“ zeigt erst den Username, dann die E-Mail', A.evaluate("document.querySelector('#kWerZeile').innerText.replace(/\\s+/g,' ').trim()") == 'Angemeldet als Neuling (neu@example.org)')
    check('Registrierung: Wunsch-Username danach nicht mehr gespeichert', A.evaluate("JSON.parse(localStorage.manna_konto).wunsch") == '')
    A.evaluate("showScreen('konto')"); A.click('#btnKAbmelden'); A.wait_for_timeout(100); A.click('#dYes'); A.wait_for_timeout(200)
    check('Konto: nach dem Abmelden wieder die Anmeldung', A.locator('#kForm').is_visible() and not A.locator('#kCodeForm').is_visible())
    # Username ist inzwischen vergeben (zwischen Registrierung und erstem Login)
    sb.nutzer('spaet@example.org', 'Lang-genug-2', bestaetigt=True); sb.users['spaet@example.org']['meta'] = {'username': 'neuling'}
    anmelden(A, 'spaet@example.org', 'Lang-genug-2'); A.wait_for_timeout(300)
    check('Registrierung: inzwischen vergebener Username wird im Pflicht-Fenster erklärt', A.locator('#nameZwang:not([hidden])').count() == 1 and 'inzwischen' in A.evaluate("document.querySelector('#nzText').textContent") and A.input_value('#nzName') == 'neuling' and A.input_value('#kName') == 'neuling')
    A.evaluate("showScreen('konto')"); A.click('#btnKAbmelden'); A.wait_for_timeout(100); A.click('#dYes'); A.wait_for_timeout(200)
    # Passwort vergessen per Code
    A.fill('#kMail', 'anna@example.org'); A.click('#btnKVergessen'); A.wait_for_timeout(300)
    check('Passwort vergessen: Mail und Code-Eingabe', sb.mails[-1][:2] == ('recover', 'anna@example.org') and A.locator('#kCodeForm').is_visible() and 'anna@example.org' in A.inner_text('#kCodeInfo'))
    A.fill('#kCode', sb.codes[('anna@example.org', 'recovery')]); A.click('#btnKCode'); A.wait_for_timeout(600)
    check('Passwort vergessen: Code meldet an und fragt neues Passwort', A.locator('#kNeuForm').is_visible() and A.evaluate("JSON.parse(localStorage.manna_konto).email") == 'anna@example.org')
    A.fill('#kNeuPass', 'Geheim-123'); A.click('#btnKNeu'); A.wait_for_timeout(300); A.wait_for_function("!syncLaeuft")
    A.evaluate("showScreen('konto')"); A.click('#btnKEntfernen'); A.wait_for_timeout(100); A.click('#dYes'); A.wait_for_timeout(200)
    sb.eintraege = {k: v for k, v in sb.eintraege.items() if k[0] != sb.users['anna@example.org']['id']}
    A.evaluate("localStorage.removeItem('manna_sync')")

    # Gerät A hat schon Daten, bevor es ein Konto gibt
    A.evaluate("""(async()=>{
      await imgPut('img-test01', %s);
      storeOwnGames([normOwn({id:'og-quiz1',name:'Bibelquiz',rounds:[{title:'Runde 1',text:'Wer baute die Arche?',img:'img-test01',extra:[]}]})]);
      lsSet(TPL_KEY,JSON.stringify([{id:'own-tpl1',name:'Weihnachten',title:'Weihnachtsquiz',points:[10,20],desc:'',cats:[{name:'Krippe',items:[{type:'frage',text:'Wie viele Weise?',answer:'3'}]}]}]));
      toggleFav('zeitungsschlagen');
      S.title='Jugendabend Brett';save();
    })()""" % json.dumps(bild))
    anmelden(A, 'anna@example.org', 'Geheim-123')
    a_id = sb.users['anna@example.org']['id']
    keys = sorted(k[1] for k in sb.eintraege if k[0] == a_id)
    check('Konto: nach dem Login angemeldet, Knopf heißt „Konto“', A.inner_text('#btnKonto') == 'Konto' and A.inner_text('#kWer') == 'anna@example.org' and A.locator('#kontoAn').is_visible())
    check('Sync: vorhandene Daten landen im Konto', keys == ['brett', 'favoriten', 'spiel:og-quiz1', 'vorlage:own-tpl1'], keys)
    check('Sync: Bild hochgeladen', (a_id, 'img-test01') in sb.bilder)
    check('Sync: Spielstand gehört nicht dazu', 'used' not in sb.eintraege[(a_id, 'brett')]['daten'] and 'score' not in json.dumps(sb.eintraege[(a_id, 'brett')]['daten']))
    check('Sync: Stand wird angezeigt', 'abgeglichen' in A.inner_text('#kStand'))
    check('Sicherheit: Zugangsdaten nur als Schlüssel, kein Passwort gespeichert', 'Geheim-123' not in A.evaluate("JSON.stringify(localStorage)"))

    # Zweites Gerät
    ctxB, B = geraet()
    anmelden(B, 'anna@example.org', 'Geheim-123')
    B.wait_for_timeout(300)
    check('Sync: zweites Gerät bekommt eigenes Spiel', B.evaluate("ownGames().map(g=>g.name)") == ['Bibelquiz'])
    check('Sync: zweites Gerät bekommt das Bild', B.evaluate("imgGet('img-test01')") == bild)
    check('Sync: zweites Gerät bekommt Vorlage und Favorit', B.evaluate("ownTpl().map(t=>t.name)") == ['Weihnachten'] and B.evaluate("favs") == ['zeitungsschlagen'])
    check('Sync: unbenutztes Standard-Brett wird durch das vorbereitete ersetzt', B.evaluate("S.title") == 'Jugendabend Brett')
    check('Sync: keine doppelten Einträge im Konto', len([k for k in sb.eintraege if k[0] == a_id]) == 4)

    # Änderung auf B, Abgleich auf A
    B.evaluate("(()=>{const g=ownGames();g[0].name='Bibelquiz XXL';storeOwnGames(g);})()")
    B.wait_for_timeout(3200); B.wait_for_function("!syncLaeuft")
    check('Sync: Änderung wird automatisch hochgeladen', sb.eintraege[(a_id, 'spiel:og-quiz1')]['daten']['name'] == 'Bibelquiz XXL')
    sync(A)
    check('Sync: Änderung kommt auf dem anderen Gerät an', A.evaluate("ownGames().map(g=>g.name)") == ['Bibelquiz XXL'])
    n_post = len([x for x in sb.log if x[0] == 'POST' and x[1] == '/rest/v1/sync_eintraege'])
    sync(A); sync(B)
    gets = [x for x in sb.log if x[1] == '/rest/v1/sync_eintraege' and x[0] == 'GET']
    check('Sync: ohne Änderung werden keine Inhalte geladen, nur Zeitstempel', all('daten' not in unquote(g[2]) for g in gets[-2:]), gets[-2:])
    check('Sync: ohne Änderung wird nichts hochgeladen', len([x for x in sb.log if x[0] == 'POST' and x[1] == '/rest/v1/sync_eintraege']) == n_post)

    # Beide ändern dasselbe Spiel: nichts darf verloren gehen
    A.evaluate("(()=>{const g=ownGames();g[0].rounds[0].text='Fassung A';kStill(()=>storeOwnGames(g));})()")
    B.evaluate("(()=>{const g=ownGames();g[0].rounds[0].text='Fassung B';kStill(()=>storeOwnGames(g));})()")
    sync(A); sync(B); sync(A); sync(B)
    ta = sorted(A.evaluate("ownGames().map(g=>g.name+'|'+g.rounds[0].text)")); tb = sorted(B.evaluate("ownGames().map(g=>g.name+'|'+g.rounds[0].text)"))
    check('Sync: Konflikt – beide Fassungen bleiben erhalten', ta == tb == ['Bibelquiz XXL (Kopie)|Fassung B', 'Bibelquiz XXL|Fassung A'], (ta, tb))
    check('Sync: Konflikt – Bild gilt für beide Fassungen', B.evaluate("imgGet('img-test01')") == bild)

    # Favoriten auf beiden Geräten: zusammenlegen
    A.evaluate("kStill(()=>toggleFav('mafia'))"); B.evaluate("kStill(()=>toggleFav('werwolf'))")
    sync(A); sync(B); sync(A)
    check('Sync: Favoriten von beiden Geräten werden zusammengelegt', A.evaluate("[...favs].sort()") == B.evaluate("[...favs].sort()") == ['mafia', 'werwolf', 'zeitungsschlagen'], (A.evaluate("favs"), B.evaluate("favs")))

    # Löschen
    A.evaluate("lsSet(TPL_KEY,'[]');datenGeaendert()"); A.wait_for_timeout(3200); A.wait_for_function("!syncLaeuft")
    check('Sync: Löschen wird als „gelöscht“ markiert', sb.eintraege[(a_id, 'vorlage:own-tpl1')]['geloescht'] is True and sb.eintraege[(a_id, 'vorlage:own-tpl1')]['daten'] is None)
    sync(B)
    check('Sync: gelöschte Vorlage verschwindet auch auf dem anderen Gerät', B.evaluate("ownTpl().length") == 0)

    # Spielbrett: nicht austauschen, während gespielt wird
    B.evaluate("(()=>{S.used={'0-0':1};S.teams[0].score=20;kStill(()=>save());})()")
    A.evaluate("S.title='Neues Brett von A';save()"); A.wait_for_timeout(3200); A.wait_for_function("!syncLaeuft")
    B.evaluate("showScreen('gmenu')"); sync(B); B.evaluate("renderGMenu()")
    check('Sync: laufendes Spiel wird nicht überschrieben', B.evaluate("S.title") == 'Jugendabend Brett' and B.evaluate("S.teams[0].score") == 20)
    check('Sync: Hinweis im Gameshow-Menü, dass ein neues Brett wartet', B.locator('#gmList .konto-brett').count() == 1)
    B.click('#gmList .konto-brett .primary'); B.wait_for_timeout(150); B.click('#dYes'); B.wait_for_timeout(300); B.wait_for_function("!syncLaeuft")
    check('Sync: auf Wunsch wird das neue Brett übernommen', B.evaluate("S.title") == 'Neues Brett von A' and B.evaluate("S.teams[0].score") == 0 and B.evaluate("Object.keys(S.used).length") == 0)
    check('Sync: Hinweis danach weg', B.locator('#gmList .konto-brett').count() == 0)

    # Abgelaufene Anmeldung wird still erneuert
    tok = A.evaluate("JSON.parse(localStorage.manna_konto).access"); sb.abgelaufen.add(tok)
    A.evaluate("kStill(()=>toggleFav('ninja'))"); sync(A)
    check('Konto: abgelaufene Anmeldung wird erneuert', A.evaluate("JSON.parse(localStorage.manna_konto).access") != tok and 'ninja' in sb.eintraege[(a_id, 'favoriten')]['daten'])

    # Offline
    sb.offline = True; A.evaluate("kStill(()=>toggleFav('stopp'))"); sync(A)
    check('Sync: offline verständliche Meldung, nichts geht verloren', 'Offline' in A.evaluate("(showScreen('konto'),document.querySelector('#kStand').textContent)") and 'stopp' in A.evaluate("favs"))
    sb.offline = False; A.evaluate("dispatchEvent(new Event('online'))"); A.wait_for_timeout(500); A.wait_for_function("!syncLaeuft")
    check('Sync: wird nachgeholt, sobald das Internet wieder da ist', 'stopp' in sb.eintraege[(a_id, 'favoriten')]['daten'])

    # Eintrag im Konto ganz verschwunden (z. B. von Hand in der Datenbank gelöscht): nicht auf dem Gerät löschen, wieder hochladen
    sb.eintraege.pop((a_id, 'spiel:og-quiz1'), None); sync(A)
    check('Sync: im Konto verschwundener Eintrag wird wieder hochgeladen statt gelöscht', (a_id, 'spiel:og-quiz1') in sb.eintraege and 'og-quiz1' in A.evaluate("ownGames().map(g=>g.id).join()"))
    # Fremdes Konto auf demselben Gerät
    B.evaluate("showScreen('konto')"); B.click('#btnKAbmelden'); B.wait_for_timeout(100); B.click('#dYes'); B.wait_for_timeout(200)
    check('Konto: Abmelden behält die Daten auf dem Gerät', B.evaluate("localStorage.getItem('manna_konto')") is None and B.evaluate("ownGames().length") == 2 and B.inner_text('#btnKonto') == 'Anmelden')
    B.fill('#kMail', 'ben@example.org'); B.fill('#kPass', 'Geheim-456'); B.click('#btnKLogin'); B.wait_for_timeout(400)
    ben = sb.users['ben@example.org']['id']
    check('Konto: anderes Konto – erst nachfragen, nichts hochladen', B.locator('#dialog.show').count() == 1 and 'anderen Konto' in B.inner_text('#dMsg') and not [k for k in sb.eintraege if k[0] == ben])
    B.click('#dNo'); B.wait_for_timeout(300)
    check('Konto: „Abbrechen“ meldet wieder ab, nichts landet im fremden Konto', B.evaluate("localStorage.getItem('manna_konto')") is None and not [k for k in sb.eintraege if k[0] == ben])
    B.evaluate("document.querySelector('#dialog').classList.remove('show')")
    B.fill('#kMail', 'anna@example.org'); B.fill('#kPass', 'Geheim-123'); B.click('#btnKLogin'); B.wait_for_timeout(300)
    B.click('#btnKEntfernen'); B.wait_for_timeout(100); B.click('#dYes'); B.wait_for_timeout(300)
    check('Konto: Abmelden und entfernen leert das Gerät', B.evaluate("ownGames().length") == 0 and B.evaluate("ownTpl().length") == 0 and B.evaluate("favs.length") == 0 and B.evaluate("S.title") == 'Der große Preis' and B.evaluate("localStorage.getItem('manna_sync')") is None)
    check('Konto: das Konto selbst bleibt dabei erhalten', len([k for k in sb.eintraege if k[0] == a_id and not sb.eintraege[k]['geloescht']]) >= 4)
    anmelden(B, 'ben@example.org', 'Geheim-456')
    check('Sicherheit: anderes Konto sieht nichts von Anna', B.evaluate("ownGames().length") == 0 and B.evaluate("favs.length") == 0 and B.locator('#dialog.show').count() == 0)

    # Passwort zurücksetzen über den Link aus der E-Mail
    ctxC, C = geraet()
    s = sb.sitzung('anna@example.org')
    C.goto('about:blank'); C.goto(URL + f"#access_token={s['access_token']}&expires_in=3600&refresh_token={s['refresh_token']}&token_type=bearer&type=recovery"); C.wait_for_timeout(700)
    check('Konto: Link aus der Mail wird aus der Adresszeile entfernt', 'access_token' not in C.url)
    # Ab 1.36.0 fragt jede Anmeldung über einen Link mit der E-Mail-Adresse nach
    check('Konto: Link fragt mit E-Mail-Adresse nach', C.locator('#dialog.show').count() == 1 and 'anna@example.org' in C.inner_text('#dMsg'))
    C.click('#dYes'); C.wait_for_timeout(300)
    check('Konto: nach „Passwort vergessen“ wird ein neues Passwort verlangt', C.locator('#kontoScreen.show').count() == 1 and C.locator('#kNeuForm').is_visible())
    C.fill('#kNeuPass', 'Ganz-neu-789'); C.click('#btnKNeu'); C.wait_for_timeout(300)
    check('Konto: neues Passwort gespeichert', sb.users['anna@example.org']['pw'] == 'Ganz-neu-789' and not C.locator('#kNeuForm').is_visible())
    C.goto('about:blank'); C.goto(URL + '#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid'); C.wait_for_timeout(500)
    check('Konto: abgelaufener Link wird erklärt', 'abgelaufen' in C.inner_text('#kMsg') and 'error' not in C.url)
    ctxC.close()

    # Sicherheit: Anmelde-Link (z. B. Passwort zurücksetzen) für ein FREMDES Konto auf einem Gerät,
    # das zu einem anderen Konto gehört: nichts darf ungefragt in das fremde Konto hochgeladen werden
    sb.nutzer('cora@example.org', 'Geheim-999')
    ctxD, D = geraet()
    D.evaluate("storeOwnGames([normOwn({id:'og-privat',name:'Annas Spiel'})])")
    D.evaluate("lsSet('manna_sync',JSON.stringify({user:%s,base:{},zuletzt:1}))" % json.dumps(sb.users['anna@example.org']['id']))
    s2 = sb.sitzung('cora@example.org')
    D.goto('about:blank'); D.goto(URL + f"#access_token={s2['access_token']}&expires_in=3600&refresh_token={s2['refresh_token']}&token_type=bearer&type=recovery"); D.wait_for_timeout(800)
    cora = sb.users['cora@example.org']['id']
    check('Sicherheit: Anmelde-Link für fremdes Konto lädt nichts ungefragt hoch', D.locator('#dialog.show').count() == 1 and 'anderen Konto' in D.inner_text('#dMsg') and not [k for k in sb.eintraege if k[0] == cora])
    D.click('#dNo'); D.wait_for_timeout(500)
    check('Sicherheit: Abbrechen meldet den Link wieder ab', D.evaluate("localStorage.getItem('manna_konto')") is None and not [k for k in sb.eintraege if k[0] == cora])
    ctxD.close()

    # Sicherheit: präparierter Link mit den Zugangsdaten eines FREMDEN Kontos auf einem Gerät, das noch nie abgeglichen hat
    # (Login-CSRF). Vorher wurden die Daten des Geräts ungefragt in das fremde Konto hochgeladen.
    ctxE, E = geraet()
    E.evaluate("storeOwnGames([normOwn({id:'og-meins',name:'Mein Spiel'})])")
    s3 = sb.sitzung('cora@example.org')
    E.goto('about:blank'); E.goto(URL + f"#access_token={s3['access_token']}&expires_in=3600&refresh_token={s3['refresh_token']}&token_type=bearer&type=signup"); E.wait_for_timeout(800)
    check('Sicherheit: fremder Link auf neuem Gerät fragt erst (mit E-Mail des Kontos), lädt nichts hoch',
          E.locator('#dialog.show').count() == 1 and 'cora@example.org' in E.inner_text('#dMsg') and not [k for k in sb.eintraege if k[0] == cora])
    E.reload(); E.wait_for_timeout(1500)
    check('Sicherheit: App bei offener Frage geschlossen – danach nicht angemeldet, nichts hochgeladen',
          E.evaluate("localStorage.getItem('manna_konto')") is None and not [k for k in sb.eintraege if k[0] == cora])
    s3 = sb.sitzung('cora@example.org')
    E.goto('about:blank'); E.goto(URL + f"#access_token={s3['access_token']}&expires_in=3600&refresh_token={s3['refresh_token']}&token_type=bearer&type=signup"); E.wait_for_timeout(800)
    E.click('#dNo'); E.wait_for_timeout(500)
    check('Sicherheit: Abbrechen meldet ab, die eigenen Daten bleiben auf dem Gerät',
          E.evaluate("localStorage.getItem('manna_konto')") is None and E.evaluate("ownGames().length") == 1 and not [k for k in sb.eintraege if k[0] == cora])
    ctxE.close()
    # Gerät ohne eigene Daten: Bestätigungslink zeigt die E-Mail-Adresse, nach „Ja“ angemeldet (ab 1.36.0, vorher ohne Rückfrage)
    ctxF, Fp = geraet()
    s4 = sb.sitzung('cora@example.org')
    Fp.goto('about:blank'); Fp.goto(URL + f"#access_token={s4['access_token']}&expires_in=3600&refresh_token={s4['refresh_token']}&token_type=bearer&type=signup"); Fp.wait_for_timeout(800)
    check('Konto: Bestätigungslink auf leerem Gerät fragt mit E-Mail-Adresse nach', Fp.locator('#dialog.show').count() == 1 and 'cora@example.org' in Fp.inner_text('#dMsg') and Fp.evaluate("localStorage.getItem('manna_konto')") is None)
    Fp.click('#dYes'); Fp.wait_for_timeout(500)
    check('Konto: nach der Bestätigung angemeldet', Fp.evaluate("JSON.parse(localStorage.getItem('manna_konto')||'{}').email") == 'cora@example.org')
    ctxF.close()

    # Username & Daumen hoch
    def spiel(m, gid):
        m.evaluate("showScreen('coll')"); m.wait_for_timeout(300); m.evaluate("openGame(%s)" % json.dumps(gid)); m.wait_for_timeout(150)
    def zu(m):
        m.evaluate("document.querySelector('#dialog').classList.remove('show')")
    spiel(B, 'zeitungsschlagen'); B.click('#btnDaumen'); B.wait_for_timeout(200)
    check('Daumen: ohne Username Hinweis statt Daumen', B.locator('#dialog.show').count() == 1 and 'Username' in B.inner_text('#dMsg') and not sb.daumen)
    check('Username Pflicht: Konto ohne Username bekommt das Fenster', B.locator('#nameZwang:not([hidden])').count() == 1)
    zu(B); B.evaluate("showScreen('konto')"); B.wait_for_timeout(100)
    check('Username: Feld auf der Konto-Seite', B.locator('#kNameForm').is_visible() and B.input_value('#kName') == '')
    B.fill('#kName', 'b'); B.click('#btnKName'); B.wait_for_timeout(200)
    check('Username: zu kurzer Name wird abgelehnt', '3 bis 20' in B.inner_text('#kNameMsg') and sb.users['ben@example.org']['id'] not in sb.profile)
    B.fill('#kName', 'Ben_77'); B.click('#btnKName'); B.wait_for_timeout(300)
    ben_id = sb.users['ben@example.org']['id']
    check('Username: wird gespeichert', sb.profile.get(ben_id) == 'Ben_77' and B.inner_text('#kNameMsg') == '')
    check('Username Pflicht: Fenster zu, sobald ein Username gespeichert ist', B.locator('#nameZwang[hidden]').count() == 1)
    A.evaluate("showScreen('konto')"); A.wait_for_timeout(200); A.fill('#kName', 'ben_77'); A.click('#btnKName'); A.wait_for_timeout(300)
    check('Username: schon vergeben (Groß-/Kleinschreibung egal)', 'gibt es schon' in A.inner_text('#kNameMsg') and a_id not in sb.profile)
    A.fill('#kName', 'Manna'); A.click('#btnKName'); A.wait_for_timeout(300)
    check('Username: reservierter Name wird abgelehnt', 'nicht möglich' in A.inner_text('#kNameMsg') and a_id not in sb.profile)
    A.fill('#kName', 'Anna'); A.click('#btnKName'); A.wait_for_timeout(300)
    spiel(B, 'zeitungsschlagen'); B.click('#btnDaumen'); B.wait_for_timeout(300)
    check('Daumen: mit Username gesetzt', (ben_id, 'zeitungsschlagen') in sb.daumen and B.get_attribute('#btnDaumen', 'aria-pressed') == 'true' and B.inner_text('#btnDaumen .daumen-n') == '1')
    spiel(A, 'zeitungsschlagen'); A.wait_for_timeout(200)
    check('Daumen: Anzahl ist für andere sichtbar', A.inner_text('#btnDaumen .daumen-n') == '1' and A.get_attribute('#btnDaumen', 'aria-pressed') == 'false')
    A.click('#btnDaumen'); A.wait_for_timeout(300)
    check('Daumen: zweiter Daumen zählt mit', len([d for d in sb.daumen if d[1] == 'zeitungsschlagen']) == 2 and A.inner_text('#btnDaumen .daumen-n') == '2')
    A.evaluate("showScreen('coll')"); A.wait_for_timeout(400)
    check('Daumen: Symbol mit Zahl in der Liste', A.locator('.game-row .gdaumen').count() == 1 and A.inner_text('.game-row .gdaumen') == '2')
    spiel(B, 'zeitungsschlagen'); B.click('#btnDaumen'); B.wait_for_timeout(300)
    check('Daumen: nochmal tippen nimmt ihn zurück (kein Daumen runter)', (ben_id, 'zeitungsschlagen') not in sb.daumen and len(sb.daumen) == 1 and B.get_attribute('#btnDaumen', 'aria-pressed') == 'false')
    B.click('#btnDaumen'); B.wait_for_timeout(300)
    gast = gameshows_an(b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')); gast.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', sb.handle)
    G = gast.new_page(); G.on('pageerror', lambda e: errs.append('Gast: ' + str(e))); G.goto(URL); G.wait_for_timeout(400)
    if G.locator('#clDialog.show').count(): G.click('#clX')
    n_vorher = len(sb.log)
    spiel(G, 'zeitungsschlagen'); G.wait_for_timeout(300)
    check('Daumen: ohne Konto ist die Anzahl sichtbar', G.inner_text('#btnDaumen .daumen-n') == '2')
    G.click('#btnDaumen'); G.wait_for_timeout(200)
    check('Daumen: ohne Konto Hinweis zum Anmelden, nichts gespeichert', G.locator('#dialog.show').count() == 1 and 'Melde dich an' in G.inner_text('#dMsg') and len(sb.daumen) == 2)
    check('Daumen: ohne Konto nur die Zahlen abgefragt', all(x[1] == '/rest/v1/rpc/daumen_zahlen' for x in sb.log[n_vorher:]))
    check('Klicks: ohne Konto nichts gezählt', not [x for x in sb.log[n_vorher:] if 'klick' in x[1]])
    G.evaluate("showScreen('coll')"); G.wait_for_timeout(300)
    check('Aktiv: ohne Konto nichts gemeldet', not [x for x in sb.log[n_vorher:] if 'aktiv' in x[1] or 'statistik' in x[1]])

    # Sortieren nach „Meiste Likes“
    zu(G)
    namen = lambda m: m.evaluate("[...document.querySelectorAll('#gameList .gname')].map(x=>x.textContent.trim())")
    az = namen(G)
    check('Sortieren: Standard ist A–Z', az == sorted(az, key=lambda s: s.lower()) and G.get_attribute('#collSort [data-sort="az"]', 'aria-pressed') == 'true')
    G.evaluate("daumenZahlen={'nachts-in-palermo':5,'simon-says':2,'zeitungsschlagen':2};renderColl()")
    G.click('#collSort [data-sort="likes"]'); G.wait_for_timeout(150)
    nl = namen(G)
    check('Sortieren: Meiste Likes zuerst, bei Gleichstand alphabetisch', 'Palermo' in nl[0] and 'Simon' in nl[1] and 'Zeitung' in nl[2] and len(nl) == len(az), nl[:3])
    check('Sortieren: Auswahl wird gespeichert', G.evaluate("localStorage.getItem('manna_sortierung')") == '"likes"' and G.get_attribute('#collSort [data-sort="likes"]', 'aria-pressed') == 'true')
    G.fill('#collSearch', 'zeitung'); G.wait_for_timeout(300)
    check('Sortieren: bei der Suche ausgeblendet', not G.locator('#collSort').is_visible())
    G.fill('#collSearch', ''); G.wait_for_timeout(300)
    G.click('#collSort [data-sort="az"]'); G.wait_for_timeout(150)
    check('Sortieren: zurück zu A–Z', namen(G) == az)
    gast.close()

    # Zuletzt aktiv & Statistik (nur Admin)
    check('Aktiv: angemeldet gemeldet (einmal, nicht bei jedem Seitenwechsel)', sb.aktiv.get(a_id, 0) >= 1 and sb.aktiv.get(ben_id, 0) == 1, str(sb.aktiv))
    vorher = sb.aktiv.get(ben_id, 0)
    for s in ['coll', 'konto', 'home', 'coll']: B.evaluate("showScreen('%s')" % s); B.wait_for_timeout(60)
    check('Aktiv: Seitenwechsel melden nicht jedes Mal', sb.aktiv.get(ben_id) == vorher)
    B.evaluate("lsSet(ST_AKTIV_KEY,JSON.stringify({user:konto.id,zeit:Date.now()-2*3600e3}))"); B.evaluate("showScreen('home')"); B.wait_for_timeout(200)
    check('Aktiv: nach einer Stunde wieder gemeldet', sb.aktiv.get(ben_id) == vorher + 1)
    # Ab 1.55.1 zeigt die App keine Statistik mehr (steht nur noch im Editor). Geprüft wird nur noch still, ob der Admin angemeldet ist.
    n_vorher = len(sb.log)
    B.evaluate("showScreen('konto')"); B.wait_for_timeout(300); B.evaluate("showScreen('home')"); B.evaluate("showScreen('konto')"); B.wait_for_timeout(300)
    check('Statistik: Konto-Seite fragt keine Zahlen mehr ab', B.locator('#kStat').count() == 0 and not [x for x in sb.log[n_vorher:] if x[1] in ('/rest/v1/rpc/admin_statistik', '/rest/v1/rpc/admin_nutzer')])
    sb.admins.add(a_id)
    A.evaluate("localStorage.removeItem('manna_gc_geprueft')"); A.reload(); A.wait_for_timeout(500)   # neu geladen: die App fragt die Datenbank wieder
    if A.locator('#clDialog.show').count(): A.click('#clX')
    n_vorher = len(sb.log)
    A.evaluate("showScreen('konto')"); A.wait_for_timeout(400)
    kt = A.inner_text('#kontoScreen')
    check('Statistik: auch der Admin sieht in der App keine Zahlen', A.locator('#kStat, .stat-zahlen, .stat-top, #btnStatNutzer').count() == 0 and 'Statistik' not in kt and 'Registrierte Nutzer' not in kt and not [x for x in sb.log[n_vorher:] if x[1] in ('/rest/v1/rpc/admin_statistik', '/rest/v1/rpc/admin_nutzer')], kt[:200])
    check('Statistik: Admin-Gerät wird weiter von der Besucherzählung ausgenommen', A.evaluate("localStorage.getItem('skipgc')") == 't')
    check('Nutzerliste: kein Admin bekommt nichts', B.evaluate("kRest('/rest/v1/rpc/admin_nutzer',{method:'POST',body:{}}).then(()=>'ok',e=>e.code||e.status)") in ('42501', 403))
    A.evaluate("showScreen('home')")

    # Klicks
    for _ in range(3): spiel(A, 'simon-says'); A.wait_for_timeout(100)
    A.wait_for_timeout(300)
    check('Klicks: Öffnen zählt pro Konto und Spiel hoch', sb.klicks.get((a_id, 'simon-says')) == 3 and sb.klicks.get((a_id, 'zeitungsschlagen'), 0) >= 1)
    check('Klicks: anderes Konto zählt getrennt', sb.klicks.get((ben_id, 'zeitungsschlagen'), 0) >= 1 and (ben_id, 'simon-says') not in sb.klicks)
    A.evaluate("showScreen('coll')"); A.wait_for_timeout(300)
    namen_a = A.evaluate("[...document.querySelectorAll('#gameList .gname')].map(x=>x.textContent.trim())")
    check('Klicks: keine Empfehlung mehr, Liste bleibt A–Z', namen_a == sorted(namen_a, key=lambda s: s.lower()) and A.locator('.gempf, .game-row.empf').count() == 0, namen_a[:3])
    check('Klicks: keine Klickzahlen und kein Empfehlen-Schalter im Browser', A.evaluate("localStorage.getItem('manna_klicks')===null&&localStorage.getItem('manna_empfehlen')===null") and A.locator('#kEmpfehlen').count() == 0)

    # Konto löschen
    B.evaluate("showScreen('konto')"); B.click('#btnKLoeschen'); B.wait_for_timeout(100)
    check('Konto löschen: deutliche Warnung', 'endgültig' in B.inner_text('#dMsg'))
    B.click('#dYes'); B.wait_for_timeout(400)
    check('Konto löschen: Konto und Daten weg, abgemeldet', 'ben@example.org' not in sb.users and not [k for k in sb.eintraege if k[0] == ben] and ben not in sb.profile and not [d for d in sb.daumen if d[0] == ben] and not [k for k in sb.klicks if k[0] == ben] and B.evaluate("localStorage.getItem('manna_konto')") is None)

    v = gameshows_an(b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')); v.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', sb.handle)
    vp = v.new_page(); vp.on('pageerror', lambda e: errs.append('Zuschauer: ' + str(e))); vp.goto(URL + '#zuschauer'); vp.wait_for_timeout(400)
    check('Konto: Zuschaueransicht zeigt keinen Konto-Knopf', not vp.locator('#btnKonto').is_visible())
    v.close()
    A.set_viewport_size({'width': 390, 'height': 844}); A.evaluate("showScreen('konto')"); A.wait_for_timeout(200)
    check('Konto: Handy ohne seitliches Scrollen', not A.evaluate('document.documentElement.scrollWidth > innerWidth'))
    A.evaluate("showScreen('home')"); A.wait_for_timeout(100)
    box = A.evaluate("(()=>{const a=document.querySelector('#btnKonto').getBoundingClientRect(),b=document.querySelector('#homeBrand').getBoundingClientRect();return a.bottom<=b.top||a.right<=b.left||a.left>=b.right})()")
    check('Konto: Knopf überdeckt auf dem Handy nicht das Logo', box)
    check('Konto: keine JavaScript-Fehler (auch keine CSP-Verstöße)', not errs, '; '.join(errs))
    ctxA.close(); ctxB.close(); b.close()

def teilen_checks(p):
    """Ab 1.38.0: Eigene Adressen für Spiele und Artikel, Zurück im Browser, Teilen-Knöpfe. Ab 1.47.0 haben Spiele …/spiele/<id>/,
    alte Links mit #spiel/<id> öffnen das Spiel weiter und werden auf die neue Adresse umgestellt."""
    print('Links und Teilen')
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    errs = []
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
    m.goto(URL); m.wait_for_timeout(300)
    aid = m.evaluate('ARTIKEL[0].id')
    gid = m.evaluate('loadGames().then(()=>GAMES[0].id)')
    m.goto('about:blank'); m.goto(URL + '#artikel/' + aid); m.wait_for_timeout(400)
    r = m.evaluate('[screenName,location.hash,!!document.querySelector("#artTeilen .teilen [data-teilen=kopieren]"),!!document.querySelector("#artTeilen .teilen [data-teilen=whatsapp]")]')
    check('Link zu einem Artikel öffnet ihn direkt, mit Teilen-Knöpfen', r == ['art', '#artikel/' + aid, True, True], str(r))
    check('Artikel: Überschrift zum Teilen', 'Teile diesen Artikel mit deinem Team!' in m.text_content('#artTeilen .teilen h3'))
    m.goto('about:blank'); m.goto(URL + '#spiel/' + gid); m.wait_for_timeout(800)
    r = m.evaluate('[screenName,location.pathname+location.hash,[...document.querySelectorAll("#gameSheet .game-actions > *")].map(b=>b.id||b.dataset.teilen)]')
    check('Alter Link (#spiel/…) öffnet das Spiel direkt, Adresse wird zur neuen', r[:2] == ['game', '/spiele/' + gid + '/'], str(r))
    check('Spiel: Teilen-Knöpfe in der Zeile mit Favorit und Gefällt mir', r[2] == ['btnFav', 'btnDaumen', 'kopieren', 'whatsapp'] and m.locator('#gameSheet .note.teilen').count() == 0, str(r))
    m.goto('about:blank'); m.goto(URL + '#spiel/gibt-es-nicht'); m.wait_for_timeout(800)
    r = m.evaluate('[screenName,location.hash]')
    check('Link zu unbekanntem Spiel: Spielesammlung, Adresse aufgeräumt', r == ['coll', ''], str(r))
    m.goto('about:blank'); m.goto(URL); m.wait_for_timeout(300)
    m.click('#gcColl'); m.wait_for_timeout(500)
    m.evaluate('g=>openGame(g)', gid); m.wait_for_timeout(100)
    check('Spiel öffnen: Adresszeile zeigt das Spiel', m.evaluate('location.pathname+location.hash') == '/spiele/' + gid + '/')
    m.go_back(); m.wait_for_timeout(200)
    r = m.evaluate('[screenName,location.pathname+location.hash]')
    check('Zurück im Browser: wieder in der Spielesammlung', r == ['coll', '/index.html'], str(r))
    m.go_forward(); m.wait_for_timeout(200)
    check('Vor im Browser: wieder beim Spiel', m.evaluate('[screenName,location.pathname+location.hash]') == ['game', '/spiele/' + gid + '/'])
    m.evaluate('window._u=null;window.open=u=>{window._u=u;}')
    m.click('#gameSheet [data-teilen=whatsapp]')
    u = m.evaluate('window._u') or ''
    check('WhatsApp-Knopf öffnet wa.me mit dem Link', u.startswith('https://wa.me/?text=') and ('%2Fspiele%2F' + gid + '%2F') in u and '%23' not in u, u)
    import urllib.parse
    wt = urllib.parse.unquote(u.split('text=', 1)[1]).split('\n')
    check('WhatsApp-Text: Satz, Spieltitel, Link', wt[0] == 'Schau dir dieses Spiel auf Manna an:' and wt[1] == m.evaluate('g=>GAMES.find(x=>x.id===g).name', gid) and wt[2] == URL.rsplit('/', 1)[0] + '/spiele/' + gid + '/', wt)
    ctx.grant_permissions(['clipboard-read', 'clipboard-write'], origin=URL.rstrip('/'))
    m.click('#gameSheet [data-teilen=kopieren]'); m.wait_for_timeout(200)
    check('Link kopieren: neue Adresse in der Zwischenablage', m.evaluate('navigator.clipboard.readText()') == URL.rsplit('/', 1)[0] + '/spiele/' + gid + '/')
    m.click('#btnGameBack'); m.wait_for_timeout(100)
    check('Zurück-Knopf der App: Adresse aufgeräumt (Startadresse der App)', m.evaluate('[screenName,location.pathname+location.hash]') == ['coll', '/'])
    ctx.close()
    check('Links und Teilen: keine JavaScript-Fehler', not errs, '; '.join(errs[:3]))
    b.close()

def spielseiten_checks(p):
    """Ab 1.47.0: Spielseiten …/spiele/<id>/ im Browser: sehen aus und funktionieren wie die App, auch offline, für ältere App-Fassungen
    und ohne JavaScript (Suchmaschinen)."""
    print('Spielseiten im Browser')
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    errs = []
    BASIS = URL.rsplit('/', 1)[0]
    d = json.loads(FIXTURE['json']); g0 = d['spiele'][0]; gid = g0['id']
    def neu(**kw):
        ctx = b.new_context(**dict(dict(viewport={'width': 1280, 'height': 900}, service_workers='block'), **kw))
        m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
        m.on('console', lambda c: errs.append('Konsole: ' + c.text) if c.type == 'error' and 'status of 404' not in c.text else None)
        return ctx, m
    zustand = lambda m: m.evaluate('[screenName,location.pathname+location.hash,document.title]')

    ctx, m = neu()
    antwort = m.goto(BASIS + '/spiele/' + gid + '/'); m.wait_for_timeout(800)
    r = zustand(m)
    check('Spielseite öffnet das Spiel in der App, Adresse bleibt', antwort.status == 200 and r == ['game', '/spiele/' + gid + '/', g0['name'] + ' – Manna'], str(r))
    check('Spielseite: alle Knöpfe der App (Favorit, Gefällt mir, Teilen)', m.evaluate('[...document.querySelectorAll("#gameSheet .game-actions > *")].map(b=>b.id||b.dataset.teilen)') == ['btnFav', 'btnDaumen', 'kopieren', 'whatsapp'])
    check('Spielseite: Titel aus Papierbuchstaben wie in der App', m.locator('#gameTitle').count() == 1)
    m.click('#btnGameBack'); m.wait_for_timeout(200)
    r = zustand(m)
    check('Spielseite: Zurück zur Spielesammlung, Adresse wird zur Startadresse', r == ['coll', '/', 'Manna'], str(r))
    m.locator('.game-row').first.click(); m.wait_for_timeout(200)
    check('Aus der Sammlung ein Spiel öffnen: neue Adresse', zustand(m)[1].startswith('/spiele/'))
    m.go_back(); m.wait_for_timeout(200)
    check('Zurück im Browser: Spielesammlung', zustand(m)[:2] == ['coll', '/'])
    m.goto(BASIS + '/spiele/' + gid); m.wait_for_timeout(800)
    check('Adresse ohne Schrägstrich am Ende: führt zum Spiel', zustand(m)[:2] == ['game', '/spiele/' + gid + '/'], str(zustand(m)))
    antwort = m.goto(BASIS + '/spiele/gibt-es-nicht/'); m.wait_for_timeout(800)
    r = zustand(m)
    check('Gelöschtes Spiel: Status 404, Spielesammlung mit Hinweis wie bisher', antwort.status == 404 and r[:2] == ['coll', '/'] and 'gibt es nicht mehr' in m.text_content('#toast'), str(r))
    antwort = m.goto(BASIS + '/gibt/es/nicht'); m.wait_for_timeout(500)
    check('Unbekannte Adresse: Status 404, Startseite der App', antwort.status == 404 and zustand(m)[:2] == ['home', '/'], str(zustand(m)))
    m.goto(URL + '#artikel/' + m.evaluate('ARTIKEL[0].id')); m.wait_for_timeout(300)
    check('Artikel-Links bleiben wie bisher', zustand(m)[:2] == ['art', '/index.html#artikel/' + m.evaluate('ARTIKEL[0].id')])
    m.goto(BASIS + '/spiele/' + gid + '/'); m.wait_for_timeout(800)
    check('Anmelden: Bestätigungs-Mail führt zur Startadresse, nicht zur Spielseite', m.evaluate('kRedirect()') == BASIS + '/')
    ctx.close()

    # Umbenanntes Spiel: alter Link und alte Adresse führen zum neuen Namen
    orig = FIXTURE['json']
    d2 = json.loads(orig); d2['umzuege'] = {'alter-name': gid}; FIXTURE['json'] = json.dumps(d2).encode()
    try:
        ctx, m = neu()
        m.goto(URL + '#spiel/alter-name'); m.wait_for_timeout(800)
        check('Umbenanntes Spiel: alter Link führt zum neuen Namen', zustand(m)[:2] == ['game', '/spiele/' + gid + '/'], str(zustand(m)))
        ctx.close()
    finally:
        FIXTURE['json'] = orig

    # Ohne JavaScript (wie eine Suchmaschine ohne Rendern): Spieltext steht in der Seite
    ctx, m = neu(java_script_enabled=False)
    m.goto(BASIS + '/spiele/' + gid + '/'); m.wait_for_timeout(200)
    txt = m.evaluate('document.getElementById("gameSheet").textContent')
    check('Ohne JavaScript: Spielname, Kurzbeschreibung und Ablauf stehen in der Seite', g0['name'] in txt and g0['kurz'] in txt and g0['ablauf'][0] in txt)
    check('Ohne JavaScript: Titel und Beschreibung im Kopf', m.title() == g0['name'] + ' – Manna' and m.locator('meta[name=description]').get_attribute('content').startswith(g0['kurz'][:40]))
    ctx.close()

    # Sieht exakt aus wie die App: Spielseite und alter Link im Bild vergleichen (PC und Handy)
    for vp in [{'width': 1280, 'height': 900}, {'width': 390, 'height': 760}]:
        ctx, m = neu(viewport=vp)
        m.goto(URL + '#spiel/' + gid); m.wait_for_timeout(900); m.mouse.move(0, 0); bild_alt = m.screenshot(full_page=True)
        m.goto(BASIS + '/spiele/' + gid + '/'); m.wait_for_timeout(900); m.mouse.move(0, 0); bild_neu = m.screenshot(full_page=True)
        check(f'Spielseite sieht genauso aus wie das Spiel in der App ({vp["width"]} px)', bild_alt == bild_neu)
        ctx.close()

    # Ältere App-Fassung im Offline-Speicher (bis 1.46.0, kennt nur #spiel/<id>): öffnet das Spiel trotzdem
    alt = subprocess.run(['git', '-C', ROOT, 'show', 'c12f784:js/teilen.js'], capture_output=True, text=True).stdout
    if alt:
        ctx, m = neu()
        m.route('**/js/teilen.js', lambda route, req: route.fulfill(status=200, content_type='text/javascript; charset=utf-8', body=alt))
        m.goto(BASIS + '/spiele/' + gid + '/'); m.wait_for_timeout(900)
        check('Ältere App-Fassung: Spielseite öffnet das Spiel', m.evaluate('[screenName,location.hash]') == ['game', '#spiel/' + gid], str(m.evaluate('[screenName,location.hash]')))
        ctx.close()
    else:
        check('Ältere App-Fassung: teilen.js aus 1.46.0 gefunden (git)', False)

    # Service Worker: Spielseiten öffnen sofort und offline (die App aus dem Offline-Speicher liest das Spiel aus der Adresse)
    ctx, m = neu(service_workers='allow')
    m.goto(URL); m.wait_for_timeout(300)
    m.evaluate("navigator.serviceWorker.register('sw.js').then(()=>navigator.serviceWorker.ready)"); m.reload(); m.wait_for_timeout(900)
    m.goto(BASIS + '/spiele/' + gid + '/'); m.wait_for_timeout(900)
    check('Service Worker: Spielseite öffnet das Spiel', zustand(m)[:2] == ['game', '/spiele/' + gid + '/'] and m.evaluate('!!navigator.serviceWorker.controller'), str(zustand(m)))
    ctx.set_offline(True)
    n = ctx.new_page()
    try:
        n.goto(BASIS + '/spiele/' + d['spiele'][1]['id'] + '/'); n.wait_for_timeout(900)
        r = n.evaluate('[screenName,location.pathname,document.querySelector("#gameTitle")?document.querySelector("#gameTitle").textContent:""]')
        check('Service Worker: Spielseite auch offline', r[:2] == ['game', '/spiele/' + d['spiele'][1]['id'] + '/'] and r[2].replace(' ', '') == d['spiele'][1]['name'].replace(' ', ''), str(r))
    except Exception as e:
        check('Service Worker: Spielseite auch offline', False, str(e)[:80])
    n.close(); ctx.set_offline(False)
    m.evaluate("navigator.serviceWorker.getRegistrations().then(rs=>Promise.all(rs.map(r=>r.unregister())))")
    ctx.close()

    check('Spielseiten im Browser: keine JavaScript-Fehler', not errs, '; '.join(errs[:3]))
    b.close()

class FakeSupabaseMaterial(FakeSupabase):
    """Wie FakeSupabase, dazu der Speicherbereich „material“ (supabase/material.sql): hochladen und löschen nur mit Admin-Login."""
    def __init__(self):
        super().__init__(); self.dateien = {}; self.geloescht = []
    def handle(self, route, request):
        u = urlparse(request.url); path = unquote(u.path)
        if not path.startswith('/storage/v1/object/'): return super().handle(route, request)
        cors = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'}
        js = lambda code, body: route.fulfill(status=code, content_type='application/json', body=json.dumps(body), headers=cors)
        if request.method == 'OPTIONS': return route.fulfill(status=204, headers=cors)
        h = request.headers
        if h.get('apikey') != self.KEY: return js(401, {'message': 'Invalid API key'})
        if h.get('authorization') not in ('Bearer admin-1', 'Bearer admin-2'): return js(403, {'message': 'new row violates row-level security policy'})
        if request.method == 'POST' and path.startswith('/storage/v1/object/material/'):
            k = path[len('/storage/v1/object/material/'):]
            if k in self.dateien: return js(400, {'message': 'The resource already exists'})
            if h.get('content-type') != 'application/pdf': return js(415, {'message': 'mime type not supported'})
            self.dateien[k] = request.post_data_buffer; return js(200, {'Key': 'material/' + k})
        if request.method == 'DELETE' and path == '/storage/v1/object/material':
            weg = json.loads(request.post_data or '{}').get('prefixes', [])
            for k in weg: self.dateien.pop(k, None)
            self.geloescht += weg; return js(200, [{'name': k} for k in weg])
        return js(404, {'message': 'not found'})

def downloads_checks(p):
    """Ab 1.39.0: Material-PDFs zu Spielen. App zeigt Download-Knöpfe, der Editor lädt PDFs zu Supabase hoch."""
    print('Material zum Herunterladen')
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    errs = []
    orig = FIXTURE['json']
    d = json.loads(orig); g0 = d['spiele'][0]
    g0['downloads'] = [{'titel': 'Spielkarten <b>A4</b>', 'datei': g0['id'] + '/spielkarten-a1b2c3d4.pdf'}, {'titel': 'Böse', 'datei': '../../etc/passwd'}]
    FIXTURE['json'] = json.dumps(d).encode()
    try:
        ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
        m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
        m.goto(URL + '#spiel/' + g0['id']); m.wait_for_timeout(800)
        links = m.evaluate('[...document.querySelectorAll("#gameSheet .downloads a")].map(a=>[a.textContent,a.getAttribute("href"),a.target])')
        check('Downloads: Überschrift in der Spielansicht', 'Wir haben hier auch so Material schon für dich fertig ...' == (m.text_content('#gameSheet .downloads h3') or '').strip())
        check('Downloads: Knopf mit Titel, Link zu Supabase, neuer Tab', links == [['Spielkarten <b>A4</b>PDF', 'https://atdfiktajxmhjqrhwgbb.supabase.co/storage/v1/object/public/material/' + g0['id'] + '/spielkarten-a1b2c3d4.pdf', '_blank']], str(links))
        check('Downloads: kaputter Pfad wird nicht angezeigt, Titel nur als Text', m.locator('#gameSheet .downloads b').count() == 0 and len(links) == 1)
        m.set_viewport_size({'width': 390, 'height': 844}); m.wait_for_timeout(200)
        check('Downloads: Handy ohne seitliches Scrollen', not m.evaluate('document.documentElement.scrollWidth > innerWidth'))
        m.goto(URL + '#spiel/' + d['spiele'][1]['id']); m.wait_for_timeout(800)
        check('Downloads: Spiel ohne PDFs zeigt keinen Bereich', m.locator('#gameSheet .downloads').count() == 0)
        ctx.close()
    finally:
        FIXTURE['json'] = orig

    print('Editor: PDFs hochladen')
    sb = FakeSupabaseMaterial()
    dd = os.path.join(ROOT, 'tests', 'testspiele')
    gh = FakeGitHub({'spiele/' + f: open(os.path.join(dd, f), encoding='utf-8').read() for f in os.listdir(dd) if f.endswith('.txt')})
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    ctx.route('https://api.github.com/**', gh.handle); ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', sb.handle)
    ctx.add_init_script("try{if(!localStorage.getItem('test-modus-frei'))localStorage.setItem('manna-editor-modus','alle')}catch(e){}")   # Editor startet sonst im Arbeitsmodus
    e = ctx.new_page(); e.on('pageerror', lambda x: errs.append(str(x))); e.on('console', (lambda c: errs.append('CSP: ' + c.text) if 'Content Security Policy' in c.text else None))
    e.goto(EDITOR); e.wait_for_timeout(300); e.fill('#inToken', 'testtoken'); e.click('#btnLogin'); e.wait_for_timeout(700)
    e.locator('.game', has_text='Zeitungsschlagen').first.click(); e.wait_for_timeout(300)
    check('Editor-Downloads: ohne Supabase-Login kein Hochladen, mit Hinweis', e.is_disabled('#btnDlAdd') and 'Eingereicht' in e.inner_text('#dlHint'))
    e.click('#btnBack'); e.wait_for_timeout(200)
    e.fill('#inSbMail', 'kontakt@manna-games.de'); e.fill('#inSbPass', 'Pw-7xQ!test'); e.click('#btnSbLogin'); e.wait_for_timeout(500)
    e.locator('.game', has_text='Zeitungsschlagen').first.click(); e.wait_for_timeout(300)
    check('Editor-Downloads: mit Login hochladen möglich', not e.is_disabled('#btnDlAdd'))
    pdf = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'
    e.set_input_files('#dlFile', files=[{'name': 'kein-pdf.pdf', 'mimeType': 'application/pdf', 'buffer': b'hallo welt'}]); e.wait_for_timeout(300)
    check('Editor-Downloads: Datei ohne PDF-Inhalt abgelehnt', 'keine PDF' in e.inner_text('#dlMsg') and not sb.dateien)
    e.set_input_files('#dlFile', files=[{'name': 'Zeitungs_Karten.pdf', 'mimeType': 'application/pdf', 'buffer': pdf}]); e.wait_for_timeout(500)
    k1 = list(sb.dateien)
    check('Editor-Downloads: PDF bei Supabase hochgeladen (Ordner = Spiel)', len(k1) == 1 and re.fullmatch(r'zeitungsschlagen/zeitungs-karten-[0-9a-f]{8}\.pdf', k1[0]) and sb.dateien[k1[0]] == pdf, str(k1))
    check('Editor-Downloads: Titel aus dem Dateinamen, Vorschau zeigt ihn', e.input_value('.dl-titel') == 'Zeitungs Karten' and 'Zeitungs Karten (PDF)' in e.inner_text('#prevCard'))
    check('Editor-Downloads: Ansehen-Link zeigt auf die Datei', e.get_attribute('.dl-item a', 'href').endswith('/storage/v1/object/public/material/' + k1[0]))
    e.fill('.dl-titel', ''); e.click('#btnPublish'); e.wait_for_timeout(400)
    check('Editor-Downloads: ohne Titel wird nicht veröffentlicht', 'Titel für jede PDF' in e.inner_text('#toast') and 'Downloads' not in gh.files['spiele/zeitungsschlagen.txt'])
    e.fill('.dl-titel', 'Karten zum Ausdrucken'); e.click('#btnPublish'); e.wait_for_timeout(900)
    txt = gh.files['spiele/zeitungsschlagen.txt']
    check('Editor-Downloads: Spiel mit Downloads-Zeile gespeichert', ('Downloads:\n- Karten zum Ausdrucken | ' + k1[0]) in txt, txt[:400])
    r = build_text(txt)
    check('Editor-Downloads: Bau-Schritt nimmt das Spiel an', r.returncode == 0, (r.stdout + r.stderr)[:300])
    e.locator('.game', has_text='Zeitungsschlagen').first.click(); e.wait_for_timeout(300)
    e.click('.dl-ersetzen'); e.set_input_files('#dlFile', files=[{'name': 'neu.pdf', 'mimeType': 'application/pdf', 'buffer': pdf + b'%neu'}]); e.wait_for_timeout(500)
    k2 = [k for k in sb.dateien if k != k1[0]]
    check('Editor-Downloads: Ersetzen lädt neue Datei hoch, alte bleibt bis zum Speichern', len(k2) == 1 and k1[0] in sb.dateien and e.input_value('.dl-titel') == 'Karten zum Ausdrucken', str(list(sb.dateien)))
    e.click('#btnPublish'); e.wait_for_timeout(900)
    check('Editor-Downloads: nach dem Speichern ist die alte Fassung wirklich gelöscht', k1[0] not in sb.dateien and k2 and k2[0] in sb.dateien and k2[0] in gh.files['spiele/zeitungsschlagen.txt'], str(sb.geloescht))
    e.locator('.game', has_text='Zeitungsschlagen').first.click(); e.wait_for_timeout(300)
    e.set_input_files('#dlFile', files=[{'name': 'wieder weg.pdf', 'mimeType': 'application/pdf', 'buffer': pdf}]); e.wait_for_timeout(500)
    k3 = [k for k in sb.dateien if k not in k2]
    e.locator('.dl-item').nth(1).locator('.dl-weg').click(); e.wait_for_timeout(300)
    check('Editor-Downloads: neu hochgeladene und gleich entfernte PDF wird sofort gelöscht', len(k3) == 1 and k3[0] not in sb.dateien and e.locator('.dl-item').count() == 1)
    e.click('#btnDelete'); e.wait_for_timeout(200); e.click('#mBtns .danger'); e.wait_for_timeout(900)
    check('Editor-Downloads: Spiel löschen löscht auch seine PDFs', 'spiele/zeitungsschlagen.txt' not in gh.files and not sb.dateien, str(list(sb.dateien)))
    check('Material zum Herunterladen: keine JavaScript-Fehler (auch keine CSP-Verstöße)', not errs, '; '.join(errs[:3]))
    b.close()

def gc_checks(p):
    """Ab 1.44.0: Ist der Admin angemeldet, zählt GoatCounter dieses Gerät nicht mehr (auch nach dem Abmelden, auch nicht den ersten Aufruf)."""
    print('Besucherzählung (eigene Besuche)')
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    errs = []
    BASIS = URL.rsplit('/', 1)[0]
    gezaehlt_besuche = [[]]   # Aufrufe der festen Adresse /_besuch im jeweils letzten Lauf (ab 1.55.0)
    def lauf(konto_id, admin, verzoegerung=0, speicher=None):
        ctx = b.new_context(viewport={'width': 390, 'height': 760}, service_workers='block')
        ctx.add_init_script("Object.defineProperty(Navigator.prototype,'webdriver',{get:()=>false});")
        if konto_id:
            ctx.add_init_script("try{if(!sessionStorage.getItem('gcTestStart')){sessionStorage.setItem('gcTestStart','1');localStorage.setItem('manna_konto',JSON.stringify({access:'a1',refresh:'r1',exp:Math.floor(Date.now()/1000)+3600,id:'" + konto_id + "',email:'test@example.org'}))}}catch(e){}")
        gezaehlt, gefragt, besuche = [], [], []
        def seite(route, request):
            pfad = urlparse(request.url).path or '/'
            if pfad == '/': pfad = '/index.html'
            route.fulfill(response=route.fetch(url=BASIS + pfad))
        def sb(route, request):
            cors = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'}
            if request.method == 'OPTIONS': return route.fulfill(status=204, headers=cors)
            path = urlparse(request.url).path
            if path == '/rest/v1/rpc/admin_statistik':
                gefragt.append(1)
                if verzoegerung: time.sleep(verzoegerung)
                if not admin: return route.fulfill(status=403, content_type='application/json', body='{"code":"42501","message":"kein_admin"}', headers=cors)
                return route.fulfill(status=200, content_type='application/json', body='{"stand":"2026-12-03T18:00:00+00:00","nutzer":1}', headers=cors)
            return route.fulfill(status=200, content_type='application/json', body='[]', headers=cors)
        def gc(route, request):
            (besuche if 'p=%2F_besuch' in request.url else gezaehlt).append(request.url); route.fulfill(status=200, content_type='image/gif', body=b'GIF89a')
        ctx.route('https://manna-games.de/**', seite)
        ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', sb)
        ctx.route('https://twoyears.goatcounter.com/**', gc)
        m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
        gezaehlt_besuche[:] = [besuche]
        return ctx, m, gezaehlt, gefragt
    # Admin angemeldet: schon der erste Aufruf wird nicht gezählt, auch wenn die Datenbank etwas braucht
    ctx, m, gez, gef = lauf('00000000-0000-4000-8000-0000000000ad', True, verzoegerung=1.5)
    m.goto('https://manna-games.de/'); m.wait_for_timeout(6000)
    check('Zählung: Admin angemeldet, schon der erste Aufruf zählt nicht', not gez and len(gef) == 1 and m.evaluate("localStorage.getItem('skipgc')") == 't', (len(gez), len(gef)))
    m.evaluate("localStorage.removeItem('manna_konto')"); m.reload(); m.wait_for_timeout(1500)
    check('Zählung: Admin meldet auch keinen Besuch der ganzen Seite', not gezaehlt_besuche[0], gezaehlt_besuche[0])
    check('Zählung: nach dem Abmelden zählt das Gerät weiter nicht', not gez and m.evaluate("localStorage.getItem('manna_konto')") is None, len(gez))
    ctx.close()
    # Anderes Konto: wird gezählt, die Datenbank wird nur einmal gefragt
    ctx, m, gez, gef = lauf('00000000-0000-4000-8000-0000000000aa', False)
    m.goto('https://manna-games.de/'); m.wait_for_timeout(1500)
    check('Zählung: anderes Konto wird normal gezählt', len(gez) == 1 and m.evaluate("localStorage.getItem('skipgc')") is None, len(gez))
    m.reload(); m.wait_for_timeout(1500)
    check('Zählung: anderes Konto, beim nächsten Laden ohne neue Anfrage gezählt', len(gez) == 2 and len(gef) == 1, (len(gez), len(gef)))
    ctx.close()
    # Ohne Konto: sofort gezählt, keine Anfrage an die Datenbank
    ctx, m, gez, gef = lauf(None, False)
    m.goto('https://manna-games.de/'); m.wait_for_timeout(800)
    check('Zählung: ohne Konto wird gezählt, ohne Anfrage an die Datenbank', len(gez) == 1 and not gef and 'p=%2F' in gez[0], (len(gez), len(gef)))
    # Ab 1.51.1: Jedes in der App geöffnete Spiel zählt mit seiner Adresse
    m.click('#gcColl'); m.wait_for_timeout(400)
    bes = gezaehlt_besuche[0]
    check('Zählung: je Laden ein Besuch der ganzen Seite, ohne Herkunft und ohne Adresse der Unterseite', len(bes) == 1 and 'p=%2F_besuch&t=Besuch&rnd=' in bes[0] and 'r=' not in bes[0].split('?')[1].replace('rnd=', ''), bes)
    check('Zählung: für den Besuch wird nichts auf dem Gerät gespeichert', m.evaluate("Object.keys(localStorage).concat(Object.keys(sessionStorage)).filter(k => /besuch|gc/i.test(k)).length") == 0 and m.evaluate('document.cookie') == '')
    check('Zählung: die Spielesammlung selbst zählt nicht extra', len(gez) == 1, len(gez))
    m.locator('#gameList .game-row').first.click(); m.wait_for_timeout(500)
    pfad1 = m.evaluate('location.pathname')
    check('Zählung: geöffnetes Spiel zählt mit seiner Adresse und seinem Titel', len(gez) == 2 and pfad1.startswith('/spiele/') and ('p=' + pfad1.replace('/', '%2F')) in gez[-1] and 't=' in gez[-1] and 't=Manna&' not in gez[-1], (pfad1, gez[-1:]))
    m.click('#btnGameBack'); m.wait_for_timeout(300); m.locator('#gameList .game-row').nth(1).click(); m.wait_for_timeout(500)
    check('Zählung: zweites Spiel zählt ebenfalls', len(gez) == 3 and m.evaluate('location.pathname') != pfad1 and m.evaluate('location.pathname').replace('/', '%2F') in gez[-1], gez[-1:])
    m.click('#btnGameBack'); m.wait_for_timeout(300); m.locator('#gameList .game-row').nth(1).click(); m.wait_for_timeout(500)
    check('Zählung: dasselbe Spiel erneut geöffnet zählt wieder', len(gez) == 4, len(gez))
    m.evaluate("localStorage.setItem('skipgc','t')"); m.click('#btnGameBack'); m.wait_for_timeout(300); m.locator('#gameList .game-row').first.click(); m.wait_for_timeout(500)
    check('Zählung: mit „nicht zählen“ zählen auch geöffnete Spiele nicht', len(gez) == 4, len(gez))
    check('Zählung: geöffnete Spiele melden keinen weiteren Besuch', len(bes) == 1, len(bes))
    ctx.close()
    # Direkt auf einer Spielseite gelandet: genau ein Aufruf, nicht doppelt
    ctx, m, gez, gef = lauf(None, False)
    m.goto('https://manna-games.de' + pfad1); m.wait_for_timeout(1200)
    check('Zählung: Landung auf einer Spielseite zählt genau einmal', len(gez) == 1 and pfad1.replace('/', '%2F') in gez[0], gez)
    check('Zählung: auch dort genau ein Besuch der ganzen Seite', len(gezaehlt_besuche[0]) == 1, gezaehlt_besuche[0])
    ctx.close()
    check('Zählung: keine JavaScript-Fehler', not errs, '; '.join(errs[:3]))
    b.close()

def stabilitaet_checks(p):
    """Ab 1.34.2: Seltsame Antworten von Supabase dürfen die App nicht abstürzen lassen und niemanden grundlos abmelden."""
    print('Stabilität (Konto und Abgleich)')
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    errs = []
    def lauf(modus, abgelaufen=False):
        exp = 'Math.floor(Date.now()/1000)' + ('-10' if abgelaufen else '+3600')
        ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
        ctx.add_init_script("try{localStorage.setItem('manna_konto',JSON.stringify({access:'a1',refresh:'r1',exp:" + exp + ",id:'00000000-0000-4000-8000-0000000000aa',email:'test@example.org'}))}catch(e){}")
        def handle(route, request):
            cors = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'}
            if request.method == 'OPTIONS': return route.fulfill(status=204, headers=cors)
            path = urlparse(request.url).path
            if path == '/auth/v1/token' and modus == 'bremse':
                return route.fulfill(status=429, content_type='application/json', body='{"error_code":"over_request_rate_limit"}', headers=cors)
            if path.startswith('/rest/v1/') and modus == 'html':
                return route.fulfill(status=200, content_type='text/html', body='<html><body>WLAN-Anmeldung</body></html>', headers=cors)
            if path.startswith('/rest/v1/') and modus == 'objekt':
                return route.fulfill(status=200, content_type='application/json', body='{}', headers=cors)
            return route.fulfill(status=200, content_type='application/json', body='[]', headers=cors)
        ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', handle)
        m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(modus + ': ' + str(e)))
        m.goto(URL); m.wait_for_timeout(500)
        m.evaluate("kontoSync('test')"); m.wait_for_function("!syncLaeuft")
        # Beim Start läuft nach 800 ms ein eigener Abgleich: abwarten, bis auch der fertig ist
        m.wait_for_timeout(1200); m.wait_for_function("!syncLaeuft && kStand.art!=='laeuft'")
        st = m.evaluate("({art:kStand.art,text:kStand.text,an:!!localStorage.getItem('manna_konto')})")
        ctx.close()
        return st
    st = lauf('html')
    check('Stabilität: Webseite statt Daten (z. B. WLAN-Anmeldung) gibt eine verständliche Meldung', st['art'] == 'fehler' and 'schiefgelaufen' in st['text'] and 'JSON' not in st['text'] and st['an'], str(st))
    st = lauf('objekt')
    check('Stabilität: Antwort ohne Liste lässt den Abgleich nicht abstürzen', st['art'] == 'ok' and st['an'], str(st))
    st = lauf('bremse', abgelaufen=True)
    check('Stabilität: „zu viele Anfragen“ beim Erneuern der Sitzung meldet nicht ab', st['an'] and st['art'] == 'fehler', str(st))
    check('Stabilität: keine JavaScript-Fehler', not errs, '; '.join(errs[:3]))
    b.close()

def sw_install_check():
    """Ab 1.36.0: Fehlt beim Update eine Datei, scheitert die Installation (alte, vollständige Fassung bleibt aktiv)."""
    print('Service Worker (Update-Absicherung)')
    js = r"""
const fs=require('fs'),vm=require('vm');
const src=fs.readFileSync(process.argv[1],'utf8');
function lauf(fehlt){
  const L={};const puts=[];
  const self={addEventListener:(t,f)=>{L[t]=f;},skipWaiting:()=>{},clients:{claim:()=>{}},registration:{scope:'http://x/'}};
  const caches={open:()=>Promise.resolve({put:(k)=>{puts.push(k);return Promise.resolve();}}),keys:()=>Promise.resolve([])};
  const fetch=req=>Promise.resolve({ok:!(req.url||req).includes(fehlt),status:(req.url||req).includes(fehlt)?404:200});
  function Request(u){this.url=u;}
  vm.runInNewContext(src,{self,caches,fetch,Request,location:{origin:'http://x'},URL,setTimeout,Promise,console});
  let p;L.install({waitUntil:x=>{p=x;}});
  return p.then(()=>({ok:true,puts:puts.length}),e=>({ok:false,msg:String(e&&e.message)}));
}
Promise.all([lauf('nichts-fehlt'),lauf('js/sync.js')]).then(r=>console.log(JSON.stringify(r)));
"""
    r = subprocess.run(['node', '-e', js, os.path.join(ROOT, 'sw.js')], capture_output=True, text=True)
    try: a, b = json.loads(r.stdout)
    except Exception: a, b = {}, {}
    check('Service Worker: Update mit allen Dateien klappt', a.get('ok') is True and a.get('puts', 0) > 10, r.stdout + r.stderr)
    check('Service Worker: fehlt eine Datei, scheitert das Update', b.get('ok') is False and 'sync.js' in b.get('msg', ''), r.stdout + r.stderr)

def schutz_checks(p):
    """Ab 1.36.0: voller Speicher, Hänger, zwei Geräte, Anmeldung per Link, Einbetten, Suche, Feldgrenzen."""
    print('Schutz und Stabilität (1.36.0)')
    b = p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}), args=['--no-sandbox'])
    errs = []
    cors = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'}
    KONTO = "try{localStorage.setItem('manna_konto',JSON.stringify({access:'a1',refresh:'r1',exp:Math.floor(Date.now()/1000)+3600,id:'00000000-0000-4000-8000-0000000000aa',email:'test@example.org'}))}catch(e){}"

    # 1. Voller Browser-Speicher: Hinweis statt stillem Datenverlust, nichts stürzt ab
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', lambda route, req: route.fulfill(status=204, headers=cors) if req.method == 'OPTIONS' else route.fulfill(status=200, content_type='application/json', body='[]', headers=cors))
    m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
    m.goto(URL); m.wait_for_timeout(300)
    r = m.evaluate("""()=>{const alt=Storage.prototype.setItem;Storage.prototype.setItem=function(){throw new DOMException('voll','QuotaExceededError');};
      let wurf=false;try{save();}catch(e){wurf=true;}const own=storeOwnGames([]);Storage.prototype.setItem=alt;
      return {wurf,own,toast:document.getElementById('toast').textContent};}""")
    check('Speicher voll: Speichern stürzt nicht ab', r['wurf'] is False, str(r))
    check('Speicher voll: Hinweis wird angezeigt', 'Speicher des Browsers ist voll' in r['toast'], str(r))
    check('Speicher voll: eigene Spiele melden „nicht gespeichert“', r['own'] is False, str(r))

    # 2. Bilderspeicher bricht ab (passiert bei vollem Speicher): darf nicht ewig hängen
    r = m.evaluate("""()=>{idbP=Promise.resolve({transaction(){const tx={objectStore(){return {put(){return {};}};}};setTimeout(()=>tx.onabort&&tx.onabort(),20);return tx;}});
      const t0=Date.now();return Promise.race([imgPut('img-test','data:image/png;base64,AAAA').then(()=>'fertig'),new Promise(r=>setTimeout(()=>r('haengt'),3000))]).then(x=>({x,ms:Date.now()-t0}));}""")
    check('Bilderspeicher: abgebrochener Vorgang hängt nicht', r['x'] == 'fertig', str(r))

    # 3. Suche: Tippen baut nur die Liste neu, Filter bleiben stehen
    FIXTURE_ALT = FIXTURE['json']
    # Erst warten, bis Spiele (und ggf. Daumen-Zahlen) geladen sind: Neue Daten bauen die Seite zu Recht komplett neu
    m.evaluate("showScreen('coll')"); m.wait_for_function("gamesState==='ok'&&!gamesLoading", timeout=10000); m.wait_for_timeout(1500)
    m.evaluate("window.__chip=document.querySelector('#filters .fchip')")
    m.fill('#collSearch', 'zzzz-gibt-es-nicht'); m.wait_for_timeout(400)
    r = m.evaluate("({gleich:window.__chip===document.querySelector('#filters .fchip'),leer:!!document.querySelector('#gameList .games-empty')})")
    check('Suche: Filter werden beim Tippen nicht neu gebaut', r['gleich'], str(r))
    check('Suche: Trefferliste reagiert nach kurzer Pause', r['leer'], str(r))
    ctx.close()

    # 4. Gemerkter Abgleich-Stand lässt sich nicht speichern: Abgleich bricht mit Meldung ab, statt Kopien zu erzeugen
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block'); ctx.add_init_script(KONTO)
    ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', lambda route, req: route.fulfill(status=204, headers=cors) if req.method == 'OPTIONS' else route.fulfill(status=200, content_type='application/json', body='[]', headers=cors))
    m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
    m.goto(URL); m.wait_for_timeout(300); m.wait_for_function("!syncLaeuft")
    r = m.evaluate("""()=>{const alt=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k==='manna_sync')throw new DOMException('voll','QuotaExceededError');return alt.call(this,k,v);};
      return kontoSync('test').then(()=>{Storage.prototype.setItem=alt;return {art:kStand.art,text:kStand.text,laeuft:syncLaeuft};});}""")
    check('Abgleich: voller Speicher bricht sauber mit Meldung ab', r['art'] == 'fehler' and 'Speicher' in r['text'] and not r['laeuft'], str(r))
    ctx.close()

    # 5. Zwei Geräte gleichzeitig: Ändert ein anderes Gerät den Eintrag kurz vor dem Hochladen, wird er nicht überschrieben
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block'); ctx.add_init_script(KONTO)
    ctx.add_init_script("try{localStorage.setItem('grosserPreis_own',JSON.stringify([{id:'og-test1',name:'Hier geändert'}]))}catch(e){}")
    st = {'meta': 0, 'posts': []}
    fremd = {'schluessel': 'spiel:og-test1', 'geloescht': False, 'geaendert_am': '2026-12-01T10:00:00Z', 'daten': {'name': 'Dort geändert', 'rounds': [{'title': 'x'}]}}
    def handle(route, req):
        if req.method == 'OPTIONS': return route.fulfill(status=204, headers=cors)
        u = urlparse(req.url); q = unquote(u.query)
        body = []
        if u.path == '/rest/v1/sync_eintraege' and req.method == 'GET':
            if q.startswith('select=schluessel,geloescht,geaendert_am'):
                st['meta'] += 1
                body = [] if st['meta'] == 1 else [{k: fremd[k] for k in ('schluessel', 'geloescht', 'geaendert_am')}]
            elif q.startswith('select=schluessel,geaendert_am'):
                body = [{'schluessel': fremd['schluessel'], 'geaendert_am': fremd['geaendert_am']}]   # inzwischen von Gerät B angelegt
            else:
                body = [fremd]
        elif u.path == '/rest/v1/sync_eintraege' and req.method == 'POST':
            rows = json.loads(req.post_data or '[]'); st['posts'] += [r['schluessel'] for r in rows]
            body = [{'schluessel': r['schluessel'], 'geaendert_am': '2026-12-01T10:05:00Z'} for r in rows]
        return route.fulfill(status=200, content_type='application/json', body=json.dumps(body), headers=cors)
    ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', handle)
    m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
    m.goto(URL); m.wait_for_timeout(2500); m.wait_for_function("!syncLaeuft&&!syncNochmal", timeout=10000); m.wait_for_timeout(800)
    namen = m.evaluate("ownGames().map(g=>g.name).sort()")
    erster = st['posts'][:1]
    check('Zwei Geräte: fremde Änderung wird nicht überschrieben', 'Dort geändert' in namen, f'{namen} posts={st["posts"]}')
    check('Zwei Geräte: eigene Fassung bleibt als Kopie erhalten', any('Hier geändert' in n and 'Kopie' in n for n in namen), f'{namen} posts={st["posts"]}')
    ctx.close()

    # 6. Anmeldung über einen Link ohne Daten auf dem Gerät: E-Mail-Adresse zeigen und erst nach Bestätigung anmelden
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    def auth(route, req):
        if req.method == 'OPTIONS': return route.fulfill(status=204, headers=cors)
        if urlparse(req.url).path == '/auth/v1/user':
            return route.fulfill(status=200, content_type='application/json', body=json.dumps({'id': '00000000-0000-4000-8000-0000000000bb', 'email': 'fremd@example.org'}), headers=cors)
        return route.fulfill(status=200, content_type='application/json', body='[]', headers=cors)
    ctx.route('https://atdfiktajxmhjqrhwgbb.supabase.co/**', auth)
    m = ctx.new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
    m.goto(URL + '#access_token=x1&refresh_token=y1&expires_in=3600&type=signup'); m.wait_for_timeout(800)
    r = m.evaluate("({dialog:document.getElementById('dialog').classList.contains('show'),text:document.getElementById('dMsg').textContent,an:!!localStorage.getItem('manna_konto')})")
    check('Link-Anmeldung: fragt mit E-Mail-Adresse nach', r['dialog'] and 'fremd@example.org' in r['text'], str(r))
    check('Link-Anmeldung: vor der Bestätigung nicht angemeldet', not r['an'], str(r))
    m.click('#dNo'); m.wait_for_timeout(300)
    check('Link-Anmeldung: „Nein“ meldet wieder ab', not m.evaluate("!!localStorage.getItem('manna_konto')"))
    ctx.close()

    # 7. Einbetten in eine fremde Seite: Manna wird nicht im Rahmen angezeigt
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    m = ctx.new_page()
    # Beide Seiten unter erfundenen öffentlichen Adressen: Chromium blockiert Rahmen von außen auf localhost ohnehin
    def manna_test(route, req):
        pfad = os.path.join(ROOT, urlparse(req.url).path.lstrip('/') or 'index.html')
        if not os.path.isfile(pfad): return route.fulfill(status=404, body='')
        typ = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.json': 'application/json'}.get(os.path.splitext(pfad)[1], 'application/octet-stream')
        return route.fulfill(status=200, content_type=typ, body=open(pfad, 'rb').read())
    m.route('http://manna.test/**', manna_test)
    m.route('http://fremd.test/', lambda route, req: route.fulfill(status=200, content_type='text/html', body='<iframe id="f" src="http://manna.test/index.html" width="800" height="600"></iframe>'))
    m.goto('http://fremd.test/'); m.wait_for_timeout(1500)
    oben = m.url
    fr = [f for f in m.frames if 'manna.test' in f.url]
    versteckt = bool(fr) and fr[0].evaluate("document.documentElement.style.display==='none'")
    check('Einbetten: fremde Seite kann Manna nicht im Rahmen zeigen', 'index.html' in oben or versteckt, f'{oben} {versteckt}')
    ctx.close()

    # 8. Grenzen der Felder kommen aus js/spielformat.js (App und Editor)
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, service_workers='block')
    m = ctx.new_page(); m.goto(URL); m.wait_for_timeout(300)
    r = m.evaluate("renderSubmit(),({name:document.getElementById('sName').maxLength,ablauf:document.getElementById('sAblauf').maxLength,soll:MannaSpiel.MAX})")
    check('Feldgrenzen: Einreichen nutzt MAX aus spielformat.js', r['name'] == r['soll']['name'] and r['ablauf'] == r['soll']['ablauf'], str(r))
    m.goto(EDITOR); m.wait_for_timeout(300)
    check('Feldgrenzen: Editor nutzt MAX aus spielformat.js', m.evaluate("document.getElementById('fName').maxLength===MannaSpiel.MAX.name"))
    ctx.close()

    check('Schutz und Stabilität: keine JavaScript-Fehler', not errs, '; '.join(errs[:3]))
    b.close()

if __name__ == '__main__':
    httpd = serve()
    try:
        static_checks()
        spiele_checks()
        artikel_checks()
        texte_liste()
        seiten_checks()
        sw_install_check()
        # --schnell: nur Dateien, Spiele und Artikel (wenige Sekunden). Reicht, wenn sich nur artikel/*.txt oder spiele/*.txt geändert haben.
        if '--schnell' in sys.argv:
            print('\nSchnelltest: Browser-Prüfungen übersprungen (nur für Stände, deren Code schon komplett geprüft ist).')
        else:
          with sync_playwright() as p:
              browser_checks(p)
              gameshows_aus_checks(p)
              mobile_checks(p)
              editor_checks(p)
              editor_artikel_checks(p)
              einreichen_checks(p)
              konto_checks(p)
              stabilitaet_checks(p)
              gc_checks(p)
              teilen_checks(p)
              spielseiten_checks(p)
              downloads_checks(p)
              schutz_checks(p)
    except Exception:
        traceback.print_exc(); results.append(('Testlauf ohne Absturz', False, ''))
    finally:
        httpd.shutdown()
    failed = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(failed)} von {len(results)} Prüfungen bestanden.')
    sys.exit(1 if failed else 0)
