# Artikel für „Pädagogischer Kram“

Jede Datei hier ist ein Artikel. Kachel und Artikelseite in der App entstehen daraus automatisch.
Am einfachsten im Editor bearbeiten (manna-games.de/editor/, unter der Spielesammlung). Der baut `js/artikel.js` gleich mit.
Bei Änderungen von Hand danach `node tools/build-artikel.js` ausführen (baut `js/artikel.js`). Der GitHub-Lauf macht das ohnehin vor den Tests.
Das Format selbst steht in `js/artikelformat.js` (Editor und Bau-Schritt benutzen dieselbe Datei).

**Dateiname:** `<Nummer>-<id>.txt`, z. B. `30-kleingruppen.txt`. Die Nummer bestimmt die Reihenfolge der Kacheln,
die id wird für Links gebraucht. Neue Artikel am besten in Zehnerschritten einsortieren.

**Aufbau:**

```
# Titel des Artikels
Kachel: Text auf der Kachel (Pflicht)
Kacheltitel: nur wenn auf der Kachel ein anderer Titel stehen soll
Untertitel: kleine Zeile unter dem Titel (optional)
KI-Hinweis: kursiver Hinweis oben im Artikel (optional)
Versteckt: ja  (optional: Datei bleibt, Artikel erscheint nicht in der App)

Einleitung. Jede Zeile ist ein Absatz.
- Zeilen mit Bindestrich werden Aufzählungspunkte

## Abschnitt

Text des Abschnitts.

### Unterpunkt
Text des Unterpunkts.
```

- `## Abschnitt {id}`: optionale Sprungmarke. Die Gruppenphasen brauchen ihre Marken ({anfang}, {rollen} …), nicht ändern.
- Zeilen mit `//` am Anfang sind Notizen und erscheinen nicht in der App.
- Ein neuer Artikel ändert die Version nicht und kommt nicht in den Changelog (wie neue Spiele).
