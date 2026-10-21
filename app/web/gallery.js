/* Shared image folders, touch sorting and deletion in the gallery's organize mode. */
const G = {group: null, organizing: false, loading: false, drag: null, hold: null, suppress: 0, ghost: null};
const galleryBar = document.createElement('div');
galleryBar.className = 'gallery-folder-heading';
galleryBar.hidden = true;
galleryBar.innerHTML = `<button class="icon-button" id="gallery-back" aria-label="Zur Gesamtansicht">←</button><h2 id="gallery-group-name"></h2><button class="icon-button" id="gallery-rename" aria-label="Gruppe umbenennen">${icon('edit')}</button>`;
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
  if (value) { S.layout = 'grid'; localStorage.setItem('opengym.layout', 'grid'); }
  organizeButton.setAttribute('aria-label', value ? 'Ordnen beenden' : 'Galerie ordnen');
  organizeButton.classList.toggle('organizing-done', value);
  organizeButton.innerHTML = value ? '<span>Fertig</span>' : icon('sort');
  outsideDrop.hidden = !value || !G.group;
  renderGallery(S.galleryTotal || 0);
}
organizeButton.onclick = () => setOrganizing(!G.organizing);
$('#gallery-back').onclick = () => { G.group = null; S.page = 1; S.galleryRevision = ''; loadGallery(true); };
$('#gallery-rename').onclick = () => {
  $('#gallery-name-input').value = G.group.name;
  galleryConfirm('Gruppe umbenennen', '', 'Speichern', async () => {
    await api('gallery/group/rename', {id:G.group.id, name:$('#gallery-name-input').value});
  }, true);
};

