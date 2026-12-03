'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{}};vm.runInNewContext(fs.readFileSync('web/chart-base.js','utf8'),context);
test('Ctrl-wheel changes map zoom by one tenth around the pointer',()=>{
 let handler,removed,zoom=8,position;const container={addEventListener(type,fn,options){assert.equal(type,'wheel');assert.equal(options.capture,true);handler=fn;},removeEventListener(type,fn){removed=fn;}};
 const map={options:{},getContainer:()=>container,scrollWheelZoom:{enable(){}},getZoom:()=>zoom,mouseEventToContainerPoint:()=>({x:12,y:34}),setZoomAround(point,value){position=point;zoom=value;}};
 const control=context.window.OfflineChart.smoothZoom(map);assert.equal(map.options.zoomSnap,.1);
 const event=(ctrl,deltaY)=>({ctrlKey:ctrl,deltaY,preventDefault(){this.prevented=true},stopPropagation(){this.stopped=true}});
 const normal=event(false,-100);handler(normal);assert.equal(zoom,8);assert.equal(normal.prevented,undefined);
 const up=event(true,-100);handler(up);assert.equal(zoom,8.1);assert(up.prevented&&up.stopped);assert.equal(position.x,12);
 handler(event(true,100));assert.equal(zoom,8);control.cancel();assert.equal(removed,handler);
});
