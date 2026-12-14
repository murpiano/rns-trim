'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
test('wheel and touchpad only zoom map; Ctrl keys alone zoom the active tab UI',()=>{
 const handlers={},opened=[];let active='corrections';const window={location:{search:'?desktop=1'},document:{querySelector:()=>({dataset:{view:active}})},interfaceZoom:{change:(view,direction)=>opened.push([view,direction])}};window.parent=window;
 vm.runInNewContext(fs.readFileSync('web/chart-base.js','utf8'),{window,document:{addEventListener:(type,fn)=>handlers[type]=fn}});
 const event=extra=>({target:{closest:()=>false},preventDefault(){this.prevented=true;},stopImmediatePropagation(){this.stopped=true;},...extra});
 let zoom=8;const map={getZoom:()=>zoom,setZoomAround:(p,z)=>zoom=z,mouseEventToContainerPoint:()=>({x:1,y:2})};
 for(const physical of [false,true]){window.physicalControlDown=physical;handlers.wheel(event({ctrlKey:true,deltaY:-10,target:{closest:()=>({offlineChartMap:map})}}));assert.equal(opened.length,0);}assert.equal(Math.round(zoom*10),82);
 const normal=event({ctrlKey:false,deltaY:-1,target:{closest:()=>({offlineChartMap:map})}});const before=zoom;for(let i=0;i<30;i++)handlers.wheel(normal);assert(normal.prevented);assert(Math.abs(zoom-before-.3)<1e-8);assert.equal(opened.length,0);
 const outside=event({ctrlKey:false,deltaY:-100});handlers.wheel(outside);assert(!outside.prevented);
 handlers.keydown(event({ctrlKey:true,code:'Minus'}));assert.deepEqual(opened.pop(),['corrections','out']);active='measurement';handlers.keydown(event({ctrlKey:true,code:'Equal'}));assert.deepEqual(opened.pop(),['measurement','in']);
 const plain=event({code:'Equal'});handlers.keydown(plain);assert(!plain.prevented);const typed=event({ctrlKey:true,code:'Minus',target:{closest:()=>true}});handlers.keydown(typed);assert(!typed.prevented);
});
