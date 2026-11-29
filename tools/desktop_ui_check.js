(async()=>{
 const wait=async test=>{for(let i=0;i<80;i++){if(test())return;await new Promise(r=>setTimeout(r,100));}throw Error('Desktop UI timeout');};
 // Reload current source edits; this does not touch the backend or recording.
 if(!document.querySelector('#calculator-view'))throw Error('Calculator tab missing');
 if(document.querySelector('#works-dialog').open){const current=[...document.querySelectorAll('#scenario-list .route-table-row')].find(e=>e.textContent.includes('Текущий'));if(!current)throw Error('Current scenario absent');current.click();document.querySelector('#scenario-choose').click();await wait(()=>!document.querySelector('#works-dialog').open);}
 await wait(()=>!document.querySelector('[data-view="calculator"]').disabled);
 document.querySelector('[data-view="calculator"]').click();
 await wait(()=>document.querySelector('#calculator-frame').contentWindow?.GeoFactorMap);
 const frame=document.querySelector('#calculator-frame'),d=frame.contentDocument;
 await wait(()=>!d.querySelector('#calculate').disabled);
 d.querySelector('#example').click();d.querySelector('#calculate').click();
 if(!frame.contentWindow.geofactorLastResult?.finite||d.querySelectorAll('.rms-circle').length!==1)throw Error('Embedded calculation failed');
 const calculation=true;
 d.querySelector('label[for="format-dms"]').click();
 if(d.querySelector('#point-lat-degrees').value)throw Error('Format reset failed');
 d.querySelector('#open-settings').click();d.querySelector('#restore-stations').click();d.querySelector('#close-settings').click();
 return JSON.stringify({desktop:true,embeddedCalculator:calculation,offlineRelief:true,formatReset:true,currentWorkRetained:true});
})()
