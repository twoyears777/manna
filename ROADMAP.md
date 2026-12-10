# Roadmap – Manna

## Das Ziel
Spiele und Werkzeuge für Jugendleiterinnen und Jugendleiter: schnell das passende Gruppenspiel finden, am Handy, Tablet oder PC. Kern ist die Spielesammlung, dazu der Bereich „Pädagogik“, freiwillige Konten und „Spiel einreichen“.

Leitgedanke (siehe „Unsere Vision“ auf der Startseite): Ehrenamtliche sollen ohne viel Technik und ohne Vorbereitung einen guten Spieleabend gestalten können. Website und spätere App sollen komplett auf dem Handy laufen (der Editor ausgenommen).

## Stand (03.12.2026, Version 1.43.1)
- **100 Spiele** in der Spielesammlung (erreicht am 03.12.2026)
- Konten sind live (seit Version 1.29.0), Registrierung für alle (seit 1.31.0), Spiel einreichen mit Konto (seit 1.32.0)
- Gameshows und Beamer sind seit dem 26.11.2026 pausiert und ausgeblendet (siehe unten)
- Instagram @manna.games ist am 03.12.2026 gestartet
- Nächstes Technik-Ziel: Handy-tauglich (Etappe 3)

## Strategie: erst Inhalt, dann Wachstum
- Der Fokus liegt darauf, möglichst viel **Hilfreiches für Jugendleiter** hineinzulegen: Spiele, Vorlagen und praktische Funktionen, die im Alltag fehlen.
- Erst wenn viel guter Inhalt da ist, soll das Projekt bewusst wachsen (Verbreitung). Davon profitiert es am meisten.
- Monetarisierung kommt erst, wenn das Tool groß und gut genutzt ist.
- Qualität vor Menge: lieber erprobte, gut beschriebene Inhalte als viele halbe.
- Keine KI-Funktionen in der App.

---

## Etappen

### Erstes Standbein – Web-App unter manna-games.de ✔
- ✔ Domain manna-games.de mit GitHub Pages verbunden (24.11.2026), www.manna-games.de geht auch, die alte Adresse leitet weiter
- ✔ Arbeitgeber geklärt (24.11.2026), er befürwortet das Projekt
- ✔ Impressum und Datenschutzhinweis (Version 1.24.0)
- ✔ Startseite entschlankt, Texte von Lukas (Version 1.27.0), Einleitung ohne Spieleshows (Version 1.42.2)
- ✔ Anonyme Besucherzählung mit GoatCounter, ohne Cookies, Datenschutz angepasst (Version 1.27.0)
- Code bleibt öffentlich (kostenloser App-Bau über GitHub). Bezahlinhalte später getrennt aufbewahren

### Etappe 1 – Spielesammlung, erste Version ✔
- ✔ Eintrag „Spielesammlung“ auf der Startseite (Version 1.12.0)
- ✔ Übersichtliche Liste mit Filtern: Alter (Kinder 6–12, Jugendliche 13–17, Erwachsene 18+), Personen (3–9, 10–19, 20–39, 40 und mehr), drinnen/draußen, Material ja/nein
- ✔ Detailseite pro Spiel: Ablauf, Material, Rollen, Varianten, Gefahren und Risiken, Tipp (Version 1.13.0)
- ✔ ca. 20 erprobte Gruppenspiele mit Kurzbeschreibung, Ablauf, Material, Dauer, Gruppengröße
- ✔ Suche in der Spielesammlung (Version 1.25.0) (durchsucht alle Texte, verzeiht Tippfehler und Umlaute, zeigt die Fundstelle; auf dem Handy sind die Filter eingeklappt)
- ✔ Felder „Methode“ (Version 1.40.0) und „Mini-Spiel“ (Version 1.41.0) im Spieleformat und im Editor, Filter „Spieleshow“ für Mini-Spiele (Version 1.42.0)
- ✔ Teilen, Favorit und Gefällt mir als Knopfzeile am Spiel (Version 1.43.0)
- Später überlegen: Filter für Dauer und ruhig/wild
- Später: Rollen bei „Nachts in Palermo“ anpassen und erweitern (weitere Sonderrollen, andere Verteilung)
- Hinweise zu Sicherheit und Körperkontakt, niemand wird bloßgestellt
- **Lukas schreibt neu:** Artikel „Sicherheit“ und „Erlebnispädagogik“ (bisher KI-Entwürfe). Seit 1.35.0 in der App versteckt (`Versteckt: ja` in `artikel/40-sicherheit.txt` und `artikel/50-erlebnispaedagogik.txt`). Wenn die neuen Texte da sind: Text ersetzen, KI-Hinweis und `Versteckt: ja` entfernen.
- Idee für später: Anleitung zur Ersten Hilfe im Artikel „Sicherheit“

