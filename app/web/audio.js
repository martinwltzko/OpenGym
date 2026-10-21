/* Audio providers share the studio queue; browsing never loads model weights. */
const A = {mode:'sound_effects',models:[],loading:false,signature:'',modelSignature:'',lastJob:''};
$('#panel-audio').innerHTML = `<div id="audio-install" class="card audio-install" role="status" hidden></div><form id="audio-form" class="composer card"><div class="audio-modes" aria-label="Audiomodus"><button type="button" data-audio-mode="sound_effects" class="selected">Soundeffekte</button><button type="button" data-audio-mode="music">Musik</button></div><label>Modell<select id="audio-model"></select></label><p id="audio-model-status" class="audio-status" role="status"></p><label>Beschreibung<textarea id="audio-prompt" rows="4" required maxlength="3000" placeholder="Regen auf einem Blechdach, fernes Donnergrollen …"></textarea></label><div class="field-row"><label>Dauer in Sekunden<input id="audio-duration" type="number" min="1" max="120" value="10" required></label><label id="audio-bpm-field" hidden>Tempo · BPM<input id="audio-bpm" type="number" min="30" max="300" value="120"></label></div><div id="audio-song-options" class="audio-options" hidden><label class="checkbox"><input type="checkbox" id="audio-instrumental" checked>Instrumental</label><label id="audio-lyrics-field" hidden>Songtext<textarea id="audio-lyrics" rows="5" maxlength="4000" placeholder="[Verse]\n…\n[Chorus]\n…"></textarea></label><label id="audio-language-field" hidden>Sprache<select id="audio-language"><option value="en">Englisch</option><option value="de">Deutsch</option><option value="es">Spanisch</option><option value="fr">Französisch</option><option value="ja">Japanisch</option><option value="zh">Chinesisch</option></select></label><label class="checkbox"><input id="audio-planner" type="checkbox">Musikplaner verwenden</label><p class="audio-hint">Der zusätzliche Sprachmodell-Schritt plant die Komposition und braucht mehr Zeit.</p></div><details><summary>Seed</summary><div class="field-row audio-seed-row"><label class="checkbox"><input type="checkbox" id="audio-random" checked>Zufällig</label><label>Seed<input id="audio-seed" type="number" value="42" min="0" max="4294967295"></label></div></details><button id="audio-submit" class="primary wide" disabled>${icon('audio')}<span>Audio erzeugen</span></button></form><h2 class="audio-library-heading">Aufnahmen</h2><div id="audio-clips" class="audio-clips"></div><details class="card audio-model-settings"><summary>Modellverwaltung</summary><p class="audio-hint">Modelle und Adapter: data/models.json</p><div id="model-bindings"></div><button id="reload-models" class="secondary wide" type="button">Konfiguration neu einlesen</button></details>`;

