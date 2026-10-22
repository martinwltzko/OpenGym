/* Conversation actions and horizontal touch gestures. Message contents stay server-owned. */
const inboxActions = document.createElement('div');
inboxActions.className = 'inbox-actions';
$('#new-chat-list').before(inboxActions);
inboxActions.append($('#new-chat-list'));
const temporaryButton = document.createElement('button');
temporaryButton.className = 'secondary compact';
temporaryButton.id = 'new-temporary-chat';
temporaryButton.textContent = 'Temporär';
temporaryButton.title = 'Chat ohne gespeicherten Verlauf';
inboxActions.prepend(temporaryButton);

const threadDelete = document.createElement('button');
threadDelete.className = 'icon-button';
threadDelete.id = 'delete-current-chat';
threadDelete.setAttribute('aria-label', 'Gespräch löschen');
threadDelete.innerHTML = icon('trash');
$('#new-chat').before(threadDelete);
const temporaryNotice = document.createElement('div');
temporaryNotice.id = 'chat-temporary';
temporaryNotice.className = 'temporary-notice';
temporaryNotice.hidden = true;
temporaryNotice.textContent = 'Temporär · Verlauf wird beim Beenden von OpenGym verworfen.';
$('#chat-loading').before(temporaryNotice);

const deleteDialog = document.createElement('dialog');
deleteDialog.id = 'delete-chat-dialog';
deleteDialog.className = 'sheet confirm-dialog';
deleteDialog.setAttribute('aria-labelledby', 'delete-chat-title');
deleteDialog.innerHTML = '<h2 id="delete-chat-title">Gespräch löschen?</h2><p id="delete-chat-description"></p><div class="confirm-actions"><button class="secondary" id="delete-chat-cancel">Abbrechen</button><button class="danger" id="delete-chat-confirm">Löschen</button></div>';
document.body.append(deleteDialog);
let deletingChat = null, conversationSignature = '', swipe = null, suppressChatClick = 0;

async function createConversation(temporary = false) {
  const created = await api('chat/new', {temporary});
  S.conversation = created.current;
  sessionStorage.setItem('opengym.conversation', S.conversation);
  S.chatRevision = '';
  await poll(true);
  showDmThread();
  $('#chat-input').focus();
}
$('#new-chat').onclick = $('#new-chat-list').onclick = () => action(() => createConversation());
temporaryButton.onclick = () => action(() => createConversation(true));
document.addEventListener('opengym:tab',event=>{if(event.detail==='dms')showDmList()});

