(()=>{
  let panel,bridge,preview=null,importId=null,history=[],contacts=[],plan=null,revision='',timer=null,autoTimer=null,busy=false;
  const $=selector=>panel.querySelector(selector);
  let esc;
  const html=`<div class="batch-top"><h2>Dialogue Batch</h2><label class="secondary batch-file-button">CSV / XML importieren<input id="batch-file" type="file" accept=".csv,.xml" hidden></label></div>
  <form id="batch-form" class="composer card" hidden><div class="field-row"><label>Modell<select id="batch-model"></select></label><label>Sprache<select id="batch-language">${['German','English','French','Spanish','Italian','Portuguese','Chinese','Japanese','Korean','Russian','Auto'].map((v,i)=>`<option value="${v}">${['Deutsch','Englisch','Französisch','Spanisch','Italienisch','Portugiesisch','Chinesisch','Japanisch','Koreanisch','Russisch','Automatisch'][i]}</option>`).join('')}</select></label></div>
  <div class="batch-source"><strong id="batch-source-name"></strong><span id="batch-source-counts"></span></div>
  <label>Vorhandenes Stimmsetup übernehmen<select id="batch-previous"><option value="">Auswählen …</option></select></label>
  <h3>Figuren</h3><div id="batch-actors"></div><div id="batch-variables-section"><h3>Variablen</h3><div id="batch-variables"></div></div>
  <label class="batch-auto"><input id="batch-auto" type="checkbox"> Automatisch starten, sobald alles vollständig ist</label>
  <p id="batch-plan" class="form-hint" role="status"></p><button class="primary wide" id="batch-generate" disabled>Batch einreihen</button></form>
  <div class="batch-history-heading"><h3>Batches</h3><button id="batch-refresh" class="text-button">Aktualisieren</button></div><div id="batch-history" class="card"></div>`;
  function actorRows(settings={}){
    $('#batch-actors').innerHTML=preview.actors.map((actor,i)=>{
      const value=settings[actor.id]||{mode:'preset',speaker:'Ryan'},choice=value.mode==='preset'?'preset-'+value.speaker:value.mode==='clone'?value.profile:value.mode;
      return `<div class="batch-actor" data-actor="${esc(actor.id)}"><label>${esc(actor.name)}<select data-actor-voice>${contacts.map(c=>`<option value="${esc(c.id)}" ${choice===c.id?'selected':''}>${esc(c.name)}${c.mode==='clone'?' · Klon':''}</option>`).join('')}<option value="design" ${choice==='design'?'selected':''}>Stimme beschreiben</option><option value="mute" ${choice==='mute'?'selected':''}>Stumm</option></select></label><label>Stimme / Sprechweise<textarea data-actor-instruct rows="2" maxlength="500" placeholder="Optional, bei beschriebener Stimme erforderlich">${esc(value.instruct||'')}</textarea></label></div>`;
    }).join('');
  }
  function variableRows(values={}){
    $('#batch-variables-section').hidden=!preview.variables.length;
    $('#batch-variables').innerHTML=preview.variables.map(v=>`<label class="batch-variable">${esc(v.token)}<textarea data-variable="${esc(v.token)}" rows="3" placeholder="Ein gesprochener Wert pro Zeile">${esc((values[v.token]||[]).join('\n'))}</textarea></label>`).join('');
  }
  function request(){
    const actors={};panel.querySelectorAll('[data-actor]').forEach(row=>{
      const choice=row.querySelector('[data-actor-voice]').value,instruct=row.querySelector('[data-actor-instruct]').value;
      const contact=contacts.find(c=>c.id===choice);
      actors[row.dataset.actor]=contact?{mode:contact.mode,speaker:contact.speaker||'Ryan',profile:contact.profile,instruct}:{mode:choice,speaker:'Ryan',instruct};
    });
    const replacements={};panel.querySelectorAll('[data-variable]').forEach(field=>replacements[field.dataset.variable]=field.value.split('\n').map(v=>v.trim()).filter(Boolean));
    return {import:importId,model:$('#batch-model').value,language:$('#batch-language').value,actors,replacements};
  }
  function schedulePlan(){clearTimeout(timer);clearTimeout(autoTimer);$('#batch-generate').disabled=true;timer=setTimeout(checkPlan,400)}
  async function checkPlan(){
    if(!importId||busy)return;const data=request(),key=JSON.stringify(data);
    try{
      const result=await bridge.api('plan',data);if(key!==JSON.stringify(request()))return;plan=result;
      $('#batch-plan').textContent=`${result.total} WAVs · ${result.to_generate} neu · ${result.reused} wiederverwendet · ${result.skipped} manuell`;
      $('#batch-generate').disabled=!result.total||!data.model;
      if($('#batch-auto').checked&&result.total&&!result.skipped&&!panel.contains(document.activeElement)){
        $('#batch-plan').textContent+=' · Start in 4 Sekunden';autoTimer=setTimeout(()=>submit(),4000);
      }
    }catch(e){plan=null;$('#batch-plan').textContent=e.message;$('#batch-generate').disabled=true;}
  }
  async function submit(){
    if(busy||!plan?.total)return;busy=true;clearTimeout(autoTimer);$('#batch-generate').disabled=true;
    try{await bridge.api('generate',request());$('#batch-auto').checked=false;bridge.toast('Batch eingereiht. Fortschritt in der Warteschlange.');await loadHistory();}
    finally{busy=false;await checkPlan()}
  }
  async function loadHistory(){
    const data=await bridge.api('history');history=data.items;const signature=JSON.stringify(history);if(signature===revision)return;revision=signature;
    $('#batch-history').innerHTML=history.length?history.map(row=>`<div class="batch-history-row"><div><strong>${esc(row.source_name)}</strong><small>${new Date(row.created_at*1000).toLocaleString('de-DE')} · ${esc({queued:'Wartet',running:'Läuft',completed:'Fertig',cancelled:'Abgebrochen',failed:'Fehlgeschlagen'}[row.status]||row.status)} · ${row.results.length}/${row.total} WAVs</small>${row.error?`<p class="form-hint">${esc(row.error)}</p>`:''}</div><button type="button" class="icon-button" data-batch-edit="${row.id}" aria-label="Batch-Konfiguration öffnen">${bridge.icon('edit')}</button>${row.results.length?`<a class="icon-button" href="${bridge.download(row.id)}" download aria-label="Batch als ZIP herunterladen">${bridge.icon('download')}</a>`:''}</div>`).join(''):'<div class="empty"><p>Noch keine Batches.</p></div>';
    const previous=$('#batch-previous').value;$('#batch-previous').innerHTML='<option value="">Auswählen …</option>'+history.map(row=>`<option value="${row.id}">${esc(row.source_name)} · ${new Date(row.created_at*1000).toLocaleDateString('de-DE')}</option>`).join('');$('#batch-previous').value=previous;
  }
  function showPreview(value,settings={},replacements={}){
    preview=value;$('#batch-form').hidden=false;$('#batch-source-name').textContent=value.source_name;$('#batch-source-counts').textContent=`${value.actors.length} Figuren · ${value.summary.entries} Einträge`;
    actorRows(settings);variableRows(replacements);schedulePlan();
  }
  async function loadInputs(){
    const models=await window.fetch('/api/models',{cache:'no-store'}).then(r=>r.json());
    const voices=await window.fetch('/api/voice/contacts',{cache:'no-store'}).then(r=>r.json());contacts=voices.items;
    const choice=$('#batch-model').value||sessionStorage.getItem('opengym.model.tts-dialogue')||models.defaults.speech;
    $('#batch-model').innerHTML=models.providers.filter(p=>p.installed&&p.capabilities.includes('speech')).map(p=>`<option value="${esc(p.id)}">${esc(p.label)}</option>`).join('');
    if([...$('#batch-model').options].some(option=>option.value===choice))$('#batch-model').value=choice;
    await loadHistory();
  }
  window.OpenGymPlugins.register('tts-dialogue',{title:'Batch',html,
    mount(root,api){
      panel=root;bridge=api;esc=api.escape;
      $('#batch-file').onchange=()=>bridge.action(async()=>{const file=$('#batch-file').files[0];if(!file)return;await loadInputs();const form=new FormData();form.append('file',file);const result=await bridge.upload(form);importId=result.import;showPreview(result.preview);});
      $('#batch-form').onsubmit=e=>{e.preventDefault();bridge.action(submit)};
      $('#batch-form').oninput=schedulePlan;$('#batch-form').onchange=schedulePlan;
      $('#batch-form').addEventListener('focusin',()=>clearTimeout(autoTimer));$('#batch-form').addEventListener('focusout',()=>{if($('#batch-auto').checked)schedulePlan()});
      $('#batch-model').onchange=()=>{sessionStorage.setItem('opengym.model.tts-dialogue',$('#batch-model').value);schedulePlan()};
      $('#batch-refresh').onclick=()=>bridge.action(loadHistory);
      $('#batch-history').onclick=e=>{const button=e.target.closest('[data-batch-edit]');if(button)bridge.action(async()=>{await loadInputs();const {batch,preview:value}=await bridge.api('setup',{id:button.dataset.batchEdit});importId=batch.import;$('#batch-language').value=batch.language;$('#batch-model').value=batch.provider;$('#batch-auto').checked=false;showPreview(value,batch.actors,batch.replacements);$('#batch-form').scrollIntoView({behavior:'smooth',block:'start'});})};
      $('#batch-previous').onchange=()=>bridge.action(async()=>{if(!$('#batch-previous').value)return;const {batch,preview:old}=await bridge.api('setup',{id:$('#batch-previous').value});const settings={};for(const actor of preview.actors){const other=old.actors.find(a=>a.name.toLowerCase()===actor.name.toLowerCase());if(other)settings[actor.id]=batch.actors[other.id];}actorRows(settings);variableRows(batch.replacements);$('#batch-language').value=batch.language;schedulePlan()});
      setInterval(()=>{if(!panel.hidden)bridge.action(loadHistory)},5000);
    },onOpen(){bridge.action(loadInputs)}
  });
})();
