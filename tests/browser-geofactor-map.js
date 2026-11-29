export async function geofactorMap(page){
 const errors=[],network=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
 const assert=(ok,msg)=>{if(!ok)throw Error(msg);};await page.context().setOffline(true);
 try{
  await page.setViewportSize({width:1280,height:650});await page.goto('file:///home/bvtrots/projects/calibration/dist/geofactor.html');
  await page.locator('#example').click();await page.locator('#calculate').click();
  assert(await page.locator('.baseline').count()===2&&await page.locator('.station-ray').count()===3&&await page.locator('.angle-arc').count()===2,'Geometry incomplete');
  assert(await page.locator('.rms-circle').count()===1&&await page.locator('.leaflet-worldLand-pane canvas').count()>0,'Map layers missing');
  await page.locator('#focus-point').click();const box=await page.locator('.rms-circle').boundingBox();assert(box.width>30&&box.height>30,'RMS focus failed');
  await page.locator('#fit-map').click();const before=await page.locator('.leaflet-control-scale-line').textContent();await page.locator('#geometry').hover();await page.mouse.wheel(0,-500);await page.waitForTimeout(450);
  assert(await page.locator('.leaflet-control-scale-line').textContent()!==before,'Wheel zoom failed');
  await page.locator('#world-map').click();assert(await page.locator('.leaflet-worldLand-pane canvas').count()>0,'World chart missing');
  await page.locator('#open-settings').click();assert(await page.locator('#station0-lat-degrees').evaluate(e=>e===document.activeElement),'Station focus failed');
  await page.keyboard.press('Escape');assert(await page.locator('#open-settings').evaluate(e=>e===document.activeElement),'Focus not restored');
  await page.locator('#point-lat-degrees').fill('61');assert(await page.locator('.rms-circle').count()===0,'Stale RMS geometry');
  await page.locator('#example').click();await page.locator('#calculate').click();
  for(const width of [390,320]){await page.setViewportSize({width,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Narrow overflow');}
  assert(!errors.length&&!network.length,JSON.stringify({errors,network}));return {offline:true,geometry:true,rms:true,wheel:true,focus:true,narrow:true,errors,network};
 }finally{await page.context().setOffline(false);}
}
