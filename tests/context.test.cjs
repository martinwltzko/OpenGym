const {test}=require('node:test');
const assert=require('node:assert/strict');
const {compact,label}=require('../app/web/context.js');
test('configured context windows are readable in German and English',()=>{
  assert.equal(compact(16384),'16K');assert.equal(label(8192,'de'),'8K Kontext');assert.equal(label(4096,'en'),'4K context');
  assert.equal(label(16384,'de',true),'Kontext · 16.384 Tokens');assert.equal(label(8192,'en',true),'Context · 8,192 Tokens');
  for(const value of [undefined,null,0,-1,NaN])assert.equal(label(value),'');
});