renderConversationList = function(chat) {
  const signature = JSON.stringify([chat.conversations, S.state.job.active, chat.active_conversation]);
  if (signature === conversationSignature) return;
  conversationSignature = signature;
  const items = chat.conversations || [];
  $('#conversation-list').innerHTML = items.length ? items.map(c => {
    const active = S.state.job.active && S.state.job.kind === 'chat' && chat.active_conversation === c.id;
    return `<div class="conversation-item" data-chat-id="${esc(c.id)}"><button class="conversation-delete" data-delete-chat="${esc(c.id)}" aria-label="Gespräch löschen: ${esc(c.title)}">${icon('trash')}</button><button class="conversation-row" data-conversation="${esc(c.id)}"><span class="avatar qwen-avatar">${OpenGymChatVoice.avatar(c.voice_contact,c.cover_url,c.temporary?'◌':'Q')}</span><span class="conversation-copy"><strong translate="no">${esc(c.title === 'New conversation' ? 'Neues Gespräch' : c.title)}</strong><span class="${active ? 'typing' : ''}">${c.temporary ? '<b class="temporary-badge">Temporär</b> · ' : ''}${esc(active ? 'Qwen schreibt …' : c.preview.replace(/\*\*/g, ''))}</span></span><time>${c.updated_at ? esc(age(c.updated_at)) : ''}</time></button></div>`;
  }).join('') : '<div class="empty"><h3>Keine Gespräche</h3></div>';
};
const baseRenderChat = renderChat;
const chatRequestSettings=document.createElement('div');
chatRequestSettings.className='chat-request-settings';
chatRequestSettings.innerHTML=`<label class="chat-request-check"><input type="checkbox" id="chat-requests-enabled">Bildanfragen erlauben</label><label>Instruct-Modell<select id="chat-instruct-model"></select></label><label>Bildmodell<select id="chat-image-model"></select></label><label>Bildqualität<select id="chat-image-quality"><option value="standard">Standard · 1024 px · 50 Schritte</option><option value="compact">Kompakt · 768 px · 50 Schritte</option><option value="draft">Entwurf · 512 px · 20 Schritte</option></select></label><p class="form-hint">Nur auf ausdrücklichen Bildwunsch. Pro Gespräch gespeichert; in temporären Chats deaktiviert.</p><button type="button" class="secondary" id="chat-requests-save">Anfragen speichern</button>`;
chatRequestSettings.querySelector('#chat-requests-save').insertAdjacentHTML('beforebegin',OpenGymChatVoice.fields('chat'));
$('#dm-thread-screen .chat-settings').append(chatRequestSettings);
let chatRequestsSignature='',chatRequestsSaving=false,chatRequestsDirty=false,chatRequestsIdentity=null;
let chatRequestsTimer=null,chatRequestsPending=null,chatRequestsVersion=0;
const chatRequestStatus=document.createElement('p');chatRequestStatus.className='form-hint';chatRequestStatus.setAttribute('role','status');chatRequestSettings.append(chatRequestStatus);
const requestCopy=(de,en)=>document.documentElement?.lang==='en'?en:de;
chatRequestSettings.addEventListener('change',()=>{
  chatRequestsDirty=true;chatRequestsVersion++;
  chatRequestStatus.textContent=requestCopy('Änderungen werden gespeichert …','Saving changes …');
  clearTimeout(chatRequestsTimer);chatRequestsTimer=setTimeout(()=>action(()=>saveChatRequests()),450);
});
function chatRequestData(){return {conversation:chatRequestsIdentity,enabled:$('#chat-requests-enabled').checked,
  instruct_model:$('#chat-instruct-model').value,image_model:$('#chat-image-model').value,image_quality:$('#chat-image-quality').value,
  voice_enabled:$('#chat-voice-enabled').checked,voice_contact:$('#chat-voice-contact').value,voice_model:$('#chat-voice-model').value,router_enabled:$('#chat-router-enabled').checked,router_model:$('#chat-router-model').value};}
