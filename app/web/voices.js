/* Compact voice contacts, multilingual previews and profile configuration. */
const V = {items:[],revision:'',selected:null,loading:false,screen:'list',preview:null,profileRevision:''};
const voiceLanguageCodes = {'Deutsch':'German','Englisch':'English','Chinesisch':'Chinese','Japanisch':'Japanese','Koreanisch':'Korean','Französisch':'French','Spanisch':'Spanish','Italienisch':'Italian','Portugiesisch':'Portuguese','Russisch':'Russian'};
const voicePanel = $('#panel-voice');
const voiceDetail = document.createElement('div');
voiceDetail.id = 'voice-detail-screen';
while (voicePanel.firstChild) voiceDetail.append(voicePanel.firstChild);
const voiceList = document.createElement('div');
voiceList.id = 'voice-contact-screen'; voiceList.className = 'card voice-contact-screen';
voiceList.innerHTML = `<div class="inbox-heading"><h2>Stimmen</h2><button class="icon-button" id="voice-new-contact" aria-label="Stimmenprofil hinzufügen">${icon('plus')}</button></div><div class="voice-search"><label class="sr-only" for="voice-search">Stimme suchen</label><input id="voice-search" type="search" placeholder="Stimme suchen"></div><div id="voice-contacts"></div>`;
const voiceProfileView = document.createElement('div');
voiceProfileView.id = 'voice-profile-screen'; voiceProfileView.className = 'card voice-profile-screen';
voiceProfileView.innerHTML = `<div class="dm-header"><button class="icon-button" id="voice-profile-back" aria-label="Zurück zur Stimmenliste">←</button><h2>Stimmenprofil</h2><button class="icon-button" id="voice-profile-settings" aria-label="Name und Profilbild bearbeiten">${icon('edit')}</button></div><div id="voice-profile-config"></div>`;
voicePanel.append(voiceList,voiceProfileView,voiceDetail);
voiceDetail.hidden = voiceProfileView.hidden = true;
const contactHeader = document.createElement('div');
contactHeader.className = 'voice-contact-header';
contactHeader.innerHTML = `<button class="icon-button" id="voice-back" aria-label="Zurück zur Stimmenliste">←</button><div id="voice-selected-avatar"></div><div class="voice-contact-title"><h2 id="voice-selected-name"></h2><span id="voice-selected-type"></span></div><button class="icon-button" id="voice-contact-edit" aria-label="Stimmenprofil ansehen">${icon('info')}</button>`;
voiceDetail.prepend(contactHeader);
const languageDetails = document.createElement('details');
languageDetails.className = 'voice-languages';
languageDetails.innerHTML = '<summary>Unterstützte Sprachen</summary><ul id="voice-language-list" aria-label="Unterstützte Sprachen, schreibgeschützt"></ul>';
contactHeader.after(languageDetails);
const assignTarget = document.createElement('label');
assignTarget.innerHTML = '<span>Aufnahme speichern als</span><select id="voice-save-target"><option value="">Neues Stimmenprofil</option></select>';
$('#voice-profile-name').closest('label').before(assignTarget);

