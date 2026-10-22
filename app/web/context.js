/* Show the configured window rather than the model's theoretical maximum. */
(function(root){
  'use strict';
  function compact(tokens){return !Number.isFinite(tokens)||tokens<=0?'':tokens%1024===0?`${tokens/1024}K`:tokens.toLocaleString('en-US');}
  function label(tokens,lang='de',full=false){
    if(!Number.isFinite(tokens)||tokens<=0)return '';
    return full?`${lang==='en'?'Context':'Kontext'} · ${tokens.toLocaleString(lang==='en'?'en-US':'de-DE')} Tokens`:`${compact(tokens)} ${lang==='en'?'context':'Kontext'}`;
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={compact,label};
  root.OpenGymContext={compact,label};
  if(!root.document)return;
  const language=()=>document.documentElement.lang==='en'?'en':'de';
  function model(app){const id=document.querySelector(`[data-app-model="${app}"]`)?.value;return S.models?.providers.find(p=>p.id===id);}
  function refresh(){
    for(const app of ['dms','coding']){
      const provider=model(app),tokens=provider?.context_size,short=label(tokens,language()),full=label(tokens,language(),true);
      const subtitle=app==='dms'?document.querySelector('#chat-model-label'):document.querySelector('.coding-thread-title>span');
      if(subtitle&&provider){const text=(short?short+' · ':'')+(app==='coding'?'OpenCode · ':'')+provider.label;if(subtitle.textContent!==text)subtitle.textContent=text;subtitle.title=full;subtitle.setAttribute('translate','no');}
      const picker=document.querySelector(`[data-app-model="${app}"]`)?.closest('.app-model-picker');
      if(picker){
        let help=picker.querySelector('.model-context-info');
        if(!help){help=document.createElement('small');help.className='model-context-info';help.setAttribute('translate','no');picker.append(help);}
        help.hidden=!tokens;help.textContent=full;
      }
    }
    const provider=model('coding');
    document.querySelectorAll('#coding-project-list [data-project] .conversation-copy').forEach(copy=>{
      let info=copy.querySelector('.project-context-info');
      if(!info){info=document.createElement('small');info.className='project-context-info';info.setAttribute('translate','no');copy.append(info);}
      info.hidden=!provider?.context_size;info.textContent=label(provider?.context_size,language());
    });
  }
  document.addEventListener('DOMContentLoaded',()=>{
    const base=renderJob;renderJob=function(job){base(job);refresh();};
    for(const app of ['dms','coding'])document.querySelector(`[data-app-model="${app}"]`)?.addEventListener('change',refresh);
    const projects=document.getElementById('coding-project-list');if(projects)new MutationObserver(refresh).observe(projects,{childList:true});
    document.addEventListener('opengym:language',refresh);document.addEventListener('opengym:models',refresh);refresh();
  });
})(typeof window!=='undefined'?window:globalThis);
