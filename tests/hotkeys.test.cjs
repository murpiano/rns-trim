'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),start=source.indexOf('const shortcutDefinitions='),end=source.indexOf('function renderShortcuts()',start);
function setup(saved={}){const handlers=[],context={window:{},preferences:{json:()=>saved},document:{addEventListener:(name,handler)=>handlers.push(handler)},Promise};vm.runInNewContext(source.slice(start,end)+';this.encode=shortcutCode;',context);return context;}
const event=(code,mods={})=>({code,key:code,ctrlKey:false,altKey:false,shiftKey:false,metaKey:false,...mods});
test('default and user-defined shortcuts use physical keys and modifiers',()=>{
 const app=setup({'menu':['KeyU']});assert(app.window.appShortcuts.matches('menu',event('KeyU')));assert(!app.window.appShortcuts.matches('menu',event('KeyQ')));
 assert(app.window.appShortcuts.matches('fullscreen',event('Enter',{altKey:true})));assert(app.window.appShortcuts.matches('fullscreen',event('F12')));assert(app.window.appShortcuts.matches('fullscreen',event('F11')));
 assert(app.window.appShortcuts.matches('undo',event('KeyZ',{ctrlKey:true})));assert(app.window.appShortcuts.matches('redo',event('KeyZ',{ctrlKey:true,shiftKey:true})));
 assert(app.window.appShortcuts.matches('zoom-in',event('BracketRight')));assert(!app.window.appShortcuts.matches('zoom-in',event('Equal')));
});
test('invalid saved settings fall back to defaults',()=>{const app=setup({'menu':'bad'});assert(app.window.appShortcuts.matches('menu',event('KeyQ')));});

test('legacy map zoom bindings migrate away from native UI zoom keys',()=>{const app=setup({'zoom-in':['Equal','NumpadAdd']});assert(app.window.appShortcuts.matches('zoom-in',event('BracketRight')));assert(!app.window.appShortcuts.matches('zoom-in',event('Equal')));});
