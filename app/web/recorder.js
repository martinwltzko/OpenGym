/* Microphone reference selection plugs into the existing upload and voice-profile flow. */
const recordingCard = document.createElement('div');
recordingCard.className = 'microphone-card';
recordingCard.innerHTML = `<div class="microphone-heading"><strong>Mikrofonaufnahme</strong><span id="recording-status" role="status">3–30 Sekunden</span></div><div class="microphone-controls"><button class="record-button" id="recording-start" type="button"><span class="record-dot"></span>Aufnehmen</button><button class="record-stop" id="recording-stop" type="button" hidden><span></span>Stoppen</button><output id="recording-time">0:00</output></div><p id="recording-error" class="error-text" role="alert" hidden></p><div id="recording-result" hidden><audio id="recording-preview" controls preload="metadata" aria-label="Deine Mikrofonaufnahme"></audio><div class="recording-actions"><button class="primary compact" id="recording-use" type="button">Aufnahme verwenden</button><button class="text-button" id="recording-discard" type="button">Verwerfen</button></div></div>`;
const referenceLabel = $('#voice-reference').closest('label');
referenceLabel.before(recordingCard);
referenceLabel.firstChild.textContent = 'Oder Audiodatei auswählen';
$('#voice-reference').accept = 'audio/*,.wav,.mp3,.m4a,.mp4,.flac,.ogg,.webm,.weba,.opus';
const transcriptHint = document.createElement('div');
transcriptHint.className = 'recording-transcript-hint';
transcriptHint.innerHTML = '<span>Sprich den eingetragenen Text oder ergänze danach, was du gesagt hast.</span><button class="text-button" id="recording-sample" type="button">Vorlesetext einsetzen</button>';
$('#voice-transcript').closest('label').after(transcriptHint);
const oldHint = $('#voice-clone-new > p.form-hint');
if (oldHint) oldHint.remove();
const profilePhoto = document.createElement('label');
profilePhoto.textContent = 'Profilbild (optional)';
const profilePhotoInput = document.createElement('input');
profilePhotoInput.type = 'file'; profilePhotoInput.id = 'voice-new-profile-photo';
profilePhotoInput.accept = 'image/*,.heic,.heif,.hif,.avif,.tif,.tiff';
profilePhoto.append(profilePhotoInput);
$('#save-voice-profile').before(profilePhoto);
// Reference/profile controls precede the text to be synthesized.
$('#voice-form label[for="voice-text"]').before($('#voice-clone-fields'));
let recordingUrl = null, recordingFile = null;
const microphoneRecorder = new LocalVoiceRecorder({changed: renderRecording});
function renderRecording(state) {
  S.recordingVoice = ['requesting','recording','stopping'].includes(state.phase);
  if (!state.file && S.voiceRecording) {
    S.voiceRecording = null; S.referenceToken = S.referenceKey = null;
  }
  if (state.file !== recordingFile) {
    $('#recording-preview').pause();
    if (recordingUrl) URL.revokeObjectURL(recordingUrl);
    recordingFile = state.file;
    recordingUrl = state.file ? URL.createObjectURL(state.file) : null;
    if (recordingUrl) $('#recording-preview').src = recordingUrl;
    else $('#recording-preview').removeAttribute('src');
  }
  const selected = !!state.file && S.voiceRecording === state.file;
  const statuses = {idle:'3–30 Sekunden',requesting:'Mikrofonzugriff anfragen …',recording:'Aufnahme läuft',stopping:'Aufnahme wird vorbereitet …',ready:selected?'Aufnahme ausgewählt':'Aufnahme bereit'};
  $('#recording-status').textContent = statuses[state.phase];
  $('#recording-time').textContent = '0:'+String(Math.floor(state.seconds)).padStart(2,'0');
  $('#recording-start').hidden = S.recordingVoice;
  $('#recording-start').innerHTML = `<span class="record-dot"></span>${state.file ? 'Neu aufnehmen' : 'Aufnehmen'}`;
  $('#recording-stop').hidden = !S.recordingVoice;
  $('#recording-stop').disabled = state.phase === 'stopping';
  $('#recording-stop').innerHTML = '<span></span>'+(state.phase === 'requesting' ? 'Abbrechen' : 'Stoppen');
  recordingCard.classList.toggle('is-recording', state.phase === 'recording');
  $('#recording-result').hidden = !state.file;
  $('#recording-use').hidden = selected;
  $('#recording-error').hidden = !state.error;
  $('#recording-error').textContent = state.error;
  updateVoiceMode();
  if (S.state) renderJob(S.state.job);
}
$('#recording-start').onclick = () => {
  if (!isSecureContext || !navigator.mediaDevices?.getUserMedia || !globalThis.MediaRecorder) {
    microphoneRecorder.fail(new Error('Die Aufnahme ist hier nicht verfügbar. Öffne OpenGym über die HTTPS-Tailscale-Adresse oder localhost und nutze Safari, Chrome oder Edge.'));
    return;
  }
  microphoneRecorder.start();
};
$('#recording-stop').onclick = () => microphoneRecorder.stop();
$('#recording-discard').onclick = () => microphoneRecorder.discard();
$('#recording-use').onclick = () => {
  S.voiceRecording = microphoneRecorder.file;
  S.referenceToken = S.referenceKey = null;
  $('#voice-reference').value = '';
  renderRecording(microphoneRecorder);
};
$('#recording-sample').onclick = () => {
  $('#voice-transcript').value = 'Hallo, hier ist meine Stimme. Heute probiere ich eine neue Aufnahme aus und spreche dafür ganz ruhig und deutlich.';
  $('#voice-transcript').focus();
};
$('#voice-reference').addEventListener('change', () => {
  microphoneRecorder.discard();
  S.referenceToken = S.referenceKey = null;
});
$('#voice-mode').addEventListener('change', () => { if ($('#voice-mode').value !== 'clone') microphoneRecorder.stop(); });
$('#voice-profile').addEventListener('change', () => { if ($('#voice-profile').value) microphoneRecorder.stop(); });
document.addEventListener('click', event => {
  if (event.target.closest('#voice-new-contact')) {
    microphoneRecorder.discard();
    $('#voice-reference').value = '';
    $('#voice-transcript').value = '';
    $('#voice-profile-name').value = '';
    $('#voice-new-profile-photo').value = '';
  }
  if (event.target.closest('#voice-back,[data-nav],[data-tab]')) microphoneRecorder.stop();
});
// iOS permission sheets can temporarily hide the page; keep a pending request alive.
document.addEventListener('visibilitychange', () => microphoneRecorder.visibility(document.hidden));
document.addEventListener('opengym-reference-reset', () => {
  microphoneRecorder.discard();
  $('#voice-reference').value=''; $('#voice-new-profile-photo').value='';
  S.referenceToken=S.referenceKey=null;
});
document.addEventListener('opengym-voice-leave-recording', () => microphoneRecorder.stop());
window.addEventListener('pagehide', () => microphoneRecorder.discard());
renderRecording(microphoneRecorder);
