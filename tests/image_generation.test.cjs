'use strict';
const test=require('node:test'), assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const {translate}=require('../app/web/i18n.js');

function queue(kind='image'){
  const rendered=[],container={append:section=>rendered.push(section)};
  const items=Array.from({length:100},(_,i)=>({id:String(i),label:`Bild ${i+1}/100`,status:i<2?'completed':'queued',
    url:i===0?'/api/media/MOSS/fixture.png':undefined}));
  const context={renderQueue:()=>{rendered.length=0},S:{state:{job:{id:'batch',kind,prompt:'Neutral fixture',items}}},
    esc:text=>String(text??'').replaceAll('<','&lt;'),icon:()=>'',
    $:()=>container,document:{createElement:()=>({}),addEventListener(){}},window:{OpenGymI18n:{t:(text,dynamic)=>translate(text,'en',dynamic)}}};
  const source=fs.readFileSync('app/web/plugins.js','utf8');
  vm.runInNewContext(source.slice(source.indexOf('const queueBatchPages=')),context);
  context.renderQueue();return {rendered,context};
}

test('image batch queue shows image counts, downloads and 25 rows per page',()=>{
  const {rendered}=queue();const html=rendered[0].innerHTML;
  assert.match(html,/2\/100 images/);assert.doesNotMatch(html,/WAVs|WAV herunterladen/);
  assert.match(html,/Image 1\/100/);assert.match(html,/Image 25\/100/);assert.doesNotMatch(html,/Image 26\/100/);
  assert.match(html,/fixture.png\?download=true/);assert.equal((html.match(/class="queue-batch-line"/g)||[]).length,25);
  rendered[0].onclick({target:{closest:()=>({dataset:{batchPage:'batch',page:'3'}})}});
  assert.match(rendered[0].innerHTML,/Image 100\/100/);assert.match(rendered[0].innerHTML,/76–100 \/ 100/);
});

test('existing audio batches keep their WAV labels',()=>{
  const {rendered}=queue('audio');assert.match(rendered[0].innerHTML,/2\/100 WAVs/);assert.match(rendered[0].innerHTML,/WAV herunterladen/);
});

test('count is visible before advanced settings and accepts at most 100 images',()=>{
  const source=fs.readFileSync('app/web/index.html','utf8'),form=source.match(/<form id="create-form"[\s\S]*?<\/form>/)[0];
  assert.equal((form.match(/id="create-count"/g)||[]).length,1);
  assert.match(form,/<input id="create-count"[^>]*min="1" max="100" step="1"/);
  assert.ok(form.indexOf('id="create-count"')<form.indexOf('<details>'));
});
