'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {viewportFrame, keepMobileLineBreak} = require('../app/web/conversations.js');
test('the conversation follows the visible area above a phone keyboard', () => {
  assert.deepEqual(viewportFrame({height:488, offsetTop:42, scale:1},852), {height:488,top:42});
  assert.deepEqual(viewportFrame({height:852, offsetTop:0, scale:1},852), {height:852,top:0});
});
test('pinch zoom must not shrink the chat layout to the magnified viewport', () => {
  assert.deepEqual(viewportFrame({height:390, offsetTop:120, scale:2},852), {height:852,top:0});
});
test('desktop fallback and overscroll keep the chat inside usable screen bounds', () => {
  assert.deepEqual(viewportFrame(undefined,720), {height:720,top:0});
  assert.deepEqual(viewportFrame({height:900, offsetTop:-10, scale:1},720), {height:720,top:0});
});
test('mobile Return keeps the native line break and blocks the legacy submit handler', () => {
  let stopped = false;
  keepMobileLineBreak({key:'Enter', isComposing:false, stopImmediatePropagation(){stopped=true;},
    preventDefault(){throw new Error('Native line break must remain enabled');}}, true);
  assert.equal(stopped, true);
  for (const [mobile, isComposing, key] of [[false,false,'Enter'],[true,true,'Enter'],[true,false,'a']]) {
    keepMobileLineBreak({key,isComposing,stopImmediatePropagation(){throw new Error('Do not intercept desktop, composition or text');}}, mobile);
  }
});
