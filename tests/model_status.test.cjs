const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('app/web/settings.js','utf8');
test('model-status polling preserves the assigned speaker portrait',()=>{
  const elements=new Map(),element=id=>{if(!elements.has(id))elements.set(id,{});return elements.get(id)};
  const context={$:element,MS:{data:{models:{providers:[{id:'quality',label:'Qwen',installed:true}]}}},S:{state:{chat:{current:'fixture',conversations:[{id:'fixture',voice_contact:'speaker'}]},job:{active:false}}},
    modelChoice:()=> 'quality',OpenGymChatVoice:{avatar:(id)=>id==='speaker'?'<img src="/speaker.png">':'Q'}};
  vm.runInNewContext(source.slice(source.indexOf('function updateModelButtons()'),source.indexOf('const modelBaseRenderJob='))+'\nupdateModelButtons();updateModelButtons();',context);
  assert.match(element('#dm-thread-screen .qwen-avatar').innerHTML,/speaker.png/);
});
test('sending first persists pending conversation settings',async()=>{
  const calls=[],context={api:async(path,data)=>{calls.push(['send',path,data]);return 'ok'},flushChatRequests:async()=>calls.push(['flush']),modelChoice:()=> 'quality',FormData:class{}};
  vm.runInNewContext(source.slice(source.indexOf('const appApi=api;'),source.indexOf('function updateModelButtons()')),context);
  await context.api('chat/send',{message:'fixture'});
  assert.equal(calls[0][0],'flush');assert.equal(calls[1][1],'chat/send');assert.equal(calls[1][2].model,'quality');
});
