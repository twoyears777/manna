# Arbeitsregeln für Manna

## Veröffentlichen nur mit Freigabe (Regel!)
- Jeder Push auf `main` veröffentlicht sofort auf manna-games.de. Deshalb: **nie ohne ausdrückliches Okay von Lukas auf `main` pushen.**
- Das gilt für alles im Repo, auch für `ROADMAP.md`, `README.md` und `CHANGELOG.md`.
- Als Okay zählt z. B. „bau das alles ein“, „einbauen“, „veröffentlichen“.
- Bis dahin nur vorbereiten: lokal oder auf einem eigenen Zweig arbeiten, Tests laufen lassen, Ergebnis mit Screenshots zeigen.
- Fragt Lukas nach den Änderungen: Liste der vorbereiteten Änderungen geben und Knöpfe anbieten:
  - „Einbauen“: jetzt veröffentlichen
  - „Auf die Liste für das nächste Update setzen“: sammeln und später zusammen mit anderen Änderungen veröffentlichen
  - „Noch nicht“: liegen lassen
- Gesammelt wird auf dem Zweig `naechstes-update`. Pushes dorthin sind erlaubt: Die Tests laufen mit, veröffentlicht wird nur von `main`. Beim Einbauen wird `naechstes-update` nach `main` übernommen. Vorher `main` hineinholen, damit nichts verloren geht.
- Zu Beginn einer Sitzung prüfen, ob auf `naechstes-update` schon gesammelte Änderungen liegen.
- Datenbank-Änderungen beim Einbauen: In `supabase/` nach SQL-Dateien mit „NOCH NICHT EINGESPIELT“ suchen. Sie gehören zum Update und werden
  direkt NACH dem Push auf `main` im Supabase-Projekt „manna“ eingespielt (Reihenfolge steht oben in der Datei). Danach in der Datei
  „NOCH NICHT EINGESPIELT“ durch „Eingespielt am …“ ersetzen und `supabase/README.md` anpassen. Lukas Bescheid geben, dass es erledigt ist.

## Arbeitsweise
- Immer erst schreiben, was gemacht werden soll, bevor etwas startet.
- Texte, die für Nutzer sichtbar eingebaut werden, Lukas vorher schicken. Er formuliert sie in eigenen Worten, seine Fassung wird übernommen. Bei rechtlichen Texten danach prüfen, dass alle Pflichtangaben erhalten bleiben.
- Wünsche werden gesammelt (ROADMAP.md, Todoist-Projekt „Manna Roadmap“), umgesetzt wird auf Ansage.
- Neue Funktion = neue Version: `APP_VERSION` in `js/data.js` und `VERSION` in `sw.js` gleich hochzählen, Eintrag in `CHANGELOG` (js/data.js) und `CHANGELOG.md`.
  Dieselbe Nummer steht als `?v=…` an allen Skripten und Styles in `editor/index.html` (sonst zeigt der Browser im Editor bis zu 10 Minuten die alte Fassung). Ein Test prüft das.
- Neue Spiele in der Spielesammlung ändern die Version nicht und kommen nicht in den Changelog.
- **Keine Herkunft von Spielen im Repo (Regel!):** Das Repo ist öffentlich. Woher ein Spiel stammt (Website, Podcast, Buch, Kanal,
  eigene Unterlagen, „Recherche“), steht nirgends im Repo: nicht in Spieldateien, Code, Kommentaren, Commit-Texten oder Zweignamen.
  Commit-Texte für neue Rohfassungen nennen nur die Anzahl, z. B. „12 neue Rohfassungen“. Die Zuordnung zu Recherchen liegt nur in der
  Datenbank (Tabelle `recherchen`, nur Admin) und im privaten Drive-Doc „Manna – Recherchen-Zuordnung (privat)“.
- **Historie nicht umschreiben, ohne die Tests zu prüfen:** `tests/run_tests.py` verweist fest auf die Commit-Kennung der App-Fassung 1.46.0
  (`git show <kennung>:js/teilen.js`). Ändern sich Kennungen (Umschreiben, Force-Push), diese Zeile im selben Zug anpassen.
- Artikel für „Pädagogischer Kram“ stehen als Textdateien in `artikel/` (Format: `artikel/LIESMICH.md`). Danach `node tools/build-artikel.js`.
  Neue oder geänderte Artikel ändern die Version nicht und kommen nicht in den Changelog.
- **Öffentliche Changelogs sehr kurz (Regel!):** `CHANGELOG.md` und `CHANGELOG` in js/data.js sind öffentlich. Dort nur kurze
  Zeilen wie „Neues Feature implementiert“, „Technische Optimierung“, „Stabilität verbessert“, „Bug-Fix“, „Design angepasst“,
  ohne Funktionen zu nennen. Details stehen nur im Release-Plan-Doc.
