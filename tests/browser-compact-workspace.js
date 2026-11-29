import {openScenario} from './browser-scenarios.js';
// Read-only workspace entry and synthetic calculator data only.
export async function compactWorkspace(page){
 const assert=(ok,message)=>{if(!ok)throw Error(message);},results=[];
 for(const size of [{width:1280,height:590},{width:1366,height:768},{width:900,height:650}]){
  await page.setViewportSize(size);await page.goto('http://127.0.0.1:8771/?view=calculator');
  await openScenario(page);
  await page.locator('[data-view="calculator"]').click();const f=page.frameLocator('#calculator-frame');
  await f.locator('label[for="format-dms"]').click();await f.locator('#open-settings').click();await f.locator('#restore-stations').click();await f.locator('#close-settings').click();await f.locator('#example').click();await f.locator('#calculate').click();
  const layout=await page.evaluate(()=>{
   const frame=document.querySelector('#calculator-frame'),d=frame.contentDocument,left=d.querySelector('.result-panel'),map=d.querySelector('#geometry'),last=d.querySelector('#position-rms');
   return {pageFits:document.documentElement.scrollHeight<=innerHeight,frameFits:d.documentElement.scrollHeight<=frame.clientHeight,leftFits:left.scrollHeight<=left.clientHeight,lastVisible:last.getBoundingClientRect().bottom<=frame.clientHeight,mapFills:map.getBoundingClientRect().height>=frame.clientHeight-4,pointVisible:d.querySelector('#point-lat-degrees').getBoundingClientRect().bottom<frame.clientHeight};
  });assert(Object.values(layout).every(Boolean),JSON.stringify({size,layout}));
  for(const view of ['map','measurement','analysis','corrections']){
   await page.locator(`[data-view="${view}"]`).click();assert(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight),'Document scroll in '+view);
   assert(await page.locator('#stream').isVisible()===false,'Raw NMEA unexpectedly visible');
  }
  await page.locator('[data-view="calculator"]').click();assert(await f.locator('#factor').textContent()!=='—','Tab switch lost result');results.push({size,...layout});
 }
 return results;
}
