#!/usr/bin/env bash
# Entscheidet für den GitHub-Lauf, ob die komplette Prüfung nötig ist. Gibt „voll“ oder „schnell“ aus.
#
# „schnell“ gibt es nur, wenn sich gegenüber einem schon grün geprüften Stand ausschließlich Inhalte geändert haben
# (Spiele, Rohfassungen, abgelegte Spiele, Artikel). Dafür wird ein Abdruck über alle übrigen Dateien gebildet (Code, Tests,
# Werkzeuge, Lauf). Hat einer der letzten grünen Läufe denselben Abdruck, ist genau dieser Code schon komplett geprüft:
# Ein schneller Lauf wird nur grün, wenn es vor ihm einen grünen Lauf mit demselben Abdruck gab, am Anfang steht also immer
# eine komplette Prüfung. Im Zweifel (keine Antwort von GitHub, Stand nicht gefunden) wird komplett geprüft.
set -u
INHALT=$'\t(spiele/[^/]+\\.txt|artikel/[^/]+\\.txt|rohfassungen/.*|gelaendespiele/.*)$'
abdruck() { git ls-tree -r "$1" 2>/dev/null | grep -vE "$INHALT" | sha256sum | cut -d' ' -f1; }
leer=$(printf '' | sha256sum | cut -d' ' -f1)
ich=$(abdruck HEAD)
if [ "$ich" = "$leer" ] || [ "${GITHUB_EVENT_NAME:-}" = "workflow_dispatch" ]; then echo voll; exit 0; fi
gruen=$(gh api "repos/${GITHUB_REPOSITORY}/actions/workflows/tests.yml/runs?status=success&per_page=40" --jq '.workflow_runs[].head_sha' 2>/dev/null) || gruen=""
for s in $gruen; do
  if [ "$(abdruck "$s")" = "$ich" ]; then echo schnell; exit 0; fi
done
echo voll
