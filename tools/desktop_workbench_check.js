(async()=>{
 const wait=async test=>{for(let i=0;i<150;i++){if(test())return;await new Promise(r=>setTimeout(r,100));}throw Error('Desktop initialization timeout');};
 await wait(()=>document.querySelector('#works-dialog').open||!document.querySelector('[data-view="measurement"]')?.disabled);
 if(document.querySelector('#works-dialog').open){const current=[...document.querySelectorAll('#scenario-list .route-table-row')].find(e=>e.textContent.includes('Текущий'));if(!current)throw Error('Current scenario absent');current.click();document.querySelector('#scenario-choose').click();await wait(()=>!document.querySelector('#works-dialog').open);}
 await wait(()=>!document.querySelector('[data-view="measurement"]')?.disabled);
 document.querySelector('[data-view="measurement"]').click();
 const measure=document.querySelector('#measurement-view'),panels=[...document.querySelectorAll('.receiver-readings,.receiver-cloud')];
 const checks={instrumentsFit:measure.scrollHeight<=measure.clientHeight,panelsFit:panels.every(e=>e.scrollHeight<=e.clientHeight+1&&e.scrollWidth<=e.clientWidth+1),recordingControls:!!document.querySelector('#logger-pause'),noRootScroll:document.documentElement.scrollHeight<=innerHeight};
 document.querySelector('[data-view="map"]').click();const view=document.querySelector('#map-view');checks.mapFits=view.scrollHeight<=view.clientHeight;document.querySelector('#map-collapse').click();checks.collapsed=!document.querySelector('#map-sidebar').getClientRects().length;document.querySelector('#map-expand').click();checks.expanded=!!document.querySelector('#map-sidebar').getClientRects().length;checks.noOldMapControls=!document.querySelector('#chart-file,#map-grid-visible');checks.routesReady=!!document.querySelector('#route-create')&&!document.querySelector('#route-create').disabled;
 if(!Object.values(checks).every(Boolean))throw Error(JSON.stringify(checks));return JSON.stringify(checks);
})()
