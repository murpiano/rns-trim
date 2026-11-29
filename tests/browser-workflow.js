import {openScenario} from './browser-scenarios.js';
// Runs only against an isolated server. No real COM ports or working data.
export async function workflowSmoke(page,base='http://127.0.0.1:8766'){
 const errors=[];page.on('pageerror',error=>errors.push(error.message));
 const name='Проверка цикла '+Date.now();
 await page.goto(base+'/?view=measurement');
 await openScenario(page,name);await page.evaluate(()=>api('/api/live/start',{demo:true,tolerance:2}));
 await page.locator('[data-view="measurement"]').click();await page.waitForFunction(()=>document.querySelector('#rns-lp1').textContent!=='—');
 await page.locator('#logger-point').fill('14');await page.locator('#logger-start').click();
 await page.waitForFunction(()=>Number(document.querySelector('#logger-count').textContent.split(' ')[0])>=2);
 await page.locator('#logger-pause').click();const paused=await page.locator('#logger-count').innerText();await page.waitForTimeout(1200);
 if(await page.locator('#logger-count').innerText()!==paused)throw Error('Запись не остановилась на паузе');
 await page.locator('#logger-pause').click();await page.waitForFunction(()=>Number(document.querySelector('#logger-count').textContent.split(' ')[0])>=3);
 await page.locator('#logger-stop').click();await page.locator('[data-view="analysis"]').click();
 await page.waitForFunction(()=>document.querySelectorAll('#analysis-body .reading-select').length>=3);
 await page.locator('#analysis-select-page').click();await page.locator('#analysis-calculate').click();
 await page.waitForFunction(()=>document.querySelector('#analysis-delay-rows').children.length===2);
 await page.locator('#analysis-cloud-tab').click();if(await page.locator('#analysis-cloud circle.sample-dot').count()<3)throw Error('Нет облака измерений');
 await page.locator('[data-view="corrections"]').click();await page.locator('input[name="grid-mode"][value="calculate"]').check();
 await page.waitForFunction(()=>Number(document.querySelector('#logger-count').textContent.split(' ')[0])>=2);
 await page.locator('input[name="grid-mode"][value="off"]').check();
 const result=await page.evaluate(async()=>{const grid=await fetch('/api/grid').then(r=>r.json()),files=await fetch('/api/recordings').then(r=>r.json());const csv=await fetch('/api/recording/download?id='+files.recordings.at(-1).id).then(r=>r.text());return {approved:grid.cells.filter(c=>c.approved).length,csv,phase:grid.phase.id};});
 if(!result.approved)throw Error('Квадрат не утверждён после завершения расчёта');
 if(!result.csv.includes('ГНСС широта СК-42')||!result.csv.includes('\n\n\n'))throw Error('Неверный формат CSV');
 await page.locator('input[name="grid-mode"][value="apply"]').check();
 const mode=await page.evaluate(async()=>{const r=await fetch('/api/grid').then(r=>r.json());return r.options.mode;});if(mode!=='apply')throw Error('Режим применения не включён');
 if(errors.length)throw Error(errors.join('\n'));
 return {work:name,approved:result.approved,phase:result.phase,mode,rows:await page.locator('#analysis-count').innerText()};
}
