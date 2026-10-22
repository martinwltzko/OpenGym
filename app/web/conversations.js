/* Both conversation apps share one screen shell. Existing forms and controls
   are moved, never copied, so model choices and event handlers remain intact. */
(function (root) {
  'use strict';
  function viewportFrame(viewport, fallbackHeight) {
    if (!viewport || viewport.scale !== 1) return {height:fallbackHeight, top:0};
    return {height:Math.max(1, Math.min(fallbackHeight, viewport.height)), top:Math.max(0, viewport.offsetTop || 0)};
  }
  function keepMobileLineBreak(event, mobile) {
    if (mobile && event.key === 'Enter' && !event.isComposing) event.stopImmediatePropagation();
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {viewportFrame, keepMobileLineBreak};
  if (!root.document) return;

  const mobile = matchMedia('(max-width:760px), (pointer:coarse)');
  const reduced = matchMedia('(prefers-reduced-motion:reduce)');
  const stage = document.createElement('main');
  stage.id = 'conversation-stage'; stage.hidden = true;
  document.body.append(stage);
  const headerActions = document.querySelector('.header-actions');
  const headerHome = headerActions.parentElement;
  const page = document.querySelector('.page-shell');
  const footer = document.getElementById('mobile-nav');
  const copy = (de, en) => document.documentElement.lang === 'en' ? en : de;
  let active = null, originFocus = null, scrollOrigin = 0, viewportTick = 0;
  const apps = {};

  for (const [app, prefix] of [['dms','chat'],['coding','coding']]) {
    const thread = document.getElementById(app === 'dms' ? 'dm-thread-screen' : 'coding-thread-screen');
    const header = thread.querySelector('.dm-header');
    const heading = header.querySelector('h2').parentElement;
    heading.classList.add('thread-heading-copy');
    const title = document.createElement('button');
    title.type = 'button'; title.className = 'thread-title-button';
    title.setAttribute('aria-haspopup','dialog'); title.setAttribute('aria-expanded','false');
    title.setAttribute('aria-controls', `${prefix}-preferences`);
    heading.before(title);
    title.append(header.querySelector('.avatar'), heading);
    title.insertAdjacentHTML('beforeend','<svg class="thread-title-chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="m8 10 4 4 4-4"/></svg>');
    const back = document.getElementById(prefix + '-back');
    back.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m14 6-6 6 6 6"/></svg>';
    if (app === 'dms') heading.querySelector('h2').id = 'chat-thread-title';

    const settings = document.createElement('dialog');
    settings.id = `${prefix}-preferences`; settings.className = 'sheet thread-preferences';
    settings.setAttribute('aria-labelledby', `${prefix}-preferences-title`);
    settings.innerHTML = `<div class="dialog-heading"><h2 id="${prefix}-preferences-title"></h2><button class="icon-button" data-close="${settings.id}" aria-label="Schließen">${icon('close')}</button></div><div class="thread-preferences-body"><div class="thread-preferences-identity" translate="no"></div><div class="thread-preferences-controls"></div><div class="thread-preferences-actions"></div></div>`;
    document.body.append(settings);
    const controls = settings.querySelector('.thread-preferences-controls');
    controls.append(thread.querySelector('.app-model-picker'));
    if (app === 'dms') {
      const preferences = thread.querySelector('.chat-settings');
      preferences.open = true; controls.append(preferences);
      settings.querySelector('.thread-preferences-body').append(thread.querySelector('.chat-detail'));
    } else controls.append(thread.querySelector('.coding-project-info'));

    const actions = settings.querySelector('.thread-preferences-actions');
    const ids = app === 'dms' ? ['new-chat','delete-current-chat'] : ['coding-files','coding-new','coding-delete-current'];
    for (const id of ids) {
      const button = document.getElementById(id);
      button.hidden = false; button.dataset.threadAction = 'true'; button.type = 'button';
      const text = document.createElement('span'); button.append(text); actions.append(button);
    }
    const globalSettings = document.createElement('button');
    globalSettings.className = 'text-button thread-global-settings'; globalSettings.type = 'button';
    globalSettings.dataset.threadAction = 'true'; actions.append(globalSettings);
    globalSettings.onclick = () => document.getElementById('settings-toggle').click();
    settings.addEventListener('click', event => {
      if (event.target.closest('[data-thread-action]')) settings.close();
      if (event.target === settings) {
        const rect = settings.getBoundingClientRect();
        if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) settings.close();
      }
    }, true);
    settings.addEventListener('close', () => title.setAttribute('aria-expanded','false'));
    title.onclick = () => {
      updateLabels();
      settings.querySelector('.thread-preferences-identity').textContent = heading.querySelector('h2').textContent;
      settings.showModal(); title.setAttribute('aria-expanded','true');
    };
    const input = document.getElementById(prefix + '-input');
    input.addEventListener('keydown', event => {
      // On phone keyboards Return inserts a line; the explicit send button sends.
      keepMobileLineBreak(event, mobile.matches);
    }, true);
    apps[app] = {thread, home:thread.parentElement, header, title, heading, settings, back, input,
      messages:document.getElementById(prefix + '-messages'), globalSettings};
  }

  function updateLabels() {
    for (const [app, ui] of Object.entries(apps)) {
      if (ui.custom) continue;
      const label = app === 'dms' ? copy('Chat-Einstellungen','Chat settings') : copy('Projekt-Einstellungen','Project settings');
      ui.title.setAttribute('aria-label', label);
      ui.settings.querySelector('h2').textContent = label;
      ui.globalSettings.textContent = copy('OpenGym-Einstellungen','OpenGym settings');
      const actionLabels = app === 'dms' ? [['new-chat',copy('Neues Gespräch','New conversation')],['delete-current-chat',copy('Gespräch löschen','Delete conversation')]]
        : [['coding-files',copy('Projektdateien','Project files')],['coding-new',copy('Neues Coding-Gespräch','New coding conversation')],['coding-delete-current',copy('Projekt entfernen','Remove project')]];
      for (const [id, text] of actionLabels) document.getElementById(id).querySelector('span').textContent = text;
    }
    const chat = S.state?.chat;
    if (chat) {
      const selected = chat.conversations?.find(item => item.id === chat.current);
      const title = selected?.title;
      apps.dms.heading.querySelector('h2').textContent = !title || title === 'New conversation' ? copy('Neues Gespräch','New conversation') : title;
    }
    const selected = document.querySelector('[data-app-model="coding"]')?.selectedOptions[0];
    if (selected?.value) {
      const provider=S.models?.providers.find(p=>p.id===selected.value);
      const context=root.OpenGymContext?.label(provider?.context_size,document.documentElement.lang);
      apps.coding.heading.querySelector('span').textContent = (context?context+' · ':'')+'OpenCode · '+selected.textContent;
    }
  }
  const originalRenderChat = renderChat;
  renderChat = function (chat, force) { originalRenderChat(chat, force); updateLabels(); };
  document.querySelector('[data-app-model="coding"]').addEventListener('change', updateLabels);
  new MutationObserver(updateLabels).observe(document.querySelector('[data-app-model="coding"]'), {childList:true});

  function syncViewport() {
    cancelAnimationFrame(viewportTick);
    viewportTick = requestAnimationFrame(() => {
      const frame = viewportFrame(root.visualViewport, root.innerHeight);
      const messages = active && apps[active].messages;
      const atEnd = messages && messages.scrollHeight - messages.scrollTop - messages.clientHeight < 90;
      stage.style.setProperty('--conversation-height', `${frame.height}px`);
      stage.style.setProperty('--conversation-top', `${frame.top}px`);
      if (atEnd) messages.scrollTop = messages.scrollHeight;
    });
  }
  function closeThread() {
    if (!active) return;
    const ui = apps[active];
    ui.input.blur(); ui.settings?.close();
    ui.thread.hidden = true; ui.home.append(ui.thread);
    headerHome.append(headerActions);
    stage.hidden = true; active = null;
    document.body.classList.remove('conversation-open');
    page.inert = false; footer.inert = false;
    window.scrollTo({top:scrollOrigin, behavior:'instant'});
    if (originFocus?.isConnected && originFocus.getClientRects().length) originFocus.focus({preventScroll:true});
    ui.onClose?.();
  }
  function openThread(app) {
    if (active === app) return;
    closeThread();
    const ui = apps[app];
    originFocus = document.activeElement; scrollOrigin = window.scrollY;
    active = app; stage.append(ui.thread); ui.thread.hidden = false;
    ui.header.append(headerActions); stage.hidden = false;
    stage.setAttribute('aria-label', ui.label || (app === 'dms' ? copy('Gespräch','Conversation') : 'Coding'));
    document.body.classList.add('conversation-open');
    page.inert = true; footer.inert = true;
    updateLabels(); syncViewport();
    ui.back.focus({preventScroll:true});
    ui.messages.scrollTop = ui.messages.scrollHeight;
    if (!reduced.matches && ui.thread.animate) ui.thread.animate([{opacity:.65, transform:'translateX(16px)'},{opacity:1, transform:'none'}], {duration:300,easing:'cubic-bezier(.22,1,.36,1)'});
  }
  document.addEventListener('opengym:thread', event => {
    const {app, open} = event.detail;
    if (open && S.tab === app) openThread(app);
    else if (!open && active === app) closeThread();
  });
  document.addEventListener('opengym:tab', event => { if (active && event.detail !== active) closeThread(); });
  document.addEventListener('opengym:language', updateLabels);
  root.addEventListener('resize', syncViewport, {passive:true});
  root.visualViewport?.addEventListener('resize', syncViewport, {passive:true});
  root.visualViewport?.addEventListener('scroll', syncViewport, {passive:true});
  for (const [app, ui] of Object.entries(apps)) if (S.tab === app && !ui.thread.hidden) openThread(app);
  root.OpenGymConversations={register(route,options){
    if(apps[route])throw new Error('Conversation screen already registered');
    apps[route]={...options,custom:true,home:options.thread.parentElement};
    options.input.addEventListener('keydown',event=>keepMobileLineBreak(event,mobile.matches),true);
    return {open:()=>{if(S.tab===route)openThread(route)},close:()=>{if(active===route)closeThread()}};
  }};
  document.dispatchEvent(new CustomEvent('opengym:conversation-ready'));
  updateLabels(); syncViewport();
})(typeof window !== 'undefined' ? window : globalThis);
