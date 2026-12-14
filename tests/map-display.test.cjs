'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function setup({datum='wgs84',following=true,conversion}={}){
 const saved=new Map([['map-follow-ship',String(following)]]),moves=[],callbacks=[],labelChanges=[];let position={lat:58,lon:24},view={lat:57,lon:20,zoom:8.1,datum};
 const controller={getMapView:()=>view,setMapView:next=>{view=next;moves.push(next)}},window={navigationUI:{shipPosition:()=>position,setFollowing(){},setTrackLabels:value=>{labelChanges.push(value);return Promise.resolve()}},dispatchEvent(){},mapController:()=>controller,api:conversion||(()=>Promise.resolve({points:[{lat:58.01,lon:24.01}]}))};
 const context={innerWidth:1440,innerHeight:950,window,Event:class Event{constructor(type){this.type=type}},localStorage:{getItem:key=>saved.get(key)??null,setItem:(key,value)=>saved.set(key,value)},document:{querySelector:()=>({dataset:{view:'calculator'}})},console,setInterval:fn=>callbacks.push(fn)};
 vm.runInNewContext(fs.readFileSync('web/map-display.js','utf8'),context);return {display:window.MapDisplay,saved,moves,callbacks,labelChanges,resize:(width,height)=>{context.innerWidth=width;context.innerHeight=height},position:p=>position=p,view:()=>view};
}
test('one RNS flag stores stations and baselines together',()=>{const f=setup();f.display.set('rns',false);assert.equal(f.saved.get('map-show-stations'),'false');assert.equal(f.saved.get('map-show-baselines'),'false');assert.equal(f.display.get('rns'),false);f.display.set('rns',true);assert.equal(f.saved.get('map-show-baselines'),'true');});
test('label commands update the track manifest rather than a separate preference',()=>{const f=setup();f.display.set('labels',false);assert.deepEqual(f.labelChanges,[false]);assert.equal(f.saved.has('map-show-labels'),false);});
test('following preserves zoom and leaves a world overview until the ship moves',async()=>{const f=setup();f.display.start();await Promise.resolve();assert.equal(f.view().zoom,8.1);assert.equal(f.moves.length,1);f.callbacks[0]();assert.equal(f.moves.length,1);f.position({lat:57.5,lon:23});f.callbacks[0]();assert.equal(f.moves.length,2);f.display.follow(false);f.position({lat:55,lon:20});f.callbacks[0]();assert.equal(f.moves.length,2);});
test('disabling follow cancels an outstanding datum conversion',async()=>{let resolve;const f=setup({datum:'sk42',conversion:()=>new Promise(r=>resolve=r)});f.display.start();f.display.follow(false);resolve({points:[{lat:58.01,lon:24.01}]});await Promise.resolve();assert.equal(f.moves.length,0);});

test('ship source priorities persist order, disabled sources and corrupted legacy preferences',()=>{const f=setup();assert.deepEqual(Array.from(f.display.shipSources(),p=>p.role),['gnss','rns','rns2']);f.display.setShipSources([{role:'rns2',enabled:true},{role:'gnss',enabled:false},{role:'rns',enabled:true}]);assert.deepEqual(Array.from(f.display.shipSources(),p=>[p.role,p.enabled]),[['rns2',true],['gnss',false],['rns',true]]);assert.throws(()=>f.display.setShipSources([{role:'rns',enabled:true},{role:'rns',enabled:false}]),/порядок/);f.saved.set('map-ship-sources','[null,{"role":"invalid"},{"role":"rns","enabled":false}]');assert.deepEqual(Array.from(f.display.shipSources(),p=>p.role),['rns','gnss','rns2']);assert.ok(f.display.shipSources().every(p=>!p.enabled));});

test('following recenters after a viewport resize without changing zoom',async()=>{const f=setup();f.display.start();await Promise.resolve();assert.equal(f.moves.length,1);f.resize(1000,700);f.callbacks[0]();assert.equal(f.moves.length,2);assert.equal(f.view().zoom,8.1);f.callbacks[0]();assert.equal(f.moves.length,2);});

test('follow switches independently between tabs and resets for a new scenario',()=>{const f=setup();f.display.activate('map');f.display.follow(false);f.display.activate('measurement');assert.equal(f.display.following,true);f.display.follow(false);f.display.activate('geodesic');assert.equal(f.display.following,true);f.display.activate('map');assert.equal(f.display.following,false);f.display.activate('measurement');assert.equal(f.display.following,false);assert.equal(setup().display.following,true);});

test('map layer visibility is independent between tabs',()=>{const f=setup();f.display.activate('map');f.display.set('routes',false);f.display.activate('geodesic');assert.equal(f.display.get('routes'),true);f.display.activate('map');assert.equal(f.display.get('routes'),false);});

test('follow zoom targets the vessel immediately and disabled follow leaves zoom to the chart',()=>{
 const f=setup();f.display.start();f.moves.length=0;
 assert.equal(f.display.zoomTo(10),true);
 assert.equal(f.moves.length,1);assert.equal(f.view().zoom,10);
 assert.equal(f.view().lat,58);assert.equal(f.view().lon,24);assert.equal(f.view().followShip,true);
 f.display.follow(false);assert.equal(f.display.zoomTo(11),false);assert.equal(f.view().zoom,10);
});
