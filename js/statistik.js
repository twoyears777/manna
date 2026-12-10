/* Manna – „zuletzt aktiv“ und eigene Besuche des Admins nicht zählen (ab Version 1.33.0)
   Teil der App (Skripte in index.html), wird NACH den Konto-Dateien geladen (braucht konto, kRest aus js/konto.js).
   1. Zuletzt aktiv: Wer angemeldet ist, meldet höchstens einmal pro Stunde „bin aktiv“ (Funktion bin_aktiv()).
      Gespeichert wird pro Konto nur ein Zeitpunkt. Ohne Konto wird nichts geschickt.
   2. Eigene Besuche nicht zählen: Ist der Admin angemeldet, zählt die Besucherzählung dieses Gerät nicht mit (siehe unten).
   Ab 1.55.1: Die Statistik für den Admin steht nur noch im Editor, die App zeigt keine Zahlen mehr. */
const ST_AKTIV_KEY='manna_aktiv';   // {user, zeit}: wann zuletzt „bin aktiv“ gemeldet wurde
const ST_ABSTAND=60*60e3;

/* ---------- Zuletzt aktiv ---------- */
function aktivMelden(){
  if(VIEW||!konto)return;
  const id=konto.id,l=jget(ST_AKTIV_KEY,null);
  if(l&&l.user===id&&Date.now()-Number(l.zeit)<ST_ABSTAND&&Number(l.zeit)<=Date.now())return;
  lsSet(ST_AKTIV_KEY,JSON.stringify({user:id,zeit:Date.now()}));
  kRest('/rest/v1/rpc/bin_aktiv',{method:'POST',body:{}}).catch(()=>{/* unwichtig, Manna läuft immer weiter */});
}

/* ---------- Eigene Besuche nicht zählen (Admin, ab Version 1.44.0) ----------
   Ist der Admin angemeldet, setzt Manna auf diesem Gerät 'skipgc' (wie #nicht-zaehlen, siehe js/zaehler.js).
   Das bleibt auch nach dem Abmelden. Ob jemand Admin ist, entscheidet die Datenbank (admin_statistik() antwortet
   anderen mit 42501). Pro Konto und Gerät wird nur einmal gefragt, es werden keine neuen Daten geschickt.
   zaehler.js läuft danach (defer) und wartet auf gcPruefung, bevor es zählt. */
const GC_GEPRUEFT_KEY='manna_gc_geprueft';   // Konto-ID, für die die Datenbank schon „kein Admin“ gesagt hat
function gcAdminMerken(){lsSet('skipgc','t');}
function gcKeinAdmin(id){lsSet(GC_GEPRUEFT_KEY,id);}
function gcAdminPruefen(){
  if(VIEW||!konto)return Promise.resolve();
  const id=konto.id;
  try{if(localStorage.getItem('skipgc')==='t'||localStorage.getItem(GC_GEPRUEFT_KEY)===id)return Promise.resolve();}catch(e){return Promise.resolve();}
  return kRest('/rest/v1/rpc/admin_statistik',{method:'POST',body:{}}).then(d=>{
    if(konto&&konto.id===id&&d&&typeof d==='object'&&!Array.isArray(d))gcAdminMerken();
  },e=>{
    if(konto&&konto.id===id&&(e.code==='42501'||e.status===403))gcKeinAdmin(id);
  });
}
let gcPruefung=Promise.resolve();

let stKontoId;
function statistikKontoGewechselt(){
  if(VIEW)return;
  const id=konto?konto.id:null;
  if(id!==stKontoId){stKontoId=id;gcPruefung=gcAdminPruefen();}
  aktivMelden();
}
if(!VIEW){
  APP_HOOKS.seite.push(()=>aktivMelden());
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')aktivMelden();});
  statistikKontoGewechselt();
}