- **Release-Plan-Doc (Regel!):** Jede vorbereitete Änderung sofort auch im Release-Plan der Version eintragen: Google Drive,
  Ordner „Manna – Release-Pläne“, Doc „Manna – Release-Plan X.Y.Z“ (fehlt es, anlegen). Pro Änderung ein Abschnitt im gleichen
  Format wie die vorhandenen (Überschrift „X.Y.Z Titel“, kurzer Text, UMSETZUNG, GEPRÜFT, OFFEN) und oben „Stand“ aktualisieren.
  Gilt zusätzlich zu CHANGELOG.md, nicht statt. Eine Änderung ist erst fertig vorbereitet, wenn sie im Doc steht.
- Vor dem Einbauen: `python3 tests/run_tests.py` muss komplett grün sein.
  Ausnahme: Ändern sich nur Inhalte (`artikel/*.txt`, `spiele/*.txt`), reicht `python3 tests/run_tests.py --schnell` (wenige Sekunden).
  Der GitHub-Lauf macht es genauso (`tools/lauf-umfang.sh`): Schnelltest, wenn sich gegenüber einem grün geprüften Stand nur Inhalte
  geändert haben, sonst die komplette Prüfung. Sobald Code, Tests oder Werkzeuge dabei sind, läuft alles.
  Die Prüfungen der ausgeblendeten Gameshows laufen nur mit `--gameshows`. Wer an den Gameshows arbeitet oder sie wieder einschaltet, nimmt sie dazu.
- **Einbauen ist erst fertig, wenn das Release-Plan-Doc stimmt (Regel!):** Nach Push und Datenbank-Änderungen im Doc der Version
  oben die Statuszeile auf „LIVE seit …“ setzen und am Ende einen Abschnitt „X.Y.Z Veröffentlicht“ (UMSETZUNG / GEPRÜFT / OFFEN)
  anhängen. Danach das Doc neu lesen und prüfen, dass es wirklich drinsteht: Die Statuszeile enthält geschützte Leerzeichen,
  daran scheitert „Text ersetzen“ ohne Fehlermeldung. Erst dann Lukas Bescheid geben.
- **Release-Log (Regel!):** Das Release-Log aller Projekte ist das Google Doc **„twoyears Studio“** (Titel „Release-Log“). Sagt Lukas
  „Release-Log“, ist dieses Doc gemeint. Es ist nach Tagen gegliedert (Überschrift „Wochentag  ·  TT.MM.JJJJ“, darunter eine
  Zählzeile, neueste zuerst). Ein Tag beginnt um 5 Uhr, Releases davor zählen zum Vortag. Tage ohne Release bekommen keine
  Überschrift. Beim Einbauen nach dem Live-Gang oben beim richtigen Tag eintragen (fehlt der Tag, Überschrift und Zählzeile anlegen):
  „Manna X.Y.Z  ·  Kurztitel  ·  N Änderungen  ·  kleines/mittleres/großes Update“, die Version verlinkt auf das Release-Plan-Doc,
  darunter Wochentag, Datum und Uhrzeit des Deployments. N = Abschnitte im Release-Plan ohne „Veröffentlicht“ und „Später“
  (1–2 klein, 3–5 mittel, ab 6 groß). Dazu Tabelle „Projekte“, Zählzeile des Tages und „Stand“ anpassen, Formatierung von
  vorhandenen Einträgen übernehmen und das Doc danach neu lesen. Einbauen ist erst fertig, wenn der Eintrag steht.
  Im selben Doc die Arbeitszeit mitpflegen: in der Zählzeile des Tages „ca. X h Arbeit“ und in der Tabelle „Arbeitszeit (geschätzt)“
  die Zeile der Kalenderwoche (fehlt sie, oben anlegen): Spalte „Manna“, „Arbeitszeit“, „Releases“ und die Zeile „Summe“.
  Lukas' Zeit aus den Prompts dieser Sitzung (Aktivitäten mit unter 30 Minuten Abstand = ein Block, je Block 15 Minuten Vorlauf
  und 5 Minuten Nachlauf; parallele Arbeit an mehreren Projekten nur einmal).
  Spiele im Editor: Ab dem 10.12.2026 zählt die gemessene Zeit aus der Supabase-Tabelle `arbeitszeit` (Summe `sekunden` des Tages,
  Tag ab 5 Uhr nach `beendet_am`; der Editor misst die aktive Zeit im Formular vom Öffnen bis zum Abschicken). Für Tage davor und
  für Spiele ohne Eintrag (z. B. ohne Admin-Login im Editor gespeichert und noch nicht nachgereicht) gilt die Pauschale von 5 Minuten
  pro Spiel (je Spiel und Tag einmal, auch Rohfassungen). Editor-Commits bilden keine eigenen Blöcke, Löschen und Ablegen zählen nicht.
