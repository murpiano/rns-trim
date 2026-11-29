(async()=>{
 const wait=async test=>{for(let i=0;i<150;i++){if(test())return;await new Promise(r=>setTimeout(r,100));}throw Error('Desktop initialization timeout');};
 await wait(()=>document.querySelector('#works-dialog').open||!document.querySelector('[data-view="geodesic"]')?.disabled);
 if(document.querySelector('#works-dialog').open){const current=[...document.querySelectorAll('#scenario-list .route-table-row')].find(e=>e.textContent.includes('Текущий'));if(!current)throw Error('Current scenario absent');current.click();document.querySelector('#scenario-choose').click();await wait(()=>!document.querySelector('#works-dialog').open);}
 await wait(()=>!document.querySelector('[data-view="geodesic"]')?.disabled);
 document.querySelector('[data-view="geodesic"]').click();const frame=document.querySelector('#geodesic-frame');await wait(()=>frame.contentDocument?.querySelector('#calculate')&&!frame.contentDocument.querySelector('#calculate').disabled);
 const d=frame.contentDocument;d.querySelector('#example').click();const r=frame.contentWindow.geodesicLastResult;
 const checks={newTab:document.querySelector('[data-view="geodesic"]').previousElementSibling.dataset.view==='calculator',calculated:r?.distance>24976&&r.distance<24977&&r.north>0&&r.east<0,twoMarkers:d.querySelectorAll('.task-marker').length===2,world:d.querySelectorAll('.leaflet-worldLand-pane img,.leaflet-worldLand-pane canvas').length>0,viewportFits:document.documentElement.scrollHeight<=innerHeight&&d.documentElement.scrollHeight<=frame.clientHeight,leftFits:d.querySelector('.result-panel').scrollHeight<=d.querySelector('.result-panel').clientHeight};
 if(!Object.values(checks).every(Boolean))throw Error(JSON.stringify(checks));return JSON.stringify(checks);
})()
