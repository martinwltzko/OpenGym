/* Only a deliberate asset action creates previews. Speaker portraits are references. */
(() => {
  'use strict';
  const pending = new Set();
  let models = null, modelLoading = false;
  const copy = (de,en) => window.OpenGymI18n?.language === 'en' ? en : de;
  const inProgress = item => pending.has(item.id) || ['queued','running'].includes(item.thumbnail?.status);
  function tools(item) {
    if(item.type==='group')return '';
    const thumbnail=item.thumbnail, busy=inProgress(item);
    const label=busy?copy('Thumbnail wird erstellt …','Creating thumbnail …'):
      thumbnail?.origin==='speaker'?copy('Eigenes Thumbnail erstellen','Create custom thumbnail'):
      thumbnail?.url?copy('Thumbnail neu erstellen','Recreate thumbnail'):copy('Thumbnail erstellen','Create thumbnail');
    const download=thumbnail?.url?`<a class="asset-thumb-download" href="${esc(thumbnail.url)}${thumbnail.url.includes('?')?'&':'?'}download=true" download aria-label="${copy('Thumbnail herunterladen','Download thumbnail')}" title="${copy('Thumbnail herunterladen','Download thumbnail')}">${icon('download')}</a>`:'';
    return `<div class="asset-thumb-tools" translate="no"><button type="button" data-asset-thumbnail="${esc(item.id)}" aria-label="${label}" title="${label}" ${busy?'disabled aria-busy="true"':''}>${busy?'<span class="spinner" aria-hidden="true"></span>':icon('image')}<span class="asset-thumb-label">${label}</span>${thumbnail?.url&&!busy?'<span class="asset-thumb-ready" aria-hidden="true">✓</span>':''}</button>${download}</div>`;
  }
  function cover(item) {
    return item.thumbnail?.url?`<span class="audio-avatar asset-thumb-cover"><img src="${esc(item.thumbnail.url)}" alt="" loading="lazy" decoding="async"></span>`:`<span class="audio-avatar">${icon(SP.view==='speech'?'voice':'audio')}</span>`;
  }
  const controls=document.createElement('div');controls.id='space-asset-controls';controls.className='space-asset-controls';controls.setAttribute('translate','no');
  controls.innerHTML='<div id="space-speaker-filters" class="speaker-filters" role="group" hidden></div><label class="cover-model-picker"><span></span><select id="thumbnail-model"></select></label>';
  document.querySelector('.spaces-media-header').after(controls);
  const picker=controls.querySelector('select');
  picker.addEventListener('change',()=>sessionStorage.setItem('opengym.thumbnail.model',picker.value));
  async function loadModels() {
    if(modelLoading)return;modelLoading=true;
    try{models=await api('models');renderControls();}catch{}finally{modelLoading=false;}
  }
  function renderControls() {
    controls.querySelector('.cover-model-picker>span').textContent=copy('Cover-Modell','Cover model');
    picker.setAttribute('aria-label',copy('Lokales Modell für KI-Thumbnails','Local model for AI thumbnails'));
    if(models){
      const providers=models.providers.filter(p=>p.installed&&p.capabilities.includes('text_to_image'));
      const selected=picker.value||sessionStorage.getItem('opengym.thumbnail.model')||models.defaults.text_to_image;
      picker.innerHTML=providers.length?providers.map(p=>`<option value="${esc(p.id)}">${esc(p.label)}</option>`).join(''):`<option value="">${copy('Bildmodell installieren','Install an image model')}</option>`;
      if(providers.some(p=>p.id===selected))picker.value=selected;
      picker.disabled=!providers.length;
    }else{picker.innerHTML=`<option value="">${copy('Standardmodell','Default model')}</option>`;}
    const filters=controls.querySelector('#space-speaker-filters');filters.hidden=SP.view!=='speech';
    filters.setAttribute('aria-label',copy('Nach Sprecher filtern','Filter by speaker'));
    if(SP.view==='speech'){
      const speakers=SP.speakers||[], all=speakers.reduce((sum,s)=>sum+s.count,0);
      filters.innerHTML=[{id:'',name:copy('Alle Sprecher','All speakers'),count:all},...speakers].map(s=>`<button type="button" class="speaker-filter ${SP.speaker===s.id?'selected':''}" data-speaker-filter="${esc(s.id)}" aria-pressed="${SP.speaker===s.id}">${s.avatar_url?`<img src="${esc(s.avatar_url)}" alt="">`:s.id?`<span class="speaker-filter-initial" aria-hidden="true">${esc(s.name[0]||'?')}</span>`:''}<span>${esc(s.id==='unassigned'?copy('Ohne Stimmprofil','No voice profile'):s.name)}</span><small>${s.count}</small></button>`).join('');
    }
  }
  controls.addEventListener('click',event=>{
    const button=event.target.closest('[data-speaker-filter]');if(!button)return;
    SP.speaker=button.dataset.speakerFilter;SP.group=null;sessionStorage.setItem('opengym.space.speaker',SP.speaker);
    renderControls();refreshMedia();
  });
  async function generate(identity) {
    if(pending.has(identity))return;
    pending.add(identity);
    document.querySelectorAll('[data-asset-thumbnail]').forEach(b=>{if(b.dataset.assetThumbnail===identity){b.disabled=true;b.setAttribute('aria-busy','true');}});
    try{
      const result=await api('thumbnails',{asset:identity,model:picker.value||null});
      toast(result.queued?copy('KI-Thumbnail eingereiht.','AI thumbnail queued.'):copy('Thumbnail gespeichert.','Thumbnail saved.'));
      await poll(true);
    }catch(error){toast(error.message);}
    finally{
      pending.delete(identity);S.galleryRevision='';SP.signature='';
      await loadGallery(true);if(SP.view!=='images')await loadSpaceMedia();
    }
  }
  document.addEventListener('click',event=>{
    const button=event.target.closest('[data-asset-thumbnail]');if(button){event.preventDefault();generate(button.dataset.assetThumbnail);}
  });
  document.addEventListener('opengym:tab',event=>{if(event.detail==='gallery')loadModels();});
  document.addEventListener('opengym:language',()=>{renderControls();renderGallery(S.galleryTotal||0);if(SP.items.length)renderSpaceMedia();});
  window.OpenGymThumbnails={tools,cover,renderControls};
  renderControls();renderGallery(S.galleryTotal||0);if(SP.items.length)renderSpaceMedia();
  loadModels();
})();