### Etappe 2 – Spielekiste ausbauen
- ✔ Ziel: 100 und mehr Spiele, bevor Manna breiter weitergegeben wird (Qualität vor Menge: mit eigenen Erfahrungen, Pädagogischen Gedanken und Gruppenphasen) – erreicht am 03.12.2026
- ✔ **Spiele pflegen mit Editor** (Version 1.18.0): eigene Web-App unter `/editor/`, Spiele liegen als Textdateien in `spiele/`, Veröffentlichen direkt auf GitHub, neue Spiele erscheinen ohne App-Update
- ✔ **Spiel einreichen** (Version 1.28.0, in 1.18.0 zunächst verworfen): seit 1.32.0 nur noch mit Konto, mit „eingereicht von …“ (Username)
- ✔ Favoriten (Version 1.21.0), seit 1.29.0 auch im Konto
- ✔ **Material-PDFs zu Spielen** (Version 1.39.0): fertiges Material (z. B. Spielkarten, Vorlagen zum Ausdrucken) als PDF zum Herunterladen in der Spielansicht
  - PDFs liegen in Supabase Storage, nicht im Git-Repo: Ersetzen und Entfernen löschen alte Fassungen wirklich
  - Upload im Editor auf der Bearbeitungsseite (Hochladen, Ansehen, Ersetzen, Entfernen; mehrere Dateien pro Spiel mit Beschriftung; nur PDF, Größenprüfung)
  - Claude kann die PDFs über einen eigenen, eingeschränkten Zugang lesen, hochladen, ersetzen und löschen (Ablauf in `supabase/README.md`)
- Teilen und Sicherung wie bei den Vorlagen
- Eigene Rubrik „Geländespiele“ (am 25.11.2026 aus den Rohfassungen entfernt, Texte liegen in der Git-Historie)
- Rezensionen ausbauen (nach Daumen hoch, bewusst kein Daumen runter)

### Nebenbei – praktische Werkzeuge für den Alltag
- Ideen: Gruppen einteilen (zufällig, nach Anzahl), Zufallsauswahl (Name ziehen, wer fängt an), Abendplaner (Ablauf eines Jugendkreises mit Zeiten)
- Countdown und „Eigenes Spiel“ gehören zu den Gameshows und sind pausiert (siehe unten)

### Etappe 3 – Handy-tauglich (nächstes Technik-Ziel)
- Spielesammlung und die ganze Website fürs Handy optimieren (Bedienung, Layout, Schriftgrößen)
- Der Editor ist ausgenommen

### Konto und Sync zwischen Geräten ✔ (live seit Version 1.29.0)
- ✔ Anmeldung mit E-Mail und Passwort (entschieden am 26.11.2026 statt E-Mail-Link), Version 1.29.0
- ✔ Gespeichert und abgeglichen werden Spielbrett, eigene Vorlagen, eigene Spiele (mit Bildern) und Favoriten. Manna bleibt offline nutzbar, abgeglichen wird bei Verbindung
- ✔ Username und Daumen hoch (Version 1.30.0)
- ✔ Registrierung für alle (Version 1.31.0)
- ✔ Einreichen nur mit Konto, Klicks pro Spiel und Konto (Version 1.32.0)
- ✔ Zuletzt aktiv und Statistik für den Admin (Version 1.33.0), Liste der Nutzer (Version 1.34.0) – Statistik und Liste ab 1.55.1 nur noch im Editor
- ✔ Schutz und Grenzen: Speichergrenzen pro Konto und für alle zusammen, Notbremse beim Einreichen (Version 1.36.0)
- ✔ Konto löschen löscht auch alle Daten (DSGVO)
- Ohne Konto bleibt alles wie bisher nutzbar
- Dienst: **Supabase**, Projekt „manna“ in Frankfurt (entschieden am 24.11.2026). Kein eigener Server, Manna bleibt auf GitHub Pages. Was in der Datenbank eingerichtet ist, steht in `supabase/README.md`
  - Kostenloser Plan (Stand 11/2026): 50.000 aktive Nutzer im Monat, 500 MB Datenbank, 5 GB Datenverkehr, 1 GB Dateien
  - Haken im kostenlosen Plan: Projekt pausiert nach einer Woche ohne Aktivität (dagegen läuft der Wach-Halter, `.github/workflows/wach-halten.yml`), keine herunterladbaren Sicherungen
  - Verworfen: Firebase (Anmeldung über US-Server), Appwrite (sperrt bei Überschreitung, kleiner Anbieter)
