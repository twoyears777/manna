/* Manna – Links zu Spielen und Artikeln, Teilen
   Teil der App (Skripte in index.html), aufgeteilt nach Bereichen. Die Dateien werden in index.html in fester Reihenfolge geladen
   und teilen sich dieselben globalen Variablen. Reihenfolge nicht ändern.
   Jedes Spiel hat eine eigene Adresse: …/spiele/<id>/ (ab 1.47.0, die Seiten baut tools/build-seiten.js), jeder Artikel …/#artikel/<id>.
   Alte Links mit …/#spiel/<id> funktionieren weiter und werden beim Öffnen auf die neue Adresse umgestellt.
   Umbenannte Spiele: Die alte Adresse führt zum neuen Namen (Liste UMZUEGE aus spiele/alle.json, js/sammlung.js).
   Beim Öffnen ändert sich die Adresszeile mit, der Zurück-Knopf des Browsers führt zurück, und ein geteilter Link öffnet die Seite direkt.
   showScreen (js/menues.js) ruft adresseAnpassen() auf, openGame und openArticle merken sich vorher, was offen ist. */
const TEILEN_TXT={
  spiel:'Teile dieses Spiel mit deinem Team!',
  artikel:'Teile diesen Artikel mit deinem Team!',
  kopieren:'Link kopieren',
  whatsapp:'WhatsApp',
  whatsappSpiel:'Schau dir dieses Spiel auf Manna an:',
  kopiert:'Link kopiert.',
  nichtKopiert:'Kopieren nicht möglich. Bitte den Link aus der Adresszeile kopieren.'
};
let offenesSpiel=null,offenerArtikel=null,adresseFolgen=false;
// Wurzel der App (index.html hat <base href="/">), z. B. "/"
const APP_PFAD=(()=>{try{return new URL('./',document.baseURI).pathname;}catch(e){return '/';}})();
const SPIEL_PFAD=new RegExp('^'+APP_PFAD.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'spiele/([a-z0-9]+(?:-[a-z0-9]+)*)/?(?:index\\.html)?$');
const aufSpielPfad=()=>SPIEL_PFAD.test(location.pathname);
// Pfad ohne Spiel: auf einer Spielseite die Wurzel der App, sonst der aktuelle Pfad (z. B. /index.html)
const grundPfad=()=>aufSpielPfad()?APP_PFAD:location.pathname;
function adresseLeeren(){try{history.replaceState(null,'',grundPfad()+location.search);}catch(e){}}
const adresseVon=(art,id)=>art==='spiel'?APP_PFAD+'spiele/'+encodeURIComponent(id)+'/':grundPfad()+'#artikel/'+encodeURIComponent(id);
function linkVon(art,id){return location.origin+(art==='spiel'?adresseVon(art,id):APP_PFAD+'#artikel/'+encodeURIComponent(id));}
/* Adresse aus der Adresszeile lesen: {art:'spiel'|'artikel',id,alt} oder null (alt: alter Link mit #spiel/) */
function adresseLesen(){
  const p=SPIEL_PFAD.exec(location.pathname);
  if(p)return {art:'spiel',id:p[1]};
  const m=/^#(spiel|artikel)\/([^\/?&#]+)/.exec(location.hash||'');
  if(!m)return null;
  try{return {art:m[1],id:decodeURIComponent(m[2]),alt:m[1]==='spiel'};}catch(e){return null;}
}
const adresseJetzt=()=>location.pathname+location.hash;
/* Nach jedem Seitenwechsel: Adresszeile passend setzen. Neue Spiel- und Artikelseiten bekommen einen eigenen Verlaufseintrag
   (dann führt der Zurück-Knopf des Browsers zurück), alles andere ersetzt nur die Adresse. */