async function saveChatRequests(){
  clearTimeout(chatRequestsTimer);
  if(chatRequestsPending){await chatRequestsPending;if(chatRequestsDirty)return saveChatRequests();return;}
  if(!chatRequestsDirty)return;
  const data=chatRequestData(),version=chatRequestsVersion;
  if(data.conversation!==S.state.chat.current)throw Error(requestCopy('Bitte die Chat-Einstellungen erneut öffnen.','Please reopen chat settings.'));
  chatRequestsSaving=true;$('#chat-requests-save').disabled=true;
  chatRequestsPending=(async()=>{
    let saved=false;
    try{
      const result=await api('chat/requests',data);saved=true;
      if(chatRequestsIdentity===data.conversation){
        if(version===chatRequestsVersion)chatRequestsDirty=false;
        if(result?.requests_profile&&S.state.chat.current===data.conversation)S.state.chat.requests_profile=result.requests_profile;
        chatRequestsSignature='';chatRequestStatus.textContent=requestCopy('Gespeichert.','Saved.');
      }
      await poll(true);
    }catch(error){chatRequestStatus.textContent=requestCopy('Nicht gespeichert: ','Not saved: ')+error.message;throw error;}
    finally{
      chatRequestsPending=null;chatRequestsSaving=false;$('#chat-requests-save').disabled=false;
      if(S.state?.chat)renderChatRequests(S.state.chat);
      if(saved&&chatRequestsDirty)chatRequestsTimer=setTimeout(()=>action(()=>saveChatRequests()),450);
    }
  })();
  return chatRequestsPending;
}
async function flushChatRequests(){await saveChatRequests();}
$('#chat-requests-save').onclick=()=>action(()=>saveChatRequests());
function renderChatRequests(chat){
  if(!chat.requests_profile||!S.models||chatRequestsSaving)return;
  if(chat.current!==chatRequestsIdentity){chatRequestsIdentity=chat.current;chatRequestsDirty=false;chatRequestsSignature='';}
  if(chatRequestsDirty)return;
  const profile=chat.requests_profile;
  const providers=S.models.providers.map(({id,label,installed,capabilities})=>({id,label,installed,capabilities}));
  const signature=JSON.stringify([chat.current,profile,chat.temporary,providers]);
  if(signature===chatRequestsSignature)return;chatRequestsSignature=signature;
  for(const [id,key,role] of [['#chat-instruct-model','instruct_model','chat'],['#chat-image-model','image_model','text_to_image'],['#chat-voice-model','voice_model','speech'],['#chat-router-model','router_model','decision']]){
    const select=$(id);select.innerHTML=S.models.providers.filter(p=>p.installed&&p.capabilities.includes(role)).map(p=>`<option value="${esc(p.id)}">${esc(p.label)}</option>`).join('');select.value=profile[key];
  }
  $('#chat-requests-enabled').checked=profile.enabled&&!chat.temporary;
  $('#chat-image-quality').value=profile.image_quality||'standard';
  $('#chat-requests-enabled').disabled=chat.temporary;
  $('#chat-router-enabled').checked=profile.router_enabled===true;
  $('#chat-router-enabled').disabled=!providers.some(p=>p.installed&&p.capabilities.includes('decision'));
  $('#chat-voice-enabled').checked=profile.voice_enabled===true&&!chat.temporary;$('#chat-voice-enabled').disabled=chat.temporary;
  $('#chat-voice-contact').value=profile.voice_contact||'';
  OpenGymChatVoice.populate(chatRequestSettings,profile.voice_contact);
}
renderChat = function(chat, force = false) {
  if(chat.private&&!window.OpenGymPrivacy?.hasKey('chat:'+chat.current)){chat.locked=true;chat.messages=[];chat.requests_profile=null;chat.export_file=null;chat.detail='';}
  for(const item of chat.conversations||[])if(item.private&&!window.OpenGymPrivacy?.hasKey('chat:'+item.id)){item.locked=true;item.voice_contact=null;item.title=item.public_name||'Geschützter Chat';item.preview='Mit PIN entsperren';}
  if(chat.locked){
    chatRequestsDirty=false;chatRequestsIdentity=null;chatRequestsSignature='';
    $('#chat-messages').replaceChildren();$('#chat-input').value='';
    $('#chat-preferences')?.close();$('#chat-instruct-model').replaceChildren();$('#chat-image-model').replaceChildren();
    if(document.body.classList.contains('conversation-open')&&S.tab==='dms')showDmList();
    force=true;
  }
  const wasAtEnd=$('#chat-messages').scrollHeight-$('#chat-messages').scrollTop-$('#chat-messages').clientHeight<90;
  const voicePlayers=OpenGymChatVoice.capture($('#chat-messages'));
  baseRenderChat(chat, force);
  temporaryNotice.hidden = !chat.temporary;
  if (chat.temporary && !chat.messages.length) $('#chat-detail').textContent = '';
  renderChatRequests(chat);
  const messages=$('#chat-messages');
  for(const [index,message] of chat.messages.entries()){
    const bubble=messages.children[index];if(!bubble)continue;
    const live=S.state?.job.active&&message.requests?.some(r=>r.job_id===S.state.job.id&&r.status==='running')?S.state.job.preview:null;
    const voiceJob=S.state?.job.active&&message.requests?.some(r=>r.type==='voice'&&r.job_id===S.state.job.id)?[S.state.job.id,S.state.job.progress,S.state.job.description]:null;
    const signature=JSON.stringify([message.requests,message.request_error,message.routing,live,voiceJob]);
    if(bubble.dataset.requests===signature)continue;bubble.dataset.requests=signature;
    const oldPreview=bubble.querySelector('[data-chat-preview]');
    bubble.querySelector('.chat-request-block')?.remove();
    if(!message.requests?.length&&!message.request_error&&!message.routing?.chat_model&&!message.voice_only)continue;
    const block=document.createElement('div');block.className='chat-request-block';
    block.innerHTML=(!message.voice_only&&!message.requests?.length&&message.routing?.chat_model?`<small class="chat-model-route" translate="no">${requestCopy('Antwortmodell: ','Reply model: ')}${esc(message.routing.chat_model.label)}</small>`:'')+(message.requests||[]).map(r=>`<div class="message assistant media-message">${r.type==='voice'?OpenGymChatVoice.card(r,S.state?.job):r.url?`<button type="button" class="chat-inline-image" data-chat-image="${esc(r.id)}" aria-label="Bild öffnen"><img src="${esc(r.url)}" alt="${esc(r.prompt)}" width="512" height="512" loading="lazy"></button>`:
      `${live&&r.job_id===S.state.job.id?`<div class="chat-live-picture"><img data-chat-preview src="${esc(live.url)}" width="512" height="512" alt="Live-Vorschau"><small>Schritt ${live.step} / ${live.total}</small></div>`:''}<div class="chat-image-status">${icon('image')}<span>${esc({queued:'Bild eingereiht',running:'Bild wird erzeugt …',failed:'Bildanfrage fehlgeschlagen',cancelled:'Abgebrochen',interrupted:'Unterbrochen'}[r.status]||r.status)}</span>${r.job_id&&['queued','running'].includes(r.status)?`<button type="button" class="text-button" data-chat-image-stop="${esc(r.job_id)}">Stoppen</button>`:''}</div>`}</div>`).join('')+(message.request_error?`<div class="message assistant" role="status">${esc(message.request_error)}</div>`:message.voice_only&&!message.requests?.length?`<div class="message assistant media-message">${OpenGymChatVoice.card({status:'running'},S.state?.job)}</div>`:'');
    const newPreview=block.querySelector('[data-chat-preview]');
    if(oldPreview&&newPreview){oldPreview.src=newPreview.getAttribute('src');newPreview.replaceWith(oldPreview);}
    bubble.append(block);
  }
  const speaker=chat.conversations?.find(c=>c.id===chat.current);
  const avatar=$('#dm-thread-screen .qwen-avatar');if(avatar)avatar.innerHTML=OpenGymChatVoice.avatar(speaker?.voice_contact,speaker?.cover_url);
  OpenGymChatVoice.restore(messages,voicePlayers);
  if(wasAtEnd||force)messages.scrollTop=messages.scrollHeight;
};
$('#chat-messages').addEventListener('click',e=>{
  const voiceStop=e.target.closest('[data-voice-stop]');if(voiceStop)action(async()=>{await api('cancel',{id:voiceStop.dataset.voiceStop});await poll(true)});
  const image=e.target.closest('[data-chat-image]');
  if(image){const r=S.state.chat.messages.flatMap(m=>m.requests||[]).find(r=>r.id===image.dataset.chatImage);if(r)window.OpenGymImageViewer.open({...r,model:'Chat'});}
  const cancel=e.target.closest('[data-chat-image-stop]');if(cancel)action(async()=>{await api('cancel',{id:cancel.dataset.chatImageStop});await poll(true)});
});

