'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const context={window:{}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../web/chart-base.js'),'utf8'),context);
const viewport=context.window.OfflineChart.viewport;
const bounds=(west,south,east,north)=>({getWest:()=>west,getSouth:()=>south,getEast:()=>east,getNorth:()=>north});

test('chart viewport clips mainland and retains visible islands',()=>{
 const data={type:'FeatureCollection',features:[
  {geometry:{type:'MultiPolygon',coordinates:[[[[-10,-10],[10,-10],[10,10],[-10,10],[-10,-10]]],[[[3,3],[4,3],[4,4],[3,4],[3,3]]]]}},
  {geometry:{type:'Polygon',coordinates:[[[20,20],[21,20],[21,21],[20,21],[20,20]]]}}
 ]};
 const selected=viewport(data)(bounds(0,0,5,5));
 const polygons=selected.geometry.coordinates;
 assert.equal(polygons.length,2);
 for(const polygon of polygons)for(const ring of polygon)for(const [x,y] of ring){assert.ok(x>=0&&x<=5);assert.ok(y>=0&&y<=5);}
 assert.deepEqual(Array.from(polygons[0][0][0]),Array.from(polygons[0][0].at(-1)));
});

test('chart viewport repeats polygons across the date line',()=>{
 const data={type:'FeatureCollection',features:[{geometry:{type:'Polygon',coordinates:[[[ -180,0],[-178,0],[-178,2],[-180,2],[-180,0]]]}}]};
 const polygons=viewport(data)(bounds(179,0,183,2)).geometry.coordinates;
 assert.equal(polygons.length,1);
 assert.ok(polygons[0][0].some(([x])=>x===180));
});