function adresseAnpassen(n){
  if(VIEW||adresseFolgen)return;
  const soll=n==='game'&&offenesSpiel?adresseVon('spiel',offenesSpiel):n==='art'&&offenerArtikel?adresseVon('artikel',offenerArtikel):'';
  const ist=adresseLesen()?adresseJetzt():'';
  if(soll===ist)return;
  try{
    if(soll)history.pushState(null,'',soll);
    else if(ist)adresseLeeren();
  }catch(e){}
}
/* Titel im Browser-Tab: beim Spiel der Spielname (wie auf der Spielseite selbst), sonst „Manna“ */
function seitenTitel(n){
  const g=n==='game'&&offenesSpiel&&typeof GAMES!=='undefined'?GAMES.find(x=>x.id===offenesSpiel):null;
  return g?g.name+' – Manna':'Manna';
}
/* Spiel zu einer Adresse: das Spiel selbst oder, falls umbenannt, das Spiel unter neuem Namen */
function spielZuAdresse(id){
  if(GAMES.some(g=>g.id===id))return id;
  const neu=typeof UMZUEGE!=='undefined'&&UMZUEGE&&Object.prototype.hasOwnProperty.call(UMZUEGE,id)?UMZUEGE[id]:null;
  return neu&&GAMES.some(g=>g.id===neu)?neu:null;
}
/* Adresse zeigen: beim Start (geteilter Link) und beim Zurück/Vor im Browser */
function adresseOeffnen(){
  const a=adresseLesen();
  adresseFolgen=true;
  try{
    if(!a){
      if(screenName==='game')showScreen('coll');
      else if(screenName==='art')showScreen(artFrom==='game'?'game':'paed');
      return;
    }
    if(a.art==='artikel'){
      if(ARTIKEL.some(x=>x.id===a.id)){if(!(screenName==='art'&&offenerArtikel===a.id))openArticle(a.id,null,screenName==='game'?'game':'paed');}
      else{adresseLeeren();showScreen('paed');}
      return;
    }
    // Spiel: Ist es gerade schon aufgebaut (z. B. zurück vom Artikel), nur wieder zeigen. Sonst erst die Spiele laden.
    if(offenesSpiel===a.id&&$('#gameTitle')&&!a.alt){if(screenName!=='game')showScreen('game');return;}
    const zeigen=()=>{
      const id=spielZuAdresse(a.id);
      if(!id){adresseLeeren();showScreen('coll');toast('Dieses Spiel gibt es nicht mehr.');return;}
      if(!(offenesSpiel===id&&screenName==='game'&&$('#gameTitle')))openGame(id);
      // Alter Link (#spiel/…), umbenanntes Spiel oder Adresse ohne Schrägstrich: auf die richtige Adresse umstellen
      const soll=adresseVon('spiel',id);
      if(adresseJetzt()!==soll)try{history.replaceState(null,'',soll+location.search);}catch(e){}
    };
    if(GAMES.length)zeigen();
    else{const ziel=adresseJetzt();Promise.resolve(loadGames()).then(()=>{if(adresseJetzt()===ziel){adresseFolgen=true;try{zeigen();}finally{adresseFolgen=false;}}});}
  }finally{adresseFolgen=false;}
}
/* Teilen-Bereich unter einem Spiel oder Artikel */
/* Die beiden Knöpfe allein, z. B. in der Knopfzeile der Spielseite (js/sammlung.js) */
/* WhatsApp als Symbol (einfarbig, Sprechblase mit Hörer), gleiche Strichstärke wie Herz und Daumen */
const WHATSAPP_SVG='<svg class="wa-ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 20.5l1.3-4.2A8.6 8.6 0 1 1 8 19.3z"/><path class="wa-hoerer" d="M9.2 7.6c.3-.2.7-.2.9.1l.9 1.6c.1.3.1.6-.1.8l-.6.6c.4 1.1 1.3 2 2.4 2.4l.6-.6c.2-.2.5-.3.8-.1l1.6.9c.3.2.4.6.1.9-.6.9-1.5 1.3-2.5 1-2.4-.7-4.3-2.6-5-5-.3-1 .1-1.9.9-2.6z"/></svg>';
function teilenKnoepfe(klasse,symbol){
  const wa=symbol?`<button type="button" class="${klasse} wa-btn" data-teilen="whatsapp" aria-label="${esc(TEILEN_TXT.whatsapp)}" title="${esc(TEILEN_TXT.whatsapp)}">${WHATSAPP_SVG}</button>`
    :`<button type="button" class="${klasse}" data-teilen="whatsapp">${esc(TEILEN_TXT.whatsapp)}</button>`;
  return `<button type="button" class="${klasse}" data-teilen="kopieren">${esc(TEILEN_TXT.kopieren)}</button>${wa}`;
}
function teilenHtml(art){
  return `<section class="note teilen"><h3>${esc(art==='spiel'?TEILEN_TXT.spiel:TEILEN_TXT.artikel)}</h3>
    <div class="teilen-knoepfe">${teilenKnoepfe('teilen-btn')}</div></section>`;
}
function teilenVerbinden(box,art,id,titel){
  box.querySelectorAll('[data-teilen]').forEach(b=>b.onclick=()=>{
    const url=linkVon(art,id);
    if(b.dataset.teilen==='whatsapp'){window.open('https://wa.me/?text='+encodeURIComponent((art==='spiel'?TEILEN_TXT.whatsappSpiel+'\n':'')+titel+'\n'+url),'_blank','noopener');return;}
    linkKopieren(url);
  });
}
function linkKopieren(url){
  const alt=()=>{
    const t=document.createElement('textarea');t.value=url;t.setAttribute('readonly','');t.style.cssText='position:fixed;top:0;left:0;opacity:0';
    document.body.appendChild(t);t.select();let ok=false;try{ok=document.execCommand('copy');}catch(e){}t.remove();
    toast(ok?TEILEN_TXT.kopiert:TEILEN_TXT.nichtKopiert);
  };
  try{
    if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(url).then(()=>toast(TEILEN_TXT.kopiert),alt);
    else alt();
  }catch(e){alt();}
}
if(!VIEW){
  addEventListener('popstate',adresseOeffnen);
  // Unbekannte Adresse (die App kommt dann als 404.html, z. B. …/irgendwas): Adresszeile auf die App zurücksetzen
  if(!aufSpielPfad()&&location.pathname!==APP_PFAD&&location.pathname!==APP_PFAD+'index.html'){try{history.replaceState(null,'',APP_PFAD+location.search+location.hash);}catch(e){}}
  // Geteilter Link: Seite direkt öffnen
  if(adresseLesen())adresseOeffnen();
}
