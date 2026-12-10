# Supabase (Projekt „manna“, Frankfurt)

Hier liegt zum Nachlesen, was in der Datenbank eingerichtet ist. Ausgeführt wird es im Supabase-Projekt selbst,
nicht von hier aus.

- `konten-und-sync.sql` – Konten & Sync (ab Version 1.29.0): Tabellen `sync_eintraege` und `sync_bilder`,
  Zugriffsregeln (jeder sieht nur seine eigenen Daten), Obergrenzen gegen Missbrauch, Funktion `konto_loeschen()`, dazu `wach()` für den Wach-Halter (`.github/workflows/wach-halten.yml`).
- `einreichungen-und-admins.sql` – Spiel einreichen und Editor-Login (ab Version 1.28.0): Tabellen `einreichungen` und `admins`,
  Spam-Bremse, nächtliches Aufräumen (pg_cron, nach 6 Monaten bzw. wenn erledigt). Eingespielt am 25.11.2026,
  am 26.11.2026 nachträglich nach dem Stand in der Datenbank aufgeschrieben.
- `username-und-daumen.sql` – Username & Daumen hoch (ab Version 1.30.0): Tabellen `profile` und `daumen`, Zugriffsregeln
  (nur eigene Zeilen), Funktion `daumen_zahlen()` (Anzahl pro Spiel, für alle). Eingespielt am 26.11.2026.
- `registrierung.sql` – Registrierung für alle (ab Version 1.31.0): Funktion `username_frei()` (ist ein Username noch frei?).
  Eingespielt am 26.11.2026.
- `einreichen-mit-konto.sql` – Einreichen nur mit Konto (ab Version 1.32.0): Spalten `user_id` und `username`,
  Trigger setzt beides aus dem Login, nur Angemeldete mit Username dürfen einreichen, höchstens 5 pro Konto in 24 Stunden.
  Eingespielt am 27.11.2026.
- `klicks.sql` – Klicks pro Spiel und Konto (ab Version 1.32.0): Tabelle `klicks`, Funktion `klick_zaehlen()`,
  jeder liest nur seine eigenen Zahlen. Eingespielt am 27.11.2026.
- `statistik.sql` – Zuletzt aktiv & Admin-Statistik (ab Version 1.33.0): Tabelle `aktiv` (ein Zeitpunkt pro Konto),
  Funktionen `bin_aktiv()` und `admin_statistik()` (nur für Admins, prüft die Datenbank selbst). Eingespielt am 27.11.2026.
- `nutzerliste.sql` – Liste der Nutzer für den Admin (ab Version 1.34.0): Funktion `admin_nutzer()` (Username, registriert,
  zuletzt online; keine E-Mail-Adressen; nur für Admins, prüft die Datenbank selbst). Eingespielt am 27.11.2026.

- `schutz-und-grenzen.sql` – Schutz und Grenzen (ab Version 1.36.0): Speichergrenzen pro Konto und für alle zusammen,
  Sperre gegen gleichzeitige Anfragen, Notbremse beim Einreichen nur für neue Konten, Index. Eingespielt am 01.12.2026.
- `material.sql` – Material-PDFs zu Spielen (ab Version 1.39.0): öffentlicher Speicherbereich `material` (nur PDF, 20 MB pro Datei),
  Hochladen/Löschen nur für Admins (Editor), Freigaben für Claude (`privat.material_freigaben`, `material_freigabe_pruefen()`).
  Dazu die Funktion `functions/material/` (Claude-Zugang). Eingespielt am 03.12.2026.
- `recherchen.sql` – Recherchen im Editor (ab Version 1.48.0): Tabelle `recherchen` (Spiel-ID → Name der Recherche),
  Lesen und Ändern nur für Admins (Editor). Die Inhalte stehen nur in der Datenbank, nicht im Repo. Eingespielt am 09.12.2026.
- `feedback.sql` – Feedback aus der App (ab Version 1.50.0): Tabelle `feedback` (Text, Seite, Version, Datum, anonym), Einfügen für alle,
  Lesen und Löschen nur für Admins (Editor), Grenzen gegen Spam, Löschung nach 6 Monaten. Eingespielt am 09.12.2026.
- `arbeitszeit.sql` – Arbeitszeit im Editor (ab Version 1.53.0): Tabelle `arbeitszeit` (Spiel, Art, aktive Sekunden, Beginn, Ende),
  Anlegen, Lesen und Löschen nur für Admins (Editor). Eingespielt am 10.12.2026.
- `functions/besucher/` – Besucherzahlen im Editor (ab Version 1.55.0): holt die Zahlen bei GoatCounter ab und gibt sie nur dem
  Admin-Login zurück. Der Lese-Schlüssel liegt nur als Geheimnis `GOATCOUNTER_TOKEN` in Supabase. Eingespielt am 10.12.2026.
  Fassung 1.55.1 (liefert zusätzlich die fünf meistgeöffneten Spiele der letzten 30 Tage): NOCH NICHT EINGESPIELT.
  Reihenfolge egal: Der Editor zeigt die Liste erst, wenn die Funktion sie liefert.

## Material-PDFs: so lädt Claude hoch

