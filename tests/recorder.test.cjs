const {test}=require('node:test');
const assert=require('node:assert/strict');
const {LocalVoiceRecorder}=require('../app/web/audio-recorder.js');
function fixture({mime='audio/webm;codecs=opus',getMedia}={}) {
  let now=0,stops=0,timer,limit;
  const track={stop(){stops++}};
  const stream={getTracks:()=>[track],getAudioTracks:()=>[track]};
  class Recorder {
    static isTypeSupported(type){return type===mime}
    constructor(stream,options){this.mimeType=options?.mimeType||mime;this.state='inactive'}
    start(){this.state='recording'}
    stop(){this.state='inactive';queueMicrotask(()=>{this.ondataavailable({data:new Blob(['encoded-audio'],{type:this.mimeType})});this.onstop()})}
  }
  const recorder=new LocalVoiceRecorder({Recorder,getMedia:getMedia||(()=>Promise.resolve(stream)),now:()=>now,
    every:fn=>(timer=fn,1),later:fn=>(limit=fn,2),clearEvery(){},clearLater(){}});
  return {recorder,stream,advance:ms=>now+=ms,stops:()=>stops,tick:()=>timer(),limit:()=>limit()};
}
const flush=()=>new Promise(resolve=>setImmediate(resolve));
test('records WebM, releases the microphone, and rejects short audio',async()=>{
  const f=fixture();await f.recorder.start();f.advance(4500);f.recorder.stop();await flush();
  assert.equal(f.recorder.phase,'ready');assert.match(f.recorder.file.name,/\.webm$/);assert.ok(f.stops()>0);
  f.recorder.discard();assert.equal(f.recorder.file,null);
  await f.recorder.start();f.advance(1000);f.recorder.stop();await flush();
  assert.equal(f.recorder.phase,'idle');assert.match(f.recorder.error,/zu kurz/);
});
test('Safari MP4 becomes M4A and the duration limit stops capture',async()=>{
  const f=fixture({mime:'audio/mp4'});await f.recorder.start();f.advance(29000);f.limit();await flush();
  assert.equal(f.recorder.phase,'ready');assert.match(f.recorder.file.name,/\.m4a$/);assert.ok(f.stops()>0);
});
test('cancelled permission requests cannot reactivate the microphone',async()=>{
  let permit;
  const f=fixture({getMedia:()=>new Promise(resolve=>permit=resolve)});
  const starting=f.recorder.start();f.recorder.stop();permit(f.stream);await starting;
  assert.equal(f.recorder.phase,'idle');assert.equal(f.recorder.recorder,null);assert.ok(f.stops()>0);
});
test('denied microphone access gives an actionable error',async()=>{
  const error=new Error('denied');error.name='NotAllowedError';
  const f=fixture({getMedia:()=>Promise.reject(error)});await f.recorder.start();
  assert.equal(f.recorder.phase,'idle');assert.match(f.recorder.error,/Website-Einstellungen/);
});


test('iOS permission-sheet visibility changes do not cancel pending access',async()=>{
  let permit;const f=fixture({getMedia:()=>new Promise(resolve=>permit=resolve)});
  const starting=f.recorder.start();f.recorder.visibility(true);
  assert.equal(f.recorder.phase,'requesting');permit(f.stream);await starting;
  assert.equal(f.recorder.phase,'recording');f.advance(4500);f.recorder.visibility(true);await flush();
  assert.equal(f.recorder.phase,'ready');
});
test('microphone tracks stay alive until the final MP4 data event',async()=>{
  const f=fixture({mime:'audio/mp4'});await f.recorder.start();f.advance(4000);f.recorder.stop();
  assert.equal(f.stops(),0);await flush();assert.ok(f.stops()>0);assert.ok(f.recorder.file.size>0);
});
test('a rejected advertised format falls back to the browser default',async()=>{
  const f=fixture({mime:'audio/mp4'}),Base=f.recorder.Recorder;let attempts=0;
  class SafariRecorder extends Base{constructor(stream,options){attempts++;if(options){const e=new Error('Unsupported encoder');e.name='NotSupportedError';throw e;}super(stream,options);}}
  f.recorder.Recorder=SafariRecorder;f.recorder.preferMP4=true;
  await f.recorder.start();assert.equal(f.recorder.phase,'recording');assert.equal(attempts,2);
  f.advance(4000);f.recorder.stop();await flush();assert.match(f.recorder.file.name,/\.m4a$/);
});
