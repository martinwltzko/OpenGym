'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function harness(fail = false) {
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, {value:'',checked:false,disabled:false,innerHTML:'',append(){},setAttribute(){},querySelector(){return {insertAdjacentHTML(){}}},addEventListener(type, callback){this[type]=callback;}});
    return elements.get(id);
  };
  const profile = {enabled:false,instruct_model:'helper',image_model:'image',image_quality:'standard'};
  const S = {state:{chat:{current:'first',temporary:false,requests_profile:profile}},models:{providers:[{id:'helper',label:'Helper',installed:true,capabilities:['chat']}]}};
  const context = {setTimeout:()=>0,clearTimeout(){},OpenGymChatVoice:{fields:()=>'',populate(){}},$:element,S,document:{createElement:()=>element('request-settings')},esc:v=>v,
    action:fn=>fn(),toast(){},api:async (_route,data)=>{if(fail)throw new Error('Save failed');S.state.chat.requests_profile={...data};},poll:async()=>{}};
  const source = fs.readFileSync('app/web/chats.js','utf8');
  const start = source.indexOf('const chatRequestSettings=');
  const end = source.indexOf('\nrenderChat = function',start);
  vm.runInNewContext(source.slice(start,end)+'\nglobalThis.render=renderChatRequests;globalThis.flush=flushChatRequests;',context);
  context.render(S.state.chat);
  return {context,element,S};
}

test('unsaved image request checkbox and model selection survive status polling',()=>{
  const {context,element,S}=harness();
  element('#chat-requests-enabled').checked=true;
  element('#chat-instruct-model').value='another-model';
  element('request-settings').change();
  S.models.providers[0].context_size=8192;
  S.models.providers[0].colibri={received_bytes:1234};
  context.render(S.state.chat);
  assert.equal(element('#chat-requests-enabled').checked,true);
  assert.equal(element('#chat-instruct-model').value,'another-model');
  S.state.chat.current='second';context.render(S.state.chat);
  assert.equal(element('#chat-requests-enabled').checked,false);
});
test('save commits the draft and failed save preserves it',async()=>{
  for(const fail of [false,true]){
    const {context,element,S}=harness(fail);
    element('#chat-requests-enabled').checked=true;element('request-settings').change();
    const result=element('#chat-requests-save').onclick();
    if(fail)await assert.rejects(result,/Save failed/);else await result;
    context.render(S.state.chat);
    assert.equal(element('#chat-requests-enabled').checked,true);
    assert.equal(element('#chat-requests-save').disabled,false);
    if(!fail)assert.equal(S.state.chat.requests_profile.enabled,true);
  }
});

test('voice permission and speaker are persisted before the next send',async()=>{
  const {context,element,S}=harness();
  element('#chat-voice-enabled').checked=true;element('#chat-voice-contact').value='preset-Ryan';element('#chat-voice-model').value='tts';element('request-settings').change();
  await context.flush();assert.equal(S.state.chat.requests_profile.voice_enabled,true);assert.equal(S.state.chat.requests_profile.voice_contact,'preset-Ryan');
});

test('temporary chats can enable and save image and voice requests',async()=>{
  const {context,element,S}=harness();
  S.state.chat.temporary=true;
  context.render(S.state.chat);
  assert.equal(element('#chat-requests-enabled').disabled,false);
  assert.equal(element('#chat-voice-enabled').disabled,false);
  element('#chat-requests-enabled').checked=true;
  element('#chat-voice-enabled').checked=true;
  element('#chat-voice-contact').value='preset-Ryan';
  element('request-settings').change();
  await context.flush();context.render(S.state.chat);
  assert.equal(element('#chat-requests-enabled').checked,true);
  assert.equal(element('#chat-voice-enabled').checked,true);
  assert.equal(S.state.chat.requests_profile.enabled,true);
  assert.equal(S.state.chat.requests_profile.voice_enabled,true);
});
