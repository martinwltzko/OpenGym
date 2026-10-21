/* OpenCode's local project sessions, tool results and source files. */
const C = {project: sessionStorage.getItem('opengym.project') || '', revision: '', fresh: false, loading: false, projectsRevision: '', projects: []};
const codingPanel = $('#panel-coding');
codingPanel.innerHTML = `<div id="coding-list-screen" class="card dm-list-screen"><div class="inbox-heading"><h2>Projekte</h2><button class="icon-button" id="coding-add" aria-label="Projekt hinzufügen">${icon('plus')}</button></div><div id="coding-project-list" class="conversation-list"></div></div><div id="coding-thread-screen" class="dm-shell card coding-chat" hidden><div class="dm-header"><button class="icon-button" id="coding-back" aria-label="Zurück zur Projektliste">←</button><span class="avatar coding-avatar">${icon('code')}</span><div class="coding-thread-title"><h2 id="coding-project-title">Projekt</h2><span>OpenCode · Qwen</span></div><button class="icon-button" id="coding-files" aria-label="Projektdateien ansehen">${icon('folder')}</button></div><details class="coding-project-info"><summary>Projektordner</summary><p id="coding-path"></p></details><button id="coding-new" hidden></button><div id="coding-model-loading" class="model-loading" hidden><span class="spinner"></span>Qwen wird geladen …</div><div id="coding-messages" class="coding-messages" role="log" aria-label="Coding-Verlauf"></div><form id="coding-form" class="message-composer"><label class="sr-only" for="coding-input">Coding-Auftrag</label><textarea id="coding-input" rows="1" maxlength="16000" required placeholder="Nachricht an OpenCode …"></textarea><button class="send-button" id="coding-send" aria-label="Coding-Auftrag senden">${icon('send')}</button><button class="stop-button" id="coding-stop" type="button" hidden>Stoppen</button></form></div>`;
const projectDialog = document.createElement('dialog');
projectDialog.className = 'sheet';
projectDialog.id = 'coding-project-dialog';
projectDialog.innerHTML = `<div class="dialog-heading"><h2>Projekt hinzufügen</h2><button class="icon-button" data-close="coding-project-dialog" aria-label="Schließen">${icon('close')}</button></div><form id="coding-project-form" class="project-form"><label>Name<input id="coding-project-name" maxlength="80" required placeholder="Mein Projekt"></label><label>Vorhandener Ordner auf diesem PC<input id="coding-project-path" placeholder="C:\\Projects\\MeinProjekt"></label><p class="form-hint">Leer lassen, um einen neuen Ordner unter OpenWeights/workspaces anzulegen.</p><button class="primary wide">Projekt auswählen</button></form>`;
document.body.append(projectDialog);
const filesDialog = document.createElement('dialog');
filesDialog.className = 'sheet coding-file-dialog';
filesDialog.id = 'coding-files-dialog';
filesDialog.innerHTML = `<div class="dialog-heading"><h2>Projektdateien</h2><button class="icon-button" data-close="coding-files-dialog" aria-label="Schließen">${icon('close')}</button></div><div class="coding-file-layout"><div id="coding-file-list"></div><div><a id="coding-file-download" class="text-button" hidden download>Datei herunterladen ↗</a><pre id="coding-file-content">Datei auswählen.</pre></div></div>`;
document.body.append(filesDialog);
$('#coding-add').onclick = () => projectDialog.showModal();
$('#coding-project-form').onsubmit = e => {
  e.preventDefault();
  action(async () => {
    const project = await api('coding/projects', {name: $('#coding-project-name').value, path: $('#coding-project-path').value.trim() || null});
    C.project = project.id;
    sessionStorage.setItem('opengym.project', C.project);
    projectDialog.close();
    await loadCoding();
    showCodingThread();
  });
};
function showCodingThread() {
  $('#coding-list-screen').hidden = true;
  $('#coding-thread-screen').hidden = false;
  document.dispatchEvent(new CustomEvent('opengym:thread', {detail:{app:'coding', open:true}}));
}
function showCodingList() {
  $('#coding-list-screen').hidden = false;
  $('#coding-thread-screen').hidden = true;
  document.dispatchEvent(new CustomEvent('opengym:thread', {detail:{app:'coding', open:false}}));
  loadCoding();
}
$('#coding-back').onclick = showCodingList;
$('#coding-project-list').onclick = e => {
  if (Date.now() < suppressProjectClick) return;
  const remove = e.target.closest('[data-delete-project]');
  if (remove) { confirmDeleteProject(remove.dataset.deleteProject); return; }
  const button = e.target.closest('[data-project]');
  if (!button) return;
  action(async () => {
    C.project = button.dataset.project;
    C.revision = '';
    C.fresh = false;
    sessionStorage.setItem('opengym.project', C.project);
    await loadCoding();
    showCodingThread();
    $('#coding-messages').scrollTop = $('#coding-messages').scrollHeight;
  });
};
$('#coding-new').onclick = () => {
  C.fresh = true;
  $('#coding-messages').innerHTML = '<div class="empty"><h3>Neues Coding-Gespräch</h3></div>';
  $('#coding-input').focus();
};
async function loadCoding() {
  if (C.loading) return;
  C.loading = true;
  try {
    const data = await api('coding/state' + (C.project ? '?project=' + encodeURIComponent(C.project) : ''));
    C.projects = data.projects;
    C.project = data.current || '';
    const project = data.projects.find(p => p.id === C.project);
    $('#coding-path').textContent = project?.path || '';
    $('#coding-project-title').textContent = project?.name || 'Projekt';
    const projectSignature = JSON.stringify(data.projects);
    if (C.projectsRevision !== projectSignature) {
      C.projectsRevision = projectSignature;
      $('#coding-project-list').innerHTML = data.projects.length ? data.projects.map(p => `<div class="conversation-item"><button class="conversation-delete" data-delete-project="${esc(p.id)}" aria-label="Projekt entfernen: ${esc(p.name)}">${icon('trash')}</button><button class="conversation-row project-row" data-project="${esc(p.id)}"><span class="avatar coding-avatar">${icon('code')}</span><span class="conversation-copy"><strong>${esc(p.name)}</strong><span>${esc(p.preview || p.path)}</span></span><span class="conversation-arrow">›</span></button></div>`).join('') : '<div class="empty"><h3>Noch keine Projekte</h3><p>Über + einen Projektordner auswählen.</p></div>';
    }
    const job = S.state?.job;
    $('#coding-send').disabled = !C.project || !!job?.active || !data.installed;
    $('#coding-stop').hidden = !(job?.active && job.kind === 'coding');
    $('#coding-model-loading').hidden = !(job?.active && job.kind === 'coding' && /Loading chat model/.test(job.description));
    const revision = JSON.stringify(data.runs);
    if (C.revision === revision || C.fresh) return;
    C.revision = revision;
    const messages = $('#coding-messages');
    const atEnd = messages.scrollHeight - messages.scrollTop - messages.clientHeight < 100;
    messages.innerHTML = data.runs.length ? data.runs.map(run => `<article class="coding-run"><div class="message user">${formatMessage(run.message)}</div>${run.events.map(event => {
      const p = event.part || {};
      if (event.type === 'text') return `<div class="message assistant">${formatMessage(p.text || '')}</div>`;
      if (event.type === 'tool_use') {
        const labels = {write:'Datei erstellen',edit:'Datei bearbeiten',apply_patch:'Dateien ändern',read:'Datei lesen',glob:'Dateien suchen',grep:'Inhalt suchen',bash:'Befehl ausführen'};
        const file = (p.state?.input?.filePath || p.state?.title || '').split(/[\\/]/).pop();
        return `<details class="tool-event"><summary><span class="tool-check ${p.state?.status === 'error' ? 'tool-failed' : ''}">${p.state?.status === 'error' ? '!' : '✓'}</span><strong>${esc(labels[p.tool] || p.tool)}</strong><span>${esc(file)}</span><span class="tool-expand">⌄</span></summary><pre>${esc(JSON.stringify(p.state?.input || {}, null, 2))}</pre>${p.state?.output ? `<pre>${esc(p.state.output)}</pre>` : ''}${p.state?.error ? `<p class="error-text">${esc(p.state.error)}</p>` : ''}</details>`;
      }
      return '';
    }).join('')}${run.error ? `<p class="error-text">${esc(run.error)}</p>` : ''}${['loading','running'].includes(run.status) ? '<div class="coding-working"><span class="spinner"></span>OpenCode arbeitet …</div>' : `<div class="coding-run-status">${esc({complete:'Abgeschlossen',cancelled:'Gestoppt',failed:'Fehlgeschlagen',interrupted:'Unterbrochen'}[run.status] || run.status)}</div>`}</article>`).join('') : '<div class="empty"><h3>Coding mit OpenCode</h3><p>Projekt auswählen und einen Auftrag senden.</p></div>';
    if (atEnd) messages.scrollTop = messages.scrollHeight;
  } catch (e) { if (S.tab === 'coding') toast(e.message); }
  finally { C.loading = false; }
}
$('#coding-form').onsubmit = e => {
  e.preventDefault();
  action(async () => {
    $('#coding-send').disabled = true;
    await api('coding/send', {project: C.project, message: $('#coding-input').value, fresh: C.fresh});
    C.fresh = false;
    C.revision = '';
    $('#coding-input').value = '';
    $('#coding-input').style.height = 'auto';
    await poll(true);
    await loadCoding();
    $('#coding-messages').scrollTop = $('#coding-messages').scrollHeight;
  });
};
$('#coding-stop').onclick = () => action(async () => { await api('cancel', {id:S.state.job.id}); await poll(true); });
$('#coding-files').onclick = () => action(async () => {
  if (!C.project) throw new Error('Bitte zuerst ein Projekt auswählen.');
  const data = await api('coding/files?project=' + encodeURIComponent(C.project));
  $('#coding-file-list').innerHTML = data.files.map(name => `<button class="text-button" data-source-file="${esc(name)}">${esc(name)}</button>`).join('') || '<p>Noch keine Dateien.</p>';
  $('#coding-file-content').textContent = 'Datei auswählen.';
  $('#coding-file-download').hidden = true;
  filesDialog.showModal();
});
$('#coding-file-list').onclick = e => {
  const button = e.target.closest('[data-source-file]');
  if (!button) return;
  action(async () => {
    const url = '/api/coding/file?project=' + encodeURIComponent(C.project) + '&path=' + encodeURIComponent(button.dataset.sourceFile);
    const response = await fetch(url, {cache:'no-store'});
    if (!response.ok) throw new Error('Datei nicht verfügbar.');
    $('#coding-file-content').textContent = await response.text();
    $('#coding-file-download').href = url + '&download=true';
    $('#coding-file-download').hidden = false;
  });
};
window.addEventListener('hashchange', () => { if (S.tab === 'coding') loadCoding(); });
document.addEventListener('click', e => { if (e.target.closest('[data-nav="coding"],[data-tab="coding"]')) showCodingList(); });
$('#coding-input').oninput = e => { e.target.style.height = 'auto'; e.target.style.height = Math.min(130,e.target.scrollHeight)+'px'; };
$('#coding-input').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!$('#coding-send').disabled) $('#coding-form').requestSubmit(); } };
setInterval(() => { if (S.tab === 'coding') loadCoding(); }, 1200);
if (S.tab === 'coding') loadCoding();
document.addEventListener('opengym:tab',event=>{if(event.detail==='coding')showCodingList()});

