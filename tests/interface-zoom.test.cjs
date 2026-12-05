'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {createInterfaceZoom}=require('../desktop/interface-zoom.cjs');
test('each tab keeps its own UI scale across switching and restart',()=>{
 let saved,shown;const make=()=>createInterfaceZoom({read:()=>saved,write:value=>saved=value,apply:value=>shown=value});
 let zoom=make();zoom.activate('corrections');zoom.change('corrections','in');assert.equal(shown,1.1);zoom.activate('measurement');assert.equal(shown,1);zoom.change('measurement','out');assert.equal(shown,.9);zoom.activate('corrections');assert.equal(shown,1.1);zoom=make();zoom.activate('measurement');assert.equal(shown,.9);zoom.activate('corrections');assert.equal(shown,1.1);zoom.change('corrections','reset');assert.equal(shown,1);zoom.activate('measurement');assert.equal(shown,.9);
});
test('legacy global scale migrates to map only; invalid tabs and factors are rejected',()=>{
 let shown;const zoom=createInterfaceZoom({read:()=>1.4,write:()=>{},apply:v=>shown=v});zoom.activate('map');assert.equal(shown,1.4);zoom.activate('geodesic');assert.equal(shown,1);assert.equal(zoom.change('bad','in'),false);assert.equal(zoom.change('map','bad'),false);
});