- **Offen – entscheiden:** kostenlos bleiben oder Pro-Plan (ab 25 $ im Monat, ohne Pause und mit Sicherungen). Alte Planung: Pro ab der Freigabe für Nutzer. Wunsch: möglichst lange kostenlos
- Offen: Datenschutzhinweis ergänzen, Vertrag zur Auftragsverarbeitung mit dem Anbieter
- Überlegen: Editor für bestimmte Nutzer freischalten

### Etappe 4 – App (nur Hülle um die Web-App)
- Web-App als echte App verpacken, Bau automatisch über GitHub (ohne Mac)
- Die App spielt nur die Web-App ab. Sync läuft über das Manna-Konto, das gibt es schon
- Test per TestFlight (Apple-Entwickler-Account nötig, ca. 99 € pro Jahr)
- Eigener Name für die App

### Etappe 5 – Verbreiten (begonnen)
- ✔ 100 Spiele als Voraussetzung erreicht (03.12.2026)
- ✔ Instagram @manna.games gestartet (03.12.2026), Upload-Plan in Todoist und Google Drive
- **Vor dem Werben:** CAPTCHA einbauen und Mail-Limit prüfen
- Instagram-Account im Netzwerk teilen (WhatsApp-Status, Mitarbeitende, Kollegen, Bezirk)
- Startpaket mit Vorlagen, Ankündigungstext
- Später: **Feedback-Button**, damit Nutzer Rückmeldung geben können (erst zur Testphase, Button-Text formuliert Lukas selbst)

---

## Pausiert – Gameshows und Beamer
Seit dem 26.11.2026 ausgeblendet, nicht gelöscht. Der Code bleibt komplett drin (Schalter `GAMESHOWS_AN` in `js/data.js`) und kann später wieder genutzt werden. Die Prüfungen dazu laufen nur mit `python3 tests/run_tests.py --gameshows`.

Was es gibt:
- **„Der große Preis“** (Stand Version 1.11.0): Quiz-Gameshow mit Kategorien, Punkten und Gruppen; Feldtypen Frage, Multiple Choice, Schätzfrage, Aufgabe, ACTION; Vorlagen (Gemischtes Quiz, Bibel-Quiz, Weihnachtsquiz), eigene Vorlagen, Export/Import, Sicherung; Zuschaueransicht für den Beamer (zweites Fenster im selben Browser); Siegerehrung, Animationen, Collage-Design
- **Countdown** mit Moderator- und Zuschaueransicht (Version 1.14.0)
- **„Eigenes Spiel“** (Version 1.15.0): Gruppen, Runden und Punktevergabe einstellen, Titel- und Erklärungsfolien, Bilder per Upload, Live-Punkte, Zuschaueransicht, Siegerehrung, speichern und exportieren
- Auf Handy und Tablet startet kein Beamer-Spiel, stattdessen kommt ein Hinweis (Version 1.19.0)

Ideen, falls es weitergeht:
- Ausführliche Anleitung und FAQ: Beamer anschließen, Anzeige auf „Erweitern“ statt „Spiegeln“ (Windows-Taste + P, Mac: Systemeinstellungen → Displays), Zuschaueransicht öffnen, Fenster auf den Beamer ziehen, Vollbild
- Folien-Editor bei „Eigenes Spiel“ ausbauen (Runden verschieben, Folien während des Spiels einfügen, Countdown auf einer Folie, Vorlagen für eigene Spiele)
- Beamer-Anzeige für die Spielesammlung: Regeln groß, Punktezähler für Gruppen
- Echter Zwei-Bildschirm-Modus: Handy steuert, Beamer zeigt die Show (HDMI-Adapter oder AirPlay)
- **Designs für die Zuschaueransicht:** verschiedene Looks für den Beamer zum Auswählen (z. B. passend zu Anlass oder Jahreszeit). Zuerst eine große kostenlose Auswahl, perspektivisch zusätzliche Designs als Einmalkauf
- Weitere Vorlagen, z. B. Kennenlernabend, Freizeit-Abschlussabend
- Jugendliche spielen mit dem eigenen Handy mit (Buzzer, Schätzzahlen eintippen)

