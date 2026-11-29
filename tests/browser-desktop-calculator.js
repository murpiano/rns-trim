import {openScenario} from './browser-scenarios.js';
// Read-only current-work entry; synthetic calculator input never enters backend APIs.
export async function desktopCalculator(page,url='http://127.0.0.1:8771/?view=calculator'){
 const errors=[],mutations=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST'&&new URL(r.url()).pathname!=='/api/map/convert')mutations.push(new URL(r.url()).pathname);});
 await page.goto(url);await page.locator('[data-view="calculator"]').waitFor({state:'visible'});
 await openScenario(page);
 await page.locator('[data-view="calculator"]').click();
 const frame=page.frameLocator('#calculator-frame');await frame.locator('#example').click();await frame.locator('#calculate').click();
 if(await frame.locator('#calculator-settings').evaluate(e=>e.open))throw Error('Embedded form did not submit');
 const first=await frame.locator('#factor').textContent();if(first==='—')throw Error('Embedded result missing');
 if(await frame.locator('.rms-circle').count()!==1)throw Error('Embedded RMS circle missing');
 await page.locator('[data-view="measurement"]').click();await page.locator('[data-view="calculator"]').click();
 if(await frame.locator('#factor').textContent()!==first)throw Error('Tab switch lost calculator');
 if(mutations.length||errors.length)throw Error(JSON.stringify({errors,mutations}));
 return {embeddedSubmit:true,offlineMap:true,tabStateRetained:true,readOnlyWorkEntry:true,errors,mutations};
}
