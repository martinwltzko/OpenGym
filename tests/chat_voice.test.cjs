const test=require('node:test');
const assert=require('node:assert/strict');
const voice=require('../app/web/chat-voice.js');
test('voice card escapes generated content and never autoplays',()=>{
  const html=voice.card({id:'test',url:'/fixture.wav',type:'voice',speaker:'<script>',text:'<img onerror=bad>',instruct:'"quiet"',duration:9,status:'complete'});
  assert.match(html,/<audio preload="none"/);assert.doesNotMatch(html,/<audio controls/);assert.match(html,/data-voice-play/);assert.match(html,/class="voice-seek"/);assert.match(html,/Transkribieren/);assert.doesNotMatch(html,/autoplay|<script>|<img/);assert.match(html,/&lt;img/);assert.match(html,/0:09/);
});
test('queued voice note supports cancellation and scoped progress',()=>{
  const html=voice.card({id:'test',job_id:'job1',status:'running'},{id:'job1',active:true,progress:.42,description:'Generating'});
  assert.match(html,/data-voice-stop="job1"/);assert.match(html,/42%/);
  const other=voice.card({id:'test',job_id:'job2',status:'queued'},{id:'job1',active:true,progress:.42,description:'PRIVATE_OTHER_JOB'});
  assert.doesNotMatch(other,/PRIVATE_OTHER_JOB|42%/);
});
test('poll rendering restores the original audio player and playback',()=>{
  let resumed=0,replaced=null;
  const original={dataset:{voiceId:'v1',voiceUrl:'/voice.wav'},paused:false,play(){resumed++;return Promise.resolve()}};
  const saved=voice.capture({querySelectorAll:()=>[original]});
  const replacement={dataset:{voiceId:'v1',voiceUrl:'/voice.wav'},replaceWith(value){replaced=value}};
  voice.restore({querySelectorAll:()=>[replacement]},saved);
  assert.equal(replaced,original);assert.equal(resumed,0);
  replaced=null;replacement.dataset.voiceUrl='/new.wav';voice.restore({querySelectorAll:()=>[replacement]},saved);assert.equal(replaced,null);
});

test('speaker portraits are used and an explicit public cover takes priority',async()=>{
  const original=global.fetch;global.fetch=async()=>({ok:true,json:async()=>({items:[{id:'speaker',name:'Fixture',avatar_url:'/api/voice/contacts/speaker/avatar'}]})});
  try{await voice.load();assert.match(voice.avatar('speaker'),/contacts\/speaker\/avatar/);assert.match(voice.avatar('speaker','/cover.png'),/cover.png/);assert.equal(voice.avatar(null,null,'Q'),'Q');}finally{global.fetch=original}
});

test('voice notes suppress wrapper text, while image text is separate and retained',()=>{
  const voiceMessage={role:'assistant',content:'WRAPPER_MUST_STAY_HIDDEN',requests:[{type:'voice'}]};
  assert.equal(voice.presentation(voiceMessage).text,'');
  assert.equal(voice.presentation({...voiceMessage,requests:[],voice_only:true}).text,'');
  assert.equal(voice.presentation({role:'assistant',content:'A useful description.',requests:[{type:'image'}]}).text,'A useful description.');
  assert.equal(voice.presentation({role:'assistant',content:"I can't create images directly, but I can describe them.",requests:[{type:'image'}]}).text,'');
  assert.equal(voice.presentation({role:'user',content:'Send a voice note',voice_only:true}).text,'Send a voice note');
});
test('waveform and seeking stay bounded and timestamps format consistently',()=>{
  assert.equal(voice.clock(30),'0:30');assert.equal(voice.clock(-10),'0:00');
  assert.equal((voice.waveform([0,.5,1]).match(/<rect /g)||[]).length,3);
  assert.doesNotMatch(voice.waveform(['<script>',5,-1]),/NaN|<script>/);
  const audio={duration:20,currentTime:0};voice.seekAudio(audio,500);assert.equal(audio.currentTime,10);
  voice.seekAudio(audio,9999);assert.equal(audio.currentTime,20);voice.seekAudio(audio,-5);assert.equal(audio.currentTime,0);
  audio.duration=NaN;voice.seekAudio(audio,500);assert.equal(audio.currentTime,0);
});
