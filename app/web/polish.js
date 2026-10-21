/* Motion stays event driven: no scroll interception and no continuous render loop. */
(()=>{
  'use strict';
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const mobile=matchMedia('(max-width:640px)');
  const positions=new Map();
  let route=S.tab,frame=0;
  const activeAnimations=new WeakMap();
  function enter(element,direction=1){
    if(!element||reduced.matches||!element.animate)return;
    activeAnimations.get(element)?.cancel();
    const animation=element.animate([{opacity:.35,transform:`translateY(${8*direction}px)`},{opacity:1,transform:'none'}],{duration:280,easing:'cubic-bezier(.22,1,.36,1)'});
    activeAnimations.set(element,animation);
  }
  // Remember the old screen before setTab changes layout. Restore after app listeners render.
  const originalSetTab=setTab;
  setTab=function(id){
    positions.set(route,window.scrollY);
    originalSetTab(id);
  };
  document.addEventListener('opengym:tab',e=>{
    if(e.detail!==route){
      route=e.detail;
      cancelAnimationFrame(frame);
      frame=requestAnimationFrame(()=>{
        window.scrollTo({top:positions.get(route)||0,behavior:'instant'});
        const panel=document.querySelector('.panel:not([hidden])');
        // Do not transform the fixed mobile Spaces tabs or their containing panel.
        const content=panel?.id==='panel-gallery'?panel.querySelector('#space-images:not([hidden]),#space-media:not([hidden])'):panel;
        enter(content);
      });
    }
    updateSelections();
  });
  const selectionContainers=new Map();
  function updateSelection(container){
    if(!container.isConnected||container.getClientRects().length===0)return;
    const active=container.querySelector('.active,.selected');
    if(!active)return;
    let pill=container.querySelector(':scope > .glass-selection');
    if(!pill){pill=document.createElement('span');pill.className='glass-selection';pill.setAttribute('aria-hidden','true');container.append(pill);container.classList.add('glass-nav');}
    const r=active.getBoundingClientRect(),p=container.getBoundingClientRect();
    const x=r.left-p.left+container.scrollLeft-container.clientLeft,y=r.top-p.top+container.scrollTop-container.clientTop;
    pill.style.width=r.width+'px';pill.style.height=r.height+'px';pill.style.transform=`translate(${x}px,${y}px)`;
    pill.style.borderRadius=getComputedStyle(active).borderRadius;
    container.classList.add('glass-ready');
  }
  let selectionFrame=0;
  function updateSelections(){
    cancelAnimationFrame(selectionFrame);
    selectionFrame=requestAnimationFrame(()=>{
      document.querySelectorAll('#mobile-nav,#section-tabs,.space-tabs,.settings-tabs').forEach(container=>{
        if(!selectionContainers.has(container)){
          const observer=new MutationObserver(records=>{
            if(records.some(r=>r.type==='childList'||r.target!==container&&r.target.className!=='glass-selection'))updateSelections();
          });
          observer.observe(container,{childList:true,subtree:true,attributes:true,attributeFilter:['class','hidden']});
          selectionContainers.set(container,observer);
        }
        updateSelection(container);
      });
    });
  }
  // Animate only explicit screen changes, never message tokens or queue polling.
  for(const id of ['dm-list-screen','dm-thread-screen','coding-list-screen','coding-thread-screen','voice-contact-screen','voice-detail-screen','voice-profile-screen','space-images','space-media']){
    const element=document.getElementById(id);if(!element)continue;
    new MutationObserver(records=>{if(records.some(r=>r.attributeName==='hidden')&&!element.hidden)enter(element)}).observe(element,{attributes:true,attributeFilter:['hidden']});
  }
  document.addEventListener('toggle',event=>{
    const details=event.target;if(details.tagName==='DETAILS'&&details.open){
      for(const child of details.children)if(child.tagName!=='SUMMARY')enter(child);
    }
  },true);
  document.addEventListener('click',e=>{
    const tab=e.target.closest('.settings-tabs button');
    if(tab){tab.scrollIntoView({block:'nearest',inline:'nearest',behavior:reduced.matches?'instant':'smooth'});requestAnimationFrame(()=>enter(document.querySelector('[data-settings-section]:not([hidden])')));}
  });
  // Treat touch keyboard as a smaller viewport, so the composer keeps its space.
  function viewportChanged(){
    const vv=window.visualViewport;
    const editing=document.activeElement?.matches('textarea,input:not([type=range]):not([type=checkbox]),select');
    const keyboard=mobile.matches&&!!editing&&vv&&vv.scale===1&&innerHeight-vv.height>120;
    document.body.classList.toggle('keyboard-open',!!keyboard);
    document.documentElement.style.setProperty('--visual-height',`${vv?.height||innerHeight}px`);
    updateSelections();
  }
  window.addEventListener('resize',viewportChanged,{passive:true});
  window.visualViewport?.addEventListener('resize',viewportChanged,{passive:true});
  document.addEventListener('focusin',viewportChanged);
  document.addEventListener('focusout',()=>requestAnimationFrame(viewportChanged));
  document.addEventListener('opengym:language',updateSelections);
  // Supply a name for existing and plugin dialogs without replacing native focus handling.
  function labelDialogs(){
    document.querySelectorAll('dialog:not([aria-label]):not([aria-labelledby])').forEach(dialog=>{
      const heading=dialog.querySelector('h2,h3');if(!heading)return;
      if(!heading.id)heading.id=(dialog.id||'studio-dialog')+'-heading';
      dialog.setAttribute('aria-labelledby',heading.id);
    });
  }
  new MutationObserver(labelDialogs).observe(document.body,{childList:true});
  labelDialogs();
  document.fonts?.ready.then(updateSelections);
  reduced.addEventListener('change',()=>{if(reduced.matches)document.getAnimations().forEach(a=>a.cancel())});
  viewportChanged();
})();
