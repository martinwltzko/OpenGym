/* One shared output library, separated by media type without moving any files. */
const SP={view:sessionStorage.getItem('opengym.space')||'images',signature:'',loading:false,items:[],group:null,organizing:false,drag:null,hold:null,suppress:0,ghost:null,speaker:sessionStorage.getItem('opengym.space.speaker')||'',speakers:[]};
const imageSpace=document.createElement('div');imageSpace.className='space-images';imageSpace.id='space-images';
imageSpace.append(...$('#panel-gallery').children);$('#panel-gallery').append(imageSpace);
const spaceTabs=document.createElement('div');spaceTabs.className='space-tabs';spaceTabs.setAttribute('aria-label','Spaces');spaceTabs.setAttribute('role','tablist');
spaceTabs.innerHTML=[['images','Bilder'],['music','Music'],['sound','Sound Effects'],['speech','Sprache']].map(([id,label])=>`<button type="button" role="tab" id="space-tab-${id}" aria-controls="${id==='images'?'space-images':'space-media'}" data-space="${id}">${label}</button>`).join('');
$('#panel-gallery').prepend(spaceTabs);
const spaceMedia=document.createElement('div');spaceMedia.id='space-media';spaceMedia.hidden=true;spaceMedia.setAttribute('role','tabpanel');
spaceMedia.innerHTML=`<div class="spaces-media-header"><button class="icon-button" id="space-media-back" aria-label="Zur Gesamtansicht" hidden>←</button><h2 id="space-media-title"></h2><button class="icon-button" id="space-media-privacy" aria-label="PIN-Schutz" hidden>${spacesLockIcon()}</button><button class="icon-button" id="space-media-rename" aria-label="Gruppe umbenennen" hidden>${icon('edit')}</button><a id="space-media-create" href="#music" data-tab="music">Erstellen ↗</a><button class="icon-button" id="space-media-organize" aria-label="Aufnahmen ordnen">${icon('sort')}</button></div><div id="space-media-outside" class="gallery-outside-drop" hidden>In die Gesamtansicht verschieben</div><div id="space-media-list" class="spaces-media"></div>`;
$('#panel-gallery').append(spaceMedia);
imageSpace.setAttribute('role','tabpanel');
function selectSpace(id){
  if(!['images','music','sound','speech'].includes(id))id='images';
  endMediaDrag(null,true);SP.view=id;SP.group=null;SP.signature='';sessionStorage.setItem('opengym.space',id);
  imageSpace.hidden=id!=='images';spaceMedia.hidden=id==='images';
  spaceTabs.querySelectorAll('[data-space]').forEach(b=>{const active=b.dataset.space===id;b.classList.toggle('selected',active);b.setAttribute('aria-selected',String(active));b.tabIndex=active?0:-1;});
  const route={music:'music',sound:'sound',speech:'voice'}[id];
  $('#space-media-create').dataset.tab=route||'create';$('#space-media-create').href='#'+(route||'create');
  $('#space-media-title').textContent={music:'Music',sound:'Sound Effects',speech:'Sprache'}[id]||'';
  window.OpenGymThumbnails?.renderControls();
  if(id!=='images')loadSpaceMedia();else loadGallery();
}
spaceTabs.onclick=e=>{const button=e.target.closest('[data-space]');if(button)selectSpace(button.dataset.space)};
spaceTabs.onkeydown=e=>{if(!['ArrowLeft','ArrowRight'].includes(e.key))return;e.preventDefault();const buttons=[...spaceTabs.querySelectorAll('[data-space]')];const index=buttons.findIndex(b=>b.dataset.space===SP.view);const next=buttons[(index+(e.key==='ArrowRight'?1:buttons.length-1))%buttons.length];selectSpace(next.dataset.space);next.focus()};
async function loadSpaceMedia(){
  if(SP.loading||SP.view==='images')return;SP.loading=true;const view=SP.view;
  try{
    const data=await api('spaces?kind='+view+(SP.group?'&group='+encodeURIComponent(SP.group.id):'')+(view==='speech'&&SP.speaker?'&speaker='+encodeURIComponent(SP.speaker):''));if(SP.view!==view)return;
    if(data.group?.private&&(data.group.privacy_scopes||[data.group.privacy_scope]).some(scope=>!window.OpenGymPrivacy?.hasKey(scope))){SP.group=null;SP.items=[];SP.signature='';queueMicrotask(()=>loadSpaceMedia());return;}
    data.items=privateSpaceItems(data.items);
    const signature=JSON.stringify([view,data]);if(signature===SP.signature)return;SP.signature=signature;SP.items=data.items;SP.group=data.group;SP.speakers=data.speakers||[];renderSpaceMedia();
  }catch(e){if(S.tab==='gallery')toast(e.message)}finally{SP.loading=false}
}
function renderSpaceMedia(){
  const list=$('#space-media-list');list.classList.toggle('organizing',SP.organizing);
  const playing=new Map([...list.querySelectorAll('audio')].map(a=>[a.getAttribute('src'),{time:a.currentTime,paused:a.paused}]));
  const descriptions=new Set([...list.querySelectorAll('[data-media-item]:has(.asset-caption[open])')].map(row=>row.dataset.mediaItem));
  const caption=c=>String(c.prompt||'').length>160?`<details class="asset-caption"><summary><span class="asset-caption-preview" translate="no">${esc(c.prompt)}</span><span class="asset-caption-toggle">Beschreibung</span></summary><p translate="no">${esc(c.prompt)}</p></details>`:`<p>${esc(c.prompt)}</p>`;
  $('#space-media-back').hidden=!SP.group;$('#space-media-rename').hidden=!SP.group;$('#space-media-privacy').hidden=!SP.group;
  $('#space-media-outside').hidden=!SP.group||!SP.organizing;
  $('#space-media-create').hidden=!!SP.group;
  $('#space-media-title').textContent=SP.group?.name||{music:'Music',sound:'Sound Effects',speech:'Sprache'}[SP.view]||'';
  const organize=$('#space-media-organize');organize.setAttribute('aria-label',SP.organizing?'Ordnen beenden':'Aufnahmen ordnen');organize.classList.toggle('organizing-done',SP.organizing);organize.innerHTML=SP.organizing?'<span>Fertig</span>':icon('sort');
  list.innerHTML=SP.items.length?SP.items.map((c,i)=>c.type==='group'?`<article class="card post audio-folder" data-media-group="${esc(c.group_id)}">${SP.organizing?`<button class="gallery-remove" data-media-dissolve="${i}" aria-label="Gruppe auflösen">−</button>`:''}${SP.organizing&&c.private?`<button class="privacy-folder-delete" data-media-destroy="${i}" aria-label="Ordner samt Inhalt löschen">${icon('trash')}</button>`:''}<button type="button" class="icon-button privacy-folder-button" data-media-pin="${i}" aria-label="PIN-Schutz">${spacesLockIcon()}</button><button class="audio-folder-open" data-media-open="${i}"><span class="audio-folder-cover ${c.locked?'private-folder-cover':''}">${c.cover_url?`<img class="folder-public-cover" src="${esc(c.cover_url)}" alt="">`:c.locked?spacesLockIcon():[0,1,2,3].map(index=>c.previews?.[index]?`<img src="${esc(c.previews[index])}" alt="" loading="lazy">`:icon(SP.view==='speech'?'voice':'audio')).join('')}</span><strong translate="no">${esc(c.name)}</strong><small>${c.locked?'Mit PIN entsperren':`${c.count} Aufnahmen`}</small></button></article>`:
    `<article class="card audio-clip post" data-media-item="${esc(c.id)}">${SP.organizing?`<button class="gallery-remove" data-media-delete="${i}" aria-label="Aufnahme löschen">−</button>${SP.group?`<button class="gallery-ungroup" data-media-remove="${i}" aria-label="Aufnahme aus Gruppe entfernen">↗</button>`:''}`:''}<div class="audio-clip-heading media-drag-handle" data-media-drag="${esc(c.id)}">${window.OpenGymThumbnails?.cover(c)||`<span class="audio-avatar">${icon(SP.view==='speech'?'voice':'audio')}</span>`}<div><strong>${esc(SP.view==='speech'?c.speaker_name:c.model)}</strong><small>${esc(age(c.created_at))} · ${Number(c.duration).toFixed(1)} s</small></div>${window.OpenGymThumbnails?.tools(c)||''}</div>${caption(c)}<audio controls preload="none" src="${esc(c.url)}"></audio><div class="audio-clip-actions"><a href="${esc(c.url)}?download=true" download>WAV herunterladen</a><a href="${esc(c.meta_url)}?download=true" download>Metadaten</a></div></article>`).join(''):'<div class="empty"><p>Noch keine Aufnahmen.</p></div>';
  for(const row of list.querySelectorAll('[data-media-item]'))if(descriptions.has(row.dataset.mediaItem)&&row.querySelector('.asset-caption'))row.querySelector('.asset-caption').open=true;
  for(const audio of list.querySelectorAll('audio')){
    const saved=playing.get(audio.getAttribute('src'));if(!saved||(!saved.time&&saved.paused))continue;
    audio.addEventListener('loadedmetadata',()=>{audio.currentTime=Math.min(saved.time,Number.isFinite(audio.duration)?audio.duration:saved.time);if(!saved.paused)audio.play().catch(()=>{});},{once:true});
    audio.preload='metadata';audio.load();
  }
  window.OpenGymThumbnails?.renderControls();
}
function organizeMedia(value){SP.organizing=value;renderSpaceMedia()}
async function refreshMedia(){SP.signature='';await loadSpaceMedia()}
$('#space-media-organize').onclick=()=>organizeMedia(!SP.organizing);
$('#space-media-back').onclick=()=>{SP.group=null;refreshMedia()};
$('#space-media-privacy').onclick=()=>action(()=>window.OpenGymPrivacy.manage(SP.group.privacy_scope||'space:'+SP.group.id));
$('#space-media-rename').onclick=()=>{$('#gallery-name-input').value=SP.group.name;galleryConfirm('Gruppe umbenennen','','Speichern',async()=>{await api('gallery/group/rename',{id:SP.group.id,name:$('#gallery-name-input').value});await refreshMedia()},true)};
$('#space-media-list').onclick=e=>{
  if(Date.now()<SP.suppress||e.target.closest('.asset-thumb-tools'))return;
  const destroy=e.target.closest('[data-media-destroy]');if(destroy){const item=SP.items[+destroy.dataset.mediaDestroy];galleryConfirm('Geschützten Ordner löschen?',`„${item.name}“ und alle enthaltenen Dateien dauerhaft löschen? Dafür ist keine PIN nötig.`,'Löschen',async()=>{await api('privacy/delete',{scope:'space:'+item.group_id});await refreshMedia()});return;}
  const pin=e.target.closest('[data-media-pin]');if(pin){const item=SP.items[+pin.dataset.mediaPin];action(()=>window.OpenGymPrivacy.manage(item.privacy_scope||'space:'+item.group_id));return;}
  const open=e.target.closest('[data-media-open]');if(open){const item=SP.items[+open.dataset.mediaOpen];action(async()=>{if(!(await unlockSpaceFolder(item)))return;SP.group={id:item.group_id,name:item.name,privacy_scope:item.privacy_scope,private:item.private};await refreshMedia();});return;}
  const dissolve=e.target.closest('[data-media-dissolve]');if(dissolve){const item=SP.items[+dissolve.dataset.mediaDissolve];action(async()=>{if(!(await unlockSpaceFolder(item)))return;galleryConfirm('Gruppe auflösen?',`„${item.name}“ wird aufgelöst. Alle Aufnahmen bleiben erhalten und erscheinen wieder einzeln.${item.private&&item.privacy_scope?.startsWith('space:')?' Der PIN-Schutz dieses Ordners wird dabei entfernt.':''}`,'Auflösen',async()=>{await api('gallery/group/dissolve',{id:item.group_id});await refreshMedia()});});return;}
  const remove=e.target.closest('[data-media-delete]');if(remove){const item=SP.items[+remove.dataset.mediaDelete];galleryConfirm('Aufnahme löschen?','Die Audiodatei und ihre Metadaten werden von diesem PC gelöscht.','Löschen',async()=>{await api('gallery/delete',{image:item.id});await refreshMedia()});return;}
  const ungroup=e.target.closest('[data-media-remove]');if(ungroup)action(async()=>{await api('gallery/group/remove',{image:SP.items[+ungroup.dataset.mediaRemove].id});await refreshMedia()});
};
$('#space-media-list').addEventListener('contextmenu',e=>{if(e.target.closest('[data-media-drag]'))e.preventDefault()});
$('#space-media-list').addEventListener('pointerdown',e=>{
  const handle=e.target.closest('[data-media-drag]');if(!handle||e.button!==0||e.target.closest('.asset-thumb-tools'))return;
  SP.drag={id:handle.dataset.mediaDrag,x:e.clientX,y:e.clientY,type:e.pointerType,pointer:e.pointerId,active:false,allowed:SP.organizing};
  if(!SP.organizing)SP.hold=setTimeout(()=>{if(!SP.drag)return;$('#space-media-list').setPointerCapture(SP.drag.pointer);SP.drag.allowed=true;organizeMedia(true);SP.suppress=Date.now()+1000},550);
});
const mediaDropTarget=e=>e?document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-media-item],[data-media-group],#space-media-outside'):null;
window.addEventListener('pointermove',e=>{
  const d=SP.drag;if(!d)return;const distance=Math.hypot(e.clientX-d.x,e.clientY-d.y);if(distance>10)clearTimeout(SP.hold);
  if(!d.active&&distance>10&&(d.allowed||d.type==='mouse')){
    $('#space-media-list').setPointerCapture(d.pointer);if(!SP.organizing)organizeMedia(true);d.active=true;
    SP.ghost=document.createElement('div');SP.ghost.className='gallery-drag-ghost audio-drag-ghost';SP.ghost.innerHTML=icon(SP.view==='speech'?'voice':'audio');document.body.append(SP.ghost);
  }
  if(!d.active)return;e.preventDefault();SP.ghost.style.left=e.clientX-45+'px';SP.ghost.style.top=e.clientY-45+'px';
  document.querySelectorAll('.media-drop-target').forEach(n=>n.classList.remove('media-drop-target','gallery-drop-target'));
  const target=mediaDropTarget(e);if(target&&target.dataset.mediaItem!==d.id)target.classList.add('media-drop-target','gallery-drop-target');
  if(e.clientY<100)window.scrollBy(0,-12);else if(e.clientY>innerHeight-160)window.scrollBy(0,12);
},{passive:false});
function endMediaDrag(e,cancelled=false){
  clearTimeout(SP.hold);const d=SP.drag;if(!d)return;SP.drag=null;SP.ghost?.remove();SP.ghost=null;
  const target=!cancelled&&d.active?mediaDropTarget(e):null;if(d.active||SP.organizing)SP.suppress=Date.now()+550;
  document.querySelectorAll('.media-drop-target').forEach(n=>n.classList.remove('media-drop-target','gallery-drop-target'));
  if(!target||target.dataset.mediaItem===d.id)return;
  action(async()=>{if(target.id==='space-media-outside')await api('gallery/group/remove',{image:d.id});else await api('gallery/group',{image:d.id,target_image:target.dataset.mediaItem||null,target_group:target.dataset.mediaGroup||null});await refreshMedia()});
}
window.addEventListener('pointerup',e=>endMediaDrag(e));window.addEventListener('pointercancel',e=>endMediaDrag(e,true));
document.addEventListener('opengym:tab',e=>{if(e.detail==='gallery'&&SP.view!=='images')loadSpaceMedia()});
document.addEventListener('opengym:privacy-lock',event=>{if(!event.detail.scope.startsWith('space:'))return;$('#space-media-list').replaceChildren();SP.group=null;SP.items=[];SP.signature='';});
document.addEventListener('opengym:privacy-change',()=>{SP.signature='';if(SP.view!=='images')loadSpaceMedia();});
setInterval(()=>{if(S.tab==='gallery'&&SP.view!=='images')loadSpaceMedia()},3500);
selectSpace(SP.view);
