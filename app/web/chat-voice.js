/* Shared voice-note controls for Chat and plugin conversations. No autoplay. */
(function(root){
  'use strict';
  const words={router:['Automatische Modellwahl','Automatic model routing'],decision:['Entscheidungsmodell','Decision model'],routerHint:['Laya wählt aus installierten Modellen. Deine Modellauswahl dient als Standard; im Text genannte Modelle haben Vorrang.','Laya chooses from installed models. Your selection is the fallback; models named in the message take priority.'],enable:['Sprachnachrichten erlauben','Allow voice notes'],speaker:['Sprecherprofil','Speaker profile'],model:['TTS-Modell','TTS model'],
    choose:['Sprecherprofil wählen','Choose a speaker profile'],none:['Keine Sprecherprofile vorhanden','No speaker profiles available'],
    hint:['Kurze, natürliche Sprachnachrichten bis 30 Sekunden – nur auf Wunsch. Die Sprechweise wählt das Modell, sofern du sie nicht vorgibst.','Short, natural voice notes up to 30 seconds, only on request. The model chooses the delivery unless you specify it.'],
    clone:['Geklonte Stimmen übernehmen die Sprechweise der Referenzaufnahme. Freie Regieanweisungen unterstützt Qwen nur bei vorhandenen Stimmen.','Cloned voices inherit the reference recording’s delivery. Qwen supports free delivery instructions for preset voices.'],
    queued:['Sprachnachricht eingereiht','Voice note queued'],running:['Sprachnachricht entsteht …','Creating voice note …'],failed:['Sprachnachricht fehlgeschlagen','Voice note failed'],
    cancelled:['Abgebrochen','Cancelled'],interrupted:['Unterbrochen','Interrupted'],stop:['Stoppen','Stop'],voice:['Sprachnachricht','Voice note'],play:['Abspielen','Play'],pause:['Pausieren','Pause'],seek:['Spulen','Seek'],playError:['Audio konnte nicht abgespielt werden. Erneut versuchen.','Could not play audio. Try again.'],unlock:['Audio wird entschlüsselt. Bitte kurz warten oder den Chat entsperren.','Decrypting audio. Please wait or unlock the chat.'],text:['Transkribieren','Transcribe'],delivery:['Sprechweise','Delivery'],error:['Sprecherprofile konnten nicht geladen werden.','Could not load speaker profiles.']};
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
  function fields(prefix){return `<section class="chat-voice-settings" translate="no"><label class="chat-request-check"><input type="checkbox" id="${prefix}-voice-enabled" name="voice_enabled">${copy('enable')}</label><label>${copy('speaker')}<select id="${prefix}-voice-contact" name="voice_contact"><option value="">${t('choose')}</option></select></label><label>${copy('model')}<select id="${prefix}-voice-model" name="voice_model"></select></label><p class="form-hint">${copy('hint')}</p><p class="form-hint voice-clone-hint" hidden>${copy('clone')}</p><p class="form-hint voice-options-error" role="status" hidden></p></section><section class="chat-voice-settings chat-router-settings" translate="no"><label class="chat-request-check"><input type="checkbox" id="${prefix}-router-enabled" name="router_enabled">${copy('router')}</label><label>${copy('decision')}<select id="${prefix}-router-model" name="router_model"></select></label><p class="form-hint">${copy('routerHint')}</p></section>`;}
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
  const playIcon='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m8 5 12 7-12 7Z"/></svg>';
  const pauseIcon='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5h4v14H7zm6 0h4v14h-4z"/></svg>';
  function clock(seconds){seconds=Math.max(0,Math.floor(Number(seconds)||0));return `${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`;}
  function waveform(values){
    const peaks=Array.isArray(values)&&values.length?values.slice(0,64):Array(42).fill(.12);
    return peaks.map((v,i)=>{const height=4+28*Math.max(0,Math.min(1,Number(v)||0));return `<rect x="${i*6}" y="${(36-height)/2}" width="3.5" height="${height}" rx="1.75"/>`}).join('');
  }
  // One stored reply can present several independent bubbles, with no media panel.
  function presentation(message){
    const assistant=message.role==='assistant',requests=message.requests||[];
    const voiceOnly=assistant&&(message.voice_only||requests.some(r=>r.type==='voice'));
    let text=voiceOnly?'':String(message.content||'');
    // Older replies may contain a false capability disclaimer despite a successful image job.
    if(assistant&&requests.some(r=>r.type!=='voice')&&text.length<550&&
      /(?:\bI\s+(?:can['’]?t|cannot|am unable to)\s+(?:directly\s+)?(?:create|generate|send|show)\s+(?:\w+\s+){0,2}(?:images?|pictures?)\b|\bich\s+kann\s+(?:selbst\s+)?keine\s+bilder\s+(?:direkt\s+)?(?:erstellen|erzeugen|generieren|senden|anzeigen)\b)/i.test(text))text='';
    return {text,voiceOnly};
  }
  function card(request,job){
    const active=['queued','running'].includes(request.status),owner=job?.active&&job.id===request.job_id?job:null;
    const progress=owner?Math.round(Math.max(0,Math.min(1,owner.progress||0))*100):0;
    if(!request.url)return `<section class="chat-voice-note voice-pending" translate="no"><div class="voice-note-progress" role="status">${active?'<span class="spinner" aria-hidden="true"></span>':glyph}<span>${esc(owner?.description||t(request.status))}</span>${owner?`<small>${progress}%</small>`:''}${active&&request.job_id?`<button type="button" class="text-button" data-voice-stop="${esc(request.job_id)}">${t('stop')}</button>`:''}</div>${request.error?`<small class="voice-note-error">${esc(request.error)}</small>`:''}</section>`;
    const date=new Date(request.created_at||''),stamp=Number.isFinite(date.getTime())?date.toLocaleTimeString(lang()?'en-GB':'de-DE',{hour:'2-digit',minute:'2-digit'}):'';
    const count=Array.isArray(request.waveform)&&request.waveform.length?Math.min(64,request.waveform.length):42;
    return `<section class="chat-voice-note voice-ready" translate="no" aria-label="${esc(t('voice')+' · '+(request.speaker||''))}"><div class="voice-player"><button type="button" class="voice-play" data-voice-play aria-label="${t('play')}">${playIcon}</button><div class="voice-track"><div class="voice-scrubber"><svg class="voice-wave" viewBox="0 0 ${count*6} 36" preserveAspectRatio="none" aria-hidden="true"><g class="voice-wave-base">${waveform(request.waveform)}</g><g class="voice-wave-played">${waveform(request.waveform)}</g></svg><input class="voice-seek" type="range" min="0" max="1000" step="1" value="0" aria-label="${t('seek')}" aria-valuetext="${clock(request.duration)}"></div><span class="voice-time" data-voice-duration="${Number(request.duration)||0}">${clock(request.duration)}</span></div><span class="voice-speaker" title="${esc(request.speaker||t('speaker'))}"><span class="voice-speaker-picture" data-voice-avatar="${esc(request.contact_id||'')}">${avatar(request.contact_id,null,(request.speaker||'Q').slice(0,1))}</span><span class="voice-mic-badge">${glyph}</span></span></div><div class="voice-bottom"><details class="voice-transcript"><summary>${copy('text')}</summary><p>${esc(request.text)}</p></details>${stamp?`<time datetime="${esc(request.created_at)}">${stamp}</time>`:''}</div><span class="voice-player-error" role="status" hidden></span><audio preload="none" data-voice-id="${esc(request.id)}" data-voice-url="${esc(request.url)}" ${request.waveform?.length?'data-has-waveform="true"':''} src="${esc(request.url)}"></audio></section>`;
  }
  function refresh(audio){
    const card=audio.closest?.('.chat-voice-note');if(!card)return;
    const button=card.querySelector('[data-voice-play]'),seek=card.querySelector('.voice-seek'),time=card.querySelector('.voice-time');
    if(!button||!seek||!time)return;
    const duration=Number.isFinite(audio.duration)&&audio.duration>0?audio.duration:Number(time.dataset.voiceDuration)||0,current=Number(audio.currentTime)||0;
    const playing=!audio.paused&&!audio.ended;
    button.innerHTML=playing?pauseIcon:playIcon;button.setAttribute('aria-label',t(playing?'pause':'play'));
    button.setAttribute('aria-pressed',String(playing));
    card.classList.toggle('is-playing',playing);
    const progress=duration?Math.min(1,current/duration):0;
    card.style.setProperty('--voice-progress',`${progress*100}%`);seek.value=Math.round(progress*1000);
    seek.setAttribute('aria-valuetext',`${clock(current)} / ${clock(duration)}`);
    time.textContent=clock(current>0&&!audio.ended?current:duration);
  }
  function bind(audio){
    if(!audio.addEventListener||audio.dataset.voiceBound)return;
    audio.dataset.voiceBound='true';
    for(const type of ['play','pause','ended','timeupdate','loadedmetadata','durationchange'])audio.addEventListener(type,()=>refresh(audio));
    audio.addEventListener('error',()=>notice(audio,t('playError')));
    refresh(audio);
  }
  function notice(audio,text){const node=audio.closest?.('.chat-voice-note')?.querySelector('.voice-player-error');if(node){node.textContent=text;node.hidden=!text;}}
  async function legacyWaveform(audio){
    if(audio.dataset.hasWaveform||audio.dataset.waveLoading)return;
    const src=audio.getAttribute('src');if(!src||(!src.startsWith('blob:')&&src.includes('private=')))return;
    const Context=root.OfflineAudioContext||root.webkitOfflineAudioContext;if(!Context)return;
    audio.dataset.waveLoading='true';
    try{
      const response=await fetch(src);if(!response.ok)return;
      const decoded=await new Context(1,1,24000).decodeAudioData(await response.arrayBuffer()),samples=decoded.getChannelData(0),peaks=[];
      for(let i=0;i<42;i++){let peak=0;for(let j=Math.floor(i*samples.length/42);j<Math.floor((i+1)*samples.length/42);j++)peak=Math.max(peak,Math.abs(samples[j]));peaks.push(peak);}
      const max=Math.max(...peaks,.001),bars=waveform(peaks.map(p=>p/max));
      audio._voiceBars=bars;audio.closest('.chat-voice-note')?.querySelectorAll('.voice-wave g').forEach(g=>g.innerHTML=bars);audio.dataset.hasWaveform='true';
    }catch{}finally{delete audio.dataset.waveLoading;}
  }
  function capture(container){return new Map([...container.querySelectorAll('audio[data-voice-id]')].map(audio=>[audio.dataset.voiceId,{audio,playing:!audio.paused,open:!!audio.closest?.('.chat-voice-note')?.querySelector('details')?.open}]));}
  function restore(container,players){
    container.querySelectorAll('audio[data-voice-id]').forEach(next=>{
      const previous=players.get(next.dataset.voiceId);let audio=next;
      if(previous&&previous.audio!==next&&previous.audio.dataset.voiceUrl===next.dataset.voiceUrl){next.replaceWith(previous.audio);audio=previous.audio;if(previous.playing&&audio.paused)audio.play().catch(()=>{});const details=audio.closest?.('.chat-voice-note')?.querySelector('details');if(details)details.open=previous.open;}
      if(audio._voiceBars)audio.closest?.('.chat-voice-note')?.querySelectorAll('.voice-wave g').forEach(g=>g.innerHTML=audio._voiceBars);
      bind(audio);refresh(audio);
    });
  }
  function seekAudio(audio,value){if(Number.isFinite(audio.duration)&&audio.duration>0)audio.currentTime=Math.max(0,Math.min(1,Number(value)/1000))*audio.duration;refresh(audio);}
  const api={fields,populate,card,capture,restore,t,esc,avatar,load,presentation,clock,waveform,seekAudio};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  if(root.document){
    root.OpenGymChatVoice=api;
    root.document.addEventListener('opengym:tab',()=>load().catch(()=>{}));
    root.document.addEventListener('opengym:voice-options',()=>root.document.querySelectorAll('[data-voice-avatar]').forEach(node=>node.innerHTML=avatar(node.dataset.voiceAvatar,null,node.textContent.trim().slice(0,1))));
    root.document.addEventListener('opengym:language',()=>{root.document.querySelectorAll('[data-voice-copy]').forEach(node=>node.textContent=t(node.dataset.voiceCopy));root.document.querySelectorAll('audio[data-voice-id]').forEach(refresh);});
    root.document.addEventListener('click',async event=>{
      const button=event.target.closest('[data-voice-play]');if(!button)return;
      const audio=button.closest('.chat-voice-note').querySelector('audio');bind(audio);
      if(!audio.paused){audio.pause();return;}
      if(!audio.getAttribute('src')){notice(audio,t('unlock'));return;}
      root.document.querySelectorAll('audio[data-voice-id]').forEach(other=>{if(other!==audio)other.pause();});
      try{notice(audio,'');if(audio.ended)audio.currentTime=0;await audio.play();legacyWaveform(audio);}catch{notice(audio,t('playError'));}
    });
    root.document.addEventListener('input',event=>{if(event.target.matches('.voice-seek'))seekAudio(event.target.closest('.chat-voice-note').querySelector('audio'),event.target.value);});
  }
})(typeof window==='undefined'?globalThis:window);
