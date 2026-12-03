'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let pending=null;
const context={window:{},requestAnimationFrame:fn=>(pending=fn,1),cancelAnimationFrame:()=>{pending=null;}};
vm.runInNewContext(fs.readFileSync('web/chart-base.js','utf8'),context);
function setup(points,path){
 const events={},line={bindTooltip(value){this.value=value;},on(names,fn){for(const name of names.split(' '))events[name]=fn;},setTooltipContent(value){this.value=value;}};
 const map={getZoom:()=>8,project:p=>Array.isArray(p)?{x:p[1],y:p[0]}:{x:p.lon,y:p.lat}};
 context.window.OfflineChart.bindTrackTime(map,line,points,path);
 return {line,move(lat,lon){events.mousemove({latlng:{lat,lon}});pending?.();},remove(){events.remove();}};
}
test('track hover displays UTC time of the nearest sample and handles missing time',()=>{
 const ui=setup([{lat:1,lon:1,utc:'2026-01-01T12:34:56Z'},{lat:2,lon:2,utc:'2026-01-02T01:02:03Z'},{lat:3,lon:3,utc:null}]);
 ui.move(1.1,1.1);assert.match(ui.line.value,/01\.01\.2026.*12:34:56 UTC/);
 ui.move(2.1,2.1);assert.match(ui.line.value,/02\.01\.2026.*01:02:03 UTC/);
 ui.move(3,3);assert.equal(ui.line.value,'Время отсутствует');ui.remove();
});

test('track tooltip includes description and escapes markup',()=>{
 const ui=setup([{lat:1,lon:1,utc:'2026-01-01T12:34:56Z'}],{name:'Трек',description:'<важно>'});
 ui.move(1,1);assert.match(ui.line.value,/Трек/);assert.match(ui.line.value,/Описание: &lt;важно&gt;/);assert.match(ui.line.value,/12:34:56 UTC/);
});
test('point tooltip follows the pointer and reports available date and description',()=>{
 const events={},calls={},tooltip={setContent(v){calls.content=v;return this;},setLatLng(v){calls.position=v;return this;},addTo(){calls.open=true;return this;}};
 context.L={tooltip:()=>tooltip};const marker={on(names,fn){for(const name of names.split(' '))events[name]=fn;}},map={removeLayer(){calls.open=false;}};
 context.window.OfflineChart.bindPointInfo(map,marker,{name:'Точка',description:'<тест>',created_at:'2026-01-01T12:34:56Z'});
 events.mouseover({latlng:{lat:1,lng:2}});assert.equal(calls.open,true);assert.match(calls.content,/Точка/);assert.match(calls.content,/12:34:56 UTC/);assert.match(calls.content,/&lt;тест&gt;/);
 events.mousemove({latlng:{lat:3,lng:4}});assert.equal(calls.position.lat,3);events.mouseout();assert.equal(calls.open,false);
});
test('track label uses temporal midpoint and offsets normal to the overall direction',()=>{
 const map={getZoom:()=>8,project:([lat,lon])=>({x:lon,y:-lat})},place=context.window.OfflineChart.trackLabelPlacement;
 const horizontal=[{lat:0,lon:0,utc:'2026-01-01T00:00:00Z'},{lat:0,lon:1,utc:'2026-01-01T00:00:09Z'},{lat:0,lon:2,utc:'2026-01-01T00:00:10Z'}];
 const a=place(map,horizontal);assert.equal(a.point.lon,1);assert.ok(a.up>.99);assert.ok(a.left<.01);
 const b=place(map,[{lat:0,lon:0},{lat:1,lon:0},{lat:2,lon:0}]);assert.equal(b.point.lat,1);assert.ok(b.left>.99);assert.ok(b.up<.01);
 const c=place(map,[{lat:0,lon:0},{lat:1,lon:1},{lat:2,lon:2}]);assert.ok(c.left>.4&&c.left<.6);assert.ok(c.up>.4&&c.up<.6);
 assert.equal(place(map,[]),null);
});
