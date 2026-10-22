/* Plugin-owned state and forms; the host owns the conversation viewport and jobs. */
(() => {
  'use strict';
  let ui,b,screen,thread,preferences,memoryDialog,deleteDialog,current=null,latest=null,visible=false,polling=false,formId=null,deleting=null,swipe=null,suppressClick=0,listSignature='',messageSignature='';
  const client=crypto.randomUUID();
  const en=()=>document.documentElement.lang==='en';
  const t=(de,english)=>en()?english:de;
  const q=s=>ui.querySelector(s);
  const words={title:['Rollenspiel','Roleplay'],new:['Neues Rollenspiel','New roleplay'],name:['Name','Name'],scenario:['Szenario & Figuren','Scenario & characters'],player:['Deine Figur','Your character'],
    story:['Erzählmodell','Story model'],instruct:['Instruct-Modell','Instruct model'],memoryModel:['Gedächtnis-Modell','Memory model'],image:['Bildmodell','Image model'],images:['Bildanfragen erlauben','Allow image requests'],
    quality:['Bildqualität','Image quality'],standard:['Standard · 1024 px · 50 Schritte','Standard · 1024 px · 50 steps'],compactImage:['Kompakt · 768 px · 50 Schritte','Compact · 768 px · 50 steps'],draftImage:['Entwurf · 512 px · 20 Schritte','Draft · 512 px · 20 steps'],
    length:['Antwortlänge','Reply length'],short:['Kurz','Short'],normal:['Standard','Standard'],long:['Lang','Long'],save:['Speichern','Save'],close:['Schließen','Close'],memory:['Gedächtnis','Memory'],
    empty:['Noch keine Rollenspiele','No roleplays yet'],message:['Nachricht schreiben …','Write a message …'],send:['Nachricht senden','Send message'],back:['Zurück zur Übersicht','Back to conversations'],
    stop:['Stoppen','Stop'],download:['JSON herunterladen','Download JSON'],inspect:['Gedächtnis ansehen','View memory'],compact:['Schließen & komprimieren','Close & compact'],
    note:['Beim Verlassen wird das Gedächtnis komprimiert. Der Verlauf bleibt erhalten.','Leaving compacts the memory. The full transcript is kept.'],
    noMemory:['Noch keine komprimierten Erinnerungen.','No compacted memory yet.'],remove:['Rollenspiel löschen','Delete roleplay'],cancel:['Abbrechen','Cancel'],deleted:['Rollenspiel gelöscht.','Roleplay deleted.']};
  const w=key=>words[key][en()?1:0];
  const label=key=>`<span data-rp-copy="${key}">${w(key)}</span>`;
  const stateName=state=>({idle:t('Bereit','Ready'),pending:t('Nach dem Schließen','After closing'),queued:t('Eingereiht','Queued'),running:t('Wird komprimiert …','Compacting …'),
    complete:t('Gespeichert','Saved'),failed:t('Fehlgeschlagen','Failed'),cancelled:t('Abgebrochen','Cancelled'),interrupted:t('Unterbrochen','Interrupted')})[state]||state;
  function language(){
    for(const root of [ui,preferences,memoryDialog,deleteDialog])root?.querySelectorAll('[data-rp-copy]').forEach(node=>node.textContent=w(node.dataset.rpCopy));
    if(thread){thread.querySelector('textarea').placeholder=w('message');thread.querySelector('.thread-back').setAttribute('aria-label',w('back'));}
    messageSignature='';listSignature='';if(latest)render(latest);
  }
  function selectors(profile={}){
    for(const [key,role] of [['model','chat'],['instruct_model','chat'],['memory_model','chat'],['image_model','text_to_image'],['voice_model','speech'],['router_model','decision']]){
      const select=preferences.querySelector(`[name="${key}"]`);
      const options=(latest?.models.providers||[]).filter(p=>p.installed&&p.capabilities.includes(role));
      select.innerHTML=options.map(p=>`<option value="${b.escape(p.id)}">${b.escape(p.label)}</option>`).join('');
      const fallback=latest?.models.defaults[key==='instruct_model'||key==='memory_model'?'orchestration':role];
      select.value=options.some(p=>p.id===profile[key])?profile[key]:options.some(p=>p.id===fallback)?fallback:options[0]?.id||'';
      const showContext=()=>{
        const provider=options.find(p=>p.id===select.value),tokens=key==='model'?provider?.context_size:provider?.background_context_size||provider?.context_size;
        let info=select.parentElement.querySelector('.model-context-info');
        if(!info){info=document.createElement('small');info.className='model-context-info';info.setAttribute('translate','no');select.after(info);}
        info.textContent=window.OpenGymContext?.label(tokens,en()?'en':'de',true)||'';info.hidden=!tokens;
      };
      select.onchange=showContext;showContext();
    }
  }
  function edit(identity=null){
    formId=identity;const chat=identity?latest?.chat:null;const profile=chat?.profile||{};
    preferences.querySelector('h2').textContent=identity?t('Rollenspiel-Einstellungen','Roleplay settings'):w('new');
    const form=preferences.querySelector('form');
    form.elements.title.value=chat?.title||'';
    form.elements.scenario.value=profile.scenario||'';
    form.elements.player.value=profile.player||t('Du','You');
    form.elements.max_tokens.value=profile.max_tokens||512;
    form.elements.image_quality.value=profile.image_quality||'standard';
    form.elements.images.checked=profile.images!==false;
    form.elements.router_enabled.checked=profile.router_enabled===true;
    form.elements.router_enabled.disabled=!(latest?.models.providers||[]).some(p=>p.installed&&p.capabilities.includes('decision'));
    form.elements.voice_enabled.checked=profile.voice_enabled===true;form.elements.voice_contact.value=profile.voice_contact||'';
    window.OpenGymChatVoice.populate(preferences,profile.voice_contact);
    selectors(profile);preferences.querySelector('[data-rp-memory]').hidden=!identity;preferences.querySelector('[data-rp-delete]').hidden=!identity;
    preferences.querySelector('[data-rp-privacy]').hidden=!identity;
    preferences.showModal();
  }
  async function confirmDelete(identity){
    const chat=latest?.chats.find(c=>c.id===identity);if(!chat)return;
    deleting=identity;
    deleteDialog.querySelector('p').textContent=t(`„${chat.title}“, der Verlauf, das Gedächtnis und alle in diesem Gespräch erzeugten Bilder und Sprachnachrichten werden dauerhaft vom Datenträger gelöscht, auch aus Spaces. Laufende Aufgaben dieses Gesprächs werden gestoppt.`,
      `“${chat.title}”, its history, memory and every image and voice note generated in this conversation will be permanently deleted from disk, including Spaces. This conversation's running tasks will stop.`);
    deleteDialog.showModal();
  }
  function closeCurrent(){
    if(!current)return;
    const old=current;current=null;messageSignature='';preferences.close();memoryDialog.close();
    b.closeSignal('close',{id:old,client});
    if(latest?.chat?.private){
      thread.querySelector('.messages').replaceChildren();thread.querySelector('textarea').value='';
      preferences.querySelector('form').reset();memoryDialog.querySelector('pre').textContent='';memoryDialog.querySelector('.rp-memory-summary').textContent='';
      latest.chat=null;latest.memory=null;
    }
    q('.rp-inbox').hidden=false;
    if(visible)refresh();
  }
  async function open(identity){
    const selected=latest?.chats.find(chat=>chat.id===identity);
    if(selected?.locked&&!(await window.OpenGymPrivacy.unlock('roleplay:'+identity)))return;
    if(current&&current!==identity){screen.close();closeCurrent();}
    await b.api('open',{id:identity,client});current=identity;messageSignature='';
    await refresh();q('.rp-inbox').hidden=true;screen.open();
  }
  function render(data){
    if(data.chat?.private&&!window.OpenGymPrivacy?.hasKey('roleplay:'+data.chat.id)){data.locked=true;data.chat=null;data.memory=null;}
    for(const chat of data.chats)if(chat.private&&!window.OpenGymPrivacy?.hasKey('roleplay:'+chat.id)){chat.locked=true;chat.voice_contact=null;chat.title=chat.public_name||t('Geschützter Chat','Protected chat');chat.preview=t('Mit PIN entsperren','Unlock with PIN');chat.memory_state='locked';}
    latest=data;
    if(data.locked&&current){screen.close();closeCurrent();thread.querySelector('.messages').replaceChildren();thread.querySelector('textarea').value='';preferences.querySelector('form').reset();memoryDialog.querySelector('pre').textContent='';memoryDialog.querySelector('.rp-memory-summary').textContent='';}
    const signature=JSON.stringify(data.chats);
    if(signature!==listSignature){
      listSignature=signature;
      q('.rp-list').innerHTML=data.chats.length?data.chats.map(chat=>`<div class="conversation-item"><button class="conversation-delete" data-rp-delete="${chat.id}" aria-label="${w('remove')}: ${b.escape(chat.title)}">${b.icon('trash')}</button><button class="conversation-row" data-rp-open="${chat.id}"><span class="avatar">${window.OpenGymChatVoice.avatar(chat.voice_contact,chat.cover_url,'◌')}</span><span class="conversation-copy"><strong translate="no">${b.escape(chat.title)}</strong><span translate="no">${b.escape(chat.preview)}</span></span><span class="rp-list-state">${stateName(chat.memory_state)}</span></button></div>`).join(''):`<div class="empty"><h3>${w('empty')}</h3></div>`;
    }
    if(!current||data.chat?.id!==current)return;
    const chat=data.chat,memory=data.memory;
    thread.querySelector('h2').textContent=chat.title;
    thread.querySelector('.avatar').innerHTML=window.OpenGymChatVoice.avatar(chat.profile.voice_contact,chat.cover_url,'◌');
    const story=data.models.providers.find(p=>p.id===chat.profile.model),context=window.OpenGymContext?.label(story?.context_size,en()?'en':'de');
    thread.querySelector('.rp-model-name').textContent=(context?context+' · ':'')+(story?.label||chat.profile.model);
    thread.querySelector('[data-rp-memory]').setAttribute('aria-label',w('memory'));
    const messages=thread.querySelector('.messages');
    const voiceJob=data.job.active&&chat.messages.some(m=>m.requests?.some(r=>r.type==='voice'&&r.job_id===data.job.id))?[data.job.id,data.job.progress,data.job.description]:null;
    const msgSignature=JSON.stringify([chat.messages,chat.reply_state,memory.compaction,data.job.preview,voiceJob]);
    if(messageSignature!==msgSignature){
      const bottom=messages.scrollHeight-messages.scrollTop-messages.clientHeight<100;
      const oldPreview=messages.querySelector('[data-rp-preview]');
      const voicePlayers=window.OpenGymChatVoice.capture(messages);
      messageSignature=msgSignature;
      messages.innerHTML=chat.messages.length?chat.messages.map(m=>{
        const view=window.OpenGymChatVoice.presentation(m);
        const text=view.text?b.formatMessage(view.text):view.voiceOnly?'':(['queued','running','streaming'].includes(m.status)?`<span class="spinner" aria-hidden="true"></span><span>${t('Antwort entsteht …','Writing a reply …')}</span>`:'');
        const live=data.job.active?data.job.preview:null;
        const requests=(m.requests||[]).map(r=>`<article class="message assistant media-message">${r.type==='voice'?window.OpenGymChatVoice.card(r,data.job):r.url?`<button class="rp-image" data-rp-image="${r.id}" aria-label="${t('Bild öffnen','Open image')}"><img src="${b.escape(r.url)}" alt="${b.escape(r.prompt)}" width="512" height="512" loading="lazy"></button>`:
          `${live&&r.job_id===data.job.id&&r.status==='running'?`<div class="rp-live-picture"><img data-rp-preview src="${b.escape(live.url)}" width="512" height="512" alt="${t('Live-Vorschau','Live preview')}"><small>${t('Schritt','Step')} ${live.step} / ${live.total}</small></div>`:''}<div class="rp-request"><span>${b.icon('image')}</span><span>${r.status==='queued'?t('Bild eingereiht','Image queued'):r.status==='running'?t('Bild wird erzeugt …','Generating image …'):stateName(r.status)}${r.error?`<small>${b.escape(r.error)}</small>`:''}</span>${r.job_id&&['queued','running'].includes(r.status)?`<button class="text-button" data-rp-cancel="${r.job_id}">${w('stop')}</button>`:''}</div>`}</article>`).join('');
        const route=!view.voiceOnly&&!m.requests?.length&&m.routing?.chat_model?`<small class="chat-model-route" translate="no">${t('Antwortmodell: ','Reply model: ')}${b.escape(m.routing.chat_model.label)}</small>`:'';
        const status=['cancelled','failed','interrupted'].includes(m.status)?stateName(m.status):m.request_error?`${t('Medienanfrage: ','Media request: ')}${m.request_error}`:'';
        const pending=view.voiceOnly&&!m.requests?.length&&!status?`<article class="message assistant media-message">${window.OpenGymChatVoice.card({status:'running'},data.job)}</article>`:'';
        return `${text?`<article class="message ${m.role==='user'?'user':'assistant'}"><div translate="no">${text}</div>${route}</article>`:''}${requests}${pending}${status?`<article class="message assistant"><small class="rp-muted">${b.escape(status)}</small></article>`:''}`;
      }).join(''):`<div class="empty"><h3 translate="no">${b.escape(chat.title)}</h3><p translate="no">${b.escape(chat.profile.scenario)}</p></div>`;
      const newPreview=messages.querySelector('[data-rp-preview]');
      if(oldPreview&&newPreview){oldPreview.src=newPreview.getAttribute('src');newPreview.replaceWith(oldPreview);}
      window.OpenGymChatVoice.restore(messages,voicePlayers);
      if(bottom)messages.scrollTop=messages.scrollHeight;
    }
    const active=['queued','running'].includes(chat.reply_state);
    thread.querySelector('[type="submit"]').disabled=active;
    thread.querySelector('[data-rp-stop]').hidden=!active;
    const status=thread.querySelector('.rp-status');
    status.textContent=active?data.job.description:memory.compaction.state==='running'?t('Erinnerungen werden komprimiert …','Compacting memory …'):'';
    status.hidden=!status.textContent;
    if(memoryDialog.open)showMemory(false);
  }
  async function refresh(){
    if(polling)return;polling=true;
    const identity=current;
    try{
      const data=await b.api('state',identity?{id:identity,client}:{});
      if(current===identity){if(data.missing&&current){screen.close();closeCurrent();}render(data);}
    }catch(error){if(visible)b.toast(error.message)}finally{polling=false}
  }
  function showMemory(openDialog=true){
    if(!latest?.memory)return;
    const memory=latest.memory;
    memoryDialog.querySelector('.rp-memory-summary').textContent=memory.summary||w('noMemory');
    memoryDialog.querySelector('.rp-memory-status').textContent=stateName(memory.compaction.state)+(memory.compaction.error?' · '+memory.compaction.error:'');
    memoryDialog.querySelector('code').textContent='outputs/plugins/roleplay/'+current+'.memory.json';
    memoryDialog.querySelector('a').href=b.download(current);
    memoryDialog.querySelector('pre').textContent=JSON.stringify(memory,null,2);
    if(openDialog){preferences.close();memoryDialog.showModal();}
  }
  window.OpenGymPlugins.register('roleplay',{
    title:'Rollenspiel',
    html:'<div class="rp-inbox card"><div class="inbox-heading"><h2 data-rp-copy="title">Rollenspiel</h2><button class="icon-button" data-rp-new aria-label="Neues Rollenspiel"></button></div><div class="rp-list"></div></div><section class="plugin-conversation" id="roleplay-thread" hidden></section>',
    mount(panel,bridge){
      ui=panel;b=bridge;thread=q('#roleplay-thread');
      q('[data-rp-new]').innerHTML=b.icon('plus');
      thread.innerHTML=`<header class="dm-header"><button class="icon-button thread-back" aria-label="${w('back')}">←</button><button class="thread-title-button" aria-haspopup="dialog"><span class="avatar">${b.icon('chat')}</span><span class="thread-heading-copy"><h2></h2><span class="rp-model-name"></span></span><span class="rp-chevron">⌄</span></button><button class="icon-button" data-rp-memory aria-label="${w('memory')}">${b.icon('memory')}</button></header><div class="messages" role="log" aria-label="${w('title')}"></div><div class="rp-status notice" role="status" hidden></div><form class="message-composer"><textarea rows="1" maxlength="4000" required placeholder="${w('message')}" aria-label="${w('message')}"></textarea><button type="submit" class="send-button" aria-label="${w('send')}">${b.icon('send')}</button><button type="button" class="stop-button" data-rp-stop hidden>${w('stop')}</button></form>`;
      preferences=document.createElement('dialog');preferences.className='sheet thread-preferences';preferences.id='roleplay-preferences';
      preferences.innerHTML=`<div class="dialog-heading"><h2></h2><button class="icon-button" type="button" data-rp-dismiss aria-label="${w('close')}">${b.icon('close')}</button></div><form class="thread-preferences-body rp-form"><label>${label('name')}<input name="title" maxlength="80" placeholder="${w('new')}"></label><label>${label('scenario')}<textarea name="scenario" required maxlength="2000" rows="4"></textarea></label><label>${label('player')}<input name="player" required maxlength="80"></label><label>${label('story')}<select name="model" required></select></label><details class="rp-models"><summary>${t('Modelle & Anfragen','Models & requests')}</summary><label>${label('instruct')}<select name="instruct_model" required></select></label><label>${label('memoryModel')}<select name="memory_model" required></select></label><label>${label('image')}<select name="image_model"></select></label><label class="rp-check"><input name="images" type="checkbox" checked>${label('images')}</label><label>${label('length')}<select name="max_tokens"><option value="512">${w('short')}</option><option value="1024">${w('normal')}</option><option value="2048">${w('long')}</option></select></label></details><p class="form-hint" data-rp-copy="note">${w('note')}</p><div class="rp-form-actions"><button class="primary" type="submit">${label('save')}</button><button class="secondary" type="button" data-rp-memory>${label('inspect')}</button></div></form>`;
      memoryDialog=document.createElement('dialog');memoryDialog.className='sheet thread-preferences';memoryDialog.id='roleplay-memory';
      const quality=document.createElement('label');quality.innerHTML=`${label('quality')}<select name="image_quality"><option value="standard" data-rp-copy="standard">${w('standard')}</option><option value="compact" data-rp-copy="compactImage">${w('compactImage')}</option><option value="draft" data-rp-copy="draftImage">${w('draftImage')}</option></select>`;
      preferences.querySelector('[name="image_model"]').closest('label').after(quality);
      preferences.querySelector('.rp-models').insertAdjacentHTML('afterend',window.OpenGymChatVoice.fields('rp'));
      memoryDialog.innerHTML=`<div class="dialog-heading"><h2>${label('memory')}</h2><button class="icon-button" data-rp-dismiss aria-label="${w('close')}">${b.icon('close')}</button></div><div class="thread-preferences-body"><p class="rp-memory-status"></p><div class="rp-memory-summary" translate="no"></div><code class="rp-memory-path" translate="no"></code><details><summary>JSON</summary><pre translate="no"></pre></details><div class="rp-form-actions"><a class="secondary" download>${label('download')}</a><button class="primary" data-rp-compact>${label('compact')}</button></div></div>`;
      const remove=document.createElement('button');remove.type='button';remove.className='danger';remove.dataset.rpDelete='';remove.innerHTML=label('remove');
      const privacy=document.createElement('button');privacy.type='button';privacy.className='secondary';privacy.dataset.rpPrivacy='';privacy.textContent=t('PIN-Schutz','PIN protection');
      preferences.querySelector('form').append(privacy);privacy.onclick=()=>{const id=formId;preferences.close();b.action(()=>window.OpenGymPrivacy.manage('roleplay:'+id))};
      preferences.querySelector('form').append(remove);remove.onclick=()=>confirmDelete(formId);
      deleteDialog=document.createElement('dialog');deleteDialog.id='roleplay-delete';deleteDialog.className='sheet confirm-dialog';
      deleteDialog.innerHTML=`<h2>${label('remove')}</h2><p></p><div class="confirm-actions"><button class="secondary" data-rp-cancel-delete>${label('cancel')}</button><button class="danger" data-rp-confirm-delete>${label('remove')}</button></div>`;
      document.body.append(preferences,memoryDialog,deleteDialog);
      deleteDialog.querySelector('[data-rp-cancel-delete]').onclick=()=>deleteDialog.close();
      deleteDialog.addEventListener('close',()=>{deleting=null;q('.rp-list').querySelectorAll('.conversation-row').forEach(row=>row.style.transform='')});
      deleteDialog.querySelector('[data-rp-confirm-delete]').onclick=()=>b.action(async()=>{
        const identity=deleting,button=deleteDialog.querySelector('[data-rp-confirm-delete]');button.disabled=true;
        try{await b.api('delete',{id:identity});if(current===identity){screen.close();closeCurrent();}deleteDialog.close();listSignature='';await refresh();b.toast(w('deleted'));}finally{button.disabled=false}
      });
      screen=b.conversation({thread,header:thread.querySelector('.dm-header'),back:thread.querySelector('.thread-back'),input:thread.querySelector('textarea'),messages:thread.querySelector('.messages'),settings:preferences,label:w('title'),onClose:closeCurrent});
      thread.querySelector('.thread-back').onclick=()=>screen.close();
      thread.querySelector('.thread-title-button').onclick=()=>edit(current);
      q('[data-rp-new]').onclick=()=>edit();
      q('.rp-list').onclick=e=>{if(Date.now()<suppressClick)return;const remove=e.target.closest('[data-rp-delete]');if(remove){confirmDelete(remove.dataset.rpDelete);return;}const row=e.target.closest('[data-rp-open]');if(row)b.action(()=>open(row.dataset.rpOpen))};
      q('.rp-list').addEventListener('pointerdown',e=>{const row=e.target.closest('[data-rp-open]');if(row&&e.pointerType!=='mouse')swipe={row,x:e.clientX,y:e.clientY,dx:0,horizontal:false};});
      q('.rp-list').addEventListener('pointermove',e=>{
        if(!swipe)return;const dx=e.clientX-swipe.x,dy=e.clientY-swipe.y;
        if(!swipe.horizontal&&Math.abs(dy)>14&&Math.abs(dy)>Math.abs(dx)){swipe=null;return;}
        if(Math.abs(dx)>14&&Math.abs(dx)>Math.abs(dy)*1.3)swipe.horizontal=true;
        if(swipe.horizontal){swipe.dx=Math.max(-110,Math.min(0,dx));swipe.row.style.transform=`translateX(${swipe.dx}px)`;}
      });
      q('.rp-list').addEventListener('pointerup',()=>{if(!swipe)return;if(swipe.horizontal)suppressClick=Date.now()+500;if(swipe.dx< -70)confirmDelete(swipe.row.dataset.rpOpen);else swipe.row.style.transform='';swipe=null;});
      q('.rp-list').addEventListener('pointercancel',()=>{if(swipe)swipe.row.style.transform='';swipe=null;});
      for(const root of [thread,preferences])root.querySelector('[data-rp-memory]').onclick=()=>showMemory();
      for(const dialog of [preferences,memoryDialog])dialog.querySelector('[data-rp-dismiss]').onclick=()=>dialog.close();
      preferences.querySelector('form').onsubmit=e=>{e.preventDefault();b.action(async()=>{
        const form=e.target,button=form.querySelector('[type="submit"]');button.disabled=true;
        const data=Object.fromEntries(new FormData(form));data.images=form.elements.images.checked;data.voice_enabled=form.elements.voice_enabled.checked;data.router_enabled=form.elements.router_enabled.checked;data.max_tokens=Number(data.max_tokens);
        try{if(formId){await b.api('update',{...data,id:formId});preferences.close();await refresh();}else{const result=await b.api('new',data);preferences.close();await open(result.id);}}finally{button.disabled=false}
      })};
      thread.querySelector('form').onsubmit=e=>{e.preventDefault();b.action(async()=>{
        const input=thread.querySelector('textarea'),message=input.value;
        await b.api('send',{id:current,message});input.value='';input.style.height='';await refresh();
      })};
      thread.querySelector('textarea').oninput=e=>{e.target.style.height='auto';e.target.style.height=Math.min(e.target.scrollHeight,132)+'px'};
      thread.querySelector('[data-rp-stop]').onclick=()=>b.action(async()=>{await b.api('stop',{job:latest.chat.reply_job});await refresh()});
      thread.querySelector('.messages').onclick=e=>{
        const voiceStop=e.target.closest('[data-voice-stop]');if(voiceStop)b.action(async()=>{await b.api('stop',{job:voiceStop.dataset.voiceStop});await refresh()});
        const cancel=e.target.closest('[data-rp-cancel]');if(cancel)b.action(async()=>{await b.api('stop',{job:cancel.dataset.rpCancel});await refresh()});
        const image=e.target.closest('[data-rp-image]');if(image){const request=latest.chat.messages.flatMap(m=>m.requests||[]).find(r=>r.id===image.dataset.rpImage);if(request)b.viewImage({...request,model:w('title')});}
      };
      memoryDialog.querySelector('[data-rp-compact]').onclick=()=>{screen.close();closeCurrent();memoryDialog.close()};
      window.addEventListener('pagehide',()=>{if(current)b.closeSignal('close',{id:current,client})});
      document.addEventListener('opengym:voice-options',()=>{listSignature='';if(latest)render(latest)});
      document.addEventListener('opengym:language',language);
      document.addEventListener('opengym:privacy-change',()=>{listSignature='';messageSignature='';refresh()});
      document.addEventListener('opengym:privacy-lock',event=>{
        if(event.detail.scope==='roleplay:'+current){screen.close();closeCurrent();thread.querySelector('.messages').replaceChildren();thread.querySelector('textarea').value='';preferences.querySelector('form').reset();memoryDialog.querySelector('pre').textContent='';memoryDialog.querySelector('.rp-memory-summary').textContent='';latest=null;}
      });
      document.addEventListener('visibilitychange',()=>{if(!document.hidden&&visible)refresh()});
      setInterval(()=>{if(visible&&!document.hidden)refresh()},1500);
      refresh();
    },
    onOpen(){visible=true;refresh()},
    onClose(){visible=false;screen?.close();closeCurrent()}
  });
})();
