import {openScenario} from './browser-scenarios.js';

// Run only against an isolated server with temporary scenario storage.
export async function drawingDeletion(page,base='http://127.0.0.1:18876'){
 await page.goto(base);await openScenario(page,'Удаление во время рисования');
 if(await page.locator('#map-toolbar-actions').isHidden())await page.locator('#map-expand').click();
 await page.locator('#map-tool-route').click();
 async function startRoute(name){await page.locator('#route-create').click();await page.locator('#route-name').fill(name);await page.locator('#route-draw').click();await page.locator('#route-finish').waitFor({state:'visible'});}
 async function openManager(){if(await page.locator('#map-toolbar-actions').isHidden())await page.locator('#map-expand').click();await page.locator('#map-tool-route').click();}
 async function assertStopped(){await page.waitForFunction(()=>document.querySelector('#route-finish').hidden&&!document.querySelector('#navigation-map').classList.contains('map-placing'));}
 await startRoute('Удаляемый маршрут');await openManager();await page.locator('#map-routes-tab').click();await page.locator('#route-list .route-table-row').first().click();await page.locator('#route-delete').click();await assertStopped();
 await startRoute('Маршрут с точкой');const box=await page.locator('#navigation-map').boundingBox();await page.mouse.click(box.x+box.width*.45,box.y+box.height*.55);await page.waitForTimeout(900);await openManager();await page.locator('#map-points-tab').click();await page.locator('#independent-point-list .point-manager-row').first().click();await page.locator('#points-delete').click();await assertStopped();
 return {route:true,point:true};
}
