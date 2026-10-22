/* Small public UI bridge. Plugins inherit OpenGym's components and navigation. */
const pluginUIs=new Map();
const enabledPluginUIs=new Map();
const pluginHubs={image:'image-plugins',chat:'chat-plugins','audio-group':'audio-plugins'};
const pluginFilters=[['image','Bilder','Images'],['chat','Chat','Chat'],['audio-group','Audio','Audio']];
const pluginCopy=(de,en)=>document.documentElement.lang==='en'?en:de;
for(const [group,route] of Object.entries(pluginHubs)){
  const hub=document.createElement('section');hub.id='panel-'+route;hub.className='panel plugin-hub';hub.hidden=true;
  hub.innerHTML=`<nav class="plugin-filter-tabs" aria-label="Plugins">${pluginFilters.map(([id,de,en])=>`<a href="#${pluginHubs[id]}" data-nav="${pluginHubs[id]}" class="${group===id?'selected':''}">${pluginCopy(de,en)}</a>`).join('')}</nav><div class="plugin-apps-grid" data-plugin-grid="${group}"></div>`;$('#main-content').append(hub);
}
function renderPluginHubs(){
  for(const [group,route] of Object.entries(pluginHubs)){
    const grid=$(`[data-plugin-grid="${group}"]`),items=[...enabledPluginUIs.values()].filter(p=>p.group===group);
    const signature=JSON.stringify(items);if(grid.dataset.signature===signature)continue;grid.dataset.signature=signature;
    grid.innerHTML=items.length?items.map(p=>{const hue=[...p.id].reduce((n,c)=>(n*31+c.charCodeAt(0))%360,0);return `<button class="plugin-app" data-plugin-app="${esc(p.id)}" title="${esc(p.description)}" style="--plugin-hue:${hue}"><span class="plugin-app-icon">${icon(group==='audio-group'?'voice':group==='image'?'image':'chat')}</span><strong>${esc(p.name)}</strong></button>`}).join(''):`<div class="empty"><p>${pluginCopy('Keine Plugins aktiviert.','No plugins enabled.')}</p><button class="secondary" data-open-plugin-settings>${pluginCopy('Plugins verwalten','Manage plugins')}</button></div>`;
    grid.onclick=e=>{const app=e.target.closest('[data-plugin-app]');if(app){const id=app.dataset.pluginApp;if(pluginUIs.has(id))setTab('plugin-'+id);else{pendingPluginRoute='plugin-'+id;syncPluginUIs([...enabledPluginUIs.values()]);toast('Plugin wird geladen …');}}if(e.target.closest('[data-open-plugin-settings]')){$('#settings-dialog').showModal();$('[data-settings-view="plugins"]').click();loadSettings(true);}};
  }
}
let pluginNavigationSignature='';
function updatePluginNavigation(){
  const signature=JSON.stringify([...enabledPluginUIs.keys()].filter(id=>pluginUIs.has(id)));if(signature===pluginNavigationSignature)return;pluginNavigationSignature=signature;
  for(const [id,definition] of pluginUIs){
    const route='plugin-'+id,enabled=enabledPluginUIs.has(id),index=tabs.findIndex(t=>t.id===route);
    if(enabled&&index<0){const item=enabledPluginUIs.get(id);tabs.push({id:route,title:item.name||definition.title,icon:'grid',group:'plugins',hiddenInNavigation:true,navigationId:pluginHubs[item.group]});}
    if(!enabled&&index>=0){const hub=tabs[index].navigationId;tabs.splice(index,1);$('#panel-'+route).hidden=true;for(const group of Object.keys(S.groupRoutes||{}))if(S.groupRoutes[group]===route)delete S.groupRoutes[group];if(S.tab===route)setTab(hub||'chat-plugins');}
  }
  renderNavigation();setTab(S.tab);
}
window.OpenGymPlugins={
  register(id,definition){
    if(pluginUIs.has(id))return;
    const panel=document.createElement('section');panel.id='panel-plugin-'+id;panel.className='panel';panel.hidden=true;panel.innerHTML=definition.html;
    $('#main-content').append(panel);pluginUIs.set(id,definition);
    const back=document.createElement('button');back.className='text-button plugin-back';back.textContent='← Plugins';back.onclick=()=>setTab(pluginHubs[enabledPluginUIs.get(id)?.group||'audio-group']);panel.prepend(back);
    const bridge={api:(action,data={})=>api('plugins/'+id+'/'+action,data),
      upload:form=>api('plugins/'+id+'/upload',form),
      download:token=>'/api/plugins/'+id+'/download/'+encodeURIComponent(token),
      toast,action,escape:esc,icon,
      formatMessage,viewImage:picture=>window.OpenGymImageViewer?.open(picture),
      navigate:route=>setTab(route),
      closeSignal:(action,data)=>fetch('/api/plugins/'+id+'/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),keepalive:true}).catch(()=>{}),
      conversation:options=>{
        let handle;
        const attach=()=>handle=window.OpenGymConversations.register('plugin-'+id,options);
        if(window.OpenGymConversations)attach();else document.addEventListener('opengym:conversation-ready',attach,{once:true});
        return {open:()=>handle?.open(),close:()=>handle?.close()};
      }};
    definition.mount(panel,bridge);
    let visible=false;
    document.addEventListener('opengym:tab',e=>{const next=e.detail==='plugin-'+id;if(visible&&!next)definition.onClose?.();if(next&&!visible)definition.onOpen?.();visible=next;});
    updatePluginNavigation();
    if(pendingPluginRoute==='plugin-'+id){const route=pendingPluginRoute;pendingPluginRoute=null;setTab(route);}
  }
};
const loadingPluginUIs=new Set();
let pendingPluginRoute=initialPluginRoute;
function syncPluginUIs(items){
  enabledPluginUIs.clear();items.filter(item=>item.enabled).forEach(item=>enabledPluginUIs.set(item.id,item));
  renderPluginHubs();
  for(const item of items.filter(item=>item.enabled)){
    if(pluginUIs.has(item.id)||loadingPluginUIs.has(item.id))continue;
    loadingPluginUIs.add(item.id);
    if(item.has_style&&!document.querySelector('link[data-plugin-style="'+item.id+'"]')){const style=document.createElement('link');style.dataset.pluginStyle=item.id;style.rel='stylesheet';style.href='/api/plugins/'+item.id+'/asset/ui.css';document.head.append(style);}
    const script=document.createElement('script');script.src='/api/plugins/'+item.id+'/asset/ui.js';
    script.onerror=()=>{loadingPluginUIs.delete(item.id);script.remove();toast('Plugin-Oberfläche konnte nicht geladen werden: '+item.name)};
    document.body.append(script);
  }
  updatePluginNavigation();
}

// Batch entries remain children of one GPU job; rows are shared by all devices.
const queueBatchPages=new Map();
const pluginBaseRenderQueue=renderQueue;
renderQueue=function(){
  pluginBaseRenderQueue();
  const job=S.state?.job;if(!job)return;
  for(const owner of [job,...(job.queue||[])]){
    const items=owner.items||[];if(!items.length)continue;
    const page=Math.min(queueBatchPages.get(owner.id)||0,Math.max(0,Math.ceil(items.length/25)-1)),start=page*25;
    const section=document.createElement('section');section.className='queue-batch-lines';
    const completed=items.filter(row=>['completed','reused'].includes(row.status)).length;
    const imageBatch=owner.kind==='image',unit=imageBatch?'Bilder':'WAVs';
    const localize=text=>window.OpenGymI18n?.t(text,true)||text;
    section.innerHTML=`<div class="queue-batch-heading"><strong>${esc(owner.prompt)}</strong><span>${esc(localize(`${completed}/${items.length} ${unit}`))}</span></div>${items.slice(start,start+25).map((row,index)=>`<div class="queue-batch-line"><span>${start+index+1}</span><div><strong>${esc(imageBatch?localize(row.label):row.label)}</strong><p>${esc(row.text||'')}</p><small class="batch-line-status ${esc(row.status)}">${esc({queued:'Wartet',running:'Wird erzeugt',completed:'Fertig',reused:'Wiederverwendet',cancelled:'Abgebrochen',failed:'Fehlgeschlagen'}[row.status]||row.status)}</small></div>${row.url?`<a href="${esc(row.url)}${row.url.includes('?')?'&':'?'}download=true" download class="icon-button" aria-label="${imageBatch?'Bild herunterladen':'WAV herunterladen'}">${icon('download')}</a>`:''}</div>`).join('')}${items.length>25?`<div class="queue-batch-pages"><button class="text-button" data-batch-page="${esc(owner.id)}" data-page="${page-1}" ${!page?'disabled':''}>←</button><span>${start+1}–${Math.min(start+25,items.length)} / ${items.length}</span><button class="text-button" data-batch-page="${esc(owner.id)}" data-page="${page+1}" ${start+25>=items.length?'disabled':''}>→</button></div>`:''}`;
    section.onclick=e=>{const button=e.target.closest('[data-batch-page]');if(button){queueBatchPages.set(button.dataset.batchPage,+button.dataset.page);renderQueue()}};
    $('#queue-content').append(section);
  }
};

document.addEventListener('opengym:language',()=>{if($('#queue-dialog').open)renderQueue()});
document.addEventListener('opengym:language',()=>{
  for(const [group,route] of Object.entries(pluginHubs)){
    $(`[data-plugin-grid="${group}"]`).dataset.signature='';
    $('#panel-'+route).querySelectorAll('.plugin-filter-tabs a').forEach((a,index)=>{a.textContent=pluginCopy(pluginFilters[index][1],pluginFilters[index][2])});
  }
  renderPluginHubs();
});
