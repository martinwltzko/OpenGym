(() => {
  'use strict';
  let panel, bridge, images = [], batches = [], uploading = false, submitting = false, polling = false, signature = '';
  const $ = selector => panel.querySelector(selector);
  const text = (de, en) => document.documentElement.lang === 'en' ? en : de;
  const html = `<form class="composer card" id="ib-form">
    <label class="upload-zone" for="ib-upload"><strong>Bilder auswählen</strong><span>Ein eigener Auftrag pro Bild · bis zu 20 Bilder</span><input id="ib-upload" type="file" multiple accept="image/*,.heic,.heif,.hif,.avif,.tif,.tiff"></label>
    <div id="ib-images" class="ib-images"></div>
    <label>Bearbeitungsmodell<select id="ib-model" required></select></label>
    <label>Prompt für alle Bilder<textarea id="ib-prompt" rows="4" maxlength="4000" required placeholder="Zum Beispiel: Verwandle die Szene in eine winterliche Landschaft."></textarea></label>
    <div class="field-row"><label>Ausgabegröße<select id="ib-size"><option value="768">768 px</option><option value="1024" selected>1024 px</option><option value="1280">1280 px</option><option value="1536">1536 px</option></select></label><label>Schritte <output id="ib-step-value">25</output><input id="ib-steps" type="range" min="10" max="50" step="1" value="25"></label></div>
    <details><summary>Seed</summary><label class="check-label"><input id="ib-random" type="checkbox" checked>Zufälliger Seed pro Bild</label><label id="ib-seed-field" hidden>Seed<input id="ib-seed" type="number" min="0" max="4294967295" value="42"></label></details>
    <p class="form-hint" id="ib-notice" role="status"></p><button class="primary wide" id="ib-submit" disabled>Bilder einreihen</button>
  </form><div class="ib-heading"><h2>Batches</h2><button class="text-button" id="ib-refresh" type="button">Aktualisieren</button></div><div id="ib-history"></div>`;

  function updateSubmit() {
    $('#ib-submit').disabled = uploading || submitting || !images.length || !$('#ib-model').value;
    $('#ib-submit').textContent = uploading ? text('Bilder werden vorbereitet …', 'Preparing images …') : submitting ? text('Wird eingereiht …', 'Queueing …') : `${images.length || ''} ${text('Bilder einreihen', 'Queue images')}`.trim();
    $('#ib-upload').disabled = uploading || submitting;
    $('#ib-model').disabled = submitting;
  }
  function renderImages() {
    $('#ib-images').innerHTML = images.map((image, index) => `<div class="ib-input"><img src="${bridge.escape(image.url)}" alt="" loading="lazy"><span translate="no">${bridge.escape(image.name)}</span><button class="icon-button" type="button" data-ib-remove="${index}" aria-label="${bridge.escape(text('Bild entfernen', 'Remove image'))}">${bridge.icon('close')}</button></div>`).join('');
    updateSubmit();
  }
  async function upload(files) {
    if (!files.length || uploading || submitting) return;
    if (files.length + images.length > 20) throw new Error(text('Bitte höchstens 20 Bilder auswählen.', 'Choose no more than 20 images.'));
    if (files.some(file => file.size > 40 * 1024 * 1024)) throw new Error(text('Jedes Bild muss kleiner als 40 MB sein.', 'Each image must be smaller than 40 MB.'));
    uploading = true; updateSubmit();
    try {
      // Three 40 MB inputs also fit within the shared front door's 128 MB limit.
      for (let start = 0; start < files.length; start += 3) {
        const form = new FormData(); files.slice(start, start + 3).forEach(file => form.append('files', file));
        const response = await fetch('/api/upload', {method:'POST', body:form});
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || text('Upload fehlgeschlagen.', 'Upload failed.'));
        images.push(...result.images); renderImages();
      }
    } finally { uploading = false; $('#ib-upload').value = ''; renderImages(); }
  }
  async function loadModels() {
    const response = await fetch('/api/models', {cache:'no-store'});
    if (!response.ok) throw new Error(text('Modelle konnten nicht geladen werden.', 'Could not load models.'));
    const models = await response.json();
    const selected = $('#ib-model').value || sessionStorage.getItem('opengym.model.image-batch') || models.defaults.image_edit;
    $('#ib-model').innerHTML = models.providers.filter(model => model.installed && model.capabilities.includes('image_edit')).map(model => `<option value="${bridge.escape(model.id)}">${bridge.escape(model.label)}</option>`).join('');
    if ([...$('#ib-model').options].some(option => option.value === selected)) $('#ib-model').value = selected;
    $('#ib-notice').textContent = $('#ib-model').value ? text('Jedes Bild wird einzeln mit demselben Prompt bearbeitet. Originale bleiben erhalten.', 'Each image is edited separately with the same prompt. Originals are preserved.') : text('Bitte zuerst ein lokales Bearbeitungsmodell installieren.', 'Install a local image editing model first.');
    updateSubmit();
  }
  function statusLabel(status) {
    return ({queued:text('Wartet','Queued'),running:text('Wird bearbeitet …','Editing …'),completed:text('Fertig','Done'),failed:text('Fehlgeschlagen','Failed'),cancelled:text('Abgebrochen','Cancelled'),interrupted:text('Unterbrochen','Interrupted')})[status] || status;
  }
  function renderHistory() {
    const expanded = new Set([...panel.querySelectorAll('[data-ib-details][open]')].map(node => node.dataset.ibDetails));
    $('#ib-history').innerHTML = batches.length ? batches.map(batch => {
      const done = batch.items.filter(item => item.status === 'completed').length;
      if(batch.locked)return `<article class="card ib-batch"><header><strong>${text('Geschützter Batch','Protected batch')}</strong><button class="secondary" type="button" data-ib-unlock="${batch.id}">${text('Mit PIN entsperren','Unlock with PIN')}</button></header></article>`;
      return `<article class="card ib-batch"><header><div><strong>${new Date(batch.created_at*1000).toLocaleString(window.OpenGymI18n?.locale || 'de-DE')}</strong><span>${done}/${batch.items.length} ${text('Bilder','images')} · <span translate="no">${bridge.escape(batch.model_label)}</span></span></div><div class="ib-actions">${batch.items.some(item => item.output) ? `<a href="${bridge.download(batch.id)}" download class="icon-button" aria-label="${bridge.escape(text('Ergebnisse als ZIP herunterladen','Download results as ZIP'))}">${bridge.icon('download')}</a>` : ''}${batch.active ? `<button type="button" class="icon-button" data-ib-stop="${batch.id}" aria-label="${bridge.escape(text('Batch stoppen','Stop batch'))}">${bridge.icon('close')}</button>` : `<button type="button" class="icon-button" data-ib-delete="${batch.id}" aria-label="${bridge.escape(text('Batch löschen','Delete batch'))}">${bridge.icon('trash')}</button>`}</div></header>
        <p class="ib-prompt" translate="no">${bridge.escape(batch.prompt)}</p><details data-ib-details="${batch.id}" ${expanded.has(batch.id) || batches.length === 1 ? 'open' : ''}><summary>${text('Bilder und Ergebnisse','Images and results')}</summary><div class="ib-results">${batch.items.map((item, index) => `<div class="ib-result">${item.url ? `<button class="ib-picture" type="button" data-ib-view="${batch.id}" data-index="${index}" aria-label="${bridge.escape(text('Bild öffnen','Open image'))}"><img src="${bridge.escape(item.url)}" alt="" loading="lazy"></button>` : `<div class="ib-placeholder">${bridge.icon('image')}</div>`}<div class="ib-result-copy"><strong translate="no">${bridge.escape(item.name)}</strong><span class="ib-status-${item.status}">${statusLabel(item.status)}</span>${item.error ? `<small>${bridge.escape(item.error)}</small>` : ''}</div>${['queued','running'].includes(item.status) ? `<button type="button" class="icon-button" data-ib-stop="${batch.id}" data-index="${index}" aria-label="${bridge.escape(text('Diesen Auftrag stoppen','Stop this request'))}">${bridge.icon('close')}</button>` : ''}</div>`).join('')}</div></details></article>`;
    }).join('') : `<div class="empty"><p>${text('Noch keine Batches.','No batches yet.')}</p></div>`;
  }
  async function refresh() {
    if (polling) return;
    polling = true;
    try {
      const result = await bridge.api('history');
      // A response started before locking must never restore decrypted captions.
      batches = result.items.map(batch=>(batch.private_scopes||[]).some(scope=>!window.OpenGymPrivacy?.hasKey(scope))?{...batch,locked:true,prompt:'',items:[]}:batch);
      const next = JSON.stringify(batches);
      if (next !== signature) { signature = next; renderHistory(); }
    } finally { polling = false; }
  }
  window.OpenGymPlugins.register('image-batch', {title:'Image Batch', html,
    mount(root, api) {
      panel = root; bridge = api;
      $('#ib-upload').onchange = () => bridge.action(() => upload([...$('#ib-upload').files]));
      $('#ib-images').onclick = event => { const button = event.target.closest('[data-ib-remove]'); if (button && !uploading && !submitting) { images.splice(+button.dataset.ibRemove,1); renderImages(); } };
      $('#ib-steps').oninput = () => { $('#ib-step-value').value = $('#ib-steps').value; };
      $('#ib-random').onchange = () => { $('#ib-seed-field').hidden = $('#ib-random').checked; };
      $('#ib-model').onchange = () => { sessionStorage.setItem('opengym.model.image-batch', $('#ib-model').value); updateSubmit(); };
      $('#ib-form').onsubmit = event => {
        event.preventDefault(); if (uploading || submitting || !images.length) return;
        const request = {images:images.map(image => ({source:image.source,name:image.name})),model:$('#ib-model').value,prompt:$('#ib-prompt').value,size:+$('#ib-size').value,steps:+$('#ib-steps').value,seed:+$('#ib-seed').value,randomize:$('#ib-random').checked};
        bridge.action(async () => { submitting = true; updateSubmit(); try { const result = await bridge.api('generate', request); images = []; renderImages(); await refresh(); bridge.toast(`${result.queued} ${text('Bildaufträge eingereiht.','image requests queued.')}`); } finally { submitting = false; updateSubmit(); } });
      };
      $('#ib-refresh').onclick = () => bridge.action(refresh);
      $('#ib-history').onclick = event => {
        const unlock=event.target.closest('[data-ib-unlock]');
        if(unlock)return bridge.action(async()=>{const batch=batches.find(row=>row.id===unlock.dataset.ibUnlock);for(const scope of batch?.private_scopes||[])if(!(await window.OpenGymPrivacy.unlock(scope)))return;await refresh();});
        const stop = event.target.closest('[data-ib-stop]');
        if (stop) return bridge.action(async () => { await bridge.api('cancel', {id:stop.dataset.ibStop,...(stop.dataset.index !== undefined ? {item:+stop.dataset.index} : {})}); await refresh(); });
        const remove = event.target.closest('[data-ib-delete]');
        if (remove && confirm(text('Batch und alle darin erzeugten Bilder dauerhaft löschen, auch aus Spaces? Hochgeladene Originaldateien bleiben erhalten.','Permanently delete this batch and all images it generated, including in Spaces? Uploaded original files are preserved.'))) return bridge.action(async () => { await bridge.api('delete', {id:remove.dataset.ibDelete}); await refresh(); });
        const view = event.target.closest('[data-ib-view]');
        if (view) { const batch = batches.find(batch => batch.id === view.dataset.ibView), item = batch?.items[+view.dataset.index]; if (item?.url){const meta=new URL(item.url,location.href);meta.pathname=meta.pathname.replace(/\.png$/,'.meta');bridge.viewImage({url:item.url,meta_url:meta.href,prompt:batch.prompt,model:batch.model_label,seed:item.seed});} }
      };
      const zone = panel.querySelector('.upload-zone');
      zone.addEventListener('dragover', event => { event.preventDefault(); zone.classList.add('ib-drag'); });
      zone.addEventListener('dragleave', () => zone.classList.remove('ib-drag'));
      zone.addEventListener('drop', event => { event.preventDefault(); zone.classList.remove('ib-drag'); bridge.action(() => upload([...event.dataTransfer.files])); });
      setInterval(() => { if (!panel.hidden && !document.hidden) bridge.action(refresh); }, 2500);
      document.addEventListener('opengym:language', () => { signature = ''; renderHistory(); updateSubmit(); });
      document.addEventListener('opengym:privacy-change',()=>{signature='';if(!panel.hidden)bridge.action(refresh);});
      document.addEventListener('opengym:privacy-lock',()=>{batches=[];$('#ib-history').replaceChildren();signature='';});
    },
    onOpen() { bridge.action(async () => { await loadModels(); await refresh(); }); }
  });
})();
