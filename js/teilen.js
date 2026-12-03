/* Manna – Links zu Spielen und Artikeln, Teilen
   Teil der App (Skripte in index.html), aufgeteilt nach Bereichen. Die Dateien werden in index.html in fester Reihenfolge geladen
   und teilen sich dieselben globalen Variablen. Reihenfolge nicht ändern.
   Jedes Spiel und jeder Artikel hat eine eigene Adresse: …/#spiel/<id> und …/#artikel/<id>.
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
function adresseLeeren(){try{history.replaceState(null,'',location.pathname+location.search);}catch(e){}}
const adresseVon=(art,id)=>'#'+art+'/'+encodeURIComponent(id);
function linkVon(art,id){return location.origin+location.pathname+adresseVon(art,id);}
/* Adresse aus der Adresszeile lesen: {art:'spiel'|'artikel',id} oder null */
function adresseLesen(){
  const m=/^#(spiel|artikel)\/([^\/?&#]+)/.exec(location.hash||'');
  if(!m)return null;
  try{return {art:m[1],id:decodeURIComponent(m[2])};}catch(e){return null;}
}
/* Nach jedem Seitenwechsel: Adresszeile passend setzen. Neue Spiel- und Artikelseiten bekommen einen eigenen Verlaufseintrag
   (dann führt der Zurück-Knopf des Browsers zurück), alles andere ersetzt nur die Adresse. */
function adresseAnpassen(n){
  if(VIEW||adresseFolgen)return;
  const soll=n==='game'&&offenesSpiel?adresseVon('spiel',offenesSpiel):n==='art'&&offenerArtikel?adresseVon('artikel',offenerArtikel):'';
  const ist=adresseLesen()?location.hash:'';
  if(soll===ist)return;
  try{
    if(soll)history.pushState(null,'',soll);
    else if(ist)adresseLeeren();
  }catch(e){}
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
    if(offenesSpiel===a.id&&$('#gameTitle')){if(screenName!=='game')showScreen('game');return;}
    const zeigen=()=>{if(GAMES.some(g=>g.id===a.id))openGame(a.id);else{adresseLeeren();showScreen('coll');toast('Dieses Spiel gibt es nicht mehr.');}};
    if(GAMES.length)zeigen();
    else{const ziel=location.hash;Promise.resolve(loadGames()).then(()=>{if(location.hash===ziel){adresseFolgen=true;try{zeigen();}finally{adresseFolgen=false;}}});}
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
  // Geteilter Link: Seite direkt öffnen (die Adresse bleibt dabei stehen)
  if(adresseLesen())adresseOeffnen();
}
