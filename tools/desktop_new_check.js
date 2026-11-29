(async()=>{
 const wait=async test=>{for(let i=0;i<100;i++){if(test())return;await new Promise(r=>setTimeout(r,100));}throw Error('Окно не загрузилось');};
 await wait(()=>document.querySelector('#works-dialog').open||!document.querySelector('[data-view="map"]').disabled);
 if(document.querySelector('#works-dialog').open){const current=[...document.querySelectorAll('#scenario-list .route-table-row')].find(e=>e.textContent.includes('Текущий'));if(!current)throw Error('Current scenario absent');current.click();document.querySelector('#scenario-choose').click();await wait(()=>!document.querySelector('#works-dialog').open);}
 await wait(()=>!document.querySelector('[data-view="map"]').disabled);
 const phase=await fetch('/api/workflow').then(r=>r.json());
 document.querySelector('[data-view="corrections"]').click();await wait(()=>document.querySelector('#corrections-map').getBoundingClientRect().width>300);
 const checks={delay1:phase.phases.at(-1).delay1,delay2:phase.phases.at(-1).delay2,correctionMap:document.querySelector('#corrections-map').getBoundingClientRect().width>300,correctionLayout:document.querySelector('#corrections-view').scrollHeight<=document.querySelector('#corrections-view').clientHeight,modeControls:document.querySelectorAll('input[name="grid-mode"]').length===3,displayMenu:!!document.querySelector('.corrections-map-frame .map-display-menu'),logFolder:!!document.querySelector('#choose-log-folder')};
 document.querySelector('[data-view="calculator"]').click();await wait(()=>document.querySelector('#calculator-frame').contentDocument?.querySelector('#use-current-position'));
 checks.currentFactor=!!document.querySelector('#calculator-frame').contentDocument.querySelector('#use-current-position');
 document.querySelector('[data-view="geodesic"]').click();await wait(()=>document.querySelector('#geodesic-frame').contentDocument?.querySelector('#use-current-position'));
 checks.currentGeodesic=!!document.querySelector('#geodesic-frame').contentDocument.querySelector('#use-current-position');
 if(checks.delay1!==8.4||checks.delay2!==9.8||Object.entries(checks).some(([key,value])=>!key.startsWith('delay')&&!value))throw Error(JSON.stringify(checks));
 return JSON.stringify(checks);
})()
