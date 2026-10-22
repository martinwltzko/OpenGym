'use strict';
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = name => `<svg aria-hidden="true"><use href="#i-${name}"/></svg>`;
const tabs = [
  {id:'gallery',title:'Spaces',icon:'home',group:'spaces'},
  {id:'create',title:'Erstellen',icon:'plus',group:'image'},
  {id:'edit',title:'Bearbeiten',icon:'edit',group:'image'},
  {id:'image-plugins',title:'Plugins',icon:'grid',group:'image'},
  {id:'dms',title:'Chats',icon:'chat',group:'chat'},
  {id:'coding',title:'Coding',icon:'code',group:'chat'},
  {id:'chat-plugins',title:'Plugins',icon:'grid',group:'chat'},
  {id:'voice',title:'Voice',icon:'voice',group:'audio-group'},
  {id:'music',title:'Music',icon:'audio',group:'audio-group'},
  {id:'sound',title:'Sound',icon:'audio',group:'audio-group'},
  {id:'audio-plugins',title:'Plugins',icon:'grid',group:'audio-group'}
];
const navGroups=[{id:'spaces',title:'Spaces',icon:'home',first:'gallery'},
  {id:'image',title:'Image',icon:'image',first:'create'},
  {id:'chat',title:'Chat',icon:'chat',first:'dms'},
  {id:'audio-group',title:'Audio',icon:'audio',first:'voice'}];
