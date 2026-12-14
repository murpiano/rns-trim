'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{}};
vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../web/map.js'),'utf8').split('window.navigationUI=')[0],context);
const state=context.window.TrackControls.state;
test('deselecting a track hides controls even when an emulator is ready',()=>{
 const ready={emulationAvailable:true,emulatorStatus:'ready'};
 assert.equal(state({...ready,selected:true,pending:true}).visible,true);
 const closed=state(ready);
 for(const field of ['visible','available','start','pause','stop','editSpeed','editTime'])assert.equal(closed[field],false,field);
});
test('recording selection and playback selection show their own controls',()=>{
 const real=state({selected:true,pending:true});assert.equal(real.visible,true);assert.equal(real.start,false);assert.equal(real.editTime,false);
 const playback=state({selected:true});assert.equal(playback.visible,true);assert.equal(playback.start,true);assert.equal(playback.editSpeed,false);
 const playing=state({selected:true,playing:true});assert.equal(playing.start,false);assert.equal(playing.pause,true);assert.equal(playing.stop,true);
 const paused=state({playing:true,playPaused:true});assert.equal(paused.start,true);assert.equal(paused.pause,false);assert.equal(paused.stop,true);
});
test('explicit emulation, running and paused emulation remain accessible without a track',()=>{
 assert.equal(state({requested:true,emulationAvailable:true,emulatorStatus:'ready'}).start,true);
 for(const emulatorStatus of ['running','paused']){
  const controls=state({emulationAvailable:true,emulatorStatus});assert.equal(controls.visible,true);assert.equal(controls.stop,true);assert.equal(controls.editTime,false);assert.equal(controls.editSpeed,true);
 }
 assert.equal(state({emulatorStatus:'finished'}).visible,false);
 assert.equal(state({requested:true}).visible,false);
});
