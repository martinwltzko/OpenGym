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
    return `<div class="conversation-item" data-chat-id="${esc(c.id)}"><button class="conversation-delete" data-delete-chat="${esc(c.id)}" aria-label="Gespräch löschen: ${esc(c.title)}">${icon('trash')}</button><button class="conversation-row" data-conversation="${esc(c.id)}"><span class="avatar qwen-avatar">${c.temporary ? '◌' : 'Q'}</span><span class="conversation-copy"><strong>${esc(c.title === 'New conversation' ? 'Neues Gespräch' : c.title)}</strong><span class="${active ? 'typing' : ''}">${c.temporary ? '<b class="temporary-badge">Temporär</b> · ' : ''}${esc(active ? 'Qwen schreibt …' : c.preview.replace(/\*\*/g, ''))}</span></span><time>${c.updated_at ? esc(age(c.updated_at)) : ''}</time></button></div>`;
  }).join('') : '<div class="empty"><h3>Keine Gespräche</h3></div>';
};
const baseRenderChat = renderChat;
renderChat = function(chat, force = false) {
  baseRenderChat(chat, force);
  temporaryNotice.hidden = !chat.temporary;
  if (chat.temporary && !chat.messages.length) $('#chat-detail').textContent = '';
};

function confirmDeleteChat(identity) {
  const conversation = S.state?.chat.conversations.find(c => c.id === identity);
  if (!conversation) return;
  deletingChat = identity;
  $('#delete-chat-description').textContent = `„${conversation.title === 'New conversation' ? 'Neues Gespräch' : conversation.title}“ und der Verlauf werden gelöscht. Eine laufende Antwort in diesem Gespräch wird gestoppt.`;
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
