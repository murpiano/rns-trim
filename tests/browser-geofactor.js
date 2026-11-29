// Portable file: point entry is permanent; station parameters are a modal.
export async function geofactorSmoke(page,url='file:///home/bvtrots/projects/calibration/dist/geofactor.html'){
 const errors=[],network=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
 await page.context().setOffline(true);
 try{
  await page.goto(url);await page.locator('#calculate').click();
  if(await page.locator('#point-lat-degrees').getAttribute('aria-invalid')!=='true')throw Error('Empty coordinate accepted');
  await page.locator('#example').click();await page.locator('#calculate').click();const first=await page.evaluate(()=>window.geofactorLastResult);
  if(!first?.finite||await page.locator('.baseline').count()!==2)throw Error('Calculation/map missing');
  await page.locator('#sigma').fill('0,2');if(await page.locator('#factor').textContent()!=='—')throw Error('Stale result');
  await page.locator('#calculate').click();if(Math.abs((await page.evaluate(()=>window.geofactorLastResult.rms))/first.rms-2)>1e-10)throw Error('Sigma scaling incorrect');
  await page.locator('#point-lat-minutes').fill('60');await page.locator('#calculate').click();
  if(!await page.locator('#point-lat-minutes').evaluate(e=>e===document.activeElement&&e.getAttribute('aria-invalid')==='true'))throw Error('Invalid minute/focus handling failed');
  await page.locator('#example').click();await page.locator('#point-lat-hemisphere').selectOption('S');await page.locator('#calculate').click();
  if((await page.evaluate(()=>window.geofactorLastResult.point.lat))>=0)throw Error('South hemisphere ignored');
  await page.locator('#open-settings').click();await page.locator('#station0-lat-degrees').fill('');await page.locator('#close-settings').click();
  await page.locator('#calculate').click();if(!await page.locator('#calculator-settings').evaluate(e=>e.open))throw Error('Hidden station error did not open settings');
  await page.locator('#restore-stations').click();await page.locator('#close-settings').click();await page.locator('#example').click();await page.locator('#calculate').click();
  const labels=await page.evaluate(()=>[...document.querySelectorAll('input,select')].every(e=>e.getAttribute('aria-label')||document.querySelector(`label[for="${e.id}"]`)));
  await page.setViewportSize({width:390,height:844});const narrow=await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
  if(!labels||!narrow||errors.length||network.length)throw Error(JSON.stringify({labels,narrow,errors,network}));
  return {offline:true,validation:true,stationErrorRecovery:true,uncertaintyScaling:true,hemispheres:true,labels,narrow,errors,network};
 }finally{await page.context().setOffline(false);}
}
