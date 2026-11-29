import {openScenario} from './browser-scenarios.js';
// Executable by a Playwright runner: import { smoke } and pass a Page.
export async function smoke(page) {
  await page.goto('http://127.0.0.1:8766/?view=measurement');
  const workName='Проверка точек '+Date.now();
  await openScenario(page,workName);
  await page.getByRole('button',{name:'Приборы',exact:true}).click();
  await page.getByRole('button', {name:'Деморежим',exact:true}).click();
  await page.waitForFunction(() => document.querySelector('#rns-lp1').textContent !== '—');
  await page.locator('.legacy-point summary').click();
  await page.locator('#point-name').fill('Проверка интерфейса');
  await page.getByRole('button', {name:'Начать точку',exact:true}).click();
  await page.waitForFunction(() => document.querySelector('#record-button').textContent === 'Завершить точку' && Number(document.querySelector('#record-count').textContent)>=3);
  await page.getByRole('button', {name:'Завершить точку',exact:true}).click();
  await page.waitForFunction(() => document.querySelector('#record-button').textContent === 'Начать точку');
  await page.getByRole('button',{name:'Статистика и анализ',exact:true}).click();
  await page.getByRole('button', {name:/Точки и поправки/}).click();
  await page.getByRole('button', {name:'Проверка интерфейса',exact:true}).click();
  await page.locator('#point-dialog[open]').waitFor();
  await page.keyboard.press('Escape');
  await page.getByRole('button', {name:'Убрать точку Проверка интерфейса из расчёта',exact:true}).click();
  await page.getByRole('button', {name:'Вернуть точку',exact:true}).waitFor({state:'visible'});
  await page.getByRole('button', {name:'Вернуть точку',exact:true}).click();
  await page.getByRole('button', {name:'Проверка интерфейса',exact:true}).waitFor();
  await page.reload();
  await page.waitForFunction(()=>!document.querySelector('#works-button').disabled&&document.querySelector('#work-name').textContent);
  await page.getByRole('button',{name:'Статистика и анализ',exact:true}).click();
  await page.getByRole('button', {name:/Точки и поправки/}).click();
  await page.getByRole('button', {name:'Проверка интерфейса',exact:true}).waitFor();
}
