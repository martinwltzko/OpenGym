'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {PhotoShare, imageURL} = require('../app/web/viewer.js');
const base = 'https://opengym.example/#gallery';
const picture = imageURL('/api/media/MOSS/test.png?download=true', base);
const png = () => new Blob(['image bytes'], {type:'image/png'});
function fixture(options = {}) {
  const calls = [], phases = [];
  const share = new PhotoShare({
    navigator:{canShare:() => true, share:data => {calls.push(data); return Promise.resolve();}, ...options.navigator},
    fetch:options.fetch || (async () => ({ok:true, blob:async () => png()})),
    File, onChange:phase => phases.push(phase),
  });
  return {share, calls, phases};
}
test('only local API images can enter the viewer; attachment flags are removed', () => {
  assert.equal(picture.href, 'https://opengym.example/api/media/MOSS/test.png');
  assert.equal(imageURL('/api/media/MOSS/test.meta?download=true', base), null);
  assert.equal(imageURL('/api/media/Audio/test.wav?download=true', base), null);
  assert.equal(imageURL('https://other.example/api/image.png', base), null);
  assert.equal(imageURL('javascript:alert(1)', base), null);
  assert.equal(imageURL('/not-an-api/image.png', base), null);
  assert.ok(imageURL('/api/thumbnails/test.webp', base));
  assert.ok(imageURL('/api/voice/contacts/ryan/avatar?v=3', base));
});
test('the original file is ready before tapping Share and no URL is shared', async () => {
  let requested;
  const f = fixture({fetch:async (url,options) => {requested={url,options}; return {ok:true,blob:async () => png()};}});
  await f.share.prepare(picture);
  assert.equal(requested.url, picture.href);
  assert.equal(requested.options.credentials, 'same-origin');
  assert.equal(requested.options.redirect, 'error');
  assert.equal(f.share.phase, 'ready');
  assert.equal(f.share.file.name, 'test.png');
  const pending = f.share.share();
  assert.equal(f.calls.length, 1, 'native share must be called synchronously during the tap');
  assert.deepEqual(Object.keys(f.calls[0]), ['files']);
  assert.equal(f.calls[0].files[0].type, 'image/png');
  await pending;
  assert.equal(f.share.phase, 'ready');
});
test('cancelling the native share sheet leaves the viewer ready to try again', async () => {
  const f = fixture({navigator:{share:() => Promise.reject(Object.assign(new Error('cancel'), {name:'AbortError'}))}});
  await f.share.prepare(picture); await f.share.share();
  assert.equal(f.share.phase, 'ready');
  assert.ok(f.share.file);
});
test('unsupported file sharing and denied sharing use the inline save hint', async () => {
  const unsupported = fixture({navigator:{canShare:() => false}});
  await unsupported.share.prepare(picture);
  assert.equal(unsupported.share.phase, 'fallback');
  assert.equal(unsupported.share.file, null);
  const denied = fixture({navigator:{share:() => {throw new Error('denied');}}});
  await denied.share.prepare(picture); await denied.share.share();
  assert.equal(denied.share.phase, 'fallback');
  assert.equal(denied.calls.length, 0);
});
test('no share API means no extra fetch and no download navigation', async () => {
  const f = fixture({navigator:{share:undefined},fetch:() => {throw new Error('unnecessary fetch');}});
  await f.share.prepare(picture); await f.share.share();
  assert.equal(f.share.phase, 'fallback');
  assert.equal(f.calls.length, 0);
});
test('failed requests and non-image responses cannot reach the share sheet', async () => {
  for (const response of [{ok:false}, {ok:true,blob:async () => new Blob(['login page'],{type:'text/html'})}]) {
    const f = fixture({fetch:async () => response});
    await f.share.prepare(picture); await f.share.share();
    assert.equal(f.share.phase, 'error');
    assert.equal(f.calls.length, 0);
  }
});
test('closing or selecting another image prevents a late fetch replacing its file', async () => {
  let complete, oldSignal;
  const f = fixture({fetch:(_,options) => {oldSignal = options.signal; return new Promise(resolve => complete = resolve);}});
  const old = f.share.prepare(picture);
  f.share.cancel();
  assert.equal(oldSignal.aborted, true);
  f.share.fetch = async () => ({ok:true,blob:async () => png()});
  await f.share.prepare(imageURL('/api/media/MOSS/new.png',base));
  complete({ok:true,blob:async () => png()}); await old;
  assert.equal(f.share.file.name, 'new.png');
  assert.equal(f.share.phase, 'ready');
});
test('a late share-sheet completion does not change a reopened viewer', async () => {
  let resolve;
  const f = fixture({navigator:{share:() => new Promise(r => resolve = r)}});
  await f.share.prepare(picture);
  const sharing = f.share.share();
  f.share.cancel(); resolve(); await sharing;
  assert.equal(f.share.phase, 'idle');
  assert.equal(f.share.file, null);
});
