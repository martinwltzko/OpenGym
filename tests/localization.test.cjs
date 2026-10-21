'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {translate:t,dictionary} = require('../app/web/i18n.js');
test('interface labels have both supported languages', () => {
  for (const [source,entry] of dictionary) {
    assert.ok(entry.de, source); assert.ok(entry.en, source);
  }
  assert.equal(t('Voice','de'),'Stimme');
  assert.equal(t('Einstellungen','en'),'Settings');
  assert.equal(t('  Bild erstellen  ','en'),'  Create image  ');
  assert.equal(t('Draft · 512','de'),'Entwurf · 512');
  assert.equal(t('Sprache','en',false,'speech-tab'),'Speech');
  assert.equal(t('Sprache','en'),'Language');
});
test('runtime names and unknown content are kept verbatim', () => {
  assert.equal(t('MOSS SFT','en'),'MOSS SFT');
  assert.equal(t('My prompt: Bild erstellen','en'),'My prompt: Bild erstellen');
  assert.equal(t('C:\\Projects\\Stimme','en',true),'C:\\Projects\\Stimme');
});
test('dynamic UI labels preserve user names', () => {
  assert.equal(t('Gespräch löschen: Guten Morgen','en',true),'Delete conversation: Guten Morgen');
  assert.equal(t('Profilbild von Stimme','en',true),'Profile photo of Stimme');
  assert.equal(t('Schritt 3 / 25','en',true),'Step 3 / 25');
  assert.equal(t('Schritt 3 / 25','en',false),'Schritt 3 / 25');
  assert.equal(t('17.3 / 48.0 GB','de',true),'17,3 / 48,0 GB');
  assert.equal(t('vor 31 Min. · 5.8 s','en',true),'31 min ago · 5.8 s');
  assert.equal(t('vor 31 Min. · 5.8 s','de',true),'vor 31 Min. · 5,8 s');
  assert.equal(t('Erstellen ↗','en'),'Create ↗');
});
test('batch status and technical progress are localised', () => {
  assert.equal(t('280 WAVs · 200 neu · 75 wiederverwendet · 5 manuell','en',true),'280 WAVs · 200 new · 75 reused · 5 manual');
  assert.equal(t('Image 1/4 · Loading model','de',true),'Bild 1/4 · Modell wird geladen');
});
test('Colibri checks and model loading are localised',()=>{
  assert.equal(t('Test bestanden · 2,5 s','en',true),'Test passed · 2.5 s');
  assert.equal(t('Colibri lädt Laya …','en',true),'Colibri is loading Laya …');
  assert.equal(t('Funktionstest','en'),'Run test');
});
