// Run only against an isolated server/data directory.
export async function tracksDisplay(page,base='http://127.0.0.1:8876'){
 const errors=[];page.on('pageerror',error=>errors.push(error.message));const assert=(ok,message)=>{if(!ok)throw Error(message);};
 await page.setViewportSize({width:1280,height:800});await page.goto(base);
 await page.waitForFunction(()=>document.querySelector('#works-dialog').open||!document.querySelector('#works-button').disabled);if(!await page.locator('#works-dialog').isVisible())await page.locator('#works-button').click();await page.locator('#works-dialog').waitFor({state:'visible'});
 await page.locator('#scenario-create').click();await page.locator('#scenario-name').fill('Треки '+Date.now());await page.locator('#scenario-create-save').click();await page.locator('#scenario-create-dialog').waitFor({state:'hidden'});await page.locator('#scenario-choose').click();await page.locator('#works-dialog').waitFor({state:'hidden'});
 await page.waitForFunction(()=>document.querySelector('#work-name').textContent&&!document.querySelector('[data-view=map]').disabled);if(await page.locator('#map-toolbar-actions').isHidden())await page.locator('#map-expand').click();await page.locator('#map-tool-settings').click();await page.locator('#settings-display-tab').click();
 assert(await page.locator('#settings-display').isVisible(),'Display tab missing');assert(await page.locator('#map-display-tab').count()===0,'Old manager tab remains');
 await page.locator('#settings-show-stations').check();await page.locator('#settings-show-baselines').check();await page.waitForFunction(()=>document.querySelectorAll('.rns-station').length===3&&document.querySelectorAll('.rns-baseline').length===2);
 for(const key of ['routes','points','stations','baselines','gnss-track','rns-track']){
  await page.locator('#settings-show-'+key).uncheck();assert(!await page.locator('#map-show-'+key).isChecked(),'Settings to widget sync: '+key);
  await page.locator('#settings-show-'+key).check();
 }
 await page.locator('#settings-show-stations').uncheck();assert(await page.locator('.rns-station').count()===0&&await page.locator('.rns-baseline').count()===2,'Station visibility not independent');
 await page.locator('#settings-show-baselines').uncheck();assert(await page.locator('.rns-baseline').count()===0,'Baselines remain');
 await page.locator('#map-coordinate-datum').selectOption('wgs84');await page.locator('#map-coordinate-format').selectOption('dms');await page.locator('#map-position-source').selectOption('rns');
 await page.locator('#settings-system-tab').click();assert(await page.locator('#settings-system').isVisible(),'System settings hidden');await page.locator('#settings-rns-tab').click();assert(await page.locator('#settings-rns').isVisible(),'RNS settings hidden');await page.locator('#settings-instruments-tab').click();assert(await page.locator('#settings-instruments').isVisible(),'Instruments hidden');
 await page.locator('#settings-dialog .close-dialog').click();await page.locator('.map-frame .map-display-menu summary').click();
 for(const key of ['routes','points','stations','baselines','gnss-track','rns-track']){
  await page.locator('#map-show-'+key).uncheck();assert(!await page.locator('#settings-show-'+key).isChecked(),'Widget to settings sync: '+key);await page.locator('#map-show-'+key).check();
 }
 await page.locator('.map-frame .map-display-menu summary').click();await page.locator('#map-tool-route').click();await page.locator('#map-tracks-tab').click();await page.locator('#track-create').click();
 assert(await page.locator('#path-position-source').count()===0,'Vessel source remains in track');await page.locator('#path-name').fill('Контрольный трек');await page.locator('#path-coordinate-datum').selectOption('wgs84');await page.locator('#track-table-format').selectOption('dd');await page.locator('#path-save').click();
 await page.waitForFunction(()=>document.querySelector('#path-title').textContent==='Параметры трека');await page.locator('[data-path-close]').first().click();
 await page.evaluate(()=>api('/api/live/start',{demo:true,tolerance:2}));await page.waitForFunction(()=>!document.querySelector('#map-scenario-record').disabled);await page.locator('#map-scenario-record').click();
 await page.waitForFunction(()=>document.querySelector('#map-scenario-record').getAttribute('aria-pressed')==='true');
 assert(await page.locator('#map-position-source').inputValue()==='rns','Track changed vessel source');
 await page.locator('#map-scenario-settings').click();await page.waitForFunction(()=>document.querySelectorAll('#track-data-body tr:not(.track-data-gap)').length>=2);
 assert(await page.locator('#path-form input:disabled,#path-form select:disabled').count()===0,'Track fields locked during recording');
 const before=await page.locator('#track-data-body tr:not(.track-data-gap)').first().locator('td').nth(3).innerText();
 await page.locator('#path-coordinate-datum').selectOption('sk42');await page.waitForFunction(old=>document.querySelector('#track-data-body tr:not(.track-data-gap) td:nth-child(4)')?.textContent!==old&&document.querySelector('#track-data-body tr:not(.track-data-gap)'),before);
 await page.waitForFunction(async()=>{const doc=await api('/api/map-workspace');return doc.paths[0].coordinate_datum==='sk42';});
 const sk42=await page.locator('#track-data-body tr:not(.track-data-gap)').first().locator('td').nth(3).innerText();assert(before!==sk42,'History did not convert');
 await page.locator('#track-table-format').selectOption('dms');await page.waitForFunction(()=>document.querySelector('#track-data-body tr:not(.track-data-gap)')?.children.length===19);
 await page.evaluate(()=>{window.trackLines=[];const polyline=L.polyline;L.polyline=(points,options)=>{if(options?.className?.includes('receiver-track'))window.trackLines.push({points,options});return polyline(points,options);};});
 await page.locator('#path-gnss-color').fill('#d04080');await page.locator('#path-gnss-color').dispatchEvent('change');await page.locator('#path-gnss-line').selectOption('dashed');await page.locator('#path-gnss-width').selectOption('5');
 await page.locator('#path-name').fill('Переименован');await page.locator('#path-name').press('Tab');await page.locator('#path-interval').selectOption('3');
 await page.waitForFunction(async()=>{const doc=await api('/api/map-workspace'),p=doc.paths[0];return p.name==='Переименован'&&p.styles.gnss.color==='#d04080'&&p.styles.gnss.line==='dashed'&&p.styles.gnss.width===5&&p.interval===3&&p.coordinate_format==='dms';});
 await page.waitForFunction(()=>window.trackLines.some(line=>line.options.color==='#d04080'&&line.options.weight===5&&line.options.dashArray==='8 6'&&line.points.length>=2));
 await page.locator('[data-path-close]').first().click();await page.locator('#map-scenario-pause').click();await page.waitForFunction(()=>document.querySelector('#map-scenario-pause').getAttribute('aria-pressed')==='true');await page.locator('#map-scenario-settings').click();
 assert(await page.locator('#path-form input:disabled,#path-form select:disabled').count()===0,'Paused fields locked');
 await page.route('**/api/track/settings',route=>route.fulfill({status:500,contentType:'application/json',body:'{"error":"Ошибка сохранения для проверки"}'}));await page.locator('#path-rns-width').selectOption('4');await page.waitForFunction(()=>document.querySelector('#path-error').textContent.includes('Ошибка сохранения'));
 assert(await page.locator('#path-properties').isVisible(),'Save failure closed editor');await page.unroute('**/api/track/settings');await page.locator('#path-save').click();await page.locator('#path-properties').waitFor({state:'hidden'});
 await page.locator('#map-scenario-stop').click();await page.waitForFunction(()=>document.querySelector('#map-scenario-stop').disabled);await page.locator('#map-scenario-settings').click();assert(await page.locator('#path-form input:disabled,#path-form select:disabled').count()===0,'Finished fields locked');
 await page.locator('#path-coordinate-datum').selectOption('wgs84');await page.locator('#track-table-format').selectOption('dd');await page.waitForFunction(()=>document.querySelector('#track-data-body tr:not(.track-data-gap)')?.children.length===11);
 await page.waitForFunction(()=>!document.querySelector('#path-save').disabled);await page.screenshot({path:'/tmp/calibration-track-parameters.png'});
 await page.locator('[data-path-close]').first().click();await page.locator('#track-export').click();
 await page.evaluate(()=>api('/api/live/stop',{}));await page.reload();await page.waitForFunction(()=>document.querySelector('#works-dialog').open||!document.querySelector('#works-button').disabled);if(!await page.locator('#works-dialog').isVisible())await page.locator('#works-button').click();await page.locator('#works-dialog').waitFor({state:'visible'});await page.locator('#scenario-choose').click();await page.locator('#works-dialog').waitFor({state:'hidden'});
 await page.waitForFunction(()=>document.querySelector('#work-name').textContent&&!document.querySelector('[data-view=map]').disabled);if(await page.locator('#map-toolbar-actions').isHidden())await page.locator('#map-expand').click();await page.locator('#map-scenario-settings').click();assert(await page.locator('#path-name').inputValue()==='Переименован','Track name lost');assert(await page.locator('#path-coordinate-datum').inputValue()==='wgs84'&&await page.locator('#track-table-format').inputValue()==='dd','Track coordinates lost');await page.locator('[data-path-close]').first().click();
 await page.locator('#map-tool-settings').click();await page.locator('#settings-display-tab').click();assert(await page.locator('#map-position-source').inputValue()==='rns','Vessel source lost');await page.screenshot({path:'/tmp/calibration-display-settings.png'});
 await page.setViewportSize({width:520,height:640});const box=await page.locator('#settings-dialog').boundingBox();assert(box.x>=0&&box.y>=0&&box.x+box.width<=520&&box.y+box.height<=640,'Settings outside narrow viewport');
 await page.locator('#map-coordinate-datum').focus();await page.keyboard.press('ArrowUp');await page.keyboard.press('Escape');
 assert(errors.length===0,errors.join('; '));return {recording:true,paused:true,finished:true,historyConversion:true,format:true,persistence:true,displaySync:true,stations:true,baselines:true,saveFailure:true,narrowViewport:true,errors};
}
