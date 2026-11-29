(async()=>{
 const wait=async test=>{for(let i=0;i<150;i++){if(test())return;await new Promise(r=>setTimeout(r,100));}throw Error('Desktop initialization timeout');};
 await wait(()=>document.querySelector('#works-dialog').open||!document.querySelector('[data-view="calculator"]').disabled);
 if(document.querySelector('#works-dialog').open){const current=[...document.querySelectorAll('#scenario-list .route-table-row')].find(e=>e.textContent.includes('Текущий'));if(!current)throw Error('Current scenario absent');current.click();document.querySelector('#scenario-choose').click();await wait(()=>!document.querySelector('#works-dialog').open);}
 await wait(()=>!document.querySelector('[data-view="calculator"]').disabled);
 document.querySelector('[data-view="calculator"]').click();const frame=document.querySelector('#calculator-frame');await wait(()=>frame.contentWindow?.GeoFactorMap&&!frame.contentDocument.querySelector('#calculate').disabled);
 const d=frame.contentDocument;d.querySelector('#example').click();d.querySelector('#calculate').click();
 const overlay=navigator.windowControlsOverlay,rect=document.querySelector('.app-header').getBoundingClientRect();
 return JSON.stringify({overlay:!!overlay?.visible,titlebarHeight:rect.height,brandInTitlebar:document.querySelector('.brand').getBoundingClientRect().top<32,rayCount:d.querySelectorAll('.station-ray').length,noMiddleLines:!d.querySelector('.lop1,.lop2'),worldRelief:d.querySelectorAll('.world-relief-raster').length===3,viewportFits:document.documentElement.scrollHeight<=innerHeight&&d.documentElement.scrollHeight<=frame.clientHeight});
})()
