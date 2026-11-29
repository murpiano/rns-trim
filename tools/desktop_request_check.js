(async()=>{
 const wait=async test=>{for(let i=0;i<100;i++){if(test())return;await new Promise(r=>setTimeout(r,100));}throw Error('Desktop initialization timeout');};
 await wait(()=>document.querySelector('#works-dialog').open||!document.querySelector('[data-view="map"]').disabled);
 if(document.querySelector('#works-dialog').open){const current=[...document.querySelectorAll('#scenario-list .route-table-row')].find(e=>e.textContent.includes('Текущий'));if(!current)throw Error('Current scenario absent');current.click();document.querySelector('#scenario-choose').click();await wait(()=>!document.querySelector('#works-dialog').open);}
 await wait(()=>!document.querySelector('[data-view="map"]').disabled);
 const ports=[...document.querySelector('#gnss-port-input').options].map(x=>x.value);
 const checks={portSelect:document.querySelector('#gnss-port-input').tagName==='SELECT',com5:ports.includes('COM5'),gnssStreaming:Number(document.querySelector('#gnss-count').textContent.match(/\d+/)?.[0])>0,routeDelete:!!document.querySelector('#route-delete'),scenarioDelete:!!document.querySelector('#scenario-delete'),analysisPoints:!!document.querySelector('#analysis-points-filter')};
 document.querySelector('#map-collapse').click();checks.expandLeft=document.querySelector('#map-expand').getBoundingClientRect().left<40;document.querySelector('#map-expand').click();
 document.querySelector('#map-coordinate').click();const side=document.querySelector('#map-routes-panel');side.scrollTop=side.scrollHeight;checks.editorSaveVisible=document.querySelector('#waypoint-save').getBoundingClientRect().bottom<=innerHeight;document.querySelector('#waypoint-cancel').click();
 if(!Object.values(checks).every(Boolean))throw Error(JSON.stringify(checks));return JSON.stringify(checks);
})()
