'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
test('physical Ctrl-wheel zooms UI; trackpad pinch zooms map; typing stays intact',()=>{
 const handlers={},opened=[];const window={location:{search:'?desktop=1'},open:url=>opened.push(url)};window.parent=window;
 const context={window,document:{addEventListener:(type,fn)=>handlers[type]=fn}};vm.runInNewContext(fs.readFileSync('web/chart-base.js','utf8'),context);
 const event=extra=>({target:{closest:()=>false},preventDefault(){this.prevented=true;},stopImmediatePropagation(){this.stopped=true;},...extra});
 const plain=event({ctrlKey:false,deltaY:-100});handlers.wheel(plain);assert(!plain.prevented);
 let mapZoom=8;const map={getZoom:()=>mapZoom,setZoomAround:(p,z)=>mapZoom=z,mouseEventToContainerPoint:()=>({x:1,y:2})};const pinch=event({ctrlKey:true,deltaY:-10,target:{closest:()=>({offlineChartMap:map})}});handlers.wheel(pinch);assert.equal(opened.length,0);assert.equal(mapZoom,8.1);
 handlers.keydown(event({key:'Control',code:'ControlLeft',ctrlKey:true}));
 const up=event({ctrlKey:true,deltaY:-100});handlers.wheel(up);assert(up.prevented&&up.stopped);assert.equal(opened.pop(),'rns-window:zoom-in');
 handlers.keydown(event({ctrlKey:true,code:'Minus'}));assert.equal(opened.pop(),'rns-window:zoom-out');
 handlers.keydown(event({ctrlKey:true,code:'Digit0'}));assert.equal(opened.pop(),'rns-window:zoom-reset');
 const typed=event({code:'Minus',target:{closest:()=>true}});handlers.keydown(typed);assert(!typed.prevented);assert.equal(opened.length,0);
 handlers.keyup(event({key:'Control',code:'ControlLeft'}));assert.equal(window.physicalControlDown,false);
 const ordinary=event({code:'Equal'});handlers.keydown(ordinary);assert(!ordinary.prevented);
 const chart={options:{},scrollWheelZoom:{enable(){}},getContainer:()=>({})};context.window.OfflineChart.smoothZoom(chart);assert.equal(chart.options.zoomSnap,.1);
});
