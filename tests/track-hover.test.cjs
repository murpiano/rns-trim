'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let pending=null;
const context={window:{},requestAnimationFrame:fn=>(pending=fn,1),cancelAnimationFrame:()=>{pending=null;}};
vm.runInNewContext(fs.readFileSync('web/chart-base.js','utf8'),context);
function setup(points){
 const events={},line={bindTooltip(value){this.value=value;},on(names,fn){for(const name of names.split(' '))events[name]=fn;},setTooltipContent(value){this.value=value;}};
 const map={getZoom:()=>8,project:p=>Array.isArray(p)?{x:p[1],y:p[0]}:{x:p.lon,y:p.lat}};
 context.window.OfflineChart.bindTrackTime(map,line,points);
 return {line,move(lat,lon){events.mousemove({latlng:{lat,lon}});pending?.();},remove(){events.remove();}};
}
test('track hover displays UTC time of the nearest sample and handles missing time',()=>{
 const ui=setup([{lat:1,lon:1,utc:'2026-01-01T12:34:56Z'},{lat:2,lon:2,utc:'2026-01-02T01:02:03Z'},{lat:3,lon:3,utc:null}]);
 ui.move(1.1,1.1);assert.match(ui.line.value,/01\.01\.2026.*12:34:56 UTC/);
 ui.move(2.1,2.1);assert.match(ui.line.value,/02\.01\.2026.*01:02:03 UTC/);
 ui.move(3,3);assert.equal(ui.line.value,'Время отсутствует');ui.remove();
});
