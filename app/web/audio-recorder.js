/* Capture only after a user action; release microphone tracks on every exit path. */
class LocalVoiceRecorder {
  constructor(options = {}) {
    this.getMedia = options.getMedia || (() => navigator.mediaDevices.getUserMedia({audio:true,video:false}));
    this.Recorder = options.Recorder || globalThis.MediaRecorder;
    this.preferMP4 = options.preferMP4 ?? (/iP(hone|ad|od)/.test(globalThis.navigator?.userAgent||'') || /Macintosh/.test(globalThis.navigator?.userAgent||'')&&globalThis.navigator?.maxTouchPoints>1);
    this.now = options.now || (() => performance.now());
    this.every = options.every || ((fn, ms) => setInterval(fn, ms));
    this.later = options.later || ((fn, ms) => setTimeout(fn, ms));
    this.clearEvery = options.clearEvery || clearInterval;
    this.clearLater = options.clearLater || clearTimeout;
    this.changed = options.changed || (() => {});
    this.ticket = 0;
    this.phase = 'idle'; this.seconds = 0; this.file = null; this.error = '';
  }
  notify() { this.changed({phase:this.phase, seconds:this.seconds, file:this.file, error:this.error}); }
  release() {
    this.clearEvery(this.timer); this.clearLater(this.limit);this.clearLater(this.finalizeTimer);this.finalizeTimer=null;
    this.timer = this.limit = null;
    this.stream?.getTracks().forEach(track => track.stop());
    this.stream = null;
  }
  discard() {
    this.ticket++;
    if (this.recorder && this.recorder.state !== 'inactive') this.recorder.stop();
    this.release(); this.recorder = null;
    this.phase = 'idle'; this.seconds = 0; this.file = null; this.error = '';
    this.notify();
  }
  fail(error) {
    this.discard();
    const messages = {
      NotAllowedError:'Mikrofonzugriff wurde nicht erlaubt. Auf dem iPhone: die gleiche Adresse in Safari öffnen und in den Website-Einstellungen das Mikrofon erlauben. Danach zur Home-Screen-App zurückkehren.',
      NotFoundError:'Kein Mikrofon gefunden. Bitte ein Mikrofon anschließen oder eine Audiodatei auswählen.',
      NotReadableError:'Das Mikrofon ist gerade nicht verfügbar. Prüfe, ob eine andere Anwendung es verwendet.',
      SecurityError:'Für die Aufnahme bitte die HTTPS-Adresse von OpenGym oder localhost öffnen.'
    };
    this.error = messages[error?.name] || error?.message || 'Die Aufnahme konnte nicht gestartet werden.';
    this.notify();
  }
  async start() {
    this.discard();
    const ticket = this.ticket;
    this.phase = 'requesting'; this.notify();
    try {
      const stream = await this.getMedia();
      if (ticket !== this.ticket) { stream.getTracks().forEach(track => track.stop()); return; }
      this.stream = stream;
      const types = this.preferMP4?['audio/mp4','audio/mp4;codecs=mp4a.40.2','audio/webm;codecs=opus','audio/webm']:['audio/webm;codecs=opus','audio/mp4','audio/ogg;codecs=opus','audio/webm'];
      let recorder,mime;
      const choices=types.filter(type=>this.Recorder.isTypeSupported?.(type));choices.push(undefined);
      for(const candidate of choices){
        try{recorder=new this.Recorder(stream,candidate?{mimeType:candidate}:undefined);mime=candidate;break;}
        catch(error){if(!['NotSupportedError','TypeError'].includes(error.name)||candidate===undefined)throw error;}
      }
      this.recorder = recorder;
      const chunks = [];
      recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      recorder.onerror = event => { if (ticket === this.ticket) this.fail(event.error); };
      recorder.onstop = () => {
        if (ticket !== this.ticket) return;
        this.seconds = ((this.stopped ?? this.now()) - this.started) / 1000;
        this.release(); this.recorder = null;
        if (this.seconds < 3) { this.fail(new Error('Die Aufnahme ist zu kurz. Bitte mindestens 3 Sekunden sprechen.')); return; }
        const type = recorder.mimeType || chunks[0]?.type || mime || 'audio/webm';
        const blob = new Blob(chunks, {type});
        if (!blob.size) { this.fail(new Error('Die Aufnahme enthält keine Audiodaten. Bitte erneut aufnehmen.')); return; }
        const extension = /mp4/i.test(type) ? 'm4a' : /ogg/i.test(type) ? 'ogg' : /wav/i.test(type) ? 'wav' : 'webm';
        this.file = new File([blob], `mikrofon-${Date.now()}.${extension}`, {type});
        this.phase = 'ready'; this.notify();
      };
      stream.getAudioTracks().forEach(track => track.onended = () => this.stop());
      this.started = this.now(); this.stopped = null;
      recorder.start(250);
      this.phase = 'recording'; this.notify();
      this.timer = this.every(() => {
        this.seconds = (this.now()-this.started)/1000;
        this.notify();
        if (this.seconds >= 29) this.stop();
      }, 150);
      // Leave room for encoder padding under the server's 30-second reference limit.
      this.limit = this.later(() => this.stop(), 29000);
    } catch (error) { if (ticket === this.ticket) this.fail(error); }
  }
  visibility(hidden){if(hidden&&this.phase==='recording')this.stop();}
  stop() {
    if (this.phase === 'requesting') { this.discard(); return; }
    if (this.phase !== 'recording') return;
    this.stopped = this.now();
    this.phase = 'stopping'; this.notify();
    this.clearEvery(this.timer); this.clearLater(this.limit);
    try{
      this.recorder.stop();
      // Safari must flush its MP4 container before microphone tracks are stopped.
      this.finalizeTimer=this.later(()=>{if(this.phase==='stopping')this.fail(new Error('Die Aufnahme konnte nicht abgeschlossen werden. Bitte erneut aufnehmen.'));},5000);
    }catch(error){this.fail(error);}
  }
}
if (typeof module !== 'undefined') module.exports = {LocalVoiceRecorder};