const previewDialog = document.createElement('dialog');
previewDialog.id = 'voice-preview-dialog'; previewDialog.className = 'sheet voice-preview-dialog';
previewDialog.innerHTML = `<div class="dialog-heading"><h2>Hörprobe</h2><button class="icon-button" data-close="voice-preview-dialog" aria-label="Hörprobe schließen">${icon('close')}</button></div><div id="voice-preview-contact" class="voice-preview-contact"></div><label class="voice-preview-language">Sprache<select id="voice-preview-language"></select></label><div id="voice-preview-pending" class="preview-pending" hidden><span class="spinner"></span><span>Hörprobe wird vorbereitet …</span></div><audio id="voice-language-audio" controls preload="metadata" aria-label="Sprach-Hörprobe"></audio><p id="voice-language-text" class="voice-language-text"></p><button class="secondary wide" id="voice-preview-prepare">Fehlende Hörproben erstellen</button><button class="primary wide" id="voice-preview-use">Stimme verwenden</button>`;
document.body.append(previewDialog);
const editContactDialog = document.createElement('dialog');
editContactDialog.id = 'voice-contact-dialog'; editContactDialog.className = 'sheet';
editContactDialog.innerHTML = `<div class="dialog-heading"><h2>Stimmenkontakt</h2><button class="icon-button" data-close="voice-contact-dialog" aria-label="Schließen">${icon('close')}</button></div><form id="voice-contact-form" class="project-form"><label>Name<input id="voice-contact-name" maxlength="80" required></label><label>Profilbild hochladen<input id="voice-contact-photo" type="file" accept="image/*,.heic,.heif,.hif,.avif,.tif,.tiff"></label><button class="primary wide">Speichern</button></form>`;
document.body.append(editContactDialog);
const portraitDialog = document.createElement('dialog');
portraitDialog.id = 'voice-portrait-dialog'; portraitDialog.className = 'sheet';
portraitDialog.innerHTML = `<div class="dialog-heading"><h2>Profilbild erstellen</h2><button class="icon-button" data-close="voice-portrait-dialog" aria-label="Schließen">${icon('close')}</button></div><form id="voice-portrait-form" class="project-form"><label>Bildbeschreibung (optional)<textarea id="voice-portrait-description" rows="3" maxlength="1000" placeholder="Zum Beispiel: eine Frau mit kurzen dunklen Haaren, pastellgrüner Hintergrund"></textarea></label><button class="primary wide">Mit Qwen Image erstellen</button></form>`;
document.body.append(portraitDialog);