loadGallery = async function(force = false) {
  if (G.loading) return;
  G.loading = true;
  try {
    const data = await api(`gallery?page=${S.page}&model=${encodeURIComponent(S.filter)}${G.group ? '&group='+encodeURIComponent(G.group.id) : ''}`);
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

renderGallery = function(total) {
  const grid = S.layout === 'grid' || G.organizing;
  $('#gallery').className = 'feed' + (grid ? ' grid' : '') + (G.organizing ? ' organizing' : '');
  $('#layout-toggle').innerHTML = icon(grid ? 'feed' : 'grid');
  $('#layout-toggle').setAttribute('aria-label', grid ? 'Zur Feedansicht wechseln' : 'Zur Rasteransicht wechseln');
  $('#layout-toggle').hidden = G.organizing;
  $('#gallery').innerHTML = S.items.length ? S.items.map((p, index) => {
    if (p.type === 'group') return `<article class="post gallery-group" data-drop-group="${esc(p.group_id)}">${G.organizing ? `<button class="gallery-remove" data-dissolve-group="${esc(p.group_id)}" aria-label="Gruppe auflösen: ${esc(p.name)}">−</button>` : ''}<button class="group-cover" data-open-group="${index}" aria-label="Gruppe öffnen: ${esc(p.name)}"><span class="group-mosaic">${p.previews.map(url => `<img src="${esc(url)}" alt="" loading="lazy">`).join('')}</span><span class="group-caption"><strong>${esc(p.name)}</strong><span>${p.count} Bilder</span></span></button></article>`;
    return `<article class="post" data-drop-image="${esc(p.id)}">${G.organizing ? `<button class="gallery-remove" data-delete-image="${index}" aria-label="Bild löschen">−</button>${G.group ? `<button class="gallery-ungroup" data-ungroup-image="${index}" aria-label="Bild aus Gruppe entfernen">↗</button>` : ''}` : ''}<div class="post-heading"><span class="avatar ${p.model === 'MOSS' ? '' : 'qwen-avatar'}">${p.model === 'MOSS' ? 'M' : 'Q'}</span><div class="post-identity"><strong>${esc(p.model)}</strong><span>${esc(age(p.created_at))}</span></div><button class="icon-button" data-view="${index}" aria-label="Bild vergrößern">${icon('image')}</button></div><button class="post-image" data-view="${index}" data-drag-image="${esc(p.id)}" aria-label="Bild in voller Größe ansehen"><img src="${esc(p.url)}" alt="${esc(p.prompt || 'Generiertes Bild')}" loading="lazy" decoding="async" draggable="false"></button><div class="post-actions"><button class="edit-action" data-edit="${index}">${icon('edit')}<span>Bearbeiten</span></button><a class="icon-button download" href="${esc(p.url)}?download=true" download aria-label="Bild herunterladen">${icon('download')}</a><a class="icon-button" href="${esc(p.meta_url)}?download=true" download aria-label="Metadaten herunterladen">${icon('info')}</a></div><div class="post-caption"><p><strong>${esc(p.model)}</strong>${esc(p.prompt || '')}</p><div class="post-meta">${esc(date(p.created_at))}</div></div></article>`;
  }).join('') : `<div class="empty">${icon('image')}<h3>${G.group ? 'Gruppe leer' : 'Keine Bilder'}</h3></div>`;
  $('#gallery-pagination').innerHTML = total ? `<button id="gallery-prev" ${S.page === 1 ? 'disabled' : ''}>← Neuere</button><span>${S.page} / ${S.pages}</span><button id="gallery-next" ${S.page === S.pages ? 'disabled' : ''}>Ältere →</button>` : '';
  if ($('#gallery-prev')) $('#gallery-prev').onclick = () => { S.page--; loadGallery(true); };
  if ($('#gallery-next')) $('#gallery-next').onclick = () => { S.page++; loadGallery(true); };
};
$('#gallery').onclick = e => {
  if (Date.now() < G.suppress) return;
  const group = e.target.closest('[data-open-group]');
  if (group) {
    const item = S.items[+group.dataset.openGroup];
    G.group = {id:item.group_id, name:item.name}; S.page = 1; S.galleryRevision = ''; S.filter = 'all';
    $('#gallery-filters').querySelectorAll('button').forEach(b => b.classList.toggle('selected', b.dataset.filter === 'all'));
    loadGallery(true); return;
  }
  const dissolve = e.target.closest('[data-dissolve-group]');
  if (dissolve) {
    const item = S.items.find(p => p.group_id === dissolve.dataset.dissolveGroup);
    galleryConfirm('Gruppe auflösen?', `„${item.name}“ wird aufgelöst. Alle Bilder bleiben erhalten und erscheinen wieder einzeln in der Gesamtansicht.`, 'Auflösen', () => api('gallery/group/dissolve', {id:item.group_id})); return;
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
$('#gallery').addEventListener('contextmenu', e => { if (e.target.closest('[data-drag-image]')) e.preventDefault(); });
$('#gallery').addEventListener('pointerdown', e => {
  if (e.button !== 0 || e.target.closest('.gallery-remove,.gallery-ungroup')) return;
  const image = e.target.closest('[data-drag-image]');
  if (!image) return;
  const item = S.items.find(p => p.id === image.dataset.dragImage);
  G.drag = {id:item.id, url:item.url, x:e.clientX, y:e.clientY, type:e.pointerType, pointer:e.pointerId, active:false, allowed:G.organizing};
  if (!G.organizing) G.hold = setTimeout(() => {
    if (G.drag) $('#gallery').setPointerCapture(G.drag.pointer);
    setOrganizing(true); G.suppress = Date.now()+1000;
    if (G.drag) G.drag.allowed = true;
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
  document.querySelectorAll('.gallery-drop-target').forEach(n => n.classList.remove('gallery-drop-target'));
  const target = document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-drop-image],[data-drop-group],[data-drop-outside]');
  if (target && target.dataset.dropImage !== d.id) target.classList.add('gallery-drop-target');
  if (e.clientY < 100) window.scrollBy(0,-12);
  else if (e.clientY > innerHeight-120) window.scrollBy(0,12);
}, {passive:false});
function endGalleryDrag(e, cancelled = false) {
  clearTimeout(G.hold);
  const d = G.drag;
  if (!d) return;
  G.drag = null;
  if (d.active || G.organizing) G.suppress = Date.now()+550;
  const target = !cancelled && d.active ? document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-drop-image],[data-drop-group],[data-drop-outside]') : null;
  G.ghost?.remove(); G.ghost = null;
  document.querySelectorAll('.gallery-drop-target').forEach(n => n.classList.remove('gallery-drop-target'));
  if (!target || target.dataset.dropImage === d.id) return;
  action(async () => {
    if (target.dataset.dropOutside) await api('gallery/group/remove', {image:d.id});
    else await api('gallery/group', {image:d.id, target_image:target.dataset.dropImage || null, target_group:target.dataset.dropGroup || null});
    S.galleryRevision = ''; await loadGallery(true);
  });
}
window.addEventListener('pointerup', e => endGalleryDrag(e));
window.addEventListener('pointercancel', e => endGalleryDrag(e,true));
loadGallery(true);