function audioSelection(){return A.models.find(m=>m.id===$('#audio-model').value)}
function updateAudioModel(){
  const model=audioSelection(),ace=model?.family==='ace_step';
  $('#audio-model-status').textContent=model?(model.installed?'Installiert · wird beim Erzeugen geladen':'Installation läuft …'):'Modelle werden geladen …';
  $('#audio-submit').disabled=!model?.installed;
  $('#audio-submit span').textContent=S.state?.job.active?'Audio einreihen':'Audio erzeugen';
  $('#audio-duration').max=model?.max_duration||120;
  if(+$('#audio-duration').value>+$('#audio-duration').max)$('#audio-duration').value=$('#audio-duration').max;
  $('#audio-song-options').hidden=!ace;$('#audio-bpm-field').hidden=!ace;
  $('#audio-lyrics-field').hidden=!ace||$('#audio-instrumental').checked;
  $('#audio-language-field').hidden=!ace||$('#audio-instrumental').checked;
}
function renderAudioModels(){
  const previous=sessionStorage.getItem('opengym.model.'+A.mode)||$('#audio-model').value;
  const models=A.models.filter(m=>m.installed&&m.capabilities.includes(A.mode));
  $('#audio-model').innerHTML=models.map(m=>`<option value="${esc(m.id)}">${esc(m.label)}</option>`).join('');
  $('#audio-model').value=models.some(m=>m.id===previous)?previous:models.some(m=>m.id===A.defaults?.[A.mode])?A.defaults[A.mode]:models[0]?.id||'';
  updateAudioModel();
}
$('#audio-model').onchange=()=>{sessionStorage.setItem('opengym.model.'+A.mode,$('#audio-model').value);updateAudioModel()};$('#audio-instrumental').onchange=updateAudioModel;
document.querySelector('.audio-modes').onclick=e=>{
  const button=e.target.closest('[data-audio-mode]');if(!button)return;
  A.mode=button.dataset.audioMode;
  document.querySelectorAll('[data-audio-mode]').forEach(b=>b.classList.toggle('selected',b===button));
  $('#audio-prompt').placeholder=A.mode==='music'?'Warmer Jazz mit Klavier, Kontrabass und sanften Drums …':'Regen auf einem Blechdach, fernes Donnergrollen …';
  renderAudioModels();
};
$('#audio-form').onsubmit=e=>{e.preventDefault();action(async()=>{
  $('#audio-submit').disabled=true;
  try{
    const result=await api('audio/generate',{mode:A.mode,model:$('#audio-model').value,prompt:$('#audio-prompt').value,
      duration:+$('#audio-duration').value,bpm:+$('#audio-bpm').value,lyrics:$('#audio-lyrics').value,
      instrumental:$('#audio-instrumental').checked,language:$('#audio-language').value,
      planner:$('#audio-planner').checked,randomize:$('#audio-random').checked,seed:+$('#audio-seed').value});
    submitted(result);
  }finally{updateAudioModel()}
})};
async function loadAudio(){
  if(A.loading)return;A.loading=true;
  try{
    const [data,library]=await Promise.all([api('audio/models'),api('audio/clips')]);
    A.models=data.providers;A.defaults=data.defaults;
    const signature=JSON.stringify([data.providers,data.defaults]);
    if(signature!==A.modelSignature){A.modelSignature=signature;renderAudioModels()}else updateAudioModel();
    const install=data.installation,notice=$('#audio-install');
    notice.hidden=A.models.every(m=>m.installed);
    if(!notice.hidden){const fraction=install.file_total?Math.min(100,100*install.file_bytes/install.file_total):0;
      notice.innerHTML=`<strong>${install.stage==='failed'?'Installation angehalten':'Audio wird installiert'}</strong><p>${esc(install.provider||'')} · ${esc(install.description||'Unter Einstellungen → Modelle fortsetzen.')}</p>${install.file_total?`<p>${esc(install.file)} · ${(install.file_bytes/1e9).toFixed(2)} / ${(install.file_total/1e9).toFixed(2)} GB · maximal 8 MB/s</p><div class="progress"><span style="width:${fraction}%"></span></div>`:install.stage==='runtime'?`<p>${data.transfer?.actual_MBps?Number(data.transfer.actual_MBps).toFixed(1)+' MB/s · ':''}Limit: 8 MB/s</p><span class="spinner" aria-label="Laufzeit wird installiert"></span>`:''}`;
    }
    const clipsSignature=JSON.stringify(library.clips);
    if(A.signature!==clipsSignature){
      A.signature=clipsSignature;
      $('#audio-clips').innerHTML=library.clips.length?library.clips.map(c=>`<article class="card audio-clip"><div class="audio-clip-heading"><span class="audio-avatar">${icon('audio')}</span><div><strong>${esc(c.model)}</strong><small>${esc(age(c.created_at))} · ${Number(c.duration).toFixed(1)} s</small></div></div><p>${esc(c.prompt)}</p><audio controls preload="none" src="${esc(c.url)}"></audio><div class="audio-clip-actions"><a href="${esc(c.url)}?download=true" download>WAV herunterladen</a><a href="${esc(c.meta_url)}?download=true" download>Metadaten</a></div></article>`).join(''):'<div class="empty"><p>Noch keine Aufnahmen.</p></div>';
    }
  }catch(e){if(['music','sound'].includes(S.tab))toast(e.message)}finally{A.loading=false}
}
const modelRoleLabels={text_to_image:'Bilder',image_edit:'Bildbearbeitung',chat:'Chat & Coding',orchestration:'Hilfsmodell',speech:'Stimme',sound_effects:'Soundeffekte',music:'Musik',decision:'Entscheidungen'};
async function loadModelBindings(){const data=await api('models');$('#model-bindings').innerHTML=Object.entries(data.defaults).map(([role,id])=>`<label class="field-row">${esc(modelRoleLabels[role]||role)}<select data-model-role="${esc(role)}">${data.providers.filter(p=>p.capabilities.includes(role)).map(p=>`<option value="${esc(p.id)}" ${id===p.id?'selected':''}>${esc(p.label)}</option>`).join('')}</select></label>`).join('')}
$('#model-bindings').onchange=e=>action(async()=>{const select=e.target.closest('[data-model-role]');if(!select)return;try{await api('models/select',{role:select.dataset.modelRole,model:select.value});toast('Standardmodell gespeichert.');A.modelSignature='';await loadAudio()}finally{await loadModelBindings()}});
$('#reload-models').onclick=()=>action(async()=>{await api('models/reload',{});A.modelSignature='';await Promise.all([loadModelBindings(),loadAudio()]);toast('Modellkonfiguration geladen.');});
document.querySelector('.audio-model-settings').addEventListener('toggle',e=>{if(e.target.open)action(loadModelBindings)});

// Retain the actual player across queue polling so playback is never restarted.
const audioBaseRenderQueue=renderQueue;
renderQueue=function(){const old=$('#queue-audio-player');audioBaseRenderQueue();const job=S.state?.job;
  if(!job||job.active||job.phase!=='completed'||!['sound','audio'].includes(job.kind))return;
  const url=job.results?.[job.model]?.files?.find(p=>/\.wav$/i.test(p));if(!url)return;
  const wrapper=document.createElement('div');wrapper.className='queue-audio';
  const player=old||document.createElement('audio');player.id='queue-audio-player';player.controls=true;player.preload='none';
  if(player.getAttribute('src')!==url)player.src=url;wrapper.append(player);
  $('#queue-content').prepend(wrapper);
};
window.addEventListener('hashchange',()=>{if(['music','sound'].includes(S.tab))loadAudio()});
document.addEventListener('click',e=>{if(e.target.closest('[data-nav="music"],[data-nav="sound"]'))syncAudioTab()});
setInterval(()=>{if(['music','sound'].includes(S.tab))loadAudio()},3000);
if(['music','sound'].includes(S.tab))loadAudio();

function syncAudioTab(){
  if(!['music','sound'].includes(S.tab))return;
  const mode=S.tab==='music'?'music':'sound_effects';
  if(A.mode!==mode){A.mode=mode;renderAudioModels();}
  $('#audio-prompt').placeholder=mode==='music'?'Warmer Jazz mit Klavier, Kontrabass und sanften Drums …':'Regen auf einem Blechdach, fernes Donnergrollen …';
  loadAudio();
}
document.addEventListener('opengym:tab',syncAudioTab);
syncAudioTab();
