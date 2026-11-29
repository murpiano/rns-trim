import {openScenario} from './browser-scenarios.js';
// Main chart uses detailed Baltic coastline; calculators share the same chart.
export async function worldChart(page){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.setViewportSize({width:1280,height:650});
 await page.goto('http://127.0.0.1:8771/?desktop=1&view=map');await openScenario(page);
 await page.locator('#navigation-map .leaflet-highCoast-pane canvas').waitFor({state:'attached'});
 const primary=await page.locator('#navigation-map').evaluate(e=>({highCoast:e.querySelectorAll('.leaflet-highCoast-pane canvas').length>0,relief:e.querySelectorAll('.world-relief-raster,.relief-raster').length}));
 await page.locator('[data-view="calculator"]').click();const f=page.frameLocator('#calculator-frame');await f.locator('#world-map').click();
 const factor=await f.locator('#geometry').evaluate(e=>({world:e.querySelectorAll('.leaflet-worldLand-pane img,.leaflet-worldLand-pane canvas').length>0}));
 if(!primary.highCoast||primary.relief||!factor.world||errors.length)throw Error(JSON.stringify({primary,factor,errors}));
 return {mainDetailedCoast:true,mainWithoutRelief:true,calculatorOverview:true,errors};
}
