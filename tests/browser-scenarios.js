// Isolated server with an empty data folder only. Never runs against real scenarios.
export async function openScenario(page,name=''){
 // Pass the start window: open the named scenario, else the current or first one, else a new one.
 const dialog=page.locator('#works-dialog');await dialog.waitFor({state:'visible'});
 const rows=page.locator('#scenario-list .route-table-row'),named=name?rows.filter({hasText:name}):rows.filter({hasText:'Текущий'});
 let row=await named.count()?named.first():!name&&await rows.count()?rows.first():null;
 if(!row){await page.locator('#scenario-create').click();await page.locator('#scenario-name').fill(name||'Проверка интерфейса');await page.locator('#scenario-create-save').click();await page.locator('#scenario-create-dialog').waitFor({state:'hidden'});row=page.locator('#scenario-list .route-table-row.active');}
 await row.click();await page.locator('#scenario-choose').click();await dialog.waitFor({state:'hidden'});
 await page.waitForFunction(()=>document.querySelector('#work-name').textContent&&!document.querySelector('[data-view="map"]').disabled);
}
export async function scenarios(page,base='http://127.0.0.1:8766'){
 const errors=[];page.on('pageerror',error=>errors.push(error.message));const assert=(ok,message)=>{if(!ok)throw Error(message);};
 const rows=page.locator('#scenario-list .route-table-row'),names=()=>page.locator('#scenario-list .route-name-cell').allInnerTexts(),status=page.locator('#works-error');
 const enabled=async()=>Object.fromEntries(await Promise.all(['choose','exit','create','duplicate','delete','import','export','show-deleted'].map(async id=>[id,await page.locator('#scenario-'+id).isEnabled()])));
 const create=async name=>{await page.locator('#scenario-create').click();await page.locator('#scenario-name').fill(name);await page.locator('#scenario-create-save').click();};
 const good=async()=>status.evaluate(node=>node.classList.contains('success'));
 await page.setViewportSize({width:1280,height:720});await page.goto(base);await page.locator('#works-dialog').waitFor({state:'visible'});
 // Start: nothing is open, so the window cannot be dismissed and nothing can be launched.
 assert(await rows.count()===0,'An empty data folder must have no default scenario');
 assert(await page.locator('#works-close').isHidden(),'Start window must have no close button');
 for(let i=0;i<3;i++)await page.keyboard.press('Escape');await page.waitForTimeout(200);
 assert(await page.locator('#works-dialog').isVisible(),'Escape must not dismiss the start window');
 const first=await enabled();assert(!first.choose&&!first.duplicate&&!first.delete&&!first.export&&first.exit&&first.create&&first.import&&first['show-deleted'],'Initial button state');
 const refused=await page.evaluate(async()=>{const r=await fetch('/api/live/start',{method:'POST',headers:{'Content-Type':'application/json'},body:'{"demo":true}'});return [r.status,(await r.json()).error];});
 assert(refused[0]===400&&refused[1]==='Сначала выберите сценарий.','Reception must wait for a scenario');
 const labels=await page.locator('#works-dialog input:not([type=file]),#works-dialog select').count();assert(labels===0,'Start window must have no work parameters');
 // Create.
 await create('   ');assert((await page.locator('#scenario-create-error').innerText())==='Введите название сценария.','Empty name');await page.keyboard.press('Escape');await page.locator('#scenario-create-dialog').waitFor({state:'hidden'});
 await create('Рейс А');await page.locator('#scenario-create-dialog').waitFor({state:'hidden'});
 assert(await rows.count()===1&&await page.locator('#scenario-list .active .route-name-cell').innerText()==='Рейс А'&&await good(),'Created scenario must be selected');
 assert(await page.locator('#works-dialog').isVisible(),'Creating must not open the scenario');
 await create('рейс а');await page.waitForFunction(()=>document.querySelector('#scenario-create-error').textContent.includes('уже существует'));await page.locator('#scenario-create-cancel').click();
 await create('Рейс Б');await page.locator('#scenario-create-dialog').waitFor({state:'hidden'});
 await create('Рейс В');await page.locator('#scenario-create-dialog').waitFor({state:'hidden'});
 assert((await names()).join()==='Рейс А,Рейс Б,Рейс В','Creation order');
 // Order by pointer and by keyboard; numbers follow the position.
 await rows.nth(2).locator('.route-manager-handle').dragTo(rows.nth(0),{targetPosition:{x:120,y:4}});
 await page.waitForFunction(()=>[...document.querySelectorAll('#scenario-list .route-name-cell')].map(n=>n.textContent).join()==='Рейс В,Рейс А,Рейс Б');
 await page.waitForFunction(()=>[...document.querySelectorAll('#scenario-list .route-table-row>span:nth-child(2)')].map(n=>n.textContent).join()==='1,2,3');
 await rows.nth(0).focus();await page.keyboard.press('Alt+ArrowDown');
 await page.waitForFunction(()=>[...document.querySelectorAll('#scenario-list .route-name-cell')].map(n=>n.textContent).join()==='Рейс А,Рейс В,Рейс Б');
 assert(await page.evaluate(()=>document.activeElement.querySelector('.route-name-cell')?.textContent)==='Рейс В','Keyboard move must keep focus');
 await page.reload();await page.locator('#works-dialog').waitFor({state:'visible'});assert((await names()).join()==='Рейс А,Рейс В,Рейс Б','Order must be saved');
 // Duplicate, export, import.
 await rows.nth(0).click();await page.locator('#scenario-duplicate').click();await page.waitForFunction(()=>document.querySelectorAll('#scenario-list .route-table-row').length===4);
 assert((await names())[3]==='Рейс А копия'&&await page.locator('#scenario-list .active .route-name-cell').innerText()==='Рейс А копия','Duplicate name and selection');
 await rows.nth(0).click();const [download]=await Promise.all([page.waitForEvent('download'),page.locator('#scenario-export').click()]);
 assert(download.suggestedFilename()==='Рейс А.zip','Export file name');const file=await download.path();
 const bytes=(await import('node:fs')).readFileSync(file);
 await page.locator('#scenario-import-file').setInputFiles({name:'любое имя.zip',mimeType:'application/zip',buffer:bytes});await page.waitForFunction(()=>document.querySelectorAll('#scenario-list .route-table-row').length===5);
 assert((await names())[4]==='Рейс А 2'&&await good(),'Imported name');
 await page.locator('#scenario-import-file').setInputFiles({name:'битый.zip',mimeType:'application/zip',buffer:Buffer.from('not a zip')});await page.waitForFunction(()=>document.querySelector('#works-error').textContent.includes('повреждён'));
 assert(!await good()&&await rows.count()===5,'A broken file must be refused');
 // Delete, deleted list, restore.
 for(const name of ['Рейс А копия','Рейс А 2']){await rows.filter({hasText:name}).click();await page.locator('#scenario-delete').click();await page.locator('#map-confirmation [data-answer=yes]').click();await page.waitForFunction(value=>![...document.querySelectorAll('#scenario-list .route-name-cell')].some(n=>n.textContent===value),name);await page.waitForTimeout(1100);}
 assert(!(await enabled()).choose,'Deleting must clear the selection');
 await rows.nth(1).click();await page.locator('#scenario-delete').click();await page.locator('#map-confirmation [data-answer=no]').click();assert(await rows.count()===3,'Cancelled deletion');
 await page.locator('#scenario-show-deleted').click();await page.locator('#scenario-deleted-dialog').waitFor({state:'visible'});
 const deleted=page.locator('#scenario-deleted-list .route-table-row');
 assert((await page.locator('#scenario-deleted-list .route-name-cell').allInnerTexts()).join()==='Рейс А 2,Рейс А копия','Deleted list must start with the latest');
 assert(await deleted.first().locator('span').count()===2&&await page.locator('#scenario-restore').isDisabled(),'Deleted list columns');
 await deleted.nth(1).click();await page.locator('#scenario-restore').click();await page.waitForFunction(()=>document.querySelectorAll('#scenario-deleted-list .route-table-row').length===1);
 await page.locator('#scenario-deleted-close').click();await page.locator('#scenario-deleted-dialog').waitFor({state:'hidden'});
 assert((await names()).at(-1)==='Рейс А копия','Restored scenario must return to the list');
 // Choose; a reload of the same window continues, the header reopens the window.
 await rows.nth(0).dblclick();await page.locator('#works-dialog').waitFor({state:'hidden'});await page.waitForFunction(()=>document.querySelector('#work-name').textContent==='Рейс А');
 await page.reload();await page.waitForFunction(()=>document.querySelector('#work-name').textContent==='Рейс А');assert(await page.locator('#works-dialog').isHidden(),'Reload must continue the same scenario');
 await page.waitForFunction(()=>!document.querySelector('#works-button').disabled);await page.locator('#works-button').click();await page.locator('#works-dialog').waitFor({state:'visible'});
 assert(await page.locator('#works-close').isVisible()&&await page.locator('#scenario-list .active .route-name-cell').innerText()==='Рейс А','Reopened window');
 await page.keyboard.press('Escape');await page.locator('#works-dialog').waitFor({state:'hidden'});
 await page.locator('#works-button').click();await rows.filter({hasText:'Рейс Б'}).click();await page.locator('#scenario-choose').click();await page.locator('#works-dialog').waitFor({state:'hidden'});await page.waitForFunction(()=>document.querySelector('#work-name').textContent==='Рейс Б');
 await page.locator('#works-button').click();await page.locator('#works-dialog').waitFor({state:'visible'});const states=Object.fromEntries(await rows.evaluateAll(list=>list.map(row=>[row.querySelector('.route-name-cell').textContent,row.lastElementChild.textContent])));
 assert(states['Рейс Б']==='Текущий'&&states['Рейс А']==='Недавний'&&states['Рейс В']==='','State column '+JSON.stringify(states));
 // Deleting the open scenario returns to the mandatory choice.
 await page.locator('#scenario-delete').click();await page.locator('#map-confirmation [data-answer=yes]').click();await page.waitForFunction(()=>document.querySelector('#works-close').hidden);
 for(let i=0;i<3;i++)await page.keyboard.press('Escape');await page.waitForTimeout(200);assert(await page.locator('#works-dialog').isVisible(),'A scenario must be chosen again');
 await rows.filter({hasText:'Рейс В'}).click();await page.locator('#scenario-choose').click();await page.locator('#works-dialog').waitFor({state:'hidden'});await page.waitForFunction(()=>document.querySelector('#work-name').textContent==='Рейс В');
 // A recording blocks switching and deleting; the reason is shown in the window.
 await page.evaluate(()=>api('/api/live/start',{demo:true,tolerance:2}));await page.locator('[data-view="measurement"]').click();await page.waitForFunction(()=>document.querySelector('#rns-lp1').textContent!=='—');
 await page.locator('#logger-start').click();await page.waitForFunction(()=>document.querySelector('#works-button').disabled);
 const blocked=await page.evaluate(async()=>{const call=async(path,id)=>{const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});return [r.status,(await r.json()).error];},list=await (await fetch('/api/works')).json();return [await call('/api/works/open',list.works[0].id),await call('/api/works/archive',list.current.id)];});
 assert(blocked.every(([code,text])=>code===400&&text.startsWith('Остановите запись')),'Recording must block '+JSON.stringify(blocked));
 await page.locator('#logger-stop').click();await page.waitForFunction(()=>!document.querySelector('#works-button').disabled);
 assert(!errors.length,errors.join('\n'));return {result:'PASS',names:await names()};
}