---

## Ideen-Sammlung
Ideen, die noch keiner Etappe fest zugeordnet sind. Neue Ideen kommen hier rein.

- **Alle Texte in deinen eigenen Worten:** Am Ende sollen alle Texte, die Nutzer sehen, von dir selbst formuliert sein, **vor allem der auf der Startseite**.
  - Bei jeder Umsetzung: Ich schicke dir jeden Text, der für Nutzer sichtbar eingebaut werden soll. Du formulierst ihn in deinen Worten, ich übernehme deine Fassung.
  - Für die bestehenden Texte: Ich schicke sie dir nach und nach, du schreibst sie neu, ich baue sie ein. Offen sind unter anderem die Texte der Suche und die Bildbeschreibungen der Startseiten-Screenshots.
  - Bei rechtlichen Texten prüfe ich nach deiner Umformulierung, dass alle Pflichtangaben erhalten bleiben.
- Später denkbar: Finanzierung – **kein Abo für Ehrenamtliche**, stattdessen Einmalkäufe; Grundausstattung bleibt kostenlos
  - Vorlagenpakete (Quiz-Themenpakete, günstiger Einstieg)
  - Geländespiele mit Material zum Ausdrucken (Rollenkarten, Stationen, Geschichte) – Premium-Angebot, muss real getestet sein
  - Besondere Beamerspiele als einmaliger Extra-Kauf (keine Namen/Logos von TV-Shows verwenden)
  - Ergänzend denkbar: Träger-Lizenz für Verbände/Kirchenbezirke, freiwilliger „Unterstützen“-Knopf
  - Vorher: ein Paket mit Kollegen testen (Zahlungsbereitschaft), Gewerbe/Zahlungsanbieter klären
  - Bezahlpakete brauchen einen eigenen geschützten Speicher (z. B. Supabase mit Login), nicht das öffentliche Repo und nicht den Editor
- **Sicherer speichern:** Im Browser kann der Speicher gelöscht werden (Safari räumt z. B. Daten von Seiten weg, die länger nicht geöffnet wurden). Mit Konto liegt alles zusätzlich im Konto. Für die Nutzung ohne Konto denkbar: dauerhaften Speicher beim Browser anfragen, automatische Sicherung in einen Ordner (z. B. iCloud Drive oder OneDrive), wo der Browser das kann
- **Lieder / Liedtexte anzeigen:** erst sinnvoll, wenn das Speichern sicherer ist
  - Keine direkte SongSelect-Anbindung möglich: CCLI nimmt keine neuen API-Partner mehr auf
  - Stattdessen: SongSelect-Dateien importieren oder Text einfügen, automatisch in Folien aufteilen, Anzeige über die Zuschaueransicht
  - CCLI-Angaben unten auf jeder Folie, Liste der gezeigten Lieder für die CCLI-Meldung
  - Keine Liedtexte mitliefern, nur was Nutzer selbst importieren (CCLI-Lizenz der Gemeinde nötig)

---

## Grundsätze für Design und Inhalte
- Collage-Look: Papierschnipsel, Klebeband, Erpresserbrief-Überschriften auf ruhigem, dunklem Grund
- Keine Emojis, schlichte Strich-Symbole für Knöpfe
- Schriften: Georgia, Futura (fett) – keine Schreibmaschinen- oder Handschrift
- Menüs ohne Untertitel, Bilder ohne Bildunterschrift
- Beispiel-Inhalte sorgfältig prüfen, keine Texte aus Büchern oder fremden Webseiten übernehmen

## Arbeitsweise
- Wünsche werden gesammelt (hier und im Todoist-Projekt „Manna Roadmap“), umgesetzt wird auf Ansage („einbauen“)
- Jede Version bekommt einen Changelog-Eintrag (`js/data.js` und `CHANGELOG.md`)
- Vor jedem Update laufen die automatischen Tests (`tests/run_tests.py`)
