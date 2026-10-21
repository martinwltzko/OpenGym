/* Server-owned telemetry; opening a monitor never loads an inference model. */
(() => {
  'use strict';
  const state = {data:null,resources:null,loading:false,saving:false,dirty:false,serial:0};
  const language = () => window.OpenGymI18n?.language || document.documentElement.lang || 'de';
  const text = (de,en) => language() === 'en' ? en : de;
  const locale = () => window.OpenGymI18n?.locale || 'de-DE';
  const valid = value => typeof value === 'number' && Number.isFinite(value);
  const number = (value, digits=1) => new Intl.NumberFormat(locale(), {maximumFractionDigits:digits}).format(value);
  const energy = value => valid(value) ? (value >= 1000 ? number(value/1000,3)+' kWh' : number(value,3)+' Wh') : '—';
  const cost = value => valid(value) ? (value>0&&value<0.000001?'< ':'')+new Intl.NumberFormat(locale(), {style:'currency',currency:'EUR',minimumFractionDigits:value>0&&value<0.0001?6:value>0&&value<0.01?4:2,maximumFractionDigits:6}).format(value>0&&value<0.000001?0.000001:value) : '—';
  const watts = value => valid(value) ? number(value,1)+' W' : '—';
  const isSettingsOpen = () => document.getElementById('settings-dialog')?.open && !panel.hidden;
  const statusText = status => ({running:text('Läuft','Running'),completed:text('Fertig','Complete'),failed:text('Fehlgeschlagen','Failed'),cancelled:text('Abgebrochen','Cancelled'),interrupted:text('Unterbrochen','Interrupted')})[status] || status || '';
  const chosenEnergy = row => row?.cost_basis === 'gpu_plus_estimate' ? row.estimated_energy_wh : row?.gpu_energy_wh;

  const tab = document.createElement('button');
  tab.type='button';tab.dataset.settingsView='energy';tab.setAttribute('translate','no');
  document.querySelector('.settings-tabs')?.append(tab);
  const panel = document.createElement('section');
  panel.dataset.settingsSection='energy';panel.hidden=true;panel.className='energy-settings';panel.setAttribute('translate','no');
  panel.innerHTML = `<div class="energy-section-intro"><h3 data-energy-copy="title"></h3><p class="settings-help" data-energy-copy="scope"></p></div>
    <div id="energy-live" class="energy-live"></div>
    <form id="energy-settings-form" class="settings-form energy-settings-form">
      <div class="energy-price-fields"><label><span data-energy-copy="price"></span><div class="energy-unit-input"><input id="energy-price" type="number" min="0" max="10" step="0.0001" inputmode="decimal" placeholder="0.35"><span aria-hidden="true">€/kWh</span></div></label>
      <label><span data-energy-copy="extra"></span><div class="energy-unit-input"><input id="energy-additional" type="number" min="0" max="5000" step="0.1" inputmode="decimal" required value="0"><span aria-hidden="true">W</span></div></label></div>
      <p class="settings-help" data-energy-copy="priceHelp"></p>
      <div class="energy-save-row"><p id="energy-save-status" role="status"></p><button type="submit" class="primary" id="energy-save" data-energy-copy="save"></button></div>
    </form>
    <div class="settings-section-heading"><h3 data-energy-copy="totalTitle"></h3></div><div id="energy-totals" class="energy-totals"></div>
    <p class="settings-help" data-energy-copy="coverageHelp"></p>
    <div class="settings-section-heading"><h3 data-energy-copy="historyTitle"></h3></div><div id="energy-history" class="energy-history"></div>`;
  document.getElementById('settings-dialog')?.append(panel);
  const form=panel.querySelector('form'),priceInput=panel.querySelector('#energy-price'),additionalInput=panel.querySelector('#energy-additional');
  const saveButton=panel.querySelector('#energy-save'),saveStatus=panel.querySelector('#energy-save-status');
  function localize() {
    tab.textContent=text('Energie','Energy');
    const copy={
      title:text('Stromverbrauch & Kosten','Energy & cost'),
      scope:text('Gemessen wird die Leistungsaufnahme der GPU, einschließlich anderer Apps. Der Gesamtverbrauch des PCs wird nicht an der Steckdose gemessen.','Measures GPU board power, including other apps. Whole-PC power is not measured at the wall.'),
      price:text('Strompreis','Electricity rate'),extra:text('Übriger PC · Schätzung','Rest of PC · estimate'),
      priceHelp:text('Strompreis leer lassen, um Kosten auszublenden. Zusatzleistung 0 bedeutet: nur GPU. Tarif und Schätzung gelten für alle Geräte; Kosten werden damit neu berechnet.','Leave the rate empty to hide costs. Set additional power to 0 for GPU only. Rate and estimate apply to all devices; costs are recalculated with these values.'),
      save:text('Speichern','Save'),totalTitle:text('Erfasste Inferenz','Recorded inference'),historyTitle:text('Letzte Aufträge','Recent jobs'),
      coverageHelp:text('Verbrauch wird während aktiver Aufträge gespeichert, einschließlich Modellladen. Messlücken bleiben unberechnet. Keine Hochrechnung auf die fehlende Zeit.','Energy is saved during active jobs, including model loading. Missing samples are excluded, without extrapolating over gaps.'),
    };
    panel.querySelectorAll('[data-energy-copy]').forEach(node=>node.textContent=copy[node.dataset.energyCopy]);
    priceInput.setAttribute('aria-label',text('Strompreis in Euro pro Kilowattstunde','Electricity rate in euros per kilowatt-hour'));
    additionalInput.setAttribute('aria-label',text('Geschätzte zusätzliche Leistungsaufnahme des PCs in Watt','Estimated additional PC power in watts'));
    saveStatus.textContent='';
    renderResourcesEnergy();renderSettingsEnergy();
  }
  function measuredPower() {
    if(state.data?.current)return state.data.current.fresh ? state.data.current.gpu_power_w : null;
    const r=state.resources;
    return r?.sampled_at && Date.now()/1000-r.sampled_at<10 ? r?.gpu?.power_w : null;
  }
  function renderResourcesEnergy() {
    const gpuPower=measuredPower(),data=state.data;
    const job=data?.active || data?.last || data?.recent?.[0];
    const additional=data?.settings?.additional_watts || 0;
    const live=`<div class="energy-monitor-heading"><span>${text('GPU-Leistung','GPU power')}</span><strong>${watts(gpuPower)}</strong></div>`;
    const estimate=additional>0?`<div class="energy-monitor-estimate"><span>${text('PC · geschätzt','PC · estimate')}</span><span>≈ ${watts(valid(gpuPower)?gpuPower+additional:null)}</span></div>`:'';
    const tracked=job?`<div class="energy-monitor-job"><span>${data?.active?text('Aktueller Auftrag','Current job'):text('Letzter Auftrag','Last job')}</span><strong>${job.cost_basis==='gpu_plus_estimate'?'≈ ':''}${energy(chosenEnergy(job))}${valid(job.cost_eur)?' · '+cost(job.cost_eur):''}</strong>${valid(job.coverage_percent)&&job.coverage_percent<99?`<small>${number(job.coverage_percent,0)} % ${text('erfasst','covered')}</small>`:''}</div>`:'';
    const html=live+estimate+tracked+`<button type="button" class="text-button energy-open-settings" data-open-energy-settings>${text('Verbrauch & Kosten','Energy & cost')} <span aria-hidden="true">↗</span></button>`;
    for(const id of ['desktop-resources','mobile-resources']){
      const container=document.getElementById(id);if(!container)continue;
      let section=container.querySelector('.energy-monitor');
      if(!section){section=document.createElement('div');section.className='energy-monitor';section.setAttribute('translate','no');container.append(section);}
      if(section.innerHTML!==html)section.innerHTML=html;
    }
  }
  function metric(label,value,hint='') {
    return `<div class="energy-metric"><span>${esc(label)}</span><strong>${esc(value)}</strong>${hint?`<small>${esc(hint)}</small>`:''}</div>`;
  }
  function renderSettingsEnergy() {
    const data=state.data;
    const current=measuredPower();
    const additional=data?.settings?.additional_watts || 0;
    panel.querySelector('#energy-live').innerHTML=metric(text('GPU · gemessen','GPU · measured'),watts(current),!valid(current)?text('Sensor momentan nicht verfügbar','Sensor currently unavailable'):'')+(additional>0?metric(text('PC · geschätzt','PC · estimate'),'≈ '+watts(valid(current)?current+additional:null),'+ '+watts(additional)+' '+text('angenommen','assumed')):'');
    if(!state.dirty&&data?.settings){priceInput.value=data.settings.price_eur_kwh??'';additionalInput.value=data.settings.additional_watts??0;}
    saveButton.disabled=state.saving||!data;
    const totals=data?.totals;
    panel.querySelector('#energy-totals').innerHTML=totals?metric(text('GPU-Energie','GPU energy'),energy(totals.gpu_energy_wh),number(totals.jobs||0,0)+' '+text('Aufträge','jobs')+(valid(totals.coverage_percent)?' · '+number(totals.coverage_percent,0)+' % '+text('erfasst','covered'):''))+
      (additional>0?metric(text('Mit PC-Schätzung','With PC estimate'),'≈ '+energy(totals.estimated_energy_wh)):'')+
      metric(text('Kosten','Cost'),(additional>0&&valid(totals.cost_eur)?'≈ ':'')+cost(totals.cost_eur),data.settings.price_eur_kwh==null?text('Strompreis ergänzen','Enter an electricity rate'):number(data.settings.price_eur_kwh,4)+' €/kWh'):
      `<p class="settings-help">${text('Verbrauchsdaten werden geladen …','Loading energy data …')}</p>`;
    const recent=data?.recent;
    const history=panel.querySelector('#energy-history');
    if(!recent)return;
    const html=recent.length?recent.map(row=>{
      const started=new Date(row.started_at*1000).toLocaleString(locale(),{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'});
      const coverage=valid(row.coverage_percent)?number(row.coverage_percent,0)+' % '+text('erfasst','covered'):text('Keine Messdaten','No measurements');
      return `<article class="energy-history-row"><div class="energy-history-identity"><strong>${esc(row.model||text('Auftrag','Job'))}</strong><small>${esc(started)} · ${esc(statusText(row.status))}</small><small>${esc(coverage)} · ${number(row.duration_seconds||0,1)} s</small></div><div class="energy-history-values"><strong>${row.cost_basis==='gpu_plus_estimate'?'≈ ':''}${energy(chosenEnergy(row))}</strong><span>${cost(row.cost_eur)}</span></div></article>`;
    }).join(''):`<p class="settings-help energy-empty">${text('Noch keine Inferenz aufgezeichnet. Neue Aufträge erscheinen hier automatisch.','No inference recorded yet. New jobs will appear here automatically.')}</p>`;
    if(history.innerHTML!==html)history.innerHTML=html;
  }
  async function load() {
    if(state.loading||state.saving||document.hidden)return;
    state.loading=true;const serial=++state.serial;
    try{const data=await api('energy');if(serial!==state.serial)return;state.data=data;renderResourcesEnergy();renderSettingsEnergy();}
    catch(error){if(isSettingsOpen())saveStatus.textContent=text('Verbrauchsdaten sind gerade nicht verfügbar.','Energy data is temporarily unavailable.');}
    finally{state.loading=false;}
  }
  const baseRenderResources=renderResources;
  renderResources=function(data,force=false){
    baseRenderResources(data,force);state.resources=data;
    if(data?.energy)state.data={...data.energy,recent:state.data?.recent};
    renderResourcesEnergy();
    if(isSettingsOpen())renderSettingsEnergy();
  };
  tab.addEventListener('click',()=>{renderSettingsEnergy();load();});
  form.addEventListener('input',()=>{state.dirty=true;saveStatus.textContent='';});
  form.addEventListener('submit',async event=>{
    event.preventDefault();if(state.saving||!form.reportValidity())return;
    const price=priceInput.value===''?null:priceInput.valueAsNumber;
    const additional=additionalInput.valueAsNumber;
    if((price!==null&&!valid(price))||!valid(additional))return;
    state.saving=true;saveButton.disabled=true;const serial=++state.serial;
    try{
      const data=await api('energy/settings',{price_eur_kwh:price,additional_watts:additional});
      if(serial!==state.serial)return;
      state.data=data;state.dirty=false;renderResourcesEnergy();renderSettingsEnergy();
      saveStatus.textContent=text('Für alle Geräte gespeichert.','Saved for all devices.');
    }catch(error){saveStatus.textContent=error.message;}
    finally{state.saving=false;saveButton.disabled=false;}
  });
  document.addEventListener('click',event=>{
    if(!event.target.closest('[data-open-energy-settings]'))return;
    const dialog=document.getElementById('settings-dialog');if(!dialog.open)dialog.showModal();tab.click();
  });
  document.addEventListener('opengym:language',localize);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&isSettingsOpen())load();});
  setInterval(()=>{if(isSettingsOpen())load();},3000);
  localize();
  if(S.state?.resources)renderResources(S.state.resources);
})();
