/* Keep image viewing and sharing inside the installed app, including on iOS. */
(function (root) {
  'use strict';
  const types = {'image/png':'png','image/jpeg':'jpg','image/webp':'webp','image/gif':'gif','image/avif':'avif'};
  function imageURL(value, base) {
    try {
      const url = new URL(value, base);
      if (url.origin !== new URL(base).origin || !url.pathname.startsWith('/api/')) return null;
      if (!/\.(png|jpe?g|webp|gif|avif)$/i.test(url.pathname) && !/^\/api\/voice\/contacts\/[^/]+\/avatar$/.test(url.pathname)) return null;
      url.searchParams.delete('download');
      return url;
    } catch { return null; }
  }
  class PhotoShare {
    constructor({navigator: nav, fetch: fetcher, File: FileType, onChange = () => {}}) {
      this.nav = nav; this.fetch = fetcher; this.File = FileType; this.onChange = onChange;
      this.phase = 'idle'; this.revision = 0; this.file = null;
    }
    update(phase) { this.phase = phase; this.onChange(phase); }
    cancel() {
      this.revision++; this.controller?.abort(); this.file = null; this.phase = 'idle';
    }
    async prepare(url) {
      this.cancel();
      const revision = this.revision;
      if (!this.nav.share || !this.nav.canShare || !this.File) { this.update('fallback'); return; }
      this.controller = new AbortController();
      this.update('loading');
      try {
        const response = await this.fetch(url.href, {signal:this.controller.signal, credentials:'same-origin', redirect:'error'});
        if (!response.ok) throw new Error('Image unavailable');
        const blob = await response.blob();
        const extension = types[blob.type.toLowerCase()];
        if (!extension || !blob.size) throw new Error('Invalid image');
        const name = decodeURIComponent(url.pathname.split('/').pop()).replace(/\.[^.]+$/, '') || 'OpenGym';
        const file = new this.File([blob], `${name}.${extension}`, {type:blob.type});
        if (revision !== this.revision) return;
        if (!this.nav.canShare({files:[file]})) { this.update('fallback'); return; }
        this.file = file;
        this.update('ready');
      } catch (error) {
        if (revision === this.revision && error.name !== 'AbortError') this.update('error');
      }
    }
    // The file is prepared before the tap. Safari requires transient user activation.
    share() {
      if (!this.file || this.phase !== 'ready') return Promise.resolve();
      const revision = this.revision;
      this.update('sharing');
      let result;
      try { result = this.nav.share({files:[this.file]}); }
      catch (error) { result = Promise.reject(error); }
      return Promise.resolve(result).then(() => {
        if (revision === this.revision) this.update('ready');
      }, error => {
        if (revision === this.revision) this.update(error.name === 'AbortError' ? 'ready' : 'fallback');
      });
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {PhotoShare, imageURL};
  if (!root.document) return;

  const dialog = document.getElementById('image-dialog');
  const image = document.getElementById('viewer-image');
  const shareButton = document.getElementById('viewer-share');
  const hint = document.getElementById('viewer-save-hint');
  const pictureStatus = document.getElementById('viewer-image-status');
  const back = document.getElementById('viewer-back');
  const edit = document.getElementById('viewer-edit');
  const download = document.getElementById('viewer-download');
  const meta = document.getElementById('viewer-meta');
  const promptDetails = document.getElementById('viewer-description');
  const copy = (de, en) => document.documentElement.lang === 'en' ? en : de;
  const mobileApp = () => !!navigator.standalone || matchMedia('(display-mode: standalone)').matches || matchMedia('(pointer: coarse)').matches || matchMedia('(max-width: 760px)').matches;
  let historyKey = null, pendingBack = false, afterClose = null;
  const sharer = new PhotoShare({navigator, fetch:root.fetch.bind(root), File:root.File, onChange:render});
  function render() {
    back.querySelector('span').textContent = copy('Zurück', 'Back');
    back.setAttribute('aria-label', copy('Zurück zu OpenGym', 'Back to OpenGym'));
    edit.querySelector('span').textContent = copy('Bearbeiten', 'Edit');
    download.querySelector('span').textContent = copy('Herunterladen', 'Download');
    meta.setAttribute('aria-label', copy('Metadaten herunterladen', 'Download metadata'));
    promptDetails.querySelector('summary').textContent = copy('Bildbeschreibung', 'Image description');
    shareButton.querySelector('span').textContent = sharer.phase === 'loading' ? copy('Wird vorbereitet …', 'Preparing …') : sharer.phase === 'sharing' ? copy('Teilen …', 'Sharing …') : copy('Teilen / Sichern', 'Share / Save');
    shareButton.disabled = sharer.phase !== 'ready';
    shareButton.hidden = ['fallback','error','idle'].includes(sharer.phase);
    shareButton.setAttribute('aria-busy', String(['loading','sharing'].includes(sharer.phase)));
    hint.textContent = ['fallback','error'].includes(sharer.phase)
      ? mobileApp() ? copy('Zum Sichern das Bild gedrückt halten und „In Fotos sichern“ wählen.', 'To save, touch and hold the image and choose “Save to Photos”.') : copy('Das Original kannst du über „Herunterladen“ speichern.', 'Use Download to save the original image.')
      : sharer.phase === 'loading' ? copy('Das Originalbild wird zum Teilen vorbereitet.', 'Preparing the original image for sharing.')
      : mobileApp() ? copy('Im Teilen-Menü „Bild sichern“ wählen, um es in Fotos abzulegen.', 'Choose “Save Image” in the share menu to save it to Photos.') : copy('Teile das Originalbild oder lade es herunter.', 'Share the original image or download it.');
    dialog.classList.toggle('viewer-mobile-app', mobileApp());
    if (image.dataset.failed === 'true') pictureStatus.textContent = copy('Bild konnte nicht geladen werden. Bitte erneut öffnen.', 'Could not load the image. Please reopen it.');
    else pictureStatus.textContent = copy('Bild wird geladen …', 'Loading image …');
  }
  function finishClose() {
    pendingBack = false; historyKey = null;
    const next = afterClose; afterClose = null;
    next?.();
  }
  function closeViewer(next) {
    afterClose = next || null;
    if (dialog.open) dialog.close();
    else finishClose();
  }
  function openImage(picture) {
    if (!picture || pendingBack) return;
    const url = imageURL(picture.url, location.href);
    if (!url) return;
    S.viewer = picture;
    document.getElementById('viewer-model').textContent = picture.model || 'OpenGym';
    document.getElementById('viewer-prompt').textContent = picture.prompt || '';
    promptDetails.hidden = !picture.prompt;
    promptDetails.open = false;
    image.dataset.failed = 'false';
    pictureStatus.hidden = false;
    image.alt = picture.prompt || copy('Generiertes Bild', 'Generated image');
    image.onload = () => { pictureStatus.hidden = true; };
    image.onerror = () => { image.dataset.failed = 'true'; pictureStatus.hidden = false; render(); };
    image.src = url.href;
    const fileURL = new URL(url); fileURL.searchParams.set('download', 'true');
    download.href = fileURL.href;
    edit.hidden = picture.temporary || !picture.id || !picture.meta_url;
    const metaURL = picture.meta_url ? new URL(picture.meta_url, location.href) : null;
    meta.hidden = !metaURL || metaURL.origin !== location.origin;
    if (!meta.hidden) { metaURL.searchParams.set('download', 'true'); meta.href = metaURL.href; }
    if (!dialog.open) {
      historyKey = `image-${Date.now()}-${Math.random().toString(36).slice(2)}`;
      history.pushState({...history.state, opengymImage:historyKey}, '', location.href);
      document.documentElement.classList.add('image-viewer-open');
      dialog.showModal();
    }
    sharer.prepare(url);
  }
  root.OpenGymImageViewer = {open:openImage,close:closeViewer};
  shareButton.onclick = () => sharer.share();
  back.onclick = () => closeViewer();
  edit.onclick = () => { const picture = S.viewer; closeViewer(() => useForEdit(picture)); };
  dialog.addEventListener('close', () => {
    sharer.cancel();
    image.onload = image.onerror = null;
    image.removeAttribute('src');
    image.removeAttribute('data-private-source');image.removeAttribute('data-private-scope');
    document.getElementById('viewer-prompt').textContent='';S.viewer=null;
    document.documentElement.classList.remove('image-viewer-open');
    if (historyKey && history.state?.opengymImage === historyKey) { pendingBack = true; history.back(); }
    else finishClose();
  });
  root.addEventListener('popstate', () => {
    if (dialog.open && history.state?.opengymImage !== historyKey) dialog.close();
    else if (pendingBack) finishClose();
    else if (!dialog.open && history.state?.opengymImage) {
      const state = {...history.state}; delete state.opengymImage;
      history.replaceState(state, '', location.href);
    }
  });
  // Attachment navigation in an iPhone home-screen app has no browser Back button.
  // Catch image downloads only; audio, metadata and desktop downloads are unchanged.
  document.addEventListener('click', event => {
    const link = event.target.closest('a[download]');
    if (!link || !mobileApp()) return;
    const url = imageURL(link.href, location.href);
    if (!url) return;
    event.preventDefault(); event.stopImmediatePropagation();
    if (dialog.open && link === download) return;
    const picture = S.items.find(item => imageURL(item.url, location.href)?.href === url.href);
    openImage(picture || {url:url.href, model:copy('Bildvorschau','Image preview'), prompt:''});
  }, true);
  document.addEventListener('opengym:language', render);
  root.addEventListener('resize', () => { if (dialog.open) render(); });
  render();
})(typeof window !== 'undefined' ? window : globalThis);
