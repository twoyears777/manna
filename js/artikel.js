/* Manna – Artikel für „Pädagogischer Kram“
   NICHT VON HAND ÄNDERN: Diese Datei wird aus artikel/*.txt gebaut (node tools/build-artikel.js oder Editor).
   Kacheln und Artikelseiten entstehen daraus automatisch. Die Gruppenphasen-Schilder an den Spielen öffnen
   den Artikel 'gruppenphasen' beim Abschnitt mit derselben id wie die Phase (siehe PHASEN in spielformat.js). */
const ARTIKEL=[
 {
  "id": "gruppenphasen",
  "titel": "Gruppenphasen",
  "kachelTitel": "Gruppenphasen",
  "kachel": "Die klassischen Gruppenphasen. Absolutes Grundwissen!",
  "einleitung": "Jede Gruppe durchläuft mehrere Phasen. Es ist wichtig, als Leitung zu wissen, wo die Gruppe grade steht und das Programm daran anzupassen!",
  "abschnitte": [
   {
    "id": "anfang",
    "titel": "Anfangsphase",
    "text": "Diese Phase beginnt mit einer neuen Gruppe, aber ebenso immer, wenn jemand Neues dazukommt. Die Gruppe tastet sich ab und ist vorsichtig. Es eignen sich gut Spiele zum Kennenlernen, bei denen niemand bloßgestellt wird. Die Leitung muss darauf achten, dass alle in den Gruppenfindungsprozess einbezogen sind und bleiben."
   },
   {
    "id": "rollen",
    "titel": "Rollenfindungsphase",
    "text": "Das erste Kennenlernen ist vorbei. In dieser Phase finden sich die Rollen in der Gruppe. Es gibt Machtkämpfe, die am besten spielerisch mit klaren Regeln ausgetragen werden. Konflikte, aber auch Gruppenteilnehmende, die sich zurückziehen. Die Gruppenleitung muss sich bemühen, alle einzubeziehen und mit klaren Regeln Halt im Rollenfindungsprozess zu geben."
   },
   {
    "id": "vertraut",
    "titel": "Vertrautheitsphase",
    "text": "Die Rollen sind gefunden. Die Gruppe fühlt sich sicher. Ein Wir-Gefühl, ein starkes Vertrautheitsgefühl entsteht. Es funktionieren Spiele mit mehr Nähe, Vertrauen und Zusammenarbeit. Die Gruppe kann in dieser Phase sich „in sich selbst verlieren“. Gleichzeitig ist es die Phase, in der die Gruppe besonders leistungsfähig ist."
   },
   {
    "id": "differenz",
    "titel": "Differenzierungsphase",
    "text": "Die Gruppe ist stabil, und Einzelne zeigen wieder mehr eigene Interessen. Unterschiede dürfen sein, ohne dass die Gruppe zerfällt. Gut sind Spiele, bei denen man Verantwortung übernimmt oder sich in wechselnden Teams einbringt. Dies ist die Phase, in der die Gruppe am leistungsfähigsten ist. Punktuelle große Projekte können das Wir-Gefühl der Gruppe stark fördern."
   },
   {
    "id": "abloesung",
    "titel": "Ablösungsphase",
    "text": "Die gemeinsame Zeit geht zu Ende, zum Beispiel am Ende einer Freizeit oder wenn die Gruppe auseinandergeht. Gut sind Spiele und Rituale, die auf das Erlebte zurückschauen und einen guten Abschluss schaffen."
   }
  ]
 },
 {
  "id": "vier-ohren",
  "titel": "Vier-Ohren-Modell",
  "untertitel": "Die vier Ebenen der Kommunikation",
  "kachelTitel": "Vier-Ohren-Modell – die vier Ebenen der Kommunikation",
  "kachel": "Warum dieselbe Nachricht ganz unterschiedlich ankommen kann.",
  "einleitung": "Nach Friedemann Schulz von Thun hat jede Nachricht vier Seiten, und jeder hört mit vier „Ohren“. Missverständnisse entstehen oft, weil jemand auf einem anderen Ohr hört, als es gemeint war. In der Gruppenleitung hilft das Modell, Konflikte zu verstehen und klarer zu kommunizieren.",
  "abschnitte": [
   {
    "id": "sache",
    "titel": "Sachinhalt",
    "text": "Worüber ich informiere: die reinen Fakten. Beispiel: „Die Tür ist offen.“ Wer auf diesem Ohr hört, prüft, ob die Information sachlich stimmt."
   },
   {
    "id": "selbst",
    "titel": "Selbstoffenbarung",
    "text": "Was ich von mir zeige: Gefühle, Haltung, Befinden. Beim Satz „Die Tür ist offen.“ zum Beispiel: „Mir ist kalt.“ Wer auf diesem Ohr hört, fragt sich: Was ist mit der Person los?"
   },
   {
    "id": "beziehung",
    "titel": "Beziehung",
    "text": "Was ich von dir halte und wie wir zueinander stehen. Beim Satz „Die Tür ist offen.“ zum Beispiel: „Du denkst nie daran, sie zu schließen.“ Wer auf diesem Ohr hört, fühlt sich schnell angegriffen oder bestätigt."
   },
   {
    "id": "appell",
    "titel": "Appell",
    "text": "Wozu ich dich bringen möchte. Beim Satz „Die Tür ist offen.“ zum Beispiel: „Mach sie bitte zu.“ Wer auf diesem Ohr hört, fragt sich: Was soll ich jetzt tun?"
   }
  ]
 },
 {
  "id": "kleingruppen",
  "titel": "Kleingruppen leiten",
  "kachelTitel": "Kleingruppen leiten",
  "kachel": "Wie leite ich Kleingruppen?",
  "einleitung": "Kleingruppen leiten? Das ist gar nicht so leicht, oder? Hier haben wir für dich ein paar Background-Infos zum Thema Kleingruppen und hilfreiche Tools und Tipps, die du ausprobieren kannst!",
  "abschnitte": [
   {
    "id": "communication-patterns",
    "titel": "Communication Patterns",
    "text": "",
    "teile": [
     {
      "titel": "Kreis",
      "text": "Jeder redet nur mit seinen Nachbarn, es gibt keine Mitte."
     },
     {
      "titel": "Kette",
      "text": "Die Information wird der Reihe nach weitergegeben wie bei Stille Post. Dabei geht unterwegs normal was verloren, die Enden bekommen am wenigsten mit."
     },
     {
      "titel": "Y",
      "text": "Eine Kette mit Gabelung. Alles läuft über eine Person."
     },
     {
      "titel": "Stern",
      "text": "Alles läuft über eine Person in der Mitte. Bei einfachen Aufgaben ist das schnell und klar, aber es entsteht kein Gruppengespräch o.Ä. - bei wilden Gruppen ist Leitung schnell überfordert."
     },
     {
      "titel": "Netz",
      "text": "Jeder kann mit jedem reden. Für Gespräche und schwierige Fragen ist das am besten, braucht aber eine Leitung, die das Gespräch gezielt verteilt."
     }
    ]
   },
   {
    "id": "tools-und-tipps",
    "titel": "Tools und Tipps",
    "text": "",
    "teile": [
     {
      "titel": "Nicht werten",
      "text": "Wenn wir wollen, dass Leute antworten, müssen wir ihre Antworten wertschätzen. Also nicht bewerten!"
     },
     {
      "titel": "Verständnis zeigen",
      "text": "Zeig im Gespräch klar, dass du dein Gegenüber verstehst. Menschen öffnen sich da, wo sie sich verstanden fühlen."
     },
     {
      "titel": "Störungen haben Vorrang",
      "text": "Wenn etwas stört, kümmer dich zuerst darum, aber ohne zu schimpfen! Wenn du Störungen übergehst, laufen sie die ganze zeit weiter..."
     },
     {
      "titel": "Fragen richtig stellen",
      "text": [
       "- Stell offene Fragen.",
       "- Lies Fragen nicht vor, sag sie immer in deinen eigenen Worten.",
       "- Bau eigene Fragen mit ein, wenn dir gute einfallen.",
       "- Wenn keiner was sagt, nicht einfach weitermachen. Frag dich: Ist die Frage zu schwer? Dann formulier sie um."
      ]
     },
     {
      "titel": "Ruhig bleiben",
      "text": "Nie schreien oder lauter werden."
     },
     {
      "titel": "Leitungsstil klug wählen",
      "text": "Wähle deinen Leitungsstil sinnvoll und passend zur Gruppe!"
     },
     {
      "titel": "Der äußere Rahmen",
      "text": "Raum, Wärme, Ablenkung: Das alles hat Einfluss auf das Gespräch. Achte auch darauf, wie ihr als Gruppe sitzt. Ein echter Kreis macht einen riesen Unterschied!"
     },
     {
      "titel": "Du musst nicht alles wissen",
      "text": "Als Leitung musst du nicht auf alles eine Antwort haben. Oft ist es sogar klüger, eine Frage zurück in die Gruppe zu geben."
     },
     {
      "titel": "Transparenz",
      "text": "Wie viele Fragen, wie ist der Ablauf, wie gehts weiter? Wenn euch etwas nervt sagt das. Transparenz hilft enorm."
     },
     {
      "titel": "Blitzlicht",
      "text": "Jeder sagt kurz etwas, weil wer einmal was gesagt hat, sagt wahrscheinlich auch nochmal was."
     },
     {
      "titel": "Think-Pair-Share",
      "text": "Erst jeder kurz allein, dann Austausch zu zweit, dann im Plenum bzw. in der Kleingruppe. Funktioniert als Methode gut in Kleingruppen."
     },
     {
      "titel": "Redegegenstand",
      "text": "Der Klassiker: Nur wer den Gegenstand in der Hand hat, redet. Damit kannst du auch stille Leute gezielt zum Reden bringen."
     },
     {
      "titel": "Reflexion",
      "text": "Nimm dir nach der Gruppe kurz Zeit und schau zurück: Was lief gut, was willst du nächstes Mal anders machen? Wenn Fragen auftauchen besprich diese mit der Leitung, hol dir Rat, du bist nicht alleine in der Kleingruppenleitung!"
     }
    ]
   }
  ]
 }
];
