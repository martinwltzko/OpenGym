const test=require('node:test');
const assert=require('node:assert/strict');
const voice=require('../app/web/chat-voice.js');
test('voice card escapes generated content and never autoplays',()=>{
  const html=voice.card({id:'test',url:'/fixture.wav',type:'voice',speaker:'<script>',text:'<img onerror=bad>',instruct:'"quiet"',duration:9,status:'complete'});
  assert.match(html,/<audio controls preload="none"/);assert.doesNotMatch(html,/autoplay|<script>|<img/);assert.match(html,/&lt;img/);assert.match(html,/0:09/);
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
  assert.equal(replaced,original);assert.equal(resumed,1);
  replaced=null;replacement.dataset.voiceUrl='/new.wav';voice.restore({querySelectorAll:()=>[replacement]},saved);assert.equal(replaced,null);
});

test('speaker portraits are used and an explicit public cover takes priority',async()=>{
  const original=global.fetch;global.fetch=async()=>({ok:true,json:async()=>({items:[{id:'speaker',name:'Fixture',avatar_url:'/api/voice/contacts/speaker/avatar'}]})});
  try{await voice.load();assert.match(voice.avatar('speaker'),/contacts\/speaker\/avatar/);assert.match(voice.avatar('speaker','/cover.png'),/cover.png/);assert.equal(voice.avatar(null,null,'Q'),'Q');}finally{global.fetch=original}
});
