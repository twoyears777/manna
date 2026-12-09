/* Manna – Feedback (ab Version 1.50.0)
   Eine Lasche am rechten Rand öffnet einen Zettel mit einem Textfeld. Abgeschickt wird anonym in die Supabase-Tabelle
   „feedback“ (supabase/feedback.sql): nur Text, Seite und App-Version. Bewusst OHNE Konto, auch wenn jemand angemeldet ist
   (die Anfrage geht mit dem öffentlichen Schlüssel raus, nicht mit dem Login). Lesen kann nur der Admin im Editor.
   Wird nach js/kern.js, js/menues.js und js/supabase.js geladen. */
(function(){
  'use strict';
  if(typeof VIEW!=='undefined'&&VIEW)return;   // nicht in der Zuschaueransicht
  const DB=window.MannaDB;if(!DB)return;
  const FB_MAX=2000;
  const FT={
    lasche:'Feedback',
    titel:'Danke für dein Feedback!',
    text:'Beschreibe bitte kurz dein Wunsch oder den Fehler, den du gefunden hast.',
    platz:'Mir ist aufgefallen, dass ... ',
    senden:'Abschicken',
    hinweis:'Hinweis: Dieses Feedback ist anonym. Wir können dir keinerlei Rückmeldung geben.',
    danke:'Danke für dein Feedback ❤️',
    leer:'Bitte gib ein Text ein!',
    offline:'Du bist gerade offline. Dein Feedback ist noch hier – schick es ab, sobald du wieder Internet hast.',
    voll:'Crazy. Aktuell bekommen wir wohl zu viele Einsendungen. Versuche es bitte später erneut!',
    zu:'Schließen'
  };
  const el=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined)e.textContent=txt;return e;};
  const tab=el('button','fb-tab',FT.lasche);tab.type='button';tab.id='fbTab';
  const dim=el('div','fb-dim');dim.id='fbDim';dim.hidden=true;
  const sheet=el('form','note fb-sheet');sheet.id='fbSheet';sheet.setAttribute('role','dialog');sheet.setAttribute('aria-modal','true');sheet.setAttribute('aria-labelledby','fbTitel');sheet.noValidate=true;
  const zu=el('button','fb-zu','×');zu.type='button';zu.setAttribute('aria-label',FT.zu);
  const h=el('h3','',FT.titel);h.id='fbTitel';
  const p=el('p','',FT.text);
  const ta=el('textarea');ta.id='fbText';ta.maxLength=FB_MAX;ta.placeholder=FT.platz;ta.setAttribute('aria-labelledby','fbTitel');
  // Bot-Schutz wie beim Einreichen: verstecktes Feld, das Menschen nie ausfüllen
  const falle=el('input','fb-falle');falle.type='text';falle.id='fbWebsite';falle.tabIndex=-1;falle.autocomplete='off';falle.setAttribute('aria-hidden','true');
  const send=el('button','fb-send',FT.senden);send.type='submit';send.id='fbSend';
  const msg=el('p','fb-msg');msg.id='fbMsg';msg.setAttribute('role','alert');
  const hint=el('p','fb-hint',FT.hinweis);
  sheet.append(zu,h,p,ta,falle,send,msg,hint);dim.appendChild(sheet);
  let offenSeit=0,busy=false,vorher=null;
  const seite=()=>{
    let s=typeof screenName==='string'?screenName:'';
    const t=document.querySelector('#gameScreen.show #gameSheet h1');
    if(t)s+=': '+t.textContent.trim();
    return s.slice(0,120);
  };
  function auf(){vorher=document.activeElement;msg.textContent='';dim.hidden=false;tab.hidden=true;offenSeit=Date.now();ta.focus();}
  function schliessen(){dim.hidden=true;tab.hidden=false;if(vorher&&vorher.focus)try{vorher.focus();}catch(e){}}
  function fertig(){ta.value='';schliessen();if(typeof toast==='function')toast(FT.danke);}
  async function senden(e){
    e.preventDefault();
    if(busy)return;
    const text=ta.value.trim();
    if(!text){msg.textContent=FT.leer;ta.focus();return;}
    if(falle.value||Date.now()-offenSeit<2500){fertig();return;}   // Bot: tun, als hätte es geklappt
    busy=true;send.disabled=true;msg.textContent='';
    try{
      const r=await fetch(DB.url+'/rest/v1/feedback',{method:'POST',cache:'no-store',
        headers:{apikey:DB.key,'Content-Type':'application/json',Prefer:'return=minimal'},
        body:JSON.stringify({text:text.slice(0,FB_MAX),seite:seite(),version:typeof APP_VERSION==='string'?APP_VERSION:''})});
      if(!r.ok)throw new Error('status '+r.status);
      fertig();
    }catch(err){
      // ohne Internet kommt die Anfrage gar nicht erst an – dann nicht „zu viele Einsendungen“ behaupten
      msg.textContent=(navigator.onLine===false||err instanceof TypeError)?FT.offline:FT.voll;
    }finally{busy=false;send.disabled=false;}
  }
  tab.addEventListener('click',auf);
  zu.addEventListener('click',schliessen);
  dim.addEventListener('click',e=>{if(e.target===dim)schliessen();});
  dim.addEventListener('keydown',e=>{if(e.key==='Escape')schliessen();});
  sheet.addEventListener('submit',senden);
  document.body.append(tab,dim);
})();
