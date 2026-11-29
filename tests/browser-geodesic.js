import {openScenario} from './browser-scenarios.js';
export async function geodesicTask(page){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const assert=(ok,msg)=>{if(!ok)throw Error(msg);};
 await page.setViewportSize({width:1280,height:650});await page.goto('http://127.0.0.1:8771/?desktop=1&view=geodesic');
 await openScenario(page);await page.locator('[data-view="geodesic"]').click();
 const f=page.frameLocator('#geodesic-frame');await f.locator('#example').click();
 const initial=await f.locator('body').evaluate(()=>window.geodesicLastResult);assert(initial.distance>24976&&initial.distance<24977&&initial.north>0&&initial.east<0,'Inverse values/signs');
 assert(await f.locator('.task-marker').count()===2,'Two markers missing');
 await f.locator('#swap').click();const swapped=await f.locator('body').evaluate(()=>window.geodesicLastResult);assert(Math.abs(swapped.distance-initial.distance)<1e-7&&swapped.north<0&&swapped.east>0,'Swap');
 for(const mode of ['dms','dd','dm']){
  await f.locator(`label[for="format-${mode}"]`).click();assert(await f.locator('.position-editor input').evaluateAll(es=>es.every(e=>e.value==='')),'Format reset');
  assert(await f.locator('.task-marker').count()===0&&!await f.locator('body').evaluate(()=>window.geodesicLastResult),'Stale geometry/result');await f.locator('#example').click();
 }
 for(const size of [{width:1280,height:590},{width:900,height:650}]){
  await page.setViewportSize(size);const layout=await f.locator('body').evaluate(()=>({root:document.documentElement.scrollHeight<=innerHeight+1,left:document.querySelector('.result-panel').scrollHeight<=document.querySelector('.result-panel').clientHeight+1,map:document.querySelector('#geometry').getBoundingClientRect().height>=innerHeight-3}));assert(layout.root&&layout.left&&layout.map,'Compact viewport '+JSON.stringify(layout));
 }
 // Record public Leaflet zoom calls to prove interpolation and cursor anchoring.
 await f.locator('body').evaluate(()=>{window.zoomSamples=[];const original=L.Map.prototype.setZoomAround;L.Map.prototype.setZoomAround=function(p,z,o){const before=this.containerPointToLatLng(p);const r=original.call(this,p,z,o),after=this.containerPointToLatLng(p);window.zoomSamples.push({z,error:Math.hypot(before.lat-after.lat,before.lng-after.lng)});return r;};});
 const box=await f.locator('#geometry').boundingBox();await page.mouse.move(box.x+box.width*.6,box.y+box.height*.5);await page.mouse.wheel(0,-120);await page.waitForTimeout(800);
 const samples=await f.locator('body').evaluate(()=>window.zoomSamples);assert(samples.length>3&&samples.every(s=>s.error<.005),'Smooth anchored zoom '+JSON.stringify(samples));
 await page.locator('[data-view="calculator"]').click();const c=page.frameLocator('#calculator-frame');await c.locator('#example').click();await c.locator('#calculate').click();
 const factor=await c.locator('body').evaluate(()=>window.geofactorLastResult?.factor);assert(Number.isFinite(factor),'Factor calculation');
 const pointValue=await c.locator('#point-lat-degrees').inputValue();await c.locator('#open-settings').click();
 for(const mode of ['dms','dd','dm']){
  await c.locator(`label[for="station-format-${mode}"]`).click();assert(await c.locator('#station-editors input').evaluateAll(es=>es.every(e=>e.value==='')),'Stations reset');assert(await c.locator('#point-lat-degrees').inputValue()===pointValue,'Station format cleared point');
  await c.locator('#restore-stations').click();await c.locator('#close-settings').click();await c.locator('#calculate').click();
  const value=await c.locator('body').evaluate(()=>window.geofactorLastResult?.factor);assert(Math.abs(value-factor)<1e-10,'Station format calculation');await c.locator('#open-settings').click();
 }
 await c.locator('#close-settings').click();const stationValue=await c.locator('#station0-lat-degrees').inputValue();await c.locator('label[for="format-dd"]').click();assert(await c.locator('#station0-lat-degrees').inputValue()===stationValue,'Point format cleared stations');
 await page.locator('[data-view="geodesic"]').click();assert(await f.locator('body').evaluate(()=>!!window.geodesicLastResult),'Tab state lost');
 assert(!errors.length,errors.join(';'));return {inverse:true,swap:true,coordinateFormats:3,independentStationFormats:true,viewportFits:true,smoothZoomFrames:samples.length,tabStateRetained:true,errors};
}
