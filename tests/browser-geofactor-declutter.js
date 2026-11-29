export async function geofactorDeclutter(page){
 await page.setViewportSize({width:1280,height:650});await page.goto('file:///home/bvtrots/projects/calibration/dist/geofactor.html');
 await page.locator('#example').click();await page.locator('#calculate').click();
 const check=await page.evaluate(()=>({
  noAuxiliaryLines:document.querySelectorAll('.lop1,.lop2').length===0,stationRays:document.querySelectorAll('.station-ray').length===3,
  noMapCaptions:document.querySelectorAll('.leaflet-control-attribution,.diagram-legend').length===0,
  angles:[...document.querySelectorAll('.angle-list dt')].map(e=>e.textContent).join('|')==='α₁|α₂|γ',
  example:window.geofactorLastResult?.point.lat===window.GeoFactorExample.lat&&window.geofactorLastResult?.point.lon===window.GeoFactorExample.lon,
  bases:document.querySelectorAll('.baseline').length===2,
  circle:document.querySelectorAll('.rms-circle').length===1
 }));if(!Object.values(check).every(Boolean))throw Error(JSON.stringify(check));
 await page.locator('#open-settings').click();const editor=await page.locator('#station0-lat-degrees').evaluate(e=>({height:e.getBoundingClientRect().height,font:parseFloat(getComputedStyle(e).fontSize)}));
 if(editor.height>30||editor.font>12)throw Error('Station settings not compact');
 await page.locator('#close-settings').click();
 return {...check,compactSettings:true};
}