document.addEventListener('opengym:voice-options',()=>{conversationSignature='';if(S.state?.chat)renderChat(S.state.chat);});

async function confirmDeleteChat(identity) {
  const conversation = S.state?.chat.conversations.find(c => c.id === identity);
  if (!conversation) return;
  deletingChat = identity;
  $('#delete-chat-description').textContent = `„${conversation.title === 'New conversation' ? 'Neues Gespräch' : conversation.title}“, der Verlauf und alle in diesem Gespräch erzeugten Bilder und Sprachnachrichten werden dauerhaft vom Datenträger gelöscht, auch aus Spaces. Laufende Aufgaben dieses Gesprächs werden gestoppt.`;
  deleteDialog.showModal();
}
threadDelete.onclick = () => confirmDeleteChat(S.state.chat.current);
$('#delete-chat-cancel').onclick = () => deleteDialog.close();
deleteDialog.addEventListener('close', () => {
  deletingChat = null;
  document.querySelectorAll('.conversation-row').forEach(row => row.style.transform = '');
});
$('#delete-chat-confirm').onclick = () => action(async () => {
  const identity = deletingChat;
  const button = $('#delete-chat-confirm');
  button.disabled = true;
  try {
    const next = await api('chat/delete', {id: identity});
    if (S.conversation === identity) {
      S.conversation = next.current;
      sessionStorage.setItem('opengym.conversation', S.conversation);
      showDmList();
    }
    S.chatRevision = '';
    conversationSignature = '';
    deleteDialog.close();
    await poll(true);
    toast('Gespräch gelöscht.');
  } finally { button.disabled = false; }
});
$('#conversation-list').onclick = e => {
  if (Date.now() < suppressChatClick) return;
  const remove = e.target.closest('[data-delete-chat]');
  if (remove) { confirmDeleteChat(remove.dataset.deleteChat); return; }
  const row = e.target.closest('[data-conversation]');
  if (row) action(async () => {
    const selected=S.state.chat.conversations.find(c=>c.id===row.dataset.conversation);
    if(selected?.locked&&!(await window.OpenGymPrivacy.unlock('chat:'+selected.id)))return;
    S.conversation = row.dataset.conversation;
    sessionStorage.setItem('opengym.conversation', S.conversation);
    S.chatRevision = '';
    await poll(true);
    showDmThread();
  });
};
$('#conversation-list').addEventListener('pointerdown', e => {
  const row = e.target.closest('.conversation-row');
  if (!row || e.pointerType === 'mouse') return;
  swipe = {row, x: e.clientX, y: e.clientY, dx: 0, horizontal: false};
});
document.addEventListener('opengym:privacy-change',()=>{S.chatRevision='';conversationSignature='';poll(true);if(S.tab==='gallery')loadGallery(true);});
document.addEventListener('opengym:privacy-lock',event=>{
  if(event.detail.scope.startsWith('chat:')){
    const identity=event.detail.scope.slice(5),item=S.state?.chat.conversations.find(row=>row.id===identity);
    if(item){item.locked=true;item.voice_contact=null;item.title=item.public_name||'Geschützter Chat';item.preview='Mit PIN entsperren';}
    const row=document.querySelector(`[data-conversation="${identity}"]`);
    if(row){row.querySelector('strong').textContent=item?.public_name||'Geschützter Chat';row.querySelector('.conversation-copy>span').textContent='Mit PIN entsperren';}
  }
  if(event.detail.scope==='chat:'+S.state?.chat.current){
    chatRequestsDirty=false;chatRequestsIdentity=null;chatRequestsSignature='';
    $('#chat-messages').replaceChildren();$('#chat-input').value='';$('#chat-preferences')?.close();
    if(S.state?.chat){S.state.chat.messages=[];S.state.chat.requests_profile=null;S.state.chat.detail='';}
    showDmList();
  }
  $('#gallery').replaceChildren();$('#queue-content').replaceChildren();
});
$('#conversation-list').addEventListener('pointermove', e => {
  if (!swipe) return;
  const dx = e.clientX - swipe.x, dy = e.clientY - swipe.y;
  if (!swipe.horizontal && Math.abs(dy) > 14 && Math.abs(dy) > Math.abs(dx)) { swipe = null; return; }
  if (Math.abs(dx) > 14 && Math.abs(dx) > Math.abs(dy) * 1.3) swipe.horizontal = true;
  if (swipe.horizontal) {
    swipe.dx = Math.max(-110, Math.min(0, dx));
    swipe.row.style.transform = `translateX(${swipe.dx}px)`;
  }
});
$('#conversation-list').addEventListener('pointerup', () => {
  if (!swipe) return;
  if (swipe.horizontal) suppressChatClick = Date.now() + 500;
  if (swipe.dx < -70) confirmDeleteChat(swipe.row.dataset.conversation);
  else swipe.row.style.transform = '';
  swipe = null;
});
$('#conversation-list').addEventListener('pointercancel', () => {
  if (swipe) swipe.row.style.transform = '';
  swipe = null;
});
