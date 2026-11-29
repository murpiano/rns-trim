import {openScenario} from './browser-scenarios.js';
// Isolated synthetic stream; compact primary view and recording controls.
export async function denseInstruments(page,base='http://127.0.0.1:8766'){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));const assert=(ok,msg)=>{if(!ok)throw Error(msg);};
 await page.goto(base);await openScenario(page);await page.evaluate(()=>api('/api/live/start',{demo:true,tolerance:2})).catch(()=>{});await page.locator('[data-view="measurement"]').click();await page.waitForFunction(()=>document.querySelector('#rns-lp1').textContent!=='—');
 const sizes=[];for(const size of [{width:1280,height:590},{width:1366,height:768},{width:900,height:650}]){
  await page.setViewportSize(size);const check=await page.evaluate(()=>({root:document.documentElement.scrollHeight<=innerHeight,main:document.querySelector('#measurement-view').scrollHeight<=document.querySelector('#measurement-view').clientHeight,panels:[...document.querySelectorAll('.receiver-readings,.receiver-cloud')].every(e=>e.scrollHeight<=e.clientHeight+1&&e.scrollWidth<=e.clientWidth+1),last:document.querySelector('#vector-distance').getBoundingClientRect().bottom<innerHeight}));assert(Object.values(check).every(Boolean),JSON.stringify({size,check}));sizes.push(size);
 }
 await page.locator('#gnss-radar-scale').selectOption('5');await page.locator('#rns-radar-scale').selectOption('500');
 await page.locator('#logger-name').fill('Проверка компактного экрана');await page.locator('#logger-start').click();await page.waitForFunction(()=>document.querySelector('#logger-status').textContent.includes('Идёт'));await page.locator('#logger-pause').click();await page.waitForFunction(()=>document.querySelector('#logger-status').textContent.includes('паузе'));await page.locator('#logger-pause').click();await page.locator('#logger-stop').click();await page.waitForFunction(()=>document.querySelector('#logger-status').textContent.includes('остановлена'));
 await page.locator('[popovertarget="measurement-diagnostics"]').click();assert(await page.locator('#stream').isVisible(),'NMEA inaccessible');await page.keyboard.press('Escape');assert(!await page.locator('#stream').isVisible(),'NMEA did not close');
 await page.locator('[popovertarget="measurement-point"]').click();assert(await page.locator('#record-form').isVisible(),'Point recording inaccessible');await page.keyboard.press('Escape');
 await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Narrow overflow');assert(!errors.length,errors.join(';'));return {sizes,noScroll:true,recording:true,independentClouds:true,diagnostics:true,narrow:true,errors};
}
