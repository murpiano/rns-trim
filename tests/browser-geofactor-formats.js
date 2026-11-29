export async function geofactorFormats(page){
 const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto('file:///home/bvtrots/projects/calibration/dist/geofactor.html');
 const assert=(ok,msg)=>{if(!ok)throw Error(msg);};let expected;
 async function restore(){await page.locator('#open-settings').click();await page.locator('#restore-stations').click();await page.locator('#close-settings').click();}
 await page.locator('#point-lat-degrees').fill('invalid');
 for(const mode of ['dms','dd','dm']){
  await page.locator(`label[for="format-${mode}"]`).click();assert(await page.locator('#format-'+mode).isChecked(),'Format did not switch');
  assert(await page.locator('#point-editor input').evaluateAll(es=>es.every(e=>!e.value)),'Coordinates not reset');
  await restore();await page.locator('#example').click();await page.locator('#calculate').click();
  const r=await page.evaluate(()=>window.geofactorLastResult);if(expected===undefined)expected=r?.factor;assert(r?.finite&&Math.abs(r.factor-expected)<1e-10,'Format result incorrect');
 }
 await page.locator('#point-lat-minutes').fill('60');await page.locator('#calculate').click();await page.locator('label[for="format-dms"]').click();
 assert(!await page.locator('#point-lat-degrees').inputValue()&&!await page.locator('#form-error').textContent(),'Invalid values/error survived reset');
 await restore();for(const [axis,d,m,s] of [['lat','59','1','44,4'],['lon','26','3','16,14']])for(const [part,value] of [['degrees',d],['minutes',m],['seconds',s]])await page.locator(`#point-${axis}-${part}`).fill(value);
 await page.locator('#calculate').click();assert(Math.abs((await page.evaluate(()=>window.geofactorLastResult.point.lat))-59.029)<1e-12,'DMS manual input incorrect');
 assert(!errors.length,errors.join(';'));return {formats:3,reset:true,invalidInputReset:true,manualDms:true,errors};
}
