/* Shared image folders, touch sorting and deletion in the gallery's organize mode. */
const G = {group: null, organizing: false, loading: false, drag: null, hold: null, suppress: 0, ghost: null, savingOrder: false};
function spacesLockIcon(){return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/><path d="M12 14v3"/></svg>';}
async function unlockSpaceFolder(item){
  for(const scope of item.privacy_scopes||[item.privacy_scope])if(scope&&item.private&&!window.OpenGymPrivacy?.hasKey(scope)){
    if(!(await window.OpenGymPrivacy.unlock(scope)))return false;
  }
  return true;
}
function privateSpaceItems(items){
  return items.flatMap(item=>{
    if(item.type==='group'&&item.private&&(item.privacy_scopes||[item.privacy_scope]).some(scope=>!window.OpenGymPrivacy?.hasKey(scope)))return [{...item,locked:true,name:item.public_name||'Geschützter Ordner',count:0,previews:[]}];
    const scope=item.url&&window.OpenGymPrivacy?.scopeFor(item.url);
    return scope&&!window.OpenGymPrivacy?.hasKey(scope)?[]:[item];
  });
}
const galleryBar = document.createElement('div');
galleryBar.className = 'gallery-folder-heading';
galleryBar.hidden = true;
galleryBar.innerHTML = `<button class="icon-button" id="gallery-back" aria-label="Zur Gesamtansicht">←</button><h2 id="gallery-group-name"></h2><button class="icon-button" id="gallery-privacy" aria-label="PIN-Schutz">${spacesLockIcon()}</button><button class="icon-button" id="gallery-rename" aria-label="Gruppe umbenennen">${icon('edit')}</button>`;
$('.feed-toolbar').before(galleryBar);
const organizeButton = document.createElement('button');
organizeButton.className = 'icon-button';
organizeButton.id = 'gallery-organize';
organizeButton.setAttribute('aria-label', 'Galerie ordnen');
organizeButton.innerHTML = icon('sort');
$('#layout-toggle').before(organizeButton);
const outsideDrop = document.createElement('div');
outsideDrop.className = 'gallery-outside-drop';
outsideDrop.id = 'gallery-outside-drop';
outsideDrop.dataset.dropOutside = 'true';
outsideDrop.textContent = 'In die Gesamtansicht verschieben';
outsideDrop.hidden = true;
$('#gallery').before(outsideDrop);
const orderHint=document.createElement('p');orderHint.className='gallery-order-hint';orderHint.hidden=true;orderHint.textContent='Zum Sortieren an den Rand ziehen. Die Mitte gruppiert Bilder. Alternativ die Pfeiltasten am Bild verwenden.';outsideDrop.after(orderHint);
const galleryDialog = document.createElement('dialog');
galleryDialog.className = 'sheet confirm-dialog';
galleryDialog.id = 'gallery-action-dialog';
galleryDialog.innerHTML = '<h2 id="gallery-action-title"></h2><p id="gallery-action-description"></p><form id="gallery-rename-form" class="project-form" hidden><label>Gruppenname<input id="gallery-name-input" maxlength="80" required></label></form><div class="confirm-actions"><button class="secondary" id="gallery-action-cancel">Abbrechen</button><button class="danger" id="gallery-action-confirm">Löschen</button></div>';
document.body.append(galleryDialog);
let galleryAction = null;
$('#gallery-action-cancel').onclick = () => galleryDialog.close();
$('#gallery-action-confirm').onclick = () => action(async () => {
  const button = $('#gallery-action-confirm');
  button.disabled = true;
  try { await galleryAction(); galleryDialog.close(); await loadGallery(true); }
  finally { button.disabled = false; }
});
$('#gallery-rename-form').onsubmit = e => { e.preventDefault(); $('#gallery-action-confirm').click(); };
function galleryConfirm(title, description, label, callback, rename = false) {
  $('#gallery-action-title').textContent = title;
  $('#gallery-action-description').textContent = description;
  $('#gallery-action-confirm').textContent = label;
  $('#gallery-action-confirm').className = rename ? 'primary' : 'danger';
  $('#gallery-rename-form').hidden = !rename;
  galleryAction = callback;
  galleryDialog.showModal();
  if (rename) $('#gallery-name-input').focus();
}
function setOrganizing(value) {
  G.organizing = value;
  orderHint.hidden = !value;
  if (value) { S.layout = 'grid'; localStorage.setItem('opengym.layout', 'grid'); }
  organizeButton.setAttribute('aria-label', value ? 'Ordnen beenden' : 'Galerie ordnen');
  organizeButton.classList.toggle('organizing-done', value);
  organizeButton.innerHTML = value ? '<span>Fertig</span>' : icon('sort');
  outsideDrop.hidden = !value || !G.group;
  renderGallery(S.galleryTotal || 0);
}
organizeButton.onclick = () => setOrganizing(!G.organizing);
$('#gallery-back').onclick = () => { G.group = null; S.page = 1; S.galleryRevision = ''; loadGallery(true); };
$('#gallery-privacy').onclick=()=>action(()=>window.OpenGymPrivacy.manage(G.group.privacy_scope||'space:'+G.group.id));
$('#gallery-rename').onclick = () => {
  $('#gallery-name-input').value = G.group.name;
  galleryConfirm('Gruppe umbenennen', '', 'Speichern', async () => {
    await api('gallery/group/rename', {id:G.group.id, name:$('#gallery-name-input').value});
  }, true);
};

loadGallery = async function(force = false) {
  if (G.loading || G.savingOrder || G.drag?.active) return;
  G.loading = true;
  try {
    const data = await api(`gallery?page=${S.page}&model=${encodeURIComponent(S.filter)}${G.group ? '&group='+encodeURIComponent(G.group.id) : ''}`);
    if(data.group?.private&&(data.group.privacy_scopes||[data.group.privacy_scope]).some(scope=>!window.OpenGymPrivacy?.hasKey(scope))){G.group=null;S.items=[];S.galleryRevision='';queueMicrotask(()=>loadGallery(true));return;}
    data.items=privateSpaceItems(data.items);
    S.page = data.page; S.pages = data.pages; S.galleryTotal = data.total;
    G.group = data.group || null;
    galleryBar.hidden = !G.group;
    $('.studio-shortcuts').hidden = !!G.group;
    $('#gallery-filters').hidden = !!G.group;
    if (G.group) $('#gallery-group-name').textContent = G.group.name;
    outsideDrop.hidden = !G.organizing || !G.group;
    const revision = data.revision + S.page + S.filter + (G.group?.id || '');
    if (force || S.galleryRevision !== revision) {
      S.galleryRevision = revision; S.items = data.items;
      renderGallery(data.total);
    }
  } catch (e) { if (S.online) toast(e.message); }
  finally { G.loading = false; }
};

function galleryOrderControls(item,index) {
  if(!G.organizing)return '';
  const first=S.page===1&&index===0,last=S.page===S.pages&&index===S.items.length-1;
  return `<div class="gallery-order-controls" role="group" aria-label="Bildreihenfolge"><button type="button" data-order-item="${esc(item.id)}" data-order-direction="-1" aria-label="Nach vorne verschieben" ${first?'disabled':''}>←</button><button type="button" data-order-item="${esc(item.id)}" data-order-direction="1" aria-label="Nach hinten verschieben" ${last?'disabled':''}>→</button></div>`;
}
async function moveGalleryItem(data) {
  if(G.savingOrder)return;
  G.savingOrder=true;
  $('#gallery').setAttribute('aria-busy','true');
  try { await api('gallery/order',{...data,group:G.group?.id||null,model:S.filter});S.galleryRevision=''; }
  finally { G.savingOrder=false;$('#gallery').removeAttribute('aria-busy'); }
  await loadGallery(true);
  const button=[...document.querySelectorAll('[data-order-item]')].find(b=>b.dataset.orderItem===data.item&&Number(b.dataset.orderDirection)===data.direction);
  button?.focus({preventScroll:true});
}

renderGallery = function(total) {
  const grid = S.layout === 'grid' || G.organizing;
  $('#gallery').className = 'feed' + (grid ? ' grid' : '') + (G.organizing ? ' organizing' : '');
  $('#layout-toggle').innerHTML = icon(grid ? 'feed' : 'grid');
  $('#layout-toggle').setAttribute('aria-label', grid ? 'Zur Feedansicht wechseln' : 'Zur Rasteransicht wechseln');
  $('#layout-toggle').hidden = G.organizing;
  $('#gallery').innerHTML = S.items.length ? S.items.map((p, index) => {
    if (p.type === 'group') return `<article class="post gallery-group" data-sort-item="${esc(p.id)}" data-drop-group="${esc(p.group_id)}">${G.organizing ? `<button class="gallery-remove" data-dissolve-group="${esc(p.group_id)}" aria-label="Gruppe auflösen: ${esc(p.name)}">−</button>` : ''}${G.organizing&&p.private?`<button class="privacy-folder-delete" data-delete-private-folder="${index}" aria-label="Ordner samt Inhalt löschen">${icon('trash')}</button>`:''}<button type="button" class="icon-button privacy-folder-button" data-folder-pin="${index}" aria-label="PIN-Schutz">${spacesLockIcon()}</button><button class="group-cover" data-drag-item="${esc(p.id)}" data-open-group="${index}" aria-label="Gruppe öffnen: ${esc(p.name)}"><span class="group-mosaic ${p.locked?'private-folder-cover':''}">${p.cover_url?`<img class="folder-public-cover" src="${esc(p.cover_url)}" alt="">`:p.locked?spacesLockIcon():p.previews.map(url => `<img src="${esc(url)}" alt="" loading="lazy" draggable="false">`).join('')}</span><span class="group-caption"><strong translate="no">${esc(p.name)}</strong><span>${p.locked?'Mit PIN entsperren':`${p.count} Bilder`}</span></span></button>${galleryOrderControls(p,index)}</article>`;
    return `<article class="post" data-sort-item="${esc(p.id)}" data-drop-image="${esc(p.id)}">${G.organizing ? `<button class="gallery-remove" data-delete-image="${index}" aria-label="Bild löschen">−</button>${G.group ? `<button class="gallery-ungroup" data-ungroup-image="${index}" aria-label="Bild aus Gruppe entfernen">↗</button>` : ''}` : ''}${window.OpenGymThumbnails?.tools(p)||''}<div class="post-heading"><span class="avatar ${p.model === 'MOSS' ? '' : 'qwen-avatar'}">${p.model === 'MOSS' ? 'M' : 'Q'}</span><div class="post-identity"><strong>${esc(p.model)}</strong><span>${esc(age(p.created_at))}</span></div><button class="icon-button" data-view="${index}" aria-label="Bild vergrößern">${icon('image')}</button></div><button class="post-image" data-view="${index}" data-drag-image="${esc(p.id)}" data-drag-item="${esc(p.id)}" aria-label="Bild in voller Größe ansehen"><img src="${esc(grid&&p.thumbnail?.url?p.thumbnail.url:p.url)}" alt="${esc(p.prompt || 'Generiertes Bild')}" loading="lazy" decoding="async" draggable="false"></button>${galleryOrderControls(p,index)}<div class="post-actions"><button class="edit-action" data-edit="${index}">${icon('edit')}<span>Bearbeiten</span></button><a class="icon-button download" href="${esc(p.url)}?download=true" download aria-label="Bild herunterladen">${icon('download')}</a><a class="icon-button" href="${esc(p.meta_url)}?download=true" download aria-label="Metadaten herunterladen">${icon('info')}</a></div><div class="post-caption"><p><strong>${esc(p.model)}</strong>${esc(p.prompt || '')}</p><div class="post-meta">${esc(date(p.created_at))}</div></div></article>`;
  }).join('') : `<div class="empty">${icon('image')}<h3>${G.group ? 'Gruppe leer' : 'Keine Bilder'}</h3></div>`;
  $('#gallery-pagination').innerHTML = total ? `<button id="gallery-prev" ${S.page === 1 ? 'disabled' : ''}>← Neuere</button><span>${S.page} / ${S.pages}</span><button id="gallery-next" ${S.page === S.pages ? 'disabled' : ''}>Ältere →</button>` : '';
  const changePage = async delta => {
    S.page += delta;
    await loadGallery(true);
    window.scrollTo({top:0,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
  };
  if ($('#gallery-prev')) $('#gallery-prev').onclick = () => changePage(-1);
  if ($('#gallery-next')) $('#gallery-next').onclick = () => changePage(1);
};
$('#gallery').onclick = e => {
  if (Date.now() < G.suppress || G.savingOrder || e.target.closest('.asset-thumb-tools')) return;
  const destroy=e.target.closest('[data-delete-private-folder]');if(destroy){const item=S.items[+destroy.dataset.deletePrivateFolder];galleryConfirm('Geschützten Ordner löschen?',`„${item.name}“ und alle enthaltenen Dateien dauerhaft löschen? Dafür ist keine PIN nötig.`,'Löschen',()=>api('privacy/delete',{scope:'space:'+item.group_id}));return;}
  const pin=e.target.closest('[data-folder-pin]');if(pin){const item=S.items[+pin.dataset.folderPin];action(()=>window.OpenGymPrivacy.manage(item.privacy_scope||'space:'+item.group_id));return;}
  const reorder=e.target.closest('[data-order-item]');
  if(reorder){action(()=>moveGalleryItem({item:reorder.dataset.orderItem,direction:Number(reorder.dataset.orderDirection)}));return;}
  const group = e.target.closest('[data-open-group]');
  if (group) {
    const item = S.items[+group.dataset.openGroup];
    action(async()=>{
    if(!(await unlockSpaceFolder(item)))return;
    G.group = {id:item.group_id, name:item.name,privacy_scope:item.privacy_scope,private:item.private}; S.page = 1; S.galleryRevision = ''; S.filter = 'all';
    $('#gallery-filters').querySelectorAll('button').forEach(b => b.classList.toggle('selected', b.dataset.filter === 'all'));
    await loadGallery(true);}); return;
  }
  const dissolve = e.target.closest('[data-dissolve-group]');
  if (dissolve) {
    const item = S.items.find(p => p.group_id === dissolve.dataset.dissolveGroup);
    action(async()=>{if(!(await unlockSpaceFolder(item)))return;galleryConfirm('Gruppe auflösen?', `„${item.name}“ wird aufgelöst. Alle Bilder bleiben erhalten und erscheinen wieder einzeln in der Gesamtansicht.${item.private&&item.privacy_scope?.startsWith('space:')?' Der PIN-Schutz dieses Ordners wird dabei entfernt.':''}`, 'Auflösen', () => api('gallery/group/dissolve', {id:item.group_id}));}); return;
  }
  const remove = e.target.closest('[data-delete-image]');
  if (remove) {
    const item = S.items[+remove.dataset.deleteImage];
    galleryConfirm('Bild löschen?', 'Das Bild und seine Metadaten werden von diesem PC gelöscht.', 'Löschen', () => api('gallery/delete', {image:item.id})); return;
  }
  const ungroup = e.target.closest('[data-ungroup-image]');
  if (ungroup) { action(async () => { await api('gallery/group/remove', {image:S.items[+ungroup.dataset.ungroupImage].id}); await loadGallery(true); }); return; }
  const edit = e.target.closest('[data-edit]'), view = e.target.closest('[data-view]');
  if (edit) useForEdit(S.items[+edit.dataset.edit]);
  else if (view && !G.organizing) showImage(S.items[+view.dataset.view]);
};
$('#gallery').addEventListener('contextmenu', e => { if (e.target.closest('[data-drag-item]')) e.preventDefault(); });
$('#gallery').addEventListener('touchmove', e => { if(G.drag?.allowed)e.preventDefault(); }, {passive:false});
$('#gallery').addEventListener('pointerdown', e => {
  if (e.button !== 0 || e.target.closest('.gallery-remove,.gallery-ungroup,.gallery-order-controls,.privacy-folder-button,.privacy-folder-delete')) return;
  const image = e.target.closest('[data-drag-item]');
  if (!image) return;
  if(G.savingOrder)return;
  const item = S.items.find(p => p.id === image.dataset.dragItem);
  G.drag = {id:item.id, url:item.url||item.previews?.[0], x:e.clientX, y:e.clientY, type:e.pointerType, pointer:e.pointerId, active:false, allowed:G.organizing};
  if (!G.organizing) G.hold = setTimeout(() => {
    if (G.drag) $('#gallery').setPointerCapture(G.drag.pointer);
    setOrganizing(true); G.suppress = Date.now()+1000;
    if (G.drag) {G.drag.allowed = true;G.drag.held=true;}
  }, 550);
});
window.addEventListener('pointermove', e => {
  const d = G.drag;
  if (!d) return;
  const distance = Math.hypot(e.clientX-d.x, e.clientY-d.y);
  if (distance > 10) clearTimeout(G.hold);
  if (!d.active && distance > 10 && (d.allowed || d.type === 'mouse')) {
    $('#gallery').setPointerCapture(d.pointer);
    if (!G.organizing) setOrganizing(true);
    d.active = true;
    G.ghost = document.createElement('img');
    G.ghost.src = d.url; G.ghost.className = 'gallery-drag-ghost';
    document.body.append(G.ghost);
  }
  if (!d.active) return;
  e.preventDefault();
  G.ghost.style.left = (e.clientX-45)+'px'; G.ghost.style.top = (e.clientY-45)+'px';
  clearGalleryDrop();
  const drop=galleryDrop(e,d);
  if(drop)drop.target.classList.add(drop.position==='before'?'gallery-insert-before':drop.position==='after'?'gallery-insert-after':'gallery-drop-target');
  if (e.clientY < 100) window.scrollBy(0,-12);
  else if (e.clientY > innerHeight-120) window.scrollBy(0,12);
}, {passive:false});
function clearGalleryDrop(){
  document.querySelectorAll('.gallery-drop-target,.gallery-insert-before,.gallery-insert-after').forEach(n=>n.classList.remove('gallery-drop-target','gallery-insert-before','gallery-insert-after'));
}
function galleryDrop(e,d){
  const target=document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-sort-item],[data-drop-outside]');
  if(!target||target.dataset.sortItem===d.id)return null;
  if(target.dataset.dropOutside)return d.id.startsWith('group:')?null:{target};
  const rect=target.getBoundingClientRect(),x=(e.clientX-rect.left)/rect.width,y=(e.clientY-rect.top)/rect.height;
  const sorting=G.group||d.id.startsWith('group:')||x<.25||x>.75||y<.15||y>.85;
  return {target,position:sorting?(y<.15?'before':y>.85?'after':x<.5?'before':'after'):null};
}
function endGalleryDrag(e, cancelled = false) {
  clearTimeout(G.hold);
  const d = G.drag;
  if (!d) return;
  const drop = !cancelled && d.active ? galleryDrop(e,d) : null;
  G.drag = null;
  if($('#gallery').hasPointerCapture(d.pointer))$('#gallery').releasePointerCapture(d.pointer);
  if (d.active || d.held) G.suppress = Date.now()+550;
  G.ghost?.remove(); G.ghost = null;
  clearGalleryDrop();
  if (!drop) return;
  const target=drop.target;
  action(async () => {
    if(drop.position){await moveGalleryItem({item:d.id,target:target.dataset.sortItem,position:drop.position});return;}
    if (target.dataset.dropOutside) await api('gallery/group/remove', {image:d.id});
    else await api('gallery/group', {image:d.id, target_image:target.dataset.dropImage || null, target_group:target.dataset.dropGroup || null});
    S.galleryRevision = ''; await loadGallery(true);
  });
}
window.addEventListener('pointerup', e => endGalleryDrag(e));
window.addEventListener('pointercancel', e => endGalleryDrag(e,true));
document.addEventListener('opengym:privacy-lock',event=>{S.items=[];S.galleryRevision='';if(G.group?.privacy_scope===event.detail.scope){G.group=null;galleryBar.hidden=true;}$('#gallery').replaceChildren();});
loadGallery(true);
