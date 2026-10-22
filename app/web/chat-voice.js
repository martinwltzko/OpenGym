/* Shared voice-note controls for Chat and plugin conversations. No autoplay. */
(function(root){
  'use strict';
  const words={enable:['Sprachnachrichten erlauben','Allow voice notes'],speaker:['Sprecherprofil','Speaker profile'],model:['TTS-Modell','TTS model'],
    choose:['Sprecherprofil wählen','Choose a speaker profile'],none:['Keine Sprecherprofile vorhanden','No speaker profiles available'],
    hint:['Kurze, natürliche Sprachnachrichten bis 30 Sekunden – nur auf Wunsch. Die Sprechweise wählt das Modell, sofern du sie nicht vorgibst.','Short, natural voice notes up to 30 seconds, only on request. The model chooses the delivery unless you specify it.'],
    clone:['Geklonte Stimmen übernehmen die Sprechweise der Referenzaufnahme. Freie Regieanweisungen unterstützt Qwen nur bei vorhandenen Stimmen.','Cloned voices inherit the reference recording’s delivery. Qwen supports free delivery instructions for preset voices.'],
    queued:['Sprachnachricht eingereiht','Voice note queued'],running:['Sprachnachricht entsteht …','Creating voice note …'],failed:['Sprachnachricht fehlgeschlagen','Voice note failed'],
    cancelled:['Abgebrochen','Cancelled'],interrupted:['Unterbrochen','Interrupted'],stop:['Stoppen','Stop'],voice:['Sprachnachricht','Voice note'],text:['Gesprochener Text','Spoken text'],delivery:['Sprechweise','Delivery'],error:['Sprecherprofile konnten nicht geladen werden.','Could not load speaker profiles.']};
  const lang=()=>root.document?.documentElement.lang==='en'?1:0;
  const t=key=>(words[key]||[key,key])[lang()];
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const copy=key=>`<span data-voice-copy="${key}">${t(key)}</span>`;
  const glyph='<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-4 0h8"/></svg>';
  let pending,options=[],loaded=0;
  async function load(){
    if(pending)return pending;
    if(Date.now()-loaded<30000)return options;
    pending=fetch('/api/voice/options').then(r=>{if(!r.ok)throw Error('voices');return r.json()}).then(data=>{
      const changed=JSON.stringify(options)!==JSON.stringify(data.items);options=data.items;loaded=Date.now();
      if(changed)root.document?.dispatchEvent(new Event('opengym:voice-options'));
      return options;
    }).finally(()=>pending=null);
    return pending;
  }
  function avatar(identity,cover,fallback='Q'){
    const item=options.find(v=>v.id===identity),url=cover||item?.avatar_url;
    return url?`<img src="${esc(url)}" alt="" loading="lazy">`:esc(item?.name?.slice(0,1).toUpperCase()||fallback);
  }
  function fields(prefix){return `<section class="chat-voice-settings" translate="no"><label class="chat-request-check"><input type="checkbox" id="${prefix}-voice-enabled" name="voice_enabled">${copy('enable')}</label><label>${copy('speaker')}<select id="${prefix}-voice-contact" name="voice_contact"><option value="">${t('choose')}</option></select></label><label>${copy('model')}<select id="${prefix}-voice-model" name="voice_model"></select></label><p class="form-hint">${copy('hint')}</p><p class="form-hint voice-clone-hint" hidden>${copy('clone')}</p><p class="form-hint voice-options-error" role="status" hidden></p></section>`;}
  async function populate(container,selected){
    const select=container.querySelector('[name="voice_contact"]');if(!select)return;
    select.dataset.selected=selected||'';
    try{
      await load();
      // An older chat's asynchronous options response must never overwrite the newer selection.
      if(select.dataset.selected!==(selected||''))return;
      const current=select.value||selected||'';
      select.innerHTML=`<option value="">${t(options.length?'choose':'none')}</option>`+options.map(v=>`<option value="${esc(v.id)}">${esc(v.name)}</option>`).join('');
      select.value=current;
      const hint=()=>{container.querySelector('.voice-clone-hint').hidden=options.find(v=>v.id===select.value)?.mode!=='clone'};
      select.addEventListener('change',hint);hint();
      container.querySelector('.voice-options-error').hidden=true;
    }catch(error){const notice=container.querySelector('.voice-options-error');notice.hidden=false;notice.textContent=t('error');}
  }
  function card(request,job){
    const active=['queued','running'].includes(request.status),owner=job?.active&&job.id===request.job_id?job:null;
    const progress=owner?Math.round(Math.max(0,Math.min(1,owner.progress||0))*100):0;
    const duration=Number(request.duration)>0?` · ${Math.floor(Math.round(request.duration)/60)}:${String(Math.round(request.duration)%60).padStart(2,'0')}`:'';
    return `<section class="chat-voice-note" translate="no"><div class="chat-voice-heading"><span class="chat-voice-icon">${glyph}</span><span><strong>${esc(request.speaker||t('voice'))}</strong><small>${request.url?esc(t('voice')+duration):esc(t(request.status))}</small></span>${active&&request.job_id?`<button type="button" class="text-button" data-voice-stop="${esc(request.job_id)}">${t('stop')}</button>`:''}</div>${request.url?`<audio controls preload="none" data-voice-id="${esc(request.id)}" data-voice-url="${esc(request.url)}" src="${esc(request.url)}" aria-label="${esc(t('voice'))}"></audio><details class="voice-transcript"><summary>${t('text')}</summary><p>${esc(request.text)}</p><small>${t('delivery')}: ${esc(request.instruct)}</small>${request.instruct_applied===false?`<small>${t('clone')}</small>`:''}</details>`:active?`<div class="voice-note-progress" role="status"><span class="spinner" aria-hidden="true"></span><span>${esc(owner?.description||t(request.status))}</span>${owner?`<small>${progress}%</small>`:''}</div>`:''}${request.error?`<small class="voice-note-error">${esc(request.error)}</small>`:''}</section>`;
  }
  function capture(container){return new Map([...container.querySelectorAll('audio[data-voice-id]')].map(audio=>[audio.dataset.voiceId,{audio,playing:!audio.paused}]));}
  function restore(container,players){
    container.querySelectorAll('audio[data-voice-id]').forEach(next=>{
      const previous=players.get(next.dataset.voiceId);
      if(previous&&previous.audio!==next&&previous.audio.dataset.voiceUrl===next.dataset.voiceUrl){next.replaceWith(previous.audio);if(previous.playing)previous.audio.play().catch(()=>{});}
    });
  }
  const api={fields,populate,card,capture,restore,t,esc,avatar,load};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  if(root.document){root.OpenGymChatVoice=api;root.document.addEventListener('opengym:tab',()=>load().catch(()=>{}));root.document.addEventListener('opengym:language',()=>root.document.querySelectorAll('[data-voice-copy]').forEach(node=>node.textContent=t(node.dataset.voiceCopy)));}
})(typeof window==='undefined'?globalThis:window);