Die PDFs liegen nicht im Repo, sondern im Speicherbereich `material`. Im Spiel steht nur die Zeile
`- Titel | <spiel-id>/<name>-<8 Zeichen>.pdf` unter `Downloads:`. Ablauf für Claude (Cloud-Umgebung „manna“, die den Host
`atdfiktajxmhjqrhwgbb.supabase.co` erlaubt):

1. Freigabe holen (Supabase-Verbindung, execute_sql): `insert into privat.material_freigaben default values returning token;` (gilt 30 Minuten)
2. Hochladen: `curl -X PUT --data-binary @datei.pdf -H "x-material-freigabe: <token>" "https://atdfiktajxmhjqrhwgbb.supabase.co/functions/v1/material?pfad=<spiel-id>/<name>-<zufall>.pdf"`
3. In `spiele/<spiel-id>.txt` die Downloads-Zeile eintragen bzw. ändern (Veröffentlichen wie jede Spieländerung, also nur mit Okay).
4. Beim Ersetzen die alte Datei erst löschen, wenn das Spiel mit der neuen Zeile live ist: `curl -X DELETE -H "x-material-freigabe: <token>" "…/functions/v1/material?pfad=<alter-pfad>"`
5. Auflisten (z. B. zum Aufräumen verwaister Dateien): `curl -H "x-material-freigabe: <token>" "…/functions/v1/material?ordner=<spiel-id>"`

Gut zu wissen: Die öffentliche Adresse wird bis zu 1 Stunde zwischengespeichert (CDN). Eine gelöschte oder ersetzte Datei kann
also noch kurz abrufbar sein. Deshalb bekommt jede neue Fassung einen neuen Dateinamen.

Lesen geht ohne alles über die öffentliche Adresse `https://atdfiktajxmhjqrhwgbb.supabase.co/storage/v1/object/public/material/<pfad>`.

## Grenzen, Stand jetzt

Die Grenzen sind über mehrere SQL-Dateien verteilt, weil spätere Dateien frühere ersetzen. Hier gilt, was aktuell ist
(nach `schutz-und-grenzen.sql`):

| Was | Grenze | Datei |
|---|---|---|
| Einreichen pro Konto | 5 in 24 Stunden | `einreichen-mit-konto.sql` |
| Einreichen, Notbremse | 30 pro Stunde, nur für Konten jünger als 3 Tage | `schutz-und-grenzen.sql` |
| Abgleich: ein Eintrag | 500 KB | `schutz-und-grenzen.sql` (App: `K_MAX_EINTRAG` in `js/sync.js`) |
| Abgleich: alle Einträge eines Kontos | 2000 Stück, 5 MB | `schutz-und-grenzen.sql` |
| Abgleich: Bilder eines Kontos | 150 Stück, 30 MB, ein Bild höchstens 3 MB | `schutz-und-grenzen.sql` |
| Abgleich für alle zusammen | 300 MB (danach nimmt er nichts Neues an, Löschen geht) | `schutz-und-grenzen.sql` |
| Daumen pro Konto | 3000 | `username-und-daumen.sql` |
| Klicks pro Konto | 3000 Spiele | `klicks.sql` |
| Username | 3–20 Zeichen | `username-und-daumen.sql` |

Die Datenbank im kostenlosen Tarif fasst 500 MB.

## Einstellungen im Dashboard für die Registrierung (ab Version 1.31.0)

- Authentication → Emails → SMTP Settings: eigener Mailversand über Strato (kontakt@manna-games.de, smtp.strato.de, Port 465). Eingerichtet am 26.11.2026.
- Authentication → Emails → Templates: In „Confirm signup“ und „Reset password“ muss neben dem Link `{{ .ConfirmationURL }}`
  auch der Code `{{ .Token }}` stehen. Den Code tippt man in Manna ein, falls ein Virenscanner den Link schon geöffnet hat.
- Authentication → Sign In / Providers: „Allow new users to sign up“ und „Confirm email“ eingeschaltet.
- Authentication → Sign In / Providers → Email: Mindestlänge fürs Passwort auf 8 stellen (die App verlangt 8, Supabase
  erlaubt ohne Einstellung schon 6, wenn jemand die App umgeht). Noch zu prüfen.
- Authentication → URL Configuration: Bei „Redirect URLs“ nur `https://manna-games.de/` (und ggf. `https://manna-games.de/**`
  ohne weitere Platzhalter), kein localhost. Sonst könnten Links aus Bestätigungs-Mails auf fremde Seiten führen. Noch zu prüfen.
- „Secure password change“ NICHT einschalten: Dann verlangt Supabase beim Passwortändern nach mehr als 24 Stunden eine erneute
  Bestätigung per Mail-Code, das kann die App noch nicht (Passwort ändern würde scheitern).
- „Leaked password protection“ (Abgleich mit bekannten, geleakten Passwörtern) gibt es erst im Pro-Tarif. Beim Wechsel einschalten.

## Hinweis zur Liste der Migrationen

`registrierung.sql` wurde direkt per SQL eingespielt und steht deshalb nicht in der Migrationsliste im Dashboard.
Das ist nur Kosmetik, die Funktion ist da.