function contactAvatar(contact,extra='') {
  return contact.avatar_url ? `<img class="contact-avatar ${extra}" src="${esc(contact.avatar_url)}" alt="Profilbild von ${esc(contact.name)}" loading="lazy">` : `<span class="contact-avatar contact-initial ${extra}">${esc(contact.name.slice(0,1).toUpperCase())}</span>`;
}
function setVoiceScreen(screen) {
  if(screen!=='speak')document.dispatchEvent(new Event('opengym-voice-leave-recording'));
  V.screen = screen;
  voiceList.hidden = screen !== 'list'; voiceProfileView.hidden = screen !== 'profile'; voiceDetail.hidden = screen !== 'speak';
}
function renderContacts() {
  const query = $('#voice-search').value.trim().toLocaleLowerCase();
  const items = V.items.filter(c => (c.name+' '+c.languages.join(' ')+' '+c.languages.map(l=>window.OpenGymI18n?.t(l)||l).join(' ')).toLocaleLowerCase().includes(query));
  $('#voice-contacts').innerHTML = items.map(c => {
    const ready = Object.keys(c.previews || {}).length;
    return `<article class="voice-row"><button class="voice-story" style="--preview-completion:${ready/c.languages.length*100}%" data-preview-contact="${esc(c.id)}" aria-label="Hörproben von ${esc(c.name)}">${contactAvatar(c)}<span class="voice-play-badge"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m6 3 7 5-7 5Z"/></svg></span></button><button class="voice-row-title" data-voice-profile="${esc(c.id)}"><strong>${esc(c.name)}</strong><span>${esc(c.mode === 'clone' ? 'Geklonte Stimme' : c.native_language)} · ${c.languages.length} Sprachen${ready<c.languages.length ? ` · ${ready}/${c.languages.length} bereit` : ''}</span></button><button class="icon-button voice-profile-chevron" data-voice-profile="${esc(c.id)}" aria-label="Profil von ${esc(c.name)} ansehen">›</button></article>`;
  }).join('') || '<div class="empty"><p>Keine passende Stimme.</p></div>';
}
function updateVoiceTargets() {
  const select = $('#voice-save-target'), selected = select.value;
  const html = '<option value="">Neues Stimmenprofil</option>'+V.items.filter(c=>c.mode==='clone').map(c=>`<option value="${esc(c.id)}">${esc(c.name)} aktualisieren</option>`).join('');
  if (select.innerHTML !== html) { select.innerHTML=html; select.value=selected; }
}
async function loadContacts(force=false) {
  if (V.loading) return;
  V.loading=true;
  try {
    const data=await api('voice/contacts'); V.items=data.items;
    const revision=JSON.stringify(data);
    if (force || V.revision!==revision) { V.revision=revision; renderContacts(); updateVoiceTargets(); }
    const selected=V.items.find(c=>c.id===V.selected);
    if (selected && V.screen==='speak') showContactHeader(selected);
    if (selected && V.screen==='profile') renderProfile(selected);
    if (previewDialog.open) renderLanguagePreview();
  } catch(error) { if(S.tab==='voice')toast(error.message); }
  finally { V.loading=false; }
}
function showContactHeader(contact) {
  if ($('#voice-selected-avatar').dataset.contact !== contact.id+contact.avatar_url) {
    $('#voice-selected-avatar').innerHTML=contactAvatar(contact);
    $('#voice-selected-avatar').dataset.contact=contact.id+contact.avatar_url;
  }
  $('#voice-selected-name').textContent=contact.name;
  $('#voice-selected-type').textContent=contact.mode==='clone'?'Geklonte Stimme':'Qwen3 TTS';
  $('#voice-language-list').innerHTML=contact.languages.map(l=>`<li>${esc(l)}</li>`).join('');
  languageDetails.hidden=false; $('#voice-contact-edit').hidden=false;
}
function renderProfile(contact) {
  const revision=JSON.stringify([contact.id,contact.name,contact.avatar_url,contact.config,contact.languages]);
  if(V.profileRevision===revision)return;
  V.profileRevision=revision;
  const config=contact.config || {};
  $('#voice-profile-config').innerHTML=`<div class="profile-identity">${contactAvatar(contact)}<h2>${esc(contact.name)}</h2><span>${esc(contact.mode==='clone'?'Geklonte Stimme':contact.native_language)}</span></div><div class="voice-profile-actions"><button class="primary" id="profile-use">Verwenden</button><button class="secondary" id="profile-previews">Hörproben</button></div><button class="text-button profile-portrait-action" id="profile-portrait">${icon('image')}Profilbild erstellen</button><div class="profile-config"><h3>Konfiguration</h3><dl><div><dt>Modell</dt><dd>${esc(config.model || 'Qwen3 TTS')}</dd></div><div><dt>Stimmenmodus</dt><dd>${contact.mode==='clone'?'Stimme aus Aufnahme':'Vorhandene Stimme'}</dd></div>${contact.speaker?`<div><dt>Modellstimme</dt><dd>${esc(contact.speaker)}</dd></div>`:''}${config.reference_seconds?`<div><dt>Referenzaufnahme</dt><dd>${esc(config.reference_seconds)} Sekunden</dd></div>`:''}</dl>${config.reference_url?`<audio controls preload="none" src="${esc(config.reference_url)}" aria-label="Gespeicherte Referenzaufnahme"></audio><label>Gesprochener Referenztext<textarea readonly rows="3">${esc(config.transcript)}</textarea></label><button class="secondary wide" id="profile-reference-edit">Neue Referenz aufnehmen</button>`:''}<label class="readonly-language-label">Unterstützte Sprachen</label><ul class="profile-language-list" aria-label="Unterstützte Sprachen, schreibgeschützt">${contact.languages.map(l=>`<li>${esc(l)}</li>`).join('')}</ul></div>`;
  $('#profile-use').onclick=()=>action(()=>openVoiceContact(contact.id));
  $('#profile-previews').onclick=()=>openVoicePreview(contact.id);
  $('#profile-portrait').onclick=()=>action(async()=>{
    const button=$('#profile-portrait');button.disabled=true;
    try{submitted(await api('voice/contacts/'+encodeURIComponent(contact.id)+'/portrait',{}));}
    finally{button.disabled=false;}
  });
  const portraitOptions=document.createElement('button');
  portraitOptions.className='text-button profile-portrait-options';
  portraitOptions.textContent='Bildbeschreibung anpassen';
  $('#profile-portrait').after(portraitOptions);
  portraitOptions.onclick=()=>{$('#voice-portrait-description').value='';portraitDialog.showModal();};
  if($('#profile-reference-edit'))$('#profile-reference-edit').onclick=()=>action(()=>openVoiceReference(contact.id));
}
function showVoiceProfile(identity) {
  const contact=V.items.find(c=>c.id===identity); if(!contact)return;
  V.selected=identity; V.profileRevision=''; renderProfile(contact); setVoiceScreen('profile');
  window.scrollTo({top:0,behavior:'instant'});
}
function showVoiceContacts() { setVoiceScreen('list'); loadContacts(); }
async function openVoiceContact(identity) {
  const contact=V.items.find(c=>c.id===identity); if(!contact)return;
  V.selected=identity; await loadVoice();
  $('#voice-mode').value=contact.mode;
  if(contact.mode==='preset')$('#voice-speaker').value=contact.speaker;
  else $('#voice-profile').value=contact.profile;
  showContactHeader(contact); updateVoiceMode(); setVoiceScreen('speak');
  window.scrollTo({top:0,behavior:'instant'});
}
async function openVoiceReference(identity=null) {
  await loadVoice();
  document.dispatchEvent(new Event('opengym-reference-reset'));
  V.selected=identity;
  $('#voice-mode').value='clone'; $('#voice-profile').value='';
  $('#voice-save-target').value=identity || '';
  const contact=V.items.find(c=>c.id===identity);
  $('#voice-profile-name').value=contact?.name || '';
  $('#voice-transcript').value=contact?.config?.transcript || '';
  $('#save-voice-profile').textContent=identity?'Profil aktualisieren':'Stimmenprofil speichern';
  $('#voice-selected-avatar').innerHTML=contact?contactAvatar(contact):'<span class="contact-avatar contact-initial">+</span>';
  $('#voice-selected-avatar').dataset.contact='';
  $('#voice-selected-name').textContent=contact?.name || 'Neues Stimmenprofil';
  $('#voice-selected-type').textContent='Stimme aufnehmen';
  $('#voice-contact-edit').hidden=!contact; languageDetails.hidden=true;
  updateVoiceMode(); setVoiceScreen('speak'); window.scrollTo({top:0,behavior:'instant'});
}