const S = {tab:'gallery',state:null,items:[],page:1,pages:1,filter:'all',galleryRevision:'',chatRevision:'',resourceTime:0,editImages:[],voiceClips:[],viewer:null,layout:localStorage.getItem('opengym.layout') || 'feed',online:true,conversation:sessionStorage.getItem('opengym.conversation')||null};
const initialPluginRoute=/^#plugin-[a-z0-9-]+$/.test(location.hash)?location.hash.slice(1):null;
function showDmList(){$('#dm-list-screen').hidden=false;$('#dm-thread-screen').hidden=true;document.dispatchEvent(new CustomEvent('opengym:thread',{detail:{app:'dms',open:false}}))}
function showDmThread(){$('#dm-list-screen').hidden=true;$('#dm-thread-screen').hidden=false;if(S.state)renderChat(S.state.chat,true);document.dispatchEvent(new CustomEvent('opengym:thread',{detail:{app:'dms',open:true}}))}
function renderConversationList(chat){const items=chat.conversations||chat.choices.map(([title,id])=>({id,title,preview:'Gespräch',updated_at:0}));$('#conversation-list').innerHTML=items.length?items.map(c=>{const active=S.state.job.active&&S.state.job.kind==='chat'&&chat.active_conversation===c.id;return `<button class="conversation-row" data-conversation="${esc(c.id)}"><span class="avatar qwen-avatar">Q</span><span class="conversation-copy"><strong>${esc(c.title==='New conversation'?'Neues Gespräch':c.title)}</strong><span class="${active?'typing':''}">${esc(active?'Antwort entsteht …':c.preview.replace(/\*\*/g,''))}</span></span><time>${c.updated_at?esc(age(c.updated_at)):''}</time><span class="conversation-arrow">›</span></button>`}).join(''):'<div class="empty"><h3>Keine Gespräche</h3><p>Starte oben rechts einen neuen Chat.</p></div>'}
$('#chat-back').onclick=showDmList;
$('#conversation-list').onclick=e=>{const row=e.target.closest('[data-conversation]');if(row)action(async()=>{S.conversation=row.dataset.conversation;sessionStorage.setItem('opengym.conversation',S.conversation);S.chatRevision='';await poll(true);showDmThread()})};
$('#new-chat-list').onclick=()=>action(async()=>{const created=await api('chat/new',{});S.conversation=created.current;sessionStorage.setItem('opengym.conversation',S.conversation);S.chatRevision='';await poll(true);showDmThread();$('#chat-input').focus()});
let toastTimer, polling=false, galleryLoading=false, voiceLoading=false, stateKey='';
function renderVoicePreview(){const url=(S.previews||{})[$('#voice-speaker').value];const audio=$('#voice-preview-audio');audio.hidden=!url;if(url&&audio.getAttribute('src')!==url)audio.src=url;$('#prepare-previews').hidden=!!url;$('#voice-preview-label').textContent=url?`So klingt ${$('#voice-speaker').value}`:'Gespeicherte Hörproben werden einmalig für jede Stimme erzeugt.';const profile=(S.profiles||[]).find(p=>p.id===$('#voice-profile').value);const reference=$('#voice-profile-audio');reference.hidden=!profile;if(profile&&reference.getAttribute('src')!==profile.preview_url)reference.src=profile.preview_url}
async function uploadVoiceReference(){if(S.recordingVoice)throw new Error('Bitte die Aufnahme zuerst stoppen.');const f=S.voiceRecording||$('#voice-reference').files[0];if(!f)throw new Error('Bitte eine Aufnahme verwenden oder eine Audiodatei auswählen.');const key=f.name+f.size+f.lastModified;if(S.referenceKey===key)return S.referenceToken;const form=new FormData();form.append('file',f);S.referenceToken=(await api('voice/reference',form)).reference;S.referenceKey=key;return S.referenceToken}
$('#voice-speaker').onchange=renderVoicePreview;
$('#voice-profile').onchange=updateVoiceMode;
$('#prepare-previews').onclick=()=>action(async()=>{await api('voice/prepare-previews',{});toast('Hörproben werden erzeugt und lokal gespeichert.');await poll(true);openQueue()});
$('#save-voice-profile').onclick=()=>action(async()=>{
  if(S.savingVoice)return;
  S.savingVoice=true;
  $('#save-voice-profile').disabled=true;
  try {
    const name=$('#voice-profile-name').value.trim(),transcript=$('#voice-transcript').value.trim();
    if(!name||!transcript)throw new Error('Bitte Profilname und gesprochenen Referenztext ergänzen.');
    const reference=await uploadVoiceReference();
    let avatar=null;
    const photo=$('#voice-new-profile-photo')?.files[0];
    if(photo){const data=new FormData();data.append('files',photo);avatar=(await api('upload',data)).images[0].source;}
    const profile=await api('voice/profiles',{name,transcript,reference,avatar,profile:$('#voice-save-target')?.value||null});
    S.savedProfile=profile.id;
    await loadVoice();
    $('#voice-profile').value=profile.id;
    updateVoiceMode();
    toast('Stimmenprofil gespeichert. Die eigene Hörprobe wird jetzt erzeugt.');
    await poll(true);
    openQueue();
    return profile;
  }finally{S.savingVoice=false;if(S.state)renderJob(S.state.job);}
});
function toast(text){$('#toast').textContent=text;$('#toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').hidden=true,4500)}
async function api(path,data,method){const options={cache:'no-store'};if(data!==undefined){options.method=method||'POST';if(data instanceof FormData)options.body=data;else{options.headers={'Content-Type':'application/json'};options.body=JSON.stringify(data)}}const response=await fetch('/api/'+path,options);let result;try{result=await response.json()}catch{throw new Error('OpenGym startet gerade. Bitte einen Moment warten.')}if(!response.ok)throw new Error(typeof result.detail==='string'?result.detail:'Die Anfrage konnte nicht ausgeführt werden.');return result}
async function action(fn){try{return await fn()}catch(e){toast(e.message);return null}}
function setTab(id){
  if(id==='audio')id='sound';if(id==='spaces')id='gallery';
  const group=navGroups.find(g=>g.id===id);
  if(group)id=S.groupRoutes?.[group.id]||group.first;
  if(!tabs.some(t=>t.id===id))id='gallery';
  const changed=S.tab!==id;S.tab=id;
  const tab=tabs.find(t=>t.id===id);
  S.groupRoutes={...S.groupRoutes,[tab.group]:id};
  const panel=['music','sound'].includes(id)?'audio':id;
  document.querySelectorAll('.panel').forEach(p=>p.hidden=p.id!=='panel-'+panel);
  document.querySelectorAll('[data-nav]').forEach(b=>{
    const active=b.dataset.nav===id||b.dataset.nav===tab.group||b.dataset.nav===tab.navigationId;
    b.classList.toggle('active',active);b.setAttribute('aria-current',active?'page':'false');
  });
  $('#page-title').textContent=tab.title;
  const secondary=$('#section-tabs');
  secondary.hidden=tab.group==='spaces';
  secondary.innerHTML=tabs.filter(t=>t.group===tab.group&&!t.hiddenInNavigation).map(t=>`<a href="#${t.id}" data-nav="${t.id}" class="section-tab ${t.id===id||t.id===tab.navigationId?'active':''}" ${t.id===id||t.id===tab.navigationId?'aria-current="page"':''}>${esc(t.title)}</a>`).join('');
  history.replaceState(null,'','#'+id);
  if(changed)window.scrollTo({top:0,behavior:'instant'});
  if(id==='gallery')loadGallery();if(id==='voice')loadVoice();if(id==='dms'&&S.state)renderChat(S.state.chat,true);
  document.dispatchEvent(new CustomEvent('opengym:tab',{detail:id}));
}
function renderNavigation(){$('#desktop-nav').innerHTML=navGroups.map(g=>g.id==='spaces'?`<a class="nav-link spaces-link" href="#gallery" data-nav="gallery">${icon('home')}<span>Spaces</span></a>`:`<div class="nav-section"><div class="nav-section-label">${icon(g.icon)}<span>${g.title}</span></div>${tabs.filter(t=>t.group===g.id&&!t.hiddenInNavigation).map(t=>`<a class="nav-link nav-child" href="#${t.id}" data-nav="${t.id}"><span>${esc(t.title)}</span></a>`).join('')}</div>`).join('')}
renderNavigation();
$('#mobile-nav').innerHTML=navGroups.map(g=>`<a class="nav-link" href="#${g.first}" data-nav="${g.id}" aria-label="${g.title}">${icon(g.icon)}<span>${g.title}</span></a>`).join('');
document.addEventListener('click',e=>{const nav=e.target.closest('[data-nav],[data-tab]');if(nav){e.preventDefault();setTab(nav.dataset.nav||nav.dataset.tab)}const close=e.target.closest('[data-close]');if(close)$('#'+close.dataset.close).close()});
for(const d of document.querySelectorAll('dialog'))d.addEventListener('click',e=>{if(e.target===d){const r=d.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)d.close()}});
function openQueue(){renderQueue();if(!$('#queue-dialog').open)$('#queue-dialog').showModal()}
$('#queue-toggle').onclick=openQueue;$('#sidebar-queue').onclick=openQueue;$('#activity-open').onclick=openQueue;
$('#resources-toggle').onclick=()=>{$('#resource-dialog').showModal();if(S.state)renderResources(S.state.resources,true)};
for(const id of ['#release-desktop','#release-mobile'])$(id).onclick=()=>{galleryConfirm('Speicher freigeben?','Geladene Modelle werden entladen und bei der nächsten Anfrage erneut geladen.','Freigeben',async()=>{await api('release',{});toast('Alle Modellprozesse wurden freigegeben.');await poll()});$('#gallery-action-confirm').className='primary'};
function date(value){return new Date(value*1000).toLocaleString(window.OpenGymI18n?.locale||'de-DE',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})}
function age(value){const minutes=Math.floor((Date.now()/1000-value)/60);if(minutes<1)return'gerade eben';if(minutes<60)return`vor ${minutes} Min.`;if(minutes<1440)return`vor ${Math.floor(minutes/60)} Std.`;return date(value)}
async function loadGallery(force=false){if(galleryLoading)return;galleryLoading=true;try{const data=await api(`gallery?page=${S.page}&model=${encodeURIComponent(S.filter)}`);S.page=data.page;S.pages=data.pages;S.galleryTotal=data.total;if(force||S.galleryRevision!==data.revision+S.page+S.filter){S.galleryRevision=data.revision+S.page+S.filter;S.items=data.items;renderGallery(data.total)}}catch(e){if(S.online)toast(e.message)}finally{galleryLoading=false}}
function renderGallery(total){$('#gallery').className='feed'+(S.layout==='grid'?' grid':'');$('#layout-toggle').innerHTML=icon(S.layout==='grid'?'feed':'grid');$('#layout-toggle').setAttribute('aria-label',S.layout==='grid'?'Zur Feedansicht wechseln':'Zur Rasteransicht wechseln');$('#gallery').innerHTML=S.items.length?S.items.map((p,index)=>`<article class="post"><div class="post-heading"><span class="avatar ${p.model==='MOSS'?'':'qwen-avatar'}">${p.model==='MOSS'?'M':'Q'}</span><div class="post-identity"><strong>${esc(p.model)}</strong><span>${esc(age(p.created_at))} · Auf deinem PC erstellt</span></div><button class="icon-button" data-view="${index}" aria-label="Bild vergrößern">${icon('image')}</button></div><button class="post-image" data-view="${index}" aria-label="Bild in voller Größe ansehen"><img src="${esc(p.url)}" alt="${esc(p.prompt||'Generiertes Bild mit '+p.model)}" loading="lazy" decoding="async"></button><div class="post-actions"><button class="edit-action" data-edit="${index}">${icon('edit')}<span>Bearbeiten</span></button><a class="icon-button download" href="${esc(p.url)}?download=true" download aria-label="Bild herunterladen">${icon('download')}</a><a class="icon-button" href="${esc(p.meta_url)}?download=true" download aria-label="Metadaten herunterladen">${icon('info')}</a></div><div class="post-caption"><p><strong>${esc(p.model)}</strong>${esc(p.prompt||'Ein neues Bild aus deinem Studio.')}</p><div class="post-meta">${p.width&&p.height?`${p.width} × ${p.height} · `:''}${esc(date(p.created_at))}</div></div></article>`).join(''):`<div class="empty">${icon('image')}<h3>Noch keine Bilder</h3><p>Erstellte Bilder werden hier angezeigt.</p><button class="primary" data-tab="create">Dein erstes Bild erstellen</button></div>`;$('#gallery-pagination').innerHTML=total?`<button id="gallery-prev" ${S.page===1?'disabled':''}>← Neuere</button><span>${S.page} / ${S.pages} · ${total} Bilder</span><button id="gallery-next" ${S.page===S.pages?'disabled':''}>Ältere →</button>`:'';if($('#gallery-prev'))$('#gallery-prev').onclick=()=>{S.page--;loadGallery(true);window.scrollTo({top:0,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})};if($('#gallery-next'))$('#gallery-next').onclick=()=>{S.page++;loadGallery(true);window.scrollTo({top:0,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})}}
$('#gallery').onclick=e=>{const edit=e.target.closest('[data-edit]'),view=e.target.closest('[data-view]');if(edit)useForEdit(S.items[+edit.dataset.edit]);else if(view)showImage(S.items[+view.dataset.view])};
$('#layout-toggle').onclick=()=>{S.layout=S.layout==='grid'?'feed':'grid';localStorage.setItem('opengym.layout',S.layout);renderGallery(+(S.galleryTotal||S.items.length))};
$('#gallery-filters').onclick=e=>{const b=e.target.closest('[data-filter]');if(!b)return;S.filter=b.dataset.filter;S.page=1;$('#gallery-filters').querySelectorAll('button').forEach(x=>x.classList.toggle('selected',x===b));loadGallery(true)};
function showImage(p){window.OpenGymImageViewer?.open(p)}
function useForEdit(p){S.editImages=[{source:p.source,url:p.url,name:p.model||'Galeriebild'}];renderEditImages();setTab('edit');toast('Bild in die Bearbeitung übernommen.')}
function renderEditImages(){$('#edit-images').innerHTML=S.editImages.map((p,i)=>`<div class="reference-item"><img src="${esc(p.url)}" alt="${i===0?'Hauptbild':'Referenzbild'}"><button type="button" class="icon-button" data-remove-reference="${i}" aria-label="Referenz ${i+1} entfernen">${icon('close')}</button><span>${i===0?'Hauptbild':`Referenz ${i+1}`}</span></div>`).join('')}
$('#edit-images').onclick=e=>{const b=e.target.closest('[data-remove-reference]');if(b){S.editImages.splice(+b.dataset.removeReference,1);renderEditImages()}};
$('#edit-upload').onchange=()=>action(async()=>{const files=[...$('#edit-upload').files];if(!files.length)return;if(files.length+S.editImages.length>10)throw new Error('Du kannst höchstens zehn Bilder verwenden.');const data=new FormData();files.forEach(f=>data.append('files',f));$('#edit-submit').disabled=true;try{const result=await api('upload',data);S.editImages.push(...result.images);renderEditImages();toast(`${result.images.length} Bild(er) bereit.`)}finally{$('#edit-upload').value='';$('#edit-submit').disabled=false}});
function submitted(result){if(result?.submission)toast(`Auftrag eingereiht · Position ${result.submission.position}.`);else toast('Dein Auftrag ist gestartet.');poll();openQueue()}
$('#create-form').onsubmit=e=>{e.preventDefault();action(async()=>{const button=$('#create-submit');button.disabled=true;try{submitted(await api('generate',{prompt:$('#create-prompt').value,size:$('#create-size').value,ratio:$('#create-ratio').value,steps:+$('#create-steps').value,cfg:+$('#create-cfg').value,seed:+$('#create-seed').value,randomize:$('#create-random').checked,count:+$('#create-count').value,negative:$('#create-negative').value}))}finally{button.disabled=false}})};
$('#edit-form').onsubmit=e=>{e.preventDefault();action(async()=>{if(!S.editImages.length)throw new Error('Bitte zuerst ein Bild auswählen.');const button=$('#edit-submit');button.disabled=true;try{submitted(await api('edit',{images:S.editImages.map(p=>p.source),prompt:$('#edit-prompt').value,size:$('#edit-size').value,steps:+$('#edit-steps').value,seed:+$('#edit-seed').value,randomize:$('#edit-random').checked}))}finally{button.disabled=false}})};
document.querySelector('.suggestions').onclick=e=>{const b=e.target.closest('[data-prompt]');if(b){$('#create-prompt').value=b.dataset.prompt;$('#create-prompt').focus()}};
function renderJob(job){document.body.classList.toggle("job-active",job.active);const count=(job.queue||[]).length;$('#queue-badge').textContent=count+(job.active?1:0);$('#queue-badge').hidden=!count&&!job.active;$('#create-submit span').textContent=job.active?'Bild zur Warteschlange hinzufügen':'Bild erstellen';$('#edit-submit span').textContent=job.active?'Bearbeitung einreihen':'Bild bearbeiten';const pct=Math.round(job.progress*100);const title=job.active?(job.phase==='cancelling'?'Wird gestoppt …':job.kind==='chat'?'Antwort entsteht …':job.kind==='memory'?'Erinnerungen werden komprimiert …':job.kind==='sound'?'Audio entsteht …':job.kind==='audio'?'Stimme entsteht …':job.kind==='coding'?'OpenCode arbeitet …':'Bildgenerierung'):job.phase==='failed'?'Auftrag fehlgeschlagen':'Bereit';const memory=job.active?'Modelle arbeiten':job.memory_released?(S.state?.orchestration?.loaded?'Hilfsmodell bereit':'Modelle freigegeben'):`Speicher wird nach 60 s freigegeben`;$('#chat-loading').hidden=!(job.active&&job.kind==='chat'&&S.state.chat.active_conversation===S.state.chat.current&&/Loading chat model|Lade.*Modell/i.test(job.description));$('#studio-status').innerHTML=`<div class="studio-status-title">${esc(title)}</div><p class="studio-status-detail">${esc(job.active||job.phase==='failed'?job.description:'Kein aktiver Auftrag.')}</p>${job.active?`<div class="progress"><span style="width:${pct}%"></span></div>`:''}<div class="memory-status">${icon('memory')}${esc(memory)}</div>`;$('#activity-bar').hidden=!job.active;$('#activity-label').textContent=job.description;$('#activity-percent').textContent=job.kind==='image'?pct+'%':Math.floor(job.elapsed_seconds)+' s';$('#activity-progress').style.width=(job.kind==='image'?pct:Math.min(95,job.progress*100))+'%';if($('#queue-dialog').open)renderQueue();const busy=job.active;$('#new-chat').disabled=false;$('#new-chat-list').disabled=false;$('#chat-conversation').disabled=false;$('#chat-send').disabled=busy||!S.state.chat.installed;$('#chat-stop').hidden=!(busy&&job.kind==='chat');$('#voice-submit').disabled=busy||voiceLoading||!!S.recordingVoice;$('#prepare-previews').disabled=busy;$('#save-voice-profile').disabled=busy||!!S.recordingVoice||!!S.savingVoice;for(const id of ['#release-desktop','#release-mobile'])$(id).disabled=busy}
function renderQueue(){
  if(!S.state)return;
  const job=S.state.job,queue=job.queue||[];
  const oldImage=$('#queue-live-image');
  const imageJob=job.kind==='image';
  const result=job.results?.[job.model];
  const finalImage=!job.active&&job.phase==='completed'&&imageJob?result?.images?.at(-1):null;
  const preview=job.preview;
  const imageUrl=finalImage||preview?.url;
  const picture=imageJob&&(job.active||imageUrl)?`<div class="queue-live-preview"><div id="queue-preview-slot">${imageUrl?'':'<div class="queue-preview-waiting"><span class="spinner"></span><span>Vorschau erscheint nach dem ersten Schritt.</span></div>'}</div><div class="queue-preview-caption"><strong>${finalImage?'Fertiges Bild':'Live-Vorschau'}</strong><span>${preview&&!finalImage?`Schritt ${preview.step} / ${preview.total}`:''}</span></div></div>`:'';
  const active=job.active?`<div class="queue-active"><span class="kicker">AKTUELL</span><h3>${esc(job.model)}</h3><p>${esc(window.OpenGymI18n?.t(job.description,true)||job.description)}</p><div class="progress"><span style="width:${Math.round(job.progress*100)}%"></span></div>${picture}<button class="danger" data-cancel="${esc(job.id)}" ${job.phase==='cancelling'?'disabled':''}>${job.phase==='cancelling'?'Wird gestoppt …':'Aktuellen Auftrag stoppen'}</button></div>`:`<p class="studio-status-detail">${esc(job.phase==='failed'?job.description:'Kein aktiver Auftrag.')}</p>${picture}${finalImage?'<div class="queue-final-actions"><button class="secondary" data-tab="gallery" data-close="queue-dialog">Galerie öffnen</button></div>':''}`;
    $('#queue-content').innerHTML=active+(queue.length?queue.map((q,index)=>`<div class="queue-item"><span class="queue-number">${index+1}</span><div class="queue-details"><strong>${esc(q.model)}</strong><p>${esc(q.prompt)}</p></div><button class="icon-button" data-cancel="${esc(q.id)}" aria-label="Auftrag ${index+1} aus der Warteschlange entfernen">${icon('close')}</button></div>`).join(''):'<div class="empty"><h3>Warteschlange leer</h3></div>')+(!job.active&&job.id?`<button class="secondary wide queue-clear" data-clear-completed="${esc(job.id)}">Erledigte leeren</button>`:'');
  if(imageUrl){
    const image=oldImage||document.createElement('img');
    image.id='queue-live-image';image.alt=finalImage?'Fertiges generiertes Bild':'Live-Vorschau der laufenden Bildgenerierung';
    if(image.getAttribute('src')!==imageUrl)image.src=imageUrl;
    $('#queue-preview-slot').replaceChildren(image);
  }
}
  $('#queue-content').onclick=e=>{const clear=e.target.closest('[data-clear-completed]');if(clear){action(async()=>{clear.disabled=true;await api('queue/clear',{id:clear.dataset.clearCompleted});await poll(true)});return}const b=e.target.closest('[data-cancel]');if(b)action(async()=>{b.disabled=true;await api('cancel',{id:b.dataset.cancel});await poll()})};
