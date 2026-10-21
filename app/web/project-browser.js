/* Folder selection happens on the studio PC, including when this page is on a phone. */
const folderPicker = {data:null, busy:false, ticket:0};
const projectForm = $('#coding-project-form');
const browseProjectButton = document.createElement('button');
browseProjectButton.type = 'button'; browseProjectButton.id = 'coding-browse';
browseProjectButton.className = 'secondary wide';
browseProjectButton.innerHTML = `${icon('folder')}Ordner durchsuchen`;
$('#coding-project-path').closest('label').after(browseProjectButton);
const folderBrowser = document.createElement('div');
folderBrowser.id = 'project-folder-browser'; folderBrowser.hidden = true;
folderBrowser.innerHTML = `<div class="folder-toolbar"><button type="button" class="icon-button" id="folder-up" aria-label="Übergeordneten Ordner öffnen">←</button><button type="button" class="text-button" id="folder-roots">Dieser PC</button><span id="folder-loading" class="spinner" hidden></span></div><nav id="folder-breadcrumbs" aria-label="Ordnerpfad"></nav><div id="folder-shortcuts" class="folder-shortcuts"></div><label class="sr-only" for="folder-filter">Ordner filtern</label><input id="folder-filter" class="folder-filter" type="search" placeholder="Ordner filtern"><label class="folder-hidden"><input type="checkbox" id="folder-show-hidden">Versteckte Ordner anzeigen</label><p id="folder-error" class="error-text" role="alert" hidden></p><div id="folder-entries" class="folder-entries" aria-label="Ordner"></div><div class="folder-selection"><p id="folder-selected-path"></p><button type="button" class="primary wide" id="folder-choose" disabled>Diesen Ordner verwenden</button><button type="button" class="text-button" id="folder-cancel">Zurück zum Projekt</button></div>`;
projectDialog.append(folderBrowser);

function closeFolderBrowser() {
  folderPicker.ticket++;
  folderBrowser.hidden = true; projectForm.hidden = false;
  projectDialog.querySelector('.dialog-heading h2').textContent = 'Projekt hinzufügen';
}
function renderFolderEntries() {
  const data = folderPicker.data;
  const filter = $('#folder-filter').value.trim().toLocaleLowerCase();
  const entries = (data?.path ? data.entries : data?.drives || []).filter(p => p.name.toLocaleLowerCase().includes(filter));
  $('#folder-entries').innerHTML = entries.length ? entries.map(p => `<button type="button" class="folder-entry" data-directory="${esc(p.path)}">${icon('folder')}<span>${esc(p.name)}</span><span class="folder-chevron">›</span></button>`).join('') : '<div class="folder-empty">'+(filter?'Keine passenden Ordner.':'Keine Unterordner.')+'</div>';
  $('#folder-entries').setAttribute('aria-busy', String(folderPicker.busy));
  $('#folder-up').disabled = folderPicker.busy || !data?.path;
  $('#folder-choose').disabled = folderPicker.busy || !data?.path || data.ancestors.length < 2;
}
async function loadDirectories(path) {
  const ticket = ++folderPicker.ticket;
  folderPicker.busy = true; $('#folder-loading').hidden = false; $('#folder-error').hidden = true;
  renderFolderEntries();
  try {
    const data = await api('coding/directories?hidden='+$('#folder-show-hidden').checked+(path?'&path='+encodeURIComponent(path):''));
    if (ticket !== folderPicker.ticket) return;
    folderPicker.data = data; $('#folder-filter').value = '';
    $('#folder-breadcrumbs').innerHTML = data.ancestors.map(p => `<button type="button" data-directory="${esc(p.path)}">${esc(p.name)}</button>`).join('<span aria-hidden="true">›</span>');
    $('#folder-shortcuts').innerHTML = !data.path ? data.shortcuts.map(p=>`<button type="button" class="secondary compact" data-directory="${esc(p.path)}">${esc(p.name)}</button>`).join('') : '';
    $('#folder-selected-path').textContent = data.path || 'Laufwerk oder Schnellzugriff auswählen';
  } catch (error) {
    if(ticket===folderPicker.ticket){$('#folder-error').textContent=error.message;$('#folder-error').hidden=false;}
  } finally {
    if(ticket===folderPicker.ticket){folderPicker.busy=false;$('#folder-loading').hidden=true;renderFolderEntries();}
  }
}
browseProjectButton.onclick = () => {
  projectForm.hidden = true; folderBrowser.hidden = false;
  projectDialog.querySelector('.dialog-heading h2').textContent = 'Ordner auswählen';
  loadDirectories($('#coding-project-path').value.trim() || null);
};
folderBrowser.onclick = event => {
  const button = event.target.closest('[data-directory]');
  if(button && !folderPicker.busy)loadDirectories(button.dataset.directory);
};
$('#folder-up').onclick = () => loadDirectories(folderPicker.data?.parent || null);
$('#folder-roots').onclick = () => loadDirectories(null);
$('#folder-show-hidden').onchange = () => loadDirectories(folderPicker.data?.path || null);
$('#folder-filter').oninput = renderFolderEntries;
$('#folder-cancel').onclick = closeFolderBrowser;
$('#folder-choose').onclick = () => {
  const data=folderPicker.data;
  if(folderPicker.busy || !data?.path || data.ancestors.length<2)return;
  $('#coding-project-path').value = data.path;
  if(!$('#coding-project-name').value.trim())$('#coding-project-name').value=data.name.slice(0,80);
  closeFolderBrowser();
};
$('#coding-add').addEventListener('click', closeFolderBrowser);
projectDialog.addEventListener('close', closeFolderBrowser);
