/* PINs never leave this device. Media envelopes are authenticated and decrypted here. */
(function (root) {
  'use strict';
  const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true});
  const MAGIC=encoder.encode('OGVAULT1\n'),SCHEME='PBKDF2-SHA256/AES-256-GCM/RSA-OAEP-256',ITERATIONS=600000;
  const scopePattern=/^(chat|roleplay|space):[a-f0-9]{32}$/;
  const allowedMime=new Set(['image/png','image/jpeg','image/webp','image/gif','image/avif','audio/wav','audio/x-wav','audio/mpeg','audio/mp4','audio/ogg','audio/flac','application/zip','application/json','text/markdown','application/octet-stream']);
  function bytes(value){return value instanceof Uint8Array?value:new Uint8Array(value);}
  function toBase64(value){let text='';for(const byte of bytes(value))text+=String.fromCharCode(byte);return btoa(text);}
  function fromBase64(value){return Uint8Array.from(atob(value),c=>c.charCodeAt(0));}
  function validateScope(scope){if(!scopePattern.test(scope))throw new Error('Invalid conversation scope.');return scope;}
  async function pinKey(crypto,pin,salt){
    const raw=encoder.encode(pin);
    try{
      const material=await crypto.subtle.importKey('raw',raw,'PBKDF2',false,['deriveKey']);
      return await crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',salt,iterations:ITERATIONS},material,{name:'AES-GCM',length:256},false,['encrypt','decrypt']);
    }finally{raw.fill(0);}
  }
  async function createProtection(crypto,pin,scope){
    validateScope(scope);
    if(!/^\d{4}$/.test(pin))throw new Error('Use four digits.');
    const pair=await crypto.subtle.generateKey({name:'RSA-OAEP',modulusLength:3072,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['encrypt','decrypt']);
    const raw=bytes(await crypto.subtle.exportKey('pkcs8',pair.privateKey));
    try{
      const salt=crypto.getRandomValues(new Uint8Array(16)),nonce=crypto.getRandomValues(new Uint8Array(12));
      const key=await pinKey(crypto,pin,salt);
      const wrapped=await crypto.subtle.encrypt({name:'AES-GCM',iv:nonce,additionalData:encoder.encode('OpenGym PIN 1:'+scope)},key,raw);
      const config={scheme:SCHEME,iterations:ITERATIONS,pin_digits:4,salt:toBase64(salt),nonce:toBase64(nonce),wrapped_private:toBase64(wrapped),public_key:toBase64(await crypto.subtle.exportKey('spki',pair.publicKey))};
      const privateKey=await crypto.subtle.importKey('pkcs8',raw,{name:'RSA-OAEP',hash:'SHA-256'},false,['decrypt']);
      return {config,key:toBase64(raw),privateKey};
    }finally{raw.fill(0);}
  }
  async function unlockProtection(crypto,pin,scope,config){
    validateScope(scope);
    if(config.scheme!==SCHEME||config.iterations!==ITERATIONS)throw new Error('Unknown protection format.');
    const key=await pinKey(crypto,pin,fromBase64(config.salt));
    const raw=bytes(await crypto.subtle.decrypt({name:'AES-GCM',iv:fromBase64(config.nonce),additionalData:encoder.encode('OpenGym PIN 1:'+scope)},key,fromBase64(config.wrapped_private)));
    try{return {key:toBase64(raw),privateKey:await crypto.subtle.importKey('pkcs8',raw,{name:'RSA-OAEP',hash:'SHA-256'},false,['decrypt'])};}
    finally{raw.fill(0);}
  }
  function envelope(value){
    const raw=bytes(value);
    if(raw.length<MAGIC.length+4||!MAGIC.every((b,i)=>raw[i]===b))throw new Error('Invalid encrypted file.');
    const length=new DataView(raw.buffer,raw.byteOffset+MAGIC.length,4).getUint32(0,false),start=MAGIC.length+4;
    if(length<20||length>16384||raw.length<start+length+16)throw new Error('Invalid encrypted header.');
    const aad=raw.slice(start,start+length),header=JSON.parse(decoder.decode(aad));
    validateScope(header.scope);
    if(header.version!==1||!allowedMime.has(header.mime)||fromBase64(header.nonce).length!==12)throw new Error('Unsupported encrypted media.');
    return {header,aad,ciphertext:raw.slice(start+length)};
  }
  async function decryptEnvelope(crypto,value,scope,privateKey){
    const {header,aad,ciphertext}=envelope(value);
    if(header.scope!==scope)throw new Error('The image belongs to another conversation.');
    const secret=bytes(await crypto.subtle.decrypt({name:'RSA-OAEP',label:encoder.encode(scope)},privateKey,fromBase64(header.wrapped)));
    try{
      const key=await crypto.subtle.importKey('raw',secret,'AES-GCM',false,['decrypt']);
      return {mime:header.mime,data:await crypto.subtle.decrypt({name:'AES-GCM',iv:fromBase64(header.nonce),additionalData:aad,tagLength:128},key,ciphertext)};
    }finally{secret.fill(0);}
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={createProtection,unlockProtection,decryptEnvelope,envelope,toBase64,fromBase64,SCHEME,ITERATIONS};
  if(!root.document)return;

  const nativeFetch=root.fetch.bind(root),keys=new Map(),fileScopes=new Map(),blobs=new Map();
  const TTL=15*60*1000,placeholder='data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=';
  const copy=(de,en)=>document.documentElement.lang==='en'?en:de;
  let index={chats:[],files:[]},dialog,activeScope=null,resolveDialog=null,busy=false,mode=null;
  async function rpc(path,data){
    const response=await nativeFetch('/api/privacy/'+path,{method:data===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',headers:data===undefined?{}:{'Content-Type':'application/json'},body:data===undefined?undefined:JSON.stringify(data)});
    let value;try{value=await response.json()}catch{throw new Error(copy('OpenGym ist noch nicht bereit.','OpenGym is not ready yet.'));}
    if(!response.ok)throw new Error(typeof value.detail==='string'?value.detail:copy('Die Anfrage ist fehlgeschlagen.','The request failed.'));
    return value;
  }
  function fileURL(path){
    const parts=path.split('/');if(parts.shift()!=='outputs')return null;
    if(parts[0]==='thumbnails'&&parts.length===2)return '/api/thumbnails/'+encodeURIComponent(parts[1]);
    if(parts[0]==='plugins'&&parts.length===3)return '/api/media/plugins/'+parts.slice(1).map(encodeURIComponent).join('/');
    if(parts.length===2)return '/api/media/'+parts.map(encodeURIComponent).join('/');return null;
  }
  async function refresh(){
    index=await rpc('');fileScopes.clear();
    for(const entry of index.files){const url=fileURL(entry.path);if(url)fileScopes.set(url,entry.scope);}
    return index;
  }
  // A reload cannot silently reuse the preceding page's server grant.
  let ready=rpc('session/reset',{}).then(refresh);
  ready.catch(()=>{});
  function localURL(value){try{const url=new URL(typeof value==='string'?value:value.url,location.href);return url.origin===location.origin?url:null}catch{return null}}
  function scopeFor(value){const url=localURL(value);if(!url)return null;const supplied=url.searchParams.get('private');const scope=scopePattern.test(supplied||'')?supplied:fileScopes.get(url.pathname);return scopePattern.test(scope||'')?scope:null;}
  function liveKey(scope){const entry=keys.get(scope);if(!entry||entry.expires<=Date.now())throw new Error(copy('Bitte das Gespräch mit dem PIN entsperren.','Unlock this conversation with its PIN.'));return entry.privateKey;}
  root.fetch=async function(input,options){
    const url=localURL(input);
    if(url?.pathname.startsWith('/api/'))await ready;
    const response=await nativeFetch(input,options);
    if(response.headers.get('X-OpenGym-Encrypted')!=='1')return response;
    const scope=response.headers.get('X-OpenGym-Scope');validateScope(scope);
    const expected=scopeFor(url?.href);if(expected&&scope!==expected)throw new Error('Encrypted media scope mismatch.');
    const decoded=await decryptEnvelope(root.crypto,await response.arrayBuffer(),scope,liveKey(scope));
    // The key may have been removed while Web Crypto was working.
    liveKey(scope);
    const headers=new Headers(response.headers);headers.delete('Content-Length');headers.delete('Content-Disposition');headers.delete('Content-Encoding');
    headers.set('Content-Type',decoded.mime);headers.set('Cache-Control','no-store');headers.delete('X-OpenGym-Encrypted');
    return new Response(decoded.data,{status:response.status,statusText:response.statusText,headers});
  };
  async function imageBlob(url,scope){
    const cacheKey=scope+' '+url;let entry=blobs.get(cacheKey);
    if(entry)return entry.promise;
    entry={scope,url:null,promise:null};blobs.set(cacheKey,entry);
    entry.promise=(async()=>{
      liveKey(scope);
      const response=await root.fetch(url,{cache:'no-store',credentials:'same-origin'});
      if(!response.ok||!/^image\/|^audio\//.test(response.headers.get('Content-Type')||''))throw new Error('Media unavailable.');
      const blob=await response.blob();liveKey(scope);
      if(blobs.get(cacheKey)!==entry)throw new Error('Conversation locked.');
      entry.url=URL.createObjectURL(blob);return entry.url;
    })().catch(error=>{if(blobs.get(cacheKey)===entry)blobs.delete(cacheKey);throw error;});
    // Bound decrypted previews in memory, especially on phones.
    if(blobs.size>100){for(const [key,item] of blobs){if(item!==entry&&item.url){URL.revokeObjectURL(item.url);blobs.delete(key);break;}}}
    return entry.promise;
  }
  async function hydrate(image){
    const raw=image.getAttribute('src');if(!raw||raw.startsWith('blob:')||raw.startsWith('data:'))return;
    const scope=scopeFor(raw);if(!scope)return;
    const ticket=Symbol();image._privateTicket=ticket;image.dataset.privateScope=scope;image.dataset.privateSource=raw;
    image.setAttribute('src',placeholder);
    try{
      await ready;const url=await imageBlob(new URL(raw,location.href).href,scope);
      if(image._privateTicket===ticket&&image.isConnected){image.src=url;image.dataset.privateReady='true';}
    }catch{if(image._privateTicket===ticket){image.dataset.privateReady='false';image.alt=copy('Geschütztes Bild · Gespräch entsperren','Protected image · unlock conversation');}}
  }
  function scan(node){if(node instanceof HTMLImageElement||node instanceof HTMLMediaElement)hydrate(node);node.querySelectorAll?.('img[src],audio[src]').forEach(hydrate);}
  const observer=new MutationObserver(records=>{for(const record of records){if(record.type==='attributes')hydrate(record.target);else record.addedNodes.forEach(scan);}});
  observer.observe(document.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:['src']});
  function wipe(scope){
    keys.delete(scope);
    for(const [url,entry] of blobs){if(entry.scope===scope){if(entry.url)URL.revokeObjectURL(entry.url);blobs.delete(url);}}
    document.querySelectorAll('img[data-private-scope],audio[data-private-scope]').forEach(image=>{if(image.dataset.privateScope===scope){image._privateTicket=null;if(image instanceof HTMLMediaElement){image.pause();image.removeAttribute('src');image.load();}else image.src=placeholder;image.dataset.privateReady='false';image.alt=copy('Geschütztes Medium','Protected media');}});
    root.OpenGymImageViewer?.close?.();
    document.dispatchEvent(new CustomEvent('opengym:privacy-lock',{detail:{scope}}));
  }
  async function lock(scope){
    wipe(scope);
    try{await rpc('lock',{scope});await refresh();}finally{changed(scope);}
  }
  function changed(scope){document.dispatchEvent(new CustomEvent('opengym:privacy-change',{detail:{scope}}));}
  function remember(scope,privateKey){keys.set(scope,{privateKey,expires:Date.now()+TTL});}
  function status(scope){return index.chats.find(chat=>chat.scope===scope)||{scope,protected:false,locked:false};}
  function ensureDialog(){
    if(dialog)return;
    dialog=document.createElement('dialog');dialog.id='privacy-dialog';dialog.className='sheet privacy-dialog';dialog.setAttribute('aria-labelledby','privacy-title');dialog.setAttribute('translate','no');
    dialog.innerHTML='<form id="privacy-form"><div class="dialog-heading"><h2 id="privacy-title"></h2><button type="button" class="icon-button" id="privacy-cancel" aria-label="Schließen"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M6 18 18 6"/></svg></button></div><p id="privacy-description"></p><div id="privacy-fields"><label id="privacy-pin-label"><span></span><input id="privacy-pin" type="password" inputmode="numeric" minlength="4" maxlength="4" pattern="[0-9]{4}" autocomplete="off" spellcheck="false" autocapitalize="off" required></label><label id="privacy-repeat-label" hidden><span></span><input id="privacy-repeat" type="password" autocomplete="off"></label></div><div id="privacy-presentation"><label><span id="privacy-name-label"></span><input id="privacy-name" maxlength="80" required autocomplete="off"></label><p id="privacy-public-note" class="form-hint"></p><label class="privacy-cover-check"><input id="privacy-generate-cover" type="checkbox"><span id="privacy-cover-label"></span></label><div id="privacy-cover-options" hidden><label><span id="privacy-cover-prompt-label"></span><textarea id="privacy-cover-prompt" maxlength="1000" rows="2"></textarea></label><label><span id="privacy-cover-model-label"></span><select id="privacy-cover-model"></select></label></div><p id="privacy-cover-state" class="form-hint"></p></div><p id="privacy-attempt-warning" class="danger-text"></p><p id="privacy-error" role="alert" hidden></p><p id="privacy-security-note" class="form-hint"></p><div class="privacy-actions"><button class="primary" id="privacy-submit" type="submit"></button><button class="secondary" id="privacy-lock" type="button"></button><button class="text-button danger-text" id="privacy-remove" type="button"></button><button class="text-button danger-text" id="privacy-delete" type="button"></button></div><p id="privacy-busy" role="status" hidden><span class="spinner" aria-hidden="true"></span><span></span></p></form>';
    document.body.append(dialog);
    const q=id=>dialog.querySelector('#privacy-'+id);
    q('cancel').onclick=()=>{if(!busy)dialog.close();};
    dialog.addEventListener('cancel',event=>{if(busy)event.preventDefault()});
    dialog.addEventListener('close',()=>{q('pin').value=q('repeat').value='';const done=resolveDialog;resolveDialog=null;activeScope=null;done?.(false);});
    q('form').onsubmit=async event=>{
      event.preventDefault();if(busy)return;setBusy(true);q('error').hidden=true;
      let result=null;
      try{
        const pin=q('pin').value,scope=activeScope;
        const presentation={name:q('name').value.trim(),generate_cover:q('generate-cover').checked,prompt:q('cover-prompt').value,model:q('cover-model').value||null};
        if(mode==='manage'){await rpc('presentation',{scope,presentation});await refresh();setBusy(false);dialog.close();changed(scope);return;}
        result=mode==='protect'?await createProtection(root.crypto,pin,scope):await unlockProtection(root.crypto,pin,scope,status(scope).config);
        q('pin').value=q('repeat').value='';
        await rpc(mode==='protect'?'protect':'unlock',{scope,config:result.config,key:result.key,presentation});
        result.key=null;remember(scope,result.privateKey);await refresh();
        const done=resolveDialog;resolveDialog=null;setBusy(false);dialog.close();changed(scope);done?.(true);
      }catch(error){
        if(mode==='unlock'&&error.name==='OperationError'&&!result){
          try{
            const scope=activeScope,attempt=await rpc('failure',{scope});
            await refresh();
            if(attempt.deleted){wipe(scope);setBusy(false);dialog.close();changed(scope);root.alert(copy('Nach drei falschen PIN-Eingaben dauerhaft gelöscht.','Permanently deleted after three incorrect PIN entries.'));return;}
            q('attempt-warning').textContent=copy('Verbleibende Versuche: '+attempt.remaining+'. Danach wird dauerhaft gelöscht.','Attempts left: '+attempt.remaining+'. Permanent deletion follows.');
            error=new Error(copy('PIN falsch. Noch '+attempt.remaining+' Versuch(e), danach wird dauerhaft gelöscht.','Incorrect PIN. '+attempt.remaining+' attempt(s) left before permanent deletion.'));
          }catch(failure){error=failure;}
        }
        q('pin').value=q('repeat').value='';
        q('error').textContent=error.name==='OperationError'?copy('PIN falsch oder Schlüssel beschädigt.','Incorrect PIN or damaged key.'):error.message;q('error').hidden=false;q('pin').focus();
      }finally{if(result)result.key=null;setBusy(false);if(dialog.open&&mode!=='manage'&&!q('error').hidden)q('pin').focus();}
    };
    q('generate-cover').onchange=()=>{q('cover-options').hidden=!q('generate-cover').checked;};
    q('delete').onclick=()=>removeProtected(activeScope);
    q('lock').onclick=async()=>{const scope=activeScope;dialog.close();await lock(scope);};
    q('remove').onclick=async()=>{
      if(!confirm(copy('PIN-Schutz entfernen? Die zugehörigen Dateien werden wieder unverschlüsselt auf diesem PC gespeichert.','Remove PIN protection? The associated files will be stored unencrypted on this PC.')))return;
      setBusy(true);
      try{const scope=activeScope;await rpc('unprotect',{scope});wipe(scope);await refresh();setBusy(false);dialog.close();changed(scope);}
      catch(error){q('error').textContent=error.message;q('error').hidden=false;}finally{setBusy(false);}
    };
  }
  function setBusy(value){
    busy=value;if(!dialog)return;
    dialog.querySelectorAll('button,input,textarea,select').forEach(node=>node.disabled=value);
    dialog.querySelector('#privacy-busy').hidden=!value;dialog.setAttribute('aria-busy',String(value));
  }
  async function show(scope,unlockOnly=false){
    validateScope(scope);await ready;await refresh();
    if(unlockOnly&&status(scope).protected&&!status(scope).locked&&keys.has(scope))return true;
    ensureDialog();if(dialog.open)return false;
    if(!root.isSecureContext||!root.crypto?.subtle)throw new Error(copy('PIN-Schutz benötigt localhost oder deine Tailscale-HTTPS-Adresse.','PIN protection requires localhost or your Tailscale HTTPS address.'));
    const q=id=>dialog.querySelector('#privacy-'+id),record=status(scope);
    activeScope=scope;mode=!record.protected?'protect':record.locked||!keys.has(scope)?'unlock':'manage';
    const folder=scope.startsWith('space:');
    q('presentation').hidden=mode==='unlock';q('name').required=mode!=='unlock';q('name').value=record.public_name||'';
    q('name-label').textContent=copy('Öffentlicher Name','Public name');
    q('public-note').textContent=copy('Name und Cover bleiben auch gesperrt sichtbar. Verwende keine vertraulichen Angaben.','Name and cover remain visible while locked. Do not use confidential details.');
    q('cover-label').textContent=copy('KI-Cover über die Warteschlange erzeugen','Generate an AI cover through the queue');
    q('generate-cover').checked=false;q('cover-options').hidden=true;q('cover-prompt').value='';
    q('cover-prompt-label').textContent=copy('Cover-Beschreibung (optional)','Cover description (optional)');
    q('cover-model-label').textContent=copy('Bildmodell','Image model');
    q('cover-state').textContent=record.cover_status?copy('Cover: ','Cover: ')+({queued:copy('eingereiht','queued'),running:copy('wird erzeugt','generating'),ready:copy('bereit','ready'),failed:copy('fehlgeschlagen','failed'),cancelled:copy('abgebrochen','cancelled')}[record.cover_status]||record.cover_status)+(record.cover_error?' · '+record.cover_error:''):'';
    q('cover-model').replaceChildren();
    try{const response=await nativeFetch('/api/models');if(response.ok){const models=await response.json();for(const model of models.providers.filter(item=>item.installed&&item.capabilities.includes('text_to_image'))){const option=document.createElement('option');option.value=model.id;option.textContent=model.label;q('cover-model').append(option);}q('cover-model').value=models.defaults.text_to_image;}}catch{}
    q('attempt-warning').textContent=copy('Nach 3 falschen PIN-Eingaben werden dieser '+(folder?'Ordner':'Chat')+' und alle zugehörigen Dateien dauerhaft gelöscht. Verbleibende Versuche: '+(record.attempts_remaining??3)+'.','After 3 incorrect PIN entries, this '+(folder?'folder':'chat')+' and all associated files are permanently deleted. Attempts left: '+(record.attempts_remaining??3)+'.');
    q('delete').hidden=mode==='protect';q('delete').textContent=copy('Ohne PIN dauerhaft löschen …','Permanently delete without PIN …');
    q('title').textContent=mode==='protect'?(folder?copy('Ordner mit PIN schützen','Protect folder with a PIN'):copy('Chat mit PIN schützen','Protect chat with a PIN')):mode==='unlock'?(folder?copy('Geschützter Ordner','Protected folder'):copy('Geschützter Chat','Protected chat')):copy('PIN-Schutz','PIN protection');
    q('description').textContent=record.pending?copy('Gib die gewählte PIN ein, um die Verschlüsselung abzuschließen.','Enter your chosen PIN to complete encryption.'):mode==='protect'?copy('Vier Ziffern. Dateien und Vorschauen werden verschlüsselt gespeichert.','Four digits. Files and previews are stored encrypted.'):mode==='unlock'?copy('Nur auf diesem Gerät für 15 Minuten entsperren.','Unlock on this device for 15 minutes.'):copy('Nach 15 Minuten oder beim Neuladen wird wieder gesperrt.','Locks again after 15 minutes or when the page reloads.');
    q('security-note').textContent=mode==='protect'?copy('Die PIN bleibt im Browser. Vergessene PINs können nicht zurückgesetzt werden.','The PIN stays in your browser. Forgotten PINs cannot be reset.'):'';
    const four=mode==='protect'||record.config?.pin_digits===4;
    q('pin').minLength=four?4:1;q('pin').maxLength=four?4:128;q('pin').inputMode=four?'numeric':'text';
    if(four)q('pin').setAttribute('pattern','[0-9]{4}');else q('pin').removeAttribute('pattern');
    q('pin-label').querySelector('span').textContent=four?copy('4-stellige PIN','4-digit PIN'):copy('PIN / Passphrase','PIN / passphrase');
    q('fields').hidden=mode==='manage';q('pin').required=mode!=='manage';q('repeat-label').hidden=true;q('repeat').required=false;
    q('submit').hidden=false;q('submit').textContent=mode==='protect'?copy('Verschlüsseln & schützen','Encrypt & protect'):mode==='manage'?copy('Speichern','Save'):copy('Entsperren','Unlock');
    q('lock').hidden=mode!=='manage';q('lock').textContent=copy('Jetzt sperren','Lock now');q('remove').hidden=mode!=='manage';q('remove').textContent=copy('PIN-Schutz entfernen …','Remove PIN protection …');
    q('busy').querySelector('span:last-child').textContent=copy('Verschlüsselung wird verarbeitet …','Processing encryption …');q('error').hidden=true;
    dialog.showModal();if(mode==='unlock')q('pin').focus();else q('name').focus();
    return new Promise(resolve=>{resolveDialog=resolve;});
  }
  async function removeProtected(scope){
    if(!confirm(copy('Diesen geschützten Bereich und alle zugehörigen Dateien endgültig löschen? Die PIN ist dafür nicht erforderlich.','Permanently delete this protected area and all associated files? No PIN is required.')))return false;
    setBusy(true);
    try{await rpc('delete',{scope});wipe(scope);await refresh();setBusy(false);dialog?.close();changed(scope);return true;}
    catch(error){root.alert(error.message);return false;}finally{setBusy(false);}
  }
  root.OpenGymPrivacy={remove:removeProtected,manage:scope=>show(scope),unlock:scope=>show(scope,true),lock,status,ready:()=>ready,refresh,hasKey:scope=>(keys.get(scope)?.expires||0)>Date.now(),scopeFor};
  document.addEventListener('click',event=>{
    const media=event.target.closest('img[data-private-scope]');
    if(media&&!root.OpenGymPrivacy.hasKey(media.dataset.privateScope)){
      event.preventDefault();event.stopImmediatePropagation();
      show(media.dataset.privateScope,true).then(opened=>{if(opened&&media.isConnected&&media.dataset.privateSource)media.src=media.dataset.privateSource;}).catch(error=>root.alert(error.message));
      return;
    }
    const anchor=event.target.closest('a[download]');if(!anchor)return;
    const scope=scopeFor(anchor.href);if(!scope)return;
    event.preventDefault();event.stopImmediatePropagation();
    (async()=>{
      try{
        const response=await root.fetch(anchor.href,{cache:'no-store'});if(!response.ok)throw new Error(copy('Datei nicht verfügbar.','File unavailable.'));
        const url=URL.createObjectURL(await response.blob()),link=document.createElement('a');link.href=url;link.download=decodeURIComponent(new URL(anchor.href).pathname.split('/').pop());document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
      }catch(error){root.alert(error.message);}
    })();
  },true);
  function expire(){for(const [scope,entry] of keys)if(entry.expires<=Date.now())lock(scope).catch(()=>{});}
  setInterval(expire,1000);
  document.addEventListener('visibilitychange',expire);
  root.addEventListener('pagehide',()=>{
    for(const scope of Array.from(keys.keys()))wipe(scope);
    nativeFetch('/api/privacy/session/reset',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',credentials:'same-origin',keepalive:true}).catch(()=>{});
  });
  // Back/forward cache retains JS objects; never restore a previously unlocked view.
  root.addEventListener('pageshow',event=>{if(event.persisted){ready=rpc('session/reset',{}).then(refresh);ready.catch(()=>{});}});
  document.addEventListener('DOMContentLoaded',()=>{
    scan(document);
    const actions=document.querySelector('#chat-preferences .thread-preferences-actions');
    if(actions){
      const button=document.createElement('button');button.type='button';button.className='text-button privacy-chat-action';button.id='chat-privacy';button.textContent=copy('PIN-Schutz','PIN protection');actions.prepend(button);
      button.onclick=()=>{document.getElementById('chat-preferences').close();action(()=>show('chat:'+S.state.chat.current));};
      const base=renderChat;
      renderChat=function(chat,force){
        if(chat.locked&&keys.has('chat:'+chat.current))wipe('chat:'+chat.current);
        base(chat,force);button.hidden=!!chat.temporary;
        button.textContent=chat.private?copy('PIN-Schutz verwalten','Manage PIN protection'):copy('Mit PIN schützen','Protect with a PIN');
      };
    }
  });
})(typeof window!=='undefined'?window:globalThis);
