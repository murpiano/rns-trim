import {openScenario} from './browser-scenarios.js';
// Isolated browser check with deliberately different receiver/model positions.
export async function rnsSourcesSmoke(page,base='http://127.0.0.1:8767'){
  if(new URL(base).port!=='8767')throw Error('Isolated preview only');
  const receiver={lat:60.03,lon:27.06,raw_lat:60.03,raw_lon:27.06,input_datum:'sk42',crs:'EPSG:4284',map_position:{lat:59.0297,lon:27.058},cog:40,sog:0};
  const measured={rns_lat:60.05,rns_lon:27.08,corrected_lat:60.06,corrected_lon:27.09,map_position:{lat:60.0597,lon:27.088},gnss_lat:59.029,gnss_lon:26.054,source_time:'12:00:00',lp1:689.1,lp2:2655.5,receiver_separation:2500,correction_status:'Применена'};
  let snapshot={running:true,crs:'EPSG:4284',demo:false,gnss:{age:0,fix_age:0,fix:{lat:59.029,lon:26.054,raw_lat:60.0287,raw_lon:27.052,input_datum:'wgs84',map_position:{lat:60.0287,lon:27.052},time:'12:00:00'}},rns:{age:0,lp_age:0,lp1:689.1,lp2:2655.5,reported_fix:receiver},measurement:measured,last_pair:{position:{lat:60.05,lon:27.08}},positions:[],gnss_positions:[],events:[],logger:{status:'stopped'}};
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route(base+'/api/live',route=>route.fulfill({json:snapshot}));
  try{
    await page.goto(base+'/?view=measurement');await openScenario(page,'Источники РНС '+Date.now());
    await page.getByRole('button',{name:'Приборы',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#rns-receiver-lat').textContent!=='—');
    const read=await page.evaluate(()=>({receiver:document.querySelector('#rns-receiver-lat').textContent,expected:displayCoordinate(60.03,true),model:document.querySelector('#rns-lat').textContent,modelExpected:displayCoordinate(60.05,true),warning:document.querySelector('#rns-model-warning').textContent,collapsed:!document.querySelector('.model-coordinate-details').open}));
    if(read.receiver!==read.expected||read.model!==read.modelExpected||read.receiver===read.model||!read.collapsed||!read.warning.includes('не согласована'))throw Error('Receiver/model separation failed');
    await page.getByRole('button',{name:'Карта',exact:true}).click();await page.locator('#map-position-source').selectOption('rns');await page.waitForFunction(()=>document.querySelector('#map-status').textContent.includes('60.0300000'));
    if(!(await page.locator('#map-status').innerText()).includes('приёмник'))throw Error('Map source missing');
    await page.locator('#map-position-source').selectOption('rns-model');await page.waitForFunction(()=>document.querySelector('#map-status').textContent.includes('60.0600000'));
    snapshot={...snapshot,rns:{...snapshot.rns,reported_fix:null}};await page.locator('#map-position-source').selectOption('rns');await page.waitForFunction(()=>document.querySelector('#rns-receiver-lat').textContent==='—');
    if((await page.locator('#map-status').innerText()).includes('60.0600000'))throw Error('Model substituted for missing receiver');
    snapshot={...snapshot,rns:{...snapshot.rns,reported_fix:receiver},gnss:{age:0,fix_age:0,fix:null}};await page.locator('#map-position-source').selectOption('auto');await page.waitForFunction(()=>document.querySelector('#map-status').textContent.includes('60.0300000'));
    if(errors.length)throw Error(errors.join('\n'));
    return {receiverMatchesNmea:true,modelSeparate:true,missingReceiverNotReplaced:true,mapSourcesSelectable:true,autoUsesReceiver:true,errors};
  }finally{await page.unroute(base+'/api/live');}
}
