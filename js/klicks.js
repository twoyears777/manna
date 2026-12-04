/* Manna – Klicks pro Spiel (ab Version 1.32.0)
   Teil der App (Skripte in index.html), wird NACH den Konto-Dateien geladen (braucht konto, kRest aus js/konto.js).
   Wer angemeldet ist und ein Spiel der Spielesammlung öffnet, zählt in der Tabelle „klicks“ seine Zahl für dieses
   Spiel um 1 hoch. Die Zahlen fließen in die Admin-Statistik („Aufrufe“) ein.
   Ohne Konto wird nichts gezählt und nichts an Supabase geschickt.
   Ab 1.45.1: Die „Empfehlung für dich“ (meistgeöffnetes Spiel oben in der Spielesammlung) und der Schalter
   „Spiele empfehlen“ sind entfernt. Die alten Browser-Einträge (manna_klicks, manna_empfehlen) werden aufgeräumt.
   Sicherheit: Gezählt wird nur über die Funktion klick_zaehlen(), lesen darf jeder nur seine eigenen Zahlen
   (siehe supabase/klicks.sql). */
/* ================= KLICKS ================= */

/* Beim Öffnen eines Spiels (openGame in js/sammlung.js) */
function klickZaehlen(id){
  if(VIEW||!konto||typeof id!=='string')return;
  kRest('/rest/v1/rpc/klick_zaehlen',{method:'POST',body:{spiel:id}})
    .catch(()=>{/* Zählen ist unwichtig, Manna läuft immer weiter */});
}

if(!VIEW){try{localStorage.removeItem('manna_klicks');localStorage.removeItem('manna_empfehlen');}catch(e){}}
