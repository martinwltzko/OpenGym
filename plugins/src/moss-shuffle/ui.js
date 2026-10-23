(() => {
  'use strict';
  let panel,b,visible=false,polling=false,submitting=false,rows=[],batches=[],historyPage=1,historyPages=1,selected=null,resultPage=1,resultPages=1,results=[],last='',resultSignature='',live=null,pendingForget=null;
  const ratios=['1:1','3:2','2:3','16:9','9:16','4:3','3:4'];
  const $=s=>panel.querySelector(s), t=(de,en)=>document.documentElement.lang==='en'?en:de;
  const copy={prompts:['Prompts','Prompts'],add:['Eintrag hinzufügen','Add entry'],csv:['CSV importieren','Import CSV'],clear:['Historie leeren','Clear history'],
    series:['Serie','Batch'],model:['Modell','Model'],name:['Ordnername in Spaces','Folder name in Spaces'],count:['Gesamtanzahl','Total images'],
    quality:['Qualität','Quality'],steps:['Schritte','Steps'],ratio:['Standardformat','Default aspect ratio'],random:['Zufällig','Random'],
    note:['Prompts werden gleichverteilt mit Wiederholungen ausgewählt. Pro Bild wird ein neuer Seed verwendet.','Prompts are sampled uniformly with replacement. Each image gets a new seed.'],
    formatHint:['Ein festes Format am Prompt hat Vorrang. „Automatisch“ nutzt das Standardformat oder würfelt es pro Bild aus.','A prompt’s fixed format takes priority. “Automatic” uses the default or draws a random format per image.'],
    countHint:['Keine feste Bildgrenze. Ein Queue-Auftrag, nacheinander erzeugt.','No fixed image limit. One queue job, generated sequentially.'],
    start:['Serie einreihen','Queue batch'],history:['Serien','Batches'],refresh:['Aktualisieren','Refresh'],previous:['Zurück','Previous'],next:['Weiter','Next'],
    outputs:['Ergebnisse','Results'],close:['Schließen','Close'],empty:['Noch keine Serien.','No batches yet.'],
    forget:['Aus Historie entfernen','Remove from history'],cancel:['Abbrechen','Cancel'],remove:['Löschen','Delete']};
  const c=key=>t(...copy[key]), label=key=>`<span data-ms-copy="${key}">${c(key)}</span>`;
  const html=`<form class="composer card ms-form"><div class="ms-heading"><h2>${label('prompts')}</h2><button type="button" class="secondary" data-ms-csv-open title="CSV: prompt, ratio">${label('csv')}</button><input type="file" accept=".csv,text/csv" data-ms-csv-file hidden></div>
    <p class="form-hint">${label('formatHint')}</p><div class="ms-prompts"></div>
    <button type="button" class="secondary ms-add-entry" data-ms-add><span aria-hidden="true">＋</span>${label('add')}</button>
    <div class="ms-section"><h2>${label('series')}</h2><label>${label('name')}<input name="name" maxlength="80" autocomplete="off"></label>
    <label>${label('model')}<select name="model" required></select></label><div class="field-row"><label>${label('count')}<input name="count" type="text" inputmode="numeric" pattern="[0-9]+" value="10" required autocomplete="off"><span class="form-hint">${label('countHint')}</span></label>
    <label>${label('quality')}<select name="size"><option value="512">512 px</option><option value="768">768 px</option><option value="1024" selected>1024 px</option></select></label></div>
    <div class="field-row"><label>${label('steps')}<span class="ms-range"><input name="steps" type="range" min="1" max="100" value="50"><output>50</output></span></label><label>${label('ratio')}<select name="ratio"><option value="auto" data-ms-copy="random">${c('random')}</option>${ratios.map(r=>`<option>${r}</option>`).join('')}</select></label></div></div>
    <p class="form-hint">${label('note')}</p><p class="form-hint ms-notice" role="status"></p><button class="primary wide" type="submit" data-ms-start disabled>${label('start')}</button></form>
    <div class="ms-heading ms-history-heading"><h2>${label('history')}</h2><div class="ms-history-actions"><button type="button" class="text-button" data-ms-clear>${label('clear')}</button><button type="button" class="text-button" data-ms-refresh>${label('refresh')}</button></div></div><div class="ms-history"></div>
    <div class="ms-pager" data-ms-history-pages hidden><button class="text-button" type="button" data-ms-history-page="-1">${label('previous')}</button><span></span><button class="text-button" type="button" data-ms-history-page="1">${label('next')}</button></div>
    <section class="ms-result-panel card" hidden><div class="ms-heading"><h2>${label('outputs')}</h2><button class="icon-button" data-ms-results-close type="button" aria-label="${c('close')}">×</button></div><div class="ms-results"></div><div class="ms-pager" data-ms-result-pages><button class="text-button" type="button" data-ms-result-page="-1">${label('previous')}</button><span></span><button class="text-button" type="button" data-ms-result-page="1">${label('next')}</button></div></section>
    <dialog class="sheet confirm-dialog" data-ms-forget-dialog aria-labelledby="ms-forget-title"><h2 id="ms-forget-title">${label('forget')}</h2><p data-ms-forget-description></p><div class="confirm-actions"><button class="secondary" type="button" data-ms-forget-cancel>${label('cancel')}</button><button class="primary" type="button" data-ms-forget-confirm>${label('remove')}</button></div></dialog>`;

  function format(value){try{return BigInt(value).toLocaleString(document.documentElement.lang==='en'?'en-US':'de-DE')}catch{return String(value)}}
  function status(value){return ({queued:t('Wartet','Queued'),running:t('Wird erzeugt','Generating'),completed:t('Fertig','Done'),cancelled:t('Gestoppt','Stopped'),failed:t('Fehlgeschlagen','Failed'),interrupted:t('Unterbrochen','Interrupted')})[value]||value}
  function draft(){const form=$('form');return {...Object.fromEntries(new FormData(form)),prompts:rows.map(row=>({...row}))}}
  function saveDraft(){try{localStorage.setItem('opengym.moss-shuffle.draft',JSON.stringify(draft()))}catch{}}
  function drawPrompts(){
    $('.ms-prompts').innerHTML=rows.map((row,index)=>`<article class="ms-prompt"><div class="ms-prompt-top"><strong>Prompt ${index+1}</strong><label>${t('Format','Aspect ratio')}<select data-ms-row-ratio="${index}" aria-label="${t('Format für Prompt','Aspect ratio for prompt')} ${index+1}"><option value="auto">${t('Automatisch','Automatic')}</option>${ratios.map(r=>`<option value="${r}" ${r===row.ratio?'selected':''}>${r}</option>`).join('')}</select></label><button class="icon-button" type="button" data-ms-remove="${index}" aria-label="${t('Prompt entfernen','Remove prompt')} ${index+1}" ${rows.length===1?'disabled':''}>${b.icon('trash')}</button></div><textarea data-ms-row-prompt="${index}" rows="3" maxlength="4000" required aria-label="Prompt ${index+1}" placeholder="${t('Prompt für diesen Eintrag …','Prompt for this entry …')}">${b.escape(row.prompt)}</textarea></article>`).join('');
  }
  function applyDraft(value){
    const form=$('form');for(const name of ['name','count','size','steps','ratio','model'])if(value[name]!==undefined)form.elements[name].value=value[name];
    rows=Array.isArray(value.prompts)&&value.prompts.length?value.prompts.map(row=>({prompt:String(row.prompt||''),ratio:ratios.includes(row.ratio)?row.ratio:'auto'})):[{prompt:'',ratio:'auto'}];
    $('.ms-range output').value=form.elements.steps.value;drawPrompts();
  }
  async function options(){
    const data=await b.api('options'),select=$('[name="model"]');let previous=select.value;
    if(!previous)try{previous=JSON.parse(localStorage.getItem('opengym.moss-shuffle.draft')||'{}').model}catch{}
    select.innerHTML=data.models.map(model=>`<option value="${b.escape(model.id)}">${b.escape(model.label)}</option>`).join('');
    if([...select.options].some(option=>option.value===previous))select.value=previous;
    $('[data-ms-start]').disabled=submitting||!select.value;
    $('.ms-notice').textContent=select.value?'':t('Bitte zuerst ein lokales MOSS-Modell installieren.','Install a local MOSS model first.');
  }
  function render(){
    $('.ms-history').innerHTML=batches.length?batches.map(batch=>{
      if(batch.locked)return `<article class="card ms-batch"><strong>${t('Geschützte Serie','Protected batch')}</strong><button class="secondary" type="button" data-ms-unlock="${batch.id}">${t('Mit PIN entsperren','Unlock with PIN')}</button><button class="text-button ms-delete" type="button" data-ms-forget="${batch.id}">${b.icon('trash')}${c('remove')}</button></article>`;
      const active=['queued','running'].includes(batch.status),current=live?.id===batch.job_id?live:null;
      return `<article class="card ms-batch"><div class="ms-heading"><div class="ms-batch-title"><strong translate="no">${b.escape(batch.name)}</strong><span>${format(batch.completed)} / ${format(batch.count)} ${t('Bilder','images')} · ${status(batch.status)}</span></div><div class="ms-actions">${active?`<button class="secondary" type="button" data-ms-stop="${batch.id}">${t('Stoppen','Stop')}</button>`:BigInt(batch.completed)<BigInt(batch.count)?`<button class="secondary" type="button" data-ms-resume="${batch.id}">${t('Fortsetzen','Resume')}</button>`:''}</div></div>
      ${current?`<progress max="1" value="${current.progress}"></progress><p class="form-hint">${b.escape(current.description)}</p>${current.image_number?`<details class="ms-current"><summary>${t('Bild','Image')} ${format(current.image_number)} · ${b.escape(current.ratio)} · Seed ${current.seed}</summary><p translate="no">${b.escape(current.prompt)}</p></details>`:''}${current.preview?`<img class="ms-live" src="${b.escape(current.preview.url)}" alt="${t('Live-Vorschau','Live preview')}"><span class="form-hint">${t('Schritt','Step')} ${current.preview.step}/${current.preview.total}</span>`:''}`:''}
      ${batch.error?`<p class="ms-error">${b.escape(batch.error)}</p>`:''}<div class="ms-batch-footer">${BigInt(batch.completed)>0n?`<button class="text-button" type="button" data-ms-results="${batch.id}">${t('Bilder ansehen','View images')}</button>${!active?`<a class="text-button" href="${b.download(batch.id)}" download>ZIP ${b.icon('download')}</a>`:''}`:''}<button class="text-button" type="button" data-ms-reuse="${batch.id}">${t('Einstellungen übernehmen','Reuse settings')}</button>${!active?`<button class="text-button ms-delete" type="button" data-ms-forget="${batch.id}" aria-label="${t('Serie aus Historie löschen – Bilder behalten','Delete batch history – keep images')}">${b.icon('trash')}${c('remove')}</button>`:''}</div></article>`;
    }).join(''):`<div class="empty"><p>${c('empty')}</p></div>`;
    const pager=$('[data-ms-history-pages]');pager.hidden=historyPages<=1;pager.querySelector(':scope > span').textContent=`${historyPage} / ${historyPages}`;pager.querySelector('[data-ms-history-page="-1"]').disabled=historyPage<=1;pager.querySelector('[data-ms-history-page="1"]').disabled=historyPage>=historyPages;
  }
  async function refresh(){
    if(polling)return;polling=true;
    try{
      const data=await b.api('history',{page:historyPage});historyPage=data.page;historyPages=data.pages;live=data.live;
      batches=data.items.map(batch=>(batch.private_scopes||[]).some(scope=>!window.OpenGymPrivacy?.hasKey(scope))?{...batch,locked:true,config:null,name:''}:batch);
      const signature=JSON.stringify({batches,live,page:historyPage,pages:historyPages});if(signature!==last){last=signature;render()}
      if(selected)await loadResults(false);
    }finally{polling=false}
  }
  async function loadResults(reveal=true){
    const identity=selected,data=await b.api('results',{id:identity,page:resultPage});
    if(!visible||selected!==identity)return;
    const scopes=[...(batches.find(batch=>batch.id===identity)?.private_scopes||[]),...data.items.map(item=>new URL(item.url,location.href).searchParams.get('private')).filter(Boolean)];
    if(scopes.some(scope=>!window.OpenGymPrivacy?.hasKey(scope))){clearPrivate();return}
    resultPage=data.page;resultPages=data.pages;results=data.items;
    const signature=JSON.stringify({identity,data});if(signature===resultSignature)return;resultSignature=signature;
    $('.ms-result-panel').hidden=false;
    $('.ms-results').innerHTML=results.map((item,index)=>`<button type="button" class="ms-image" data-ms-view="${index}" aria-label="${t('Bild öffnen','Open image')} ${format(BigInt(item.index)+1n)}"><img src="${b.escape(item.url)}" alt="" loading="lazy"><span>${format(BigInt(item.index)+1n)} · ${item.ratio}</span></button>`).join('');
    const pager=$('[data-ms-result-pages]');pager.querySelector(':scope > span').textContent=`${resultPage} / ${resultPages}`;pager.querySelector('[data-ms-result-page="-1"]').disabled=resultPage<=1;pager.querySelector('[data-ms-result-page="1"]').disabled=resultPage>=resultPages;
    if(reveal)$('.ms-result-panel').scrollIntoView({behavior:'smooth',block:'start'});
  }
  function clearPrivate(){batches=[];results=[];selected=null;last='';resultSignature='';$('.ms-history').replaceChildren();$('.ms-results').replaceChildren();$('.ms-result-panel').hidden=true}
  function askForget(data){
    pendingForget=data;
    $('[data-ms-forget-description]').textContent=data.all_finished?t('Alle abgeschlossenen, gestoppten und fehlgeschlagenen Serien aus der Historie entfernen? Bilder und Spaces-Ordner bleiben erhalten.','Remove all finished, stopped and failed batches from history? Images and Spaces folders are kept.'):t('Diese Serie aus der Historie entfernen? Ihre Bilder und ihr Spaces-Ordner bleiben erhalten.','Remove this batch from history? Its images and Spaces folder are kept.');
    $('[data-ms-forget-dialog]').showModal();
  }
  async function forget(data){
    const result=await b.api('forget',data);clearPrivate();historyPage=1;await refresh();b.toast(`${result.removed} ${result.removed===1?t('Eintrag entfernt. Bilder bleiben erhalten.','entry removed. Images are kept.'):t('Einträge entfernt. Bilder bleiben erhalten.','entries removed. Images are kept.')}`);
  }
  window.OpenGymPlugins.register('moss-shuffle',{title:'MOSS Shuffle',html,
    mount(root,bridge){
      panel=root;b=bridge;let saved={};try{saved=JSON.parse(localStorage.getItem('opengym.moss-shuffle.draft')||'{}')}catch{}
      applyDraft(saved);
      $('[data-ms-forget-dialog]').addEventListener('close',()=>pendingForget=null);
      $('[data-ms-forget-cancel]').onclick=()=>$('[data-ms-forget-dialog]').close();
      $('[data-ms-forget-confirm]').onclick=()=>{const data=pendingForget;if(data){$('[data-ms-forget-dialog]').close();b.action(()=>forget(data))}};
      $('[data-ms-csv-file]').onchange=()=>b.action(async()=>{
        const input=$('[data-ms-csv-file]'),file=input.files[0];if(!file)return;
        const button=$('[data-ms-csv-open]');button.disabled=true;
        try{
          if(file.size>10*1024*1024)throw Error(t('CSV-Datei ist größer als 10 MB.','CSV file exceeds 10 MB.'));
          const form=new FormData();form.append('file',file);const result=await b.upload(form);
          const combined=[...rows.filter(row=>row.prompt.trim()),...result.prompts];
          if(combined.length>1000||combined.reduce((sum,row)=>sum+row.prompt.length,0)>200000)throw Error(t('Die gesamte Prompt-Liste ist zu groß.','The combined prompt list is too large.'));
          rows=combined;drawPrompts();saveDraft();b.toast(`${result.prompts.length} ${t('Prompts als Einträge hinzugefügt.','prompts added as entries.')}`);
        }finally{input.value='';button.disabled=false}
      });
      $('form').oninput=event=>{const row=event.target.dataset.msRowPrompt,ratio=event.target.dataset.msRowRatio;if(row!==undefined)rows[+row].prompt=event.target.value;if(ratio!==undefined)rows[+ratio].ratio=event.target.value;$('.ms-range output').value=$('[name="steps"]').value;saveDraft()};
      panel.onclick=event=>{
        if(event.target.closest('[data-ms-csv-open]'))$('[data-ms-csv-file]').click();
        if(event.target.closest('[data-ms-clear]'))askForget({all_finished:true});
        const forgotten=event.target.closest('[data-ms-forget]');if(forgotten)askForget({id:forgotten.dataset.msForget});
        if(event.target.closest('[data-ms-add]')){if(rows.length>=1000)return;rows.push({prompt:'',ratio:'auto'});drawPrompts();$('.ms-prompts').lastElementChild.querySelector('textarea').focus();saveDraft()}
        const remove=event.target.closest('[data-ms-remove]');if(remove&&rows.length>1){rows.splice(+remove.dataset.msRemove,1);drawPrompts();saveDraft()}
        const stop=event.target.closest('[data-ms-stop]');if(stop)b.action(async()=>{await b.api('cancel',{id:stop.dataset.msStop});await refresh()});
        const resume=event.target.closest('[data-ms-resume]');if(resume)b.action(async()=>{await b.api('resume',{id:resume.dataset.msResume});await refresh()});
        const reuse=event.target.closest('[data-ms-reuse]');if(reuse){const batch=batches.find(batch=>batch.id===reuse.dataset.msReuse);if(batch?.config){applyDraft(batch.config);saveDraft();$('form').scrollIntoView({behavior:'smooth',block:'start'})}}
        const view=event.target.closest('[data-ms-results]');if(view)b.action(async()=>{selected=view.dataset.msResults;resultSignature='';resultPage=1;await loadResults()});
        const image=event.target.closest('[data-ms-view]');if(image){const item=results[+image.dataset.msView];if(item)b.viewImage({url:item.url,meta_url:item.url.replace('.png','.meta'),prompt:item.prompt,model:'MOSS',seed:item.seed})}
        if(event.target.closest('[data-ms-results-close]')){selected=null;$('.ms-result-panel').hidden=true}
        const hp=event.target.closest('[data-ms-history-page]');if(hp)b.action(async()=>{historyPage+=+hp.dataset.msHistoryPage;await refresh()});
        const rp=event.target.closest('[data-ms-result-page]');if(rp)b.action(async()=>{resultPage+=+rp.dataset.msResultPage;await loadResults(false)});
        const unlock=event.target.closest('[data-ms-unlock]');if(unlock)b.action(async()=>{const batch=batches.find(batch=>batch.id===unlock.dataset.msUnlock);for(const scope of batch.private_scopes)if(!(await window.OpenGymPrivacy.unlock(scope)))return;last='';await refresh()});
      };
      $('form').onsubmit=event=>{event.preventDefault();if(submitting)return;b.action(async()=>{
        const data=draft();if(!/^[0-9]+$/.test(data.count)||BigInt(data.count)<1n)throw Error(t('Bitte eine positive Bildanzahl eingeben.','Enter a positive image count.'));
        submitting=true;$('[data-ms-start]').disabled=true;
        try{await b.api('generate',data);historyPage=1;await refresh();b.toast(t('Serie eingereiht.','Batch queued.'))}finally{submitting=false;$('[data-ms-start]').disabled=!$('[name="model"]').value}
      })};
      $('[data-ms-refresh]').onclick=()=>b.action(refresh);
      document.addEventListener('opengym:language',()=>{panel.querySelectorAll('[data-ms-copy]').forEach(node=>node.textContent=c(node.dataset.msCopy));drawPrompts();last='';resultSignature='';render();if(visible)b.action(options)});
      document.addEventListener('opengym:privacy-lock',clearPrivate);
      document.addEventListener('opengym:privacy-change',()=>{last='';if(visible)b.action(refresh)});
      setInterval(()=>{if(visible&&!document.hidden)b.action(refresh)},3000);
    },
    onOpen(){visible=true;b.action(async()=>{await options();await refresh()})},
    onClose(){visible=false;$('[data-ms-forget-dialog]').close()}
  });
})();