function renderChat(chat,force=false){renderConversationList(chat);if(!force&&S.chatRevision===(chat.conversation_revision||chat.revision))return;S.chatRevision=chat.conversation_revision||chat.revision;const messages=$('#chat-messages');const atEnd=messages.scrollHeight-messages.scrollTop-messages.clientHeight<90;messages.innerHTML=chat.messages.length?chat.messages.map((m,i)=>{const view=OpenGymChatVoice.presentation(m);return `<div class="chat-turn">${view.text?`<div class="message ${m.role==='user'?'user':'assistant'}">${formatMessage(view.text)}${m.role==='assistant'&&!m.requests?.length&&!m.voice_only&&!S.state.job.active?`<button class="speak-message" data-speak="${i}">Als Sprache ↗</button>`:''}</div>`:''}</div>`}).join(''):`<div class="empty">${icon('chat')}<h3>Neues Gespräch</h3><p>Nachricht schreiben.</p></div>`;if(atEnd||force)messages.scrollTop=messages.scrollHeight;$('#chat-conversation').innerHTML=chat.choices.map(([name,id])=>`<option value="${esc(id)}" ${id===chat.current?'selected':''}>${esc(name==='New conversation'?'Neues Gespräch':name)}</option>`).join('');$('#chat-detail').textContent=chat.detail;$('#chat-export').hidden=!chat.export_file;if(chat.export_file)$('#chat-export').href=chat.export_file+(chat.export_file.includes('?')?'&':'?')+'download=true'}
function formatMessage(value){return esc(value).replace(/```(?:[^\n]*)\n([\s\S]*?)```/g,'<pre><code>$1</code></pre>').replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>')}
$('#new-chat').onclick=()=>action(async()=>{const created=await api('chat/new',{});S.conversation=created.current;sessionStorage.setItem('opengym.conversation',S.conversation);S.chatRevision='';await poll(true);showDmThread();$('#chat-input').focus()});
$('#chat-conversation').onchange=()=>action(async()=>{S.conversation=$('#chat-conversation').value;sessionStorage.setItem('opengym.conversation',S.conversation);S.chatRevision='';await poll()});
$('#chat-form').onsubmit=e=>{e.preventDefault();action(async()=>{const input=$('#chat-input'),text=input.value.trim();if(!text)return;$('#chat-send').disabled=true;await api('chat/send',{message:text,conversation:S.state.chat.current,max_tokens:+$('#chat-length').value,temperature:+$('#chat-temperature').value});input.value='';input.style.height='auto';await poll(true);$('#chat-messages').scrollTop=$('#chat-messages').scrollHeight})};
$('#chat-input').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!$('#chat-send').disabled)$('#chat-form').requestSubmit()}};
$('#chat-input').oninput=e=>{e.target.style.height='auto';e.target.style.height=Math.min(130,e.target.scrollHeight)+'px'};
$('#chat-stop').onclick=()=>action(async()=>{await api('cancel',{id:S.state.job.id});await poll()});
$('#chat-messages').onclick=e=>{const b=e.target.closest('[data-speak]');if(b){const text=S.state.chat.messages[+b.dataset.speak].content.replace(/\*\*/g,'');$('#voice-text').value=text.slice(0,1200);setTab('voice');if(text.length>1200)toast('Die ersten 1.200 Zeichen wurden für die Sprachausgabe übernommen.')}};
function gb(bytes){return(bytes/1024**3).toFixed(1)}
function renderResources(data,force=false){if(!data||(!force&&S.resourceTime===data.sampled_at))return;S.resourceTime=data.sampled_at;const gpu=data.gpu;const meter=(name,pct,detail)=>`<div class="resource-row"><div class="resource-heading"><span>${name}</span><strong>${esc(detail)}</strong></div><div class="meter"><span style="width:${Math.min(100,Math.max(0,pct||0))}%"></span></div></div>`;const html=`<h3>Ressourcenmonitor</h3>${meter('CPU',data.cpu_percent,Math.round(data.cpu_percent)+' %')}${meter('RAM',data.ram_percent,gb(data.ram_used)+' / '+gb(data.ram_total)+' GB')}${gpu?meter('GPU',gpu.percent,Math.round(gpu.percent||0)+' %')+meter('VRAM',gpu.used_mb/gpu.total_mb*100,(gpu.used_mb/1024).toFixed(1)+' / '+(gpu.total_mb/1024).toFixed(1)+' GB'):`<p class="studio-status-detail">GPU-Werte momentan nicht verfügbar.</p>`}<p class="resource-foot">${gpu?esc(gpu.name)+(gpu.temperature?' · '+gpu.temperature+' °C':'')+'<br>':''}Gesamter PC · aktualisiert alle 2 Sekunden</p>`;$('#desktop-resources').innerHTML=html;$('#mobile-resources').innerHTML=html}
function updateVoiceMode(){const mode=$('#voice-mode').value;const profile=!!$('#voice-profile').value;$('#voice-clone-new').hidden=profile;$('#voice-preset-preview').hidden=mode!=='preset';renderVoicePreview();$('#voice-speaker-field').hidden=mode!=='preset';$('#voice-direction-field').hidden=mode==='clone';$('#voice-clone-fields').hidden=mode!=='clone';$('#voice-direction').required=mode==='design';$('#voice-reference').required=mode==='clone'&&!profile&&!S.voiceRecording;$('#voice-transcript').required=mode==='clone'&&!profile}
$('#voice-mode').onchange=updateVoiceMode;
async function loadVoice(){try{const data=await api('voice/clips');S.previews=data.previews||{};S.profiles=data.profiles||[];const selected=$('#voice-profile').value||S.savedProfile||'';$('#voice-profile').innerHTML='<option value="">Neue Stimme aus Aufnahme</option>'+S.profiles.map(p=>`<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('');$('#voice-profile').value=selected;S.savedProfile=null;renderVoicePreview();const signature=JSON.stringify(data);if(S.voiceRevision===signature)return;S.voiceRevision=signature;$('#voice-clips').innerHTML=data.items.map(c=>`<div class="card voice-clip"><strong>${esc(c.speaker||'Eigene Stimme')} · ${esc(c.duration)} s</strong><p>${esc(c.text)}</p><audio controls preload="none" src="${esc(c.url)}"></audio><a href="${esc(c.url)}?download=true" download>WAV herunterladen ↗</a></div>`).join('')}catch(e){if(S.tab==='voice')toast(e.message)}}
$('#voice-form').onsubmit=e=>{e.preventDefault();action(async()=>{voiceLoading=true;$('#voice-submit').disabled=true;try{let reference=null;if($('#voice-mode').value==='clone'&&!$('#voice-profile').value)reference=await uploadVoiceReference();await api('voice/generate',{mode:$('#voice-mode').value,text:$('#voice-text').value,language:$('#voice-language').value,speaker:$('#voice-speaker').value,instruct:$('#voice-direction').value,reference,profile:$('#voice-profile').value,reference_text:$('#voice-transcript').value});toast('Deine Sprachausgabe wird erzeugt.');await poll(true);openQueue()}finally{voiceLoading=false;$('#voice-submit').disabled=!!S.state?.job.active}})};
async function poll(force=false){if(polling){if(force){await new Promise(r=>setTimeout(r,40));return poll(true)}return;}polling=true;try{const requestedConversation=S.conversation;const data=await api('state'+(S.conversation?'?conversation='+encodeURIComponent(S.conversation):''));if(requestedConversation&&S.conversation!==requestedConversation)return;S.conversation=data.chat.current;const wasActive=S.state?.job.active;S.state=data;S.online=true;$('#chat-model-label').textContent=data.model_label+' · lokal';$('#chat-download').hidden=data.chat.installed;$('#chat-download').textContent=data.chat.download_status.replace(/\*\*/g,'');renderChat(data.chat);renderJob(data.job);renderResources(data.resources);if(wasActive&&!data.job.active){S.chatRevision='';loadGallery(true);if(S.tab==='voice')loadVoice()}if(!data.job.active&&data.chat.messages.length&&data.chat.revision===S.chatRevision&&stateKey!==data.job.id+data.job.phase){S.chatRevision='';renderChat(data.chat)}stateKey=data.job.id+data.job.phase}catch(e){if(S.online){S.online=false;toast('Verbindung zum Studio wird wiederhergestellt …')}$('#studio-status').innerHTML='<p class="studio-status-detail">OpenGym ist gerade nicht erreichbar. Die Seite verbindet sich automatisch neu.</p>'}finally{polling=false}}
window.addEventListener('hashchange',()=>setTab(location.hash.slice(1)));
document.querySelectorAll('[data-nav="dms"],[data-tab="dms"]').forEach(b=>b.addEventListener('click',showDmList));
document.addEventListener('visibilitychange',()=>{if(!document.hidden){poll();if(S.tab==='gallery')loadGallery(true)}});
setTab(location.hash.slice(1)||'gallery');updateVoiceMode();poll();setInterval(poll,900);setInterval(()=>{if(S.tab==='gallery')loadGallery();if(S.tab==='voice')loadVoice()},5000);