const projectDeleteDialog = document.createElement('dialog');
projectDeleteDialog.id = 'delete-project-dialog';
projectDeleteDialog.className = 'sheet confirm-dialog';
projectDeleteDialog.setAttribute('aria-labelledby', 'delete-project-title');
projectDeleteDialog.innerHTML = `<h2 id="delete-project-title">Projekt entfernen?</h2><p id="delete-project-description"></p><p>Der Projektordner und seine Dateien bleiben auf dem PC erhalten.</p><div class="confirm-actions"><button class="secondary" id="delete-project-cancel">Abbrechen</button><button class="danger" id="delete-project-confirm">Entfernen</button></div>`;
document.body.append(projectDeleteDialog);
const projectThreadDelete=document.createElement('button');
projectThreadDelete.id='coding-delete-current';projectThreadDelete.className='icon-button';projectThreadDelete.setAttribute('aria-label','Projekt entfernen');
projectThreadDelete.innerHTML=icon('trash');$('#coding-files').before(projectThreadDelete);
let deletingProject=null,projectSwipe=null,suppressProjectClick=0;
function confirmDeleteProject(identity){
  const project=C.projects.find(p=>p.id===identity);if(!project)return;
  deletingProject=identity;
  $('#delete-project-description').textContent=`„${project.name}“ und der Coding-Verlauf werden aus OpenGym entfernt.`;
  projectDeleteDialog.showModal();
}
projectThreadDelete.onclick=()=>confirmDeleteProject(C.project);
$('#delete-project-cancel').onclick=()=>projectDeleteDialog.close();
projectDeleteDialog.addEventListener('close',()=>{deletingProject=null;document.querySelectorAll('.project-row').forEach(r=>r.style.transform='')});
$('#delete-project-confirm').onclick=()=>action(async()=>{
  const button=$('#delete-project-confirm');button.disabled=true;
  try{
    const identity=deletingProject;
    await api('coding/projects/delete',{id:identity});
    if(C.project===identity){C.project='';C.revision='';C.fresh=false;sessionStorage.removeItem('opengym.project');showCodingList();}
    C.projectsRevision='';projectDeleteDialog.close();await loadCoding();toast('Projekt entfernt.');
  }finally{button.disabled=false}
});
$('#coding-project-list').addEventListener('pointerdown',e=>{
  const row=e.target.closest('.project-row');if(!row||e.pointerType==='mouse')return;
  projectSwipe={row,x:e.clientX,y:e.clientY,dx:0,horizontal:false};
});
$('#coding-project-list').addEventListener('pointermove',e=>{
  if(!projectSwipe)return;const dx=e.clientX-projectSwipe.x,dy=e.clientY-projectSwipe.y;
  if(!projectSwipe.horizontal&&Math.abs(dy)>14&&Math.abs(dy)>Math.abs(dx)){projectSwipe=null;return;}
  if(Math.abs(dx)>14&&Math.abs(dx)>Math.abs(dy)*1.3)projectSwipe.horizontal=true;
  if(projectSwipe.horizontal){projectSwipe.dx=Math.max(-110,Math.min(0,dx));projectSwipe.row.style.transform=`translateX(${projectSwipe.dx}px)`;}
});
$('#coding-project-list').addEventListener('pointerup',()=>{
  if(!projectSwipe)return;if(projectSwipe.horizontal)suppressProjectClick=Date.now()+500;
  if(projectSwipe.dx<-70)confirmDeleteProject(projectSwipe.row.dataset.project);else projectSwipe.row.style.transform='';
  projectSwipe=null;
});
$('#coding-project-list').addEventListener('pointercancel',()=>{if(projectSwipe)projectSwipe.row.style.transform='';projectSwipe=null});
