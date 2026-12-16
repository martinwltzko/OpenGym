/* Local-only model setup. Defaults and per-app choices are deliberately separate. */
const MS={data:null,loading:false,choices:{},signature:''};
const settingsButton=document.createElement('button');settingsButton.className='icon-button';settingsButton.id='settings-toggle';
settingsButton.setAttribute('aria-label','Einstellungen öffnen');settingsButton.innerHTML='<svg viewBox="0 0 24 24"><path d="m9 3-1 3-3 1-2 4 2 2v3l4 3 3-1 3 1 4-3v-3l2-2-2-4-3-1-1-3Z"/><circle cx="12" cy="12" r="3"/></svg>';
$('.header-actions').prepend(settingsButton);
const settingsDesktopButton=document.createElement('button');settingsDesktopButton.className='text-button';settingsDesktopButton.id='settings-desktop';settingsDesktopButton.innerHTML=settingsButton.innerHTML+'<span>Einstellungen</span>';
$('.rail-bottom a[href="/phone"]')?.replaceWith(settingsDesktopButton);
const settingsDialog=document.createElement('dialog');settingsDialog.className='settings-dialog sheet';settingsDialog.id='settings-dialog';
settingsDialog.innerHTML=`<div class="dialog-heading"><h2>Einstellungen</h2><button class="icon-button" data-close="settings-dialog" aria-label="Schließen">${icon('close')}</button></div><div class="settings-tabs"><button data-settings-view="models" class="selected">Modelle</button><button data-settings-view="access">Zugänge</button><button data-settings-view="connection">Verbindung</button></div><section data-settings-section="models"><div class="settings-section-heading"><h3>Standardmodelle</h3><button class="secondary compact" id="settings-add-model">Modell hinzufügen</button></div><p class="settings-help">Jede App kann ein anderes installiertes Modell verwenden.</p><div id="settings-defaults"></div><button class="text-button" id="settings-reload">Konfiguration neu einlesen</button><div class="settings-section-heading"><h3>Installierte Modelle</h3></div><div id="settings-installed"></div><div class="settings-section-heading"><h3>Modellkatalog</h3><span class="settings-help">Lokale Open Weights</span></div><div id="settings-install-queue" role="status"></div><div id="settings-catalog" class="settings-catalog"></div><label class="settings-switch-row"><span>Unzensierte Modelle erlauben</span><input type="checkbox" role="switch" id="settings-uncensored-toggle"><span class="settings-switch-track" aria-hidden="true"></span></label><p class="settings-help">Standardmäßig aus. Gilt für das ganze Studio: Chat, Rollenspiel und Bilder.</p></section><section data-settings-section="access" hidden><h3>Hugging Face</h3><p class="settings-help">Zugang für den Download lokaler Modellgewichte.</p><div id="settings-hf-status" class="settings-key-status"></div><form id="settings-key-form" class="settings-form"><label>Read-Token<input id="settings-hf-token" type="password" autocomplete="new-password" placeholder="hf_…" required spellcheck="false"></label><button class="primary" id="settings-save-key">Token speichern</button></form><p class="settings-help">Mit deinem Windows-Benutzer verschlüsselt. Der gespeicherte Token wird nicht angezeigt.</p><a href="https://huggingface.co/settings/tokens" target="_blank" rel="noopener" class="text-button">Hugging-Face-Token verwalten ↗</a></section><section data-settings-section="connection" hidden><h3>Auf diesem PC</h3><a href="http://127.0.0.1:7861/" class="settings-url">http://127.0.0.1:7861/</a><h3>Tailscale</h3><p class="settings-help">Zugang vom Handy über dein Tailnet. Auf neuen Installationen zunächst ausgeschaltet.</p><p id="settings-tailscale-status"></p><label class="settings-switch-row"><span>Tailscale-Zugang</span><input type="checkbox" role="switch" id="settings-tailscale-toggle"><span class="settings-switch-track" aria-hidden="true"></span></label><a href="https://tailscale.com/download/windows" target="_blank" rel="noopener" class="text-button">Tailscale für Windows ↗</a></section>`;
document.body.append(settingsDialog);
const pluginSettingsTab=document.createElement('button');pluginSettingsTab.dataset.settingsView='plugins';pluginSettingsTab.textContent='Plugins';$('.settings-tabs').append(pluginSettingsTab);
const pluginSettingsPanel=document.createElement('section');pluginSettingsPanel.dataset.settingsSection='plugins';pluginSettingsPanel.hidden=true;
pluginSettingsPanel.innerHTML='<h3>Lokale Plugins</h3><p class="settings-help">Plugin-ZIP in den Ordner <code>plugins</code> legen und hier aktivieren. Aktivierte Plugins führen lokalen Code aus.</p><div id="settings-plugins"></div>';
settingsDialog.append(pluginSettingsPanel);
const appearanceTab=document.createElement('button');appearanceTab.dataset.settingsView='appearance';appearanceTab.textContent='Darstellung';$('.settings-tabs').append(appearanceTab);
const appearancePanel=document.createElement('section');appearancePanel.dataset.settingsSection='appearance';appearancePanel.hidden=true;
appearancePanel.innerHTML=`<h3>Darstellung</h3><div class="theme-options" role="group" aria-label="Farbschema"><button class="theme-option" data-theme-mode="system" aria-pressed="false"><span class="theme-sample system" aria-hidden="true"></span>System</button><button class="theme-option" data-theme-mode="light" aria-pressed="false"><span class="theme-sample" aria-hidden="true"></span>Hell</button><button class="theme-option" data-theme-mode="dark" aria-pressed="false"><span class="theme-sample dark" aria-hidden="true"></span>Dunkel</button></div><p class="settings-help">Gilt für diesen Browser. System folgt der Einstellung deines Geräts.</p>`;
settingsDialog.append(appearancePanel);
function syncThemeChoice(){appearancePanel.querySelectorAll('[data-theme-mode]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.themeMode===window.OpenGymTheme.mode)))}
appearancePanel.onclick=e=>{const button=e.target.closest('[data-theme-mode]');if(button)window.OpenGymTheme.set(button.dataset.themeMode)};
document.addEventListener('opengym:theme',syncThemeChoice);syncThemeChoice();
$('#settings-plugins').onchange=e=>{const toggle=e.target.closest('[data-plugin-toggle]');if(toggle)action(async()=>{toggle.disabled=true;try{await api('settings/plugins/toggle',{id:toggle.dataset.pluginToggle,enabled:toggle.checked});}finally{MS.signature='';await loadSettings(true);toggle.disabled=false}})};
const addModelDialog=document.createElement('dialog');addModelDialog.id='add-local-model-dialog';addModelDialog.className='sheet settings-add-dialog';
addModelDialog.innerHTML=`<div class="dialog-heading"><h2>Lokales Modell hinzufügen</h2><button class="icon-button" data-close="add-local-model-dialog" aria-label="Schließen">${icon('close')}</button></div><form id="add-local-model-form" class="settings-form"><label>Name<input id="local-model-label" required maxlength="80" placeholder="Mein Modell"></label><label>Kompatibler Adapter<select id="local-model-template"></select></label><label>Modellpfad in OpenWeights<input id="local-model-path" required placeholder="Zum Beispiel models/Qwen/mein-modell.gguf"></label><button type="button" class="secondary" id="local-model-browse">${icon('folder')}Ordner durchsuchen</button><div id="local-qwen-files" hidden><label>DiT-Dateiname<input id="local-model-dit" placeholder="modell.safetensors"></label><label>Textencoder-Dateiname<input id="local-model-encoder" placeholder="encoder.safetensors"></label><label>VAE-Dateiname<input id="local-model-vae" placeholder="vae.safetensors"></label></div><p class="settings-help">GGUF: einzelne Datei. MOSS, Stable Audio, ACE-Step und TTS: Modellverzeichnis. Gewichte bleiben lokal.</p><button class="primary wide" id="local-model-save">Modell prüfen und hinzufügen</button></form>`;
document.body.append(addModelDialog);
const colibriOptions=document.createElement('div');colibriOptions.id='local-colibri-options';colibriOptions.hidden=true;
colibriOptions.innerHTML='<p class="settings-help">Colibri liest vorhandene Safetensors direkt. Externe lokale Laufwerke sind erlaubt; es werden keine Gewichte verschoben oder heruntergeladen.</p><div class="field-row"><label>RAM-Budget · GB<input id="local-colibri-ram" type="number" min="4" max="256" value="24"></label><label>Kontext · Tokens<input id="local-colibri-context" type="number" min="512" max="32768" step="512" value="4096"></label></div><label>CPU-Threads<input id="local-colibri-threads" type="number" min="1" max="64" value="8"></label>';
$('#local-qwen-files').after(colibriOptions);
const colibriPanel=document.createElement('section');colibriPanel.className='settings-colibri';
colibriPanel.innerHTML='<div class="settings-section-heading"><h3>Colibri</h3><button class="secondary compact" id="colibri-install-runtime">Runtime installieren</button></div><div id="colibri-models"></div>';
$('#settings-installed').after(colibriPanel);
function localModelForm(identity=null){
  const options=MS.data?.models.providers.filter(p=>!p.custom)||[];
  $('#local-model-template').innerHTML=options.map(p=>`<option value="${esc(p.id)}">${esc(p.label)}</option>`).join('');
  if(identity)$('#local-model-template').value=identity;
  $('#local-model-label').value=identity?options.find(p=>p.id===identity)?.label||'':'';
  $('#local-model-path').value='';syncLocalModelOptions();addModelDialog.showModal();
}
function syncLocalModelOptions(){
  const identity=$('#local-model-template').value,colibri=identity.includes('colibri');
  $('#local-qwen-files').hidden=identity!=='qwen-image';colibriOptions.hidden=!colibri;
  $('#local-model-path').placeholder=colibri?'E:/Models/DeepSeek-V4-Flash-0731':'models/Qwen/mein-modell.gguf';
  $('#local-model-path').closest('label').firstChild.textContent=colibri?'Modellordner':'Modellpfad in OpenWeights';
  $('#local-colibri-ram').value=identity==='laya-colibri'?4:24;
}
function renderColibri(data){
  const records=data.colibri_tests||{};
  const providers=data.models.providers.filter(p=>p.colibri&&(p.colibri.received_bytes>0||records[p.id]));
  $('#colibri-models').innerHTML=providers.map(p=>{
    const s=p.colibri,test=records[p.id],busy=['queued','running'].includes(test?.status);
    const progress=100*s.received_bytes/Math.max(1,s.total_bytes);
    const state=s.installed?'Bereit':!s.weights_ready?'Download unvollständig':!s.runtime_ready?'Runtime fehlt':'Modellkonfiguration prüfen';
    const result=test?(test.status==='completed'?`${test.passed?'Test bestanden':'Antwort prüfen'} · ${Number(test.seconds).toLocaleString(window.OpenGymI18n?.locale||'de-DE')} s`:
      ({queued:'Test eingereiht',running:'Test läuft …',failed:'Test fehlgeschlagen',cancelled:'Test abgebrochen',interrupted:'Test unterbrochen'}[test.status]||test.status)):'';
    const detail=test?.result?.answers?.department?.choice||test?.result?.text||test?.error||'';
    return `<article class="colibri-model"><div class="colibri-model-heading"><strong>${esc(p.label)}</strong><span>${esc(state)}</span></div><code translate="no">${esc(s.path)}</code>${!s.weights_ready?`<progress max="100" value="${progress}" aria-label="Download"></progress><small>${(s.received_bytes/1e9).toFixed(1)} / ${(s.total_bytes/1e9).toFixed(1)} GB · ${s.complete_files}/${s.total_files}</small>`:`<small>RAM ${s.ram_gb} GB${s.family!=='laya'?` · ${s.context_size} Tokens`:' · CPU'}</small>`}${test?`<p class="colibri-test-result" role="status"><span>${esc(result)}</span>${detail?`<small translate="no">${esc(detail)}</small>`:''}</p>`:''}<div class="colibri-actions"><button class="secondary compact" data-colibri-test="${esc(p.id)}" ${!p.installed||busy?'disabled':''}>Funktionstest</button>${busy&&test.job_id?`<button class="text-button" data-colibri-stop="${esc(test.job_id)}">Stoppen</button>`:''}${p.custom?`<button class="text-button" data-colibri-remove="${esc(p.id)}">Verknüpfung entfernen</button>`:''}</div></article>`;
  }).join('')||'<p class="settings-help">Modellordner verknüpfen oder Laya aus dem Katalog installieren.</p>';
  const runtimeReady=data.models.providers.some(p=>p.colibri?.runtime_ready);
  $('#colibri-install-runtime').hidden=runtimeReady;
  $('#colibri-install-runtime').disabled=data.install_queue.some(q=>q.model==='colibri-runtime'&&['queued','waiting','running'].includes(q.status));
}
$('#colibri-install-runtime').onclick=()=>action(async()=>{await api('settings/install',{id:'colibri-runtime'});await loadSettings(true);toast('Colibri-Installation eingereiht · 5 Mbit/s.');});
colibriPanel.onclick=e=>{
  const test=e.target.closest('[data-colibri-test]'),stop=e.target.closest('[data-colibri-stop]'),remove=e.target.closest('[data-colibri-remove]');
  if(test)action(async()=>{test.disabled=true;await api('models/colibri/test',{id:test.dataset.colibriTest});await loadSettings(true)});
  if(stop)action(async()=>{await api('cancel',{id:stop.dataset.colibriStop});await loadSettings(true)});
  if(remove)action(async()=>{await api('settings/models/remove',{id:remove.dataset.colibriRemove});await loadSettings(true)});
};
// The previous inline management card is replaced by the dedicated settings panel.
document.querySelector('.audio-model-settings')?.remove();

function modelChoice(app){return MS.choices[app]||null}
const appModelRoles={create:'text_to_image',edit:'image_edit',dms:'chat',coding:'chat',voice:'speech'};
for(const [app,role] of Object.entries(appModelRoles)){
  const label=document.createElement('label');label.className='app-model-picker';label.innerHTML=`<span>Modell</span><select data-app-model="${app}" aria-label="Modell für ${app==='dms'?'Chats':app}"></select>`;
  const target={create:'#create-form',edit:'#edit-form',voice:'#voice-form',dms:'#dm-thread-screen',coding:'#coding-thread-screen'}[app];
  if(['dms','coding'].includes(app))$(target).querySelector('.dm-header').after(label);else $(target).prepend(label);
  label.querySelector('select').onchange=e=>{MS.choices[app]=e.target.value;sessionStorage.setItem('opengym.model.'+app,e.target.value);updateModelButtons()};
}
const appApi=api;
api=async function(path,data,method){
  if(path==='chat/send')await flushChatRequests();
  const app={generate:'create',edit:'edit','chat/send':'dms','coding/send':'coding','voice/generate':'voice'}[path];
  if(app&&data&&!(data instanceof FormData))data={...data,model:modelChoice(app)};
  return appApi(path,data,method);
};
function updateModelButtons(){
  if(!MS.data)return;
  const installed=id=>MS.data.models.providers.some(p=>p.id===id&&p.installed);
  const chatModel=MS.data.models.providers.find(p=>p.id===modelChoice('dms'));
  if(chatModel){$('#chat-model-label').textContent=chatModel.label+' · lokal';$('#chat-download').hidden=chatModel.installed;$('#chat-input').placeholder='Nachricht schreiben …';const current=S.state?.chat?.conversations?.find(c=>c.id===S.state.chat.current);$('#dm-thread-screen .qwen-avatar').innerHTML=OpenGymChatVoice.avatar(current?.voice_contact,current?.cover_url,chatModel.label[0]);}
  $('#chat-send').disabled=!!S.state?.job.active||!installed(modelChoice('dms'));
  if(!installed(modelChoice('voice')))$('#voice-submit').disabled=true;
  if(!installed(modelChoice('coding')))$('#coding-send').disabled=true;
  if(!installed(modelChoice('create')))$('#create-submit').disabled=true;
  if(!installed(modelChoice('edit')))$('#edit-submit').disabled=true;
}
const modelBaseRenderJob=renderJob;
renderJob=function(job){modelBaseRenderJob(job);updateModelButtons()};
function renderAppModels(data){
  S.models=data;
  for(const [app,role] of Object.entries(appModelRoles)){
    const options=data.providers.filter(p=>p.installed&&p.capabilities.includes(role)&&(!p.apps||p.apps.includes(app)));
    const saved=MS.choices[app]||sessionStorage.getItem('opengym.model.'+app);
    const chosen=options.some(p=>p.id===saved)?saved:options.some(p=>p.id===data.defaults[role])?data.defaults[role]:options[0]?.id||'';
    MS.choices[app]=chosen;
    const select=$(`[data-app-model="${app}"]`);
    const signature=JSON.stringify([chosen,options]);
    if(select.dataset.signature!==signature){select.dataset.signature=signature;select.innerHTML=options.length?options.map(p=>`<option value="${esc(p.id)}">${esc(p.label)}</option>`).join(''):'<option value="">Kein Modell installiert</option>';select.value=chosen;}
  }
  updateModelButtons();
    document.dispatchEvent(new CustomEvent('opengym:models'));
}
async function loadSettings(render=false){
  if(MS.loading)return;MS.loading=true;
  try{MS.data=await api('settings');renderAppModels(MS.data.models);syncPluginUIs(MS.data.plugins||[]);if(render||settingsDialog.open)renderSettings();}
  catch(e){if(settingsDialog.open)toast(e.message)}finally{MS.loading=false}
}
function renderSettings(){
  const data=MS.data;if(!data)return;
  const signature=JSON.stringify(data);if(signature===MS.signature)return;MS.signature=signature;
  $('#settings-plugins').innerHTML=(data.plugins||[]).map(p=>`<div class="settings-plugin"><div><strong>${esc(p.name)}</strong><small>${esc(p.version)} · ${esc(p.archive)}</small><p class="settings-help">${esc(p.description)}</p></div><label class="settings-switch-row"><span class="sr-only">${esc(p.name)} aktivieren</span><input type="checkbox" role="switch" data-plugin-toggle="${esc(p.id)}" ${p.enabled?'checked':''}><span class="settings-switch-track" aria-hidden="true"></span></label></div>`).join('')||'<p class="settings-help">Keine gültigen Plugin-ZIPs gefunden.</p>';
  $('#settings-defaults').innerHTML=Object.entries(data.models.defaults).map(([role,id])=>`<label class="settings-default-row"><span>${esc(modelRoleLabels[role]||role)}</span><select data-default-role="${esc(role)}">${data.models.providers.filter(p=>p.capabilities.includes(role)).map(p=>`<option value="${esc(p.id)}" ${p.id===id?'selected':''} ${!p.installed?'disabled':''}>${esc(p.label)}${p.installed?'':' · nicht installiert'}</option>`).join('')}</select></label>`).join('');
  $('#settings-installed').innerHTML=data.models.providers.filter(p=>p.installed).map(p=>{
    const helper=p.id===data.models.defaults.orchestration?data.orchestration:null;
    const ram=Number(helper?.ram_bytes/1024**3||0).toLocaleString(window.OpenGymI18n?.locale||'de-DE',{minimumFractionDigits:1,maximumFractionDigits:1});
    const resident=helper?`<small><span>${helper.loaded?'Dauerhaft im RAM':'Hilfsmodell wird bei Bedarf geladen'}</span>${helper.loaded?` · CPU · ${ram} GB`:''}</small>`:'';
    return `<div class="settings-model-row"><span class="settings-model-dot"></span><div><strong>${esc(p.label)}</strong><small>${p.capabilities.map(r=>`<span>${esc(r==='chat'&&p.apps?.includes('dms')&&!p.apps.includes('coding')?'Chat':modelRoleLabels[r]||r)}</span>`).join(' · ')}</small>${resident}</div>${p.custom?`<button class="icon-button" data-remove-model="${esc(p.id)}" aria-label="Modell aus Auswahl entfernen">${icon('trash')}</button>`:''}</div>`;
  }).join('')||'<p class="settings-help">Noch keine Modellgewichte installiert.</p>';
  renderColibri(data);
  $('#settings-catalog').innerHTML=data.catalog.map(p=>{const queued=data.install_queue.some(q=>q.model===p.id&&['queued','waiting','running'].includes(q.status));return `<article class="settings-catalog-card"><strong>${esc(p.label)}</strong><p>${p.size_gb.toFixed(1)} GB Gewichte${p.gated?' · Hugging Face':''}</p>${p.note?`<small>${esc(p.note)}</small>`:''}<div><button class="${p.installed?'secondary':'primary'} compact" ${p.external?'data-link-colibri':'data-install-model'}="${esc(p.id)}" ${!p.external&&(p.installed||queued)?'disabled':''}>${p.external?'Ordner verknüpfen':p.installed?'Installiert':queued?'Eingereiht':'Installieren'}</button>${p.gated?`<a href="${esc(p.gated)}" target="_blank" rel="noopener">Modellfreigabe ↗</a>`:''}</div></article>`}).join('');
  $('#settings-install-queue').innerHTML=data.install_queue.filter(q=>q.status!=='completed').map(q=>`<p class="settings-help">${esc(data.catalog.find(p=>p.id===q.model)?.label||q.model)} · ${esc({queued:'Wartet',waiting:'Wartet auf den laufenden Download',running:'Wird installiert',failed:'Fehlgeschlagen'}[q.status]||q.status)}${q.error?' · '+esc(q.error):''}</p>`).join('');
  const configured=data.credentials.some(c=>c.id==='huggingface'&&c.configured);
  $('#settings-hf-status').textContent=configured?'Token hinterlegt':'Kein Token hinterlegt';
  $('#settings-hf-status').classList.toggle('configured',configured);
  $('#settings-tailscale-status').textContent=data.tailscale.enabled?'Handy-Zugang aktiviert':'Handy-Zugang ausgeschaltet';
  $('#settings-uncensored-toggle').checked=!!data.uncensored;
  $('#settings-tailscale-toggle').checked=!!data.tailscale.enabled;
  $('#settings-tailscale-toggle').disabled=!data.tailscale.installed;
  if(data.tailscale.installed===false)$('#settings-tailscale-status').textContent='Tailscale ist nicht installiert.';
  else if(data.tailscale.url){const link=document.createElement('a');link.href=data.tailscale.url;link.textContent=data.tailscale.url;$('#settings-tailscale-status').replaceChildren(link);}
  qrToggle.disabled=!data.tailscale.url;
  if(!data.tailscale.url){qrPanel.hidden=true;qrToggle.textContent='QR-Code fürs Handy anzeigen';}
}
settingsButton.onclick=()=>{settingsDialog.showModal();loadSettings(true)};
settingsDesktopButton.onclick=settingsButton.onclick;
$('.settings-tabs').onclick=e=>{const button=e.target.closest('[data-settings-view]');if(!button)return;document.querySelectorAll('[data-settings-view]').forEach(b=>b.classList.toggle('selected',b===button));document.querySelectorAll('[data-settings-section]').forEach(s=>s.hidden=s.dataset.settingsSection!==button.dataset.settingsView)};
$('#settings-defaults').onchange=e=>action(async()=>{const select=e.target.closest('[data-default-role]');if(select){await api('models/select',{role:select.dataset.defaultRole,model:select.value});await loadSettings(true);toast('Standard gespeichert. Deine App-Auswahl bleibt erhalten.')}});
$('#settings-reload').onclick=()=>action(async()=>{await api('models/reload',{});MS.signature='';await loadSettings(true);toast('Konfiguration geladen.')});
$('#settings-catalog').onclick=e=>{const link=e.target.closest('[data-link-colibri]');if(link){localModelForm(link.dataset.linkColibri);return;}const button=e.target.closest('[data-install-model]');if(button)action(async()=>{button.disabled=true;await api('settings/install',{id:button.dataset.installModel});await loadSettings(true);toast(button.dataset.installModel==='laya-colibri'?'Colibri-Installation eingereiht · 5 Mbit/s.':'Installation eingereiht · maximal 8 MB/s.');})};
$('#settings-installed').onclick=e=>{const button=e.target.closest('[data-remove-model]');if(button)action(async()=>{await api('settings/models/remove',{id:button.dataset.removeModel});await loadSettings(true);toast('Aus der Modellauswahl entfernt. Die Gewichte bleiben gespeichert.');})};
$('#settings-key-form').onsubmit=e=>{e.preventDefault();action(async()=>{const button=$('#settings-save-key');button.disabled=true;try{await api('settings/credential',{id:'huggingface',value:$('#settings-hf-token').value});$('#settings-hf-token').value='';await loadSettings(true);toast('Zugang gespeichert.');}finally{button.disabled=false}})};
const uncensoredDialog=document.createElement('dialog');uncensoredDialog.className='sheet';uncensoredDialog.id='uncensored-dialog';
uncensoredDialog.innerHTML=`<div class="dialog-heading"><h2>Unzensierte Modelle einschalten?</h2><button class="icon-button" data-close="uncensored-dialog" aria-label="Schließen">${icon('close')}</button></div><p>Diese Modelle lehnen kaum eine Anfrage ab, und OpenGym filtert ihre Ausgaben nicht. Tabu sind vor allem sexualisierte oder entwürdigende Bilder echter Personen ohne deren Einwilligung, jede sexualisierte Darstellung Minderjähriger, Täuschung und Belästigung. Vieles davon ist strafbar. Für Eingaben, Ergebnisse und deren Weitergabe bist du selbst verantwortlich.</p><button id="uncensored-accept" class="danger wide">Verstanden, einschalten</button>`;document.body.append(uncensoredDialog);
async function setUncensored(enabled){const toggle=$('#settings-uncensored-toggle');toggle.disabled=true;try{await api('settings/uncensored',{enabled,accepted:enabled});}finally{MS.signature='';await loadSettings(true);toggle.disabled=false}}
$('#uncensored-accept').onclick=()=>action(async()=>{uncensoredDialog.close();await setUncensored(true)});
$('#settings-uncensored-toggle').onchange=()=>action(async()=>{const toggle=$('#settings-uncensored-toggle');const enabled=toggle.checked;if(enabled){toggle.checked=false;uncensoredDialog.showModal();return;}await setUncensored(false)});
$('#settings-tailscale-toggle').onchange=()=>action(async()=>{const toggle=$('#settings-tailscale-toggle'),enabled=toggle.checked;toggle.disabled=true;$('#settings-tailscale-status').textContent=enabled?'Wird verbunden …':'Wird ausgeschaltet …';try{await api('settings/tailscale',{enabled});toast(enabled?'Tailscale-Zugang eingerichtet.':'Handy-Zugang ausgeschaltet.');}finally{MS.signature='';await loadSettings(true);toggle.disabled=!MS.data?.tailscale.installed}});
const qrToggle=document.createElement('button');qrToggle.className='secondary';qrToggle.id='settings-qr-toggle';qrToggle.textContent='QR-Code fürs Handy anzeigen';
const qrPanel=document.createElement('div');qrPanel.className='settings-qr';qrPanel.id='settings-qr';qrPanel.hidden=true;qrPanel.innerHTML='<img id="settings-qr-image" alt="QR-Code für den OpenGym-Handy-Zugang"><p>Handy mit demselben Tailnet verbinden und den Code scannen.</p>';
$('#settings-tailscale-toggle').closest('.settings-switch-row').after(qrToggle,qrPanel);
qrToggle.onclick=()=>{if(!MS.data?.tailscale.url){toast('Bitte zuerst den Tailscale-Zugang einschalten.');return;}qrPanel.hidden=!qrPanel.hidden;if(!qrPanel.hidden)$('#settings-qr-image').src='/phone-qr.png?v='+encodeURIComponent(MS.data.tailscale.url);qrToggle.textContent=qrPanel.hidden?'QR-Code fürs Handy anzeigen':'QR-Code ausblenden';};
$('#settings-add-model').onclick=()=>localModelForm();
$('#local-model-template').onchange=syncLocalModelOptions;
$('#add-local-model-form').onsubmit=e=>{e.preventDefault();action(async()=>{const button=$('#local-model-save');button.disabled=true;try{await api('settings/models/add',{label:$('#local-model-label').value,template:$('#local-model-template').value,path:$('#local-model-path').value,...(!colibriOptions.hidden?{ram_gb:Number($('#local-colibri-ram').value),context_size:Number($('#local-colibri-context').value),threads:Number($('#local-colibri-threads').value)}:{}),model_files:{dit:$('#local-model-dit').value,encoder:$('#local-model-encoder').value,vae:$('#local-model-vae').value}});addModelDialog.close();await loadSettings(true);toast('Lokales Modell hinzugefügt.');}finally{button.disabled=false}})};
$('#local-model-browse').onclick=()=>action(async()=>{await openModelBrowser()});
const modelBrowser=document.createElement('dialog');modelBrowser.className='sheet';modelBrowser.id='model-folder-dialog';
modelBrowser.innerHTML=`<div class="dialog-heading"><h2>Modell auswählen</h2><button class="icon-button" data-close="model-folder-dialog" aria-label="Schließen">${icon('close')}</button></div><button id="model-folder-up" class="text-button">← Übergeordnet</button><p id="model-folder-path" class="settings-help"></p><div id="model-folder-entries" class="folder-entries"></div><button id="model-folder-use" class="primary wide">Diesen Ordner verwenden</button>`;document.body.append(modelBrowser);
let modelBrowserPath='';
async function openModelBrowser(path='models'){
  const external=!colibriOptions.hidden;
  if(external&&path==='models')path='';
  const data=await api((external?'coding/directories':'settings/browse')+(path?'?path='+encodeURIComponent(path):''));
  modelBrowserPath=data.path||'';
  $('#model-folder-path').textContent=data.path||(external?'Dieser PC':'OpenWeights');
  $('#model-folder-up').disabled=external?!data.path:!data.parent&&data.path==='';
  $('#model-folder-up').dataset.parent=data.parent||'';
  $('#model-folder-use').disabled=!modelBrowserPath;
  const entries=external?(data.path?data.entries:[...(data.drives||[]),...(data.shortcuts||[])]).map(p=>({...p,directory:true})):data.entries;
  $('#model-folder-entries').innerHTML=entries.map(p=>`<button type="button" class="folder-entry" data-model-path="${esc(p.path)}" data-model-file="${!p.directory}">${icon(p.directory?'folder':'code')}<span>${esc(p.name)}</span></button>`).join('');
  if(!modelBrowser.open)modelBrowser.showModal();
}
$('#model-folder-entries').onclick=e=>{const button=e.target.closest('[data-model-path]');if(!button)return;if(button.dataset.modelFile==='true'){$('#local-model-path').value=button.dataset.modelPath;modelBrowser.close()}else action(()=>openModelBrowser(button.dataset.modelPath))};
$('#model-folder-up').onclick=()=>action(()=>openModelBrowser($('#model-folder-up').dataset.parent));
$('#model-folder-use').onclick=()=>{$('#local-model-path').value=modelBrowserPath;modelBrowser.close()};
loadSettings();setInterval(()=>loadSettings(),5000);

/* Keep the phone header to the wordmark and one action menu. */
(()=>{
  const header=document.querySelector('.header-actions');
  const mobile=window.matchMedia('(max-width:760px), (pointer:coarse)');
  const toggle=document.createElement('button');
  toggle.type='button';toggle.id='mobile-header-toggle';toggle.className='mobile-header-toggle';
  toggle.setAttribute('aria-label','Menü öffnen');toggle.setAttribute('aria-haspopup','menu');
  toggle.setAttribute('aria-expanded','false');toggle.setAttribute('aria-controls','mobile-header-menu');
  toggle.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.6" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1.6" fill="currentColor" stroke="none"/></svg><span class="mobile-menu-dot" hidden></span>';
  const menu=document.createElement('div');
  menu.id='mobile-header-menu';menu.className='mobile-header-menu';menu.hidden=true;
  menu.setAttribute('role','menu');menu.setAttribute('aria-label','Studio-Menü');
  const actions=[['queue-toggle','Warteschlange'],['resources-toggle','Ressourcenmonitor'],['settings-toggle','Einstellungen']];
  for(const [id,label] of actions){
    const source=document.getElementById(id),button=document.createElement('button');
    button.type='button';button.setAttribute('role','menuitem');button.tabIndex=-1;
    button.dataset.headerAction=id;
    button.innerHTML=(source.querySelector('svg')?.outerHTML||'')+'<span>'+label+'</span>';
    if(id==='queue-toggle')button.insertAdjacentHTML('beforeend','<span class="mobile-menu-count" hidden></span>');
    button.onclick=()=>{setOpen(false);source.click()};
    menu.append(button);
  }
  header.append(toggle,menu);
  const buttons=[...menu.querySelectorAll('button')];
  function setOpen(open,focus=false){
    open=!!open&&mobile.matches;menu.hidden=!open;
    toggle.setAttribute('aria-expanded',String(open));
    toggle.setAttribute('aria-label',open?'Menü schließen':'Menü öffnen');
    if(focus)(open?buttons[0]:toggle).focus();
  }
  toggle.onclick=()=>setOpen(menu.hidden,true);
  toggle.onkeydown=e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();setOpen(true);buttons[e.key==='ArrowUp'?buttons.length-1:0].focus()}};
  menu.onkeydown=e=>{
    const index=buttons.indexOf(document.activeElement);
    if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){
      e.preventDefault();const next=e.key==='Home'?0:e.key==='End'?buttons.length-1:(index+(e.key==='ArrowDown'?1:buttons.length-1))%buttons.length;
      buttons[next].focus();
    }else if(e.key==='Tab')setOpen(false);
  };
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!menu.hidden){e.preventDefault();setOpen(false,true)}});
  document.addEventListener('pointerdown',e=>{if(!header.contains(e.target))setOpen(false)});
  document.addEventListener('focusin',e=>{if(!header.contains(e.target))setOpen(false)});
  document.addEventListener('opengym:tab',()=>setOpen(false));
  mobile.addEventListener('change',()=>setOpen(false));
  const queueBadge=document.getElementById('queue-badge');
  function syncQueueCount(){
    const count=menu.querySelector('.mobile-menu-count'),hasJobs=!queueBadge.hidden&&Number(queueBadge.textContent)>0;
    count.textContent=queueBadge.textContent;count.hidden=!hasJobs;
    toggle.querySelector('.mobile-menu-dot').hidden=!hasJobs;
    toggle.classList.toggle('has-notification',hasJobs);
    toggle.setAttribute('aria-description',hasJobs?(document.documentElement.lang==='en'?'Active or queued tasks':'Aktive oder wartende Aufträge'):'');
  }
  new MutationObserver(syncQueueCount).observe(queueBadge,{attributes:true,childList:true,subtree:true,characterData:true});
  syncQueueCount();
  document.addEventListener('opengym:language',syncQueueCount);
})();