function openVoicePreview(identity) {
  const contact=V.items.find(c=>c.id===identity);if(!contact)return;
  V.preview=identity;
  $('#voice-language-audio').pause();
  $('#voice-preview-contact').innerHTML=contactAvatar(contact)+`<h3>${esc(contact.name)}</h3>`;
  $('#voice-preview-language').innerHTML=contact.languages.map(label=>`<option value="${esc(voiceLanguageCodes[label])}">${esc(label)}</option>`).join('');
  $('#voice-preview-language').value=contact.previews?.German?'German':voiceLanguageCodes[contact.languages[0]];
  renderLanguagePreview(); previewDialog.showModal();
}
function renderLanguagePreview() {
  const contact=V.items.find(c=>c.id===V.preview); if(!contact)return;
  const language=$('#voice-preview-language').value;
  const clip=contact.previews?.[language], audio=$('#voice-language-audio');
  if(clip && audio.getAttribute('src')!==clip.url){audio.pause();audio.src=clip.url;}
  if(!clip){audio.pause();audio.removeAttribute('src');}
  audio.hidden=!clip;
  $('#voice-preview-pending').hidden=!!clip;
  $('#voice-language-text').textContent=clip?.text || 'Für diese Sprache wird eine eigene Hörprobe benötigt.';
  $('#voice-preview-prepare').hidden=Object.keys(contact.previews || {}).length===contact.languages.length;
  $('#voice-preview-prepare').disabled=!!S.state?.job.active;
}
$('#voice-preview-language').onchange=renderLanguagePreview;
$('#voice-preview-use').onclick=()=>{
  const identity=V.preview,language=$('#voice-preview-language').value;
  previewDialog.close();action(async()=>{await openVoiceContact(identity);$('#voice-language').value=language;});
};
$('#voice-preview-prepare').onclick=()=>action(async()=>{await api('voice/previews',{id:V.preview});await poll(true);renderLanguagePreview();});
previewDialog.addEventListener('close',()=>$('#voice-language-audio').pause());
for(const event of ['play','pause','ended'])$('#voice-language-audio').addEventListener(event,()=>{
  document.querySelectorAll('[data-preview-contact]').forEach(button=>button.classList.toggle('is-playing',button.dataset.previewContact===V.preview&&!$('#voice-language-audio').paused));
});
$('#voice-contacts').onclick=event=>{
  const preview=event.target.closest('[data-preview-contact]');
  const profile=event.target.closest('[data-voice-profile]');
  if(preview)openVoicePreview(preview.dataset.previewContact);
  else if(profile)showVoiceProfile(profile.dataset.voiceProfile);
};
$('#voice-search').oninput=renderContacts;
$('#voice-back').onclick=()=>V.selected?showVoiceProfile(V.selected):showVoiceContacts();
$('#voice-profile-back').onclick=showVoiceContacts;
$('#voice-new-contact').onclick=()=>action(()=>openVoiceReference());
$('#voice-contact-edit').onclick=()=>showVoiceProfile(V.selected);
$('#voice-save-target').onchange=()=>{
  const contact=V.items.find(c=>c.id===$('#voice-save-target').value);
  if(contact)$('#voice-profile-name').value=contact.name;
  $('#save-voice-profile').textContent=contact?'Profil aktualisieren':'Stimmenprofil speichern';
};
$('#voice-profile-settings').onclick=()=>{
  const contact=V.items.find(c=>c.id===V.selected);
  $('#voice-contact-name').value=contact.name; $('#voice-contact-photo').value=''; editContactDialog.showModal();
};
$('#voice-contact-form').onsubmit=event=>{event.preventDefault();action(async()=>{
  let source=null;const photo=$('#voice-contact-photo').files[0];
  if(photo){const data=new FormData();data.append('files',photo);source=(await api('upload',data)).images[0].source;}
  await api('voice/contacts/'+encodeURIComponent(V.selected),{name:$('#voice-contact-name').value,source});
  editContactDialog.close();await loadContacts(true);
});};
$('#voice-portrait-form').onsubmit=event=>{event.preventDefault();action(async()=>{
  const result=await api('voice/contacts/'+encodeURIComponent(V.selected)+'/portrait',{description:$('#voice-portrait-description').value});
  portraitDialog.close();submitted(result);
});};
document.addEventListener('click',event=>{
  if(event.target.closest('[data-nav="voice"],[data-tab="voice"]'))showVoiceContacts();
  if(event.target.closest('[data-speak]')){
    setVoiceScreen('speak');if(!V.selected&&V.items.length)openVoiceContact(V.items[0].id);
  }
});
const baseVoiceSave=$('#save-voice-profile').onclick;
$('#save-voice-profile').onclick=async()=>{const profile=await baseVoiceSave();await loadContacts(true);if(profile?.id)showVoiceProfile(profile.id);};
const baseVoiceMode=updateVoiceMode;
updateVoiceMode=function(){
  baseVoiceMode();
  const mode=$('#voice-mode').value;
  const contact=V.items.find(c=>mode==='preset'?c.speaker===$('#voice-speaker').value:mode==='clone'&&c.profile===$('#voice-profile').value&&!!c.profile);
  if(contact){V.selected=contact.id;showContactHeader(contact);}
  else if(mode==='design'){
    V.selected=null;$('#voice-selected-name').textContent='Stimme beschreiben';$('#voice-selected-type').textContent='Qwen3 TTS';
    $('#voice-selected-avatar').innerHTML='<span class="contact-avatar contact-initial">✦</span>';
    $('#voice-contact-edit').hidden=true;languageDetails.hidden=true;
  }
};
$('#voice-mode').onchange=updateVoiceMode;$('#voice-profile').onchange=updateVoiceMode;$('#voice-speaker').onchange=updateVoiceMode;
setInterval(()=>{if(S.tab==='voice')loadContacts();},4000);
if(S.tab==='voice')loadContacts();
document.addEventListener('opengym:tab',event=>{if(event.detail==='voice')showVoiceContacts()});
