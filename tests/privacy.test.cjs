'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {webcrypto}=require('node:crypto');
const {spawnSync}=require('node:child_process');
const path=require('node:path');
const fs=require('node:fs');
const {createProtection,unlockProtection,decryptEnvelope,envelope,fromBase64}=require('../app/web/privacy.js');
const scope='chat:'+'a'.repeat(32),pin='0123';
let fixture;
const setup=()=>fixture||(fixture=createProtection(webcrypto,pin,scope));
test('PIN wrapping stays browser-compatible and unlock keys cannot be exported',async()=>{
  const record=await setup(),opened=await unlockProtection(webcrypto,pin,scope,record.config);
  assert.equal(record.key,opened.key);assert.equal(opened.privateKey.extractable,false);
  assert.equal(record.config.iterations,600000);assert.equal(record.config.public_key.includes(pin),false);
  assert.equal(record.config.pin_digits,4);
  assert.equal(JSON.stringify(record.config).includes(record.key.slice(0,80)),false);
  await assert.rejects(webcrypto.subtle.exportKey('pkcs8',opened.privateKey));
  await assert.rejects(unlockProtection(webcrypto,'incorrect-pin',scope,record.config));
  await assert.rejects(unlockProtection(webcrypto,pin,'roleplay:'+'a'.repeat(32),record.config));
  await assert.rejects(unlockProtection(webcrypto,pin,scope,{...record.config,iterations:1}));
  await assert.rejects(createProtection(webcrypto,'123',scope));
  await assert.rejects(createProtection(webcrypto,'abcd',scope));
  await assert.rejects(createProtection(webcrypto,'12345',scope));
});
test('Python image envelopes decrypt locally and reject tampering or another chat',async t=>{
  const python=process.env.OPENGYM_TEST_PYTHON||path.resolve('inference/MOSS/runtime/cpython-3.12.14-windows-x86_64-none/python.exe');
  if(!fs.existsSync(python)){t.skip('Local Python is not installed');return;}
  const record=await setup();
  const script="import json,sys;from app.privacy.crypto import seal,b64;x=json.load(sys.stdin);print(b64(seal(b'own synthetic image pixels',x['scope'],x['public_key'],'image/png')))";
  const result=spawnSync(python,['-c',script],{cwd:path.resolve('.'),input:JSON.stringify({scope,public_key:record.config.public_key}),encoding:'utf8',windowsHide:true});
  assert.equal(result.status,0,result.stderr);
  const raw=fromBase64(result.stdout.trim()),decoded=await decryptEnvelope(webcrypto,raw,scope,record.privateKey);
  assert.equal(new TextDecoder().decode(decoded.data),'own synthetic image pixels');assert.equal(decoded.mime,'image/png');
  await assert.rejects(decryptEnvelope(webcrypto,raw,'chat:'+'b'.repeat(32),record.privateKey));
  const corrupt=raw.slice();corrupt[corrupt.length-1]^=1;
  await assert.rejects(decryptEnvelope(webcrypto,corrupt,scope,record.privateKey));
  assert.throws(()=>envelope(new Uint8Array([1,2,3])));
  const evil=raw.slice(),needle=new TextEncoder().encode('image/png');
  const start=evil.findIndex((b,i)=>needle.every((n,j)=>evil[i+j]===n));evil.set(new TextEncoder().encode('text/html'),start);
  assert.throws(()=>envelope(evil),/Unsupported/);
});

test('four zero digits and legacy PIN configurations remain compatible for folder audio',async t=>{
  const folder='space:'+'c'.repeat(32),record=await createProtection(webcrypto,'0000',folder);
  const legacy={...record.config};delete legacy.pin_digits;
  assert.equal((await unlockProtection(webcrypto,'0000',folder,legacy)).key,record.key);
  const python=process.env.OPENGYM_TEST_PYTHON||path.resolve('inference/MOSS/runtime/cpython-3.12.14-windows-x86_64-none/python.exe');
  if(!fs.existsSync(python)){t.skip('Local Python is not installed');return;}
  const script="import json,sys;from app.privacy.crypto import seal,b64;x=json.load(sys.stdin);print(b64(seal(b'RIFF synthetic audio',x['scope'],x['public_key'],'audio/wav')))";
  const result=spawnSync(python,['-c',script],{cwd:path.resolve('.'),input:JSON.stringify({scope:folder,public_key:record.config.public_key}),encoding:'utf8',windowsHide:true});
  assert.equal(result.status,0,result.stderr);
  const raw=fromBase64(result.stdout.trim()),decoded=await decryptEnvelope(webcrypto,raw,folder,record.privateKey);
  assert.equal(decoded.mime,'audio/wav');assert.equal(new TextDecoder().decode(decoded.data),'RIFF synthetic audio');
  await assert.rejects(decryptEnvelope(webcrypto,raw,scope,record.privateKey));
});
