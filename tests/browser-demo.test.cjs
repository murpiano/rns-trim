const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const GeoFactor=require('../geofactor/math.js');
const root=path.resolve(__dirname,'..');
const bundle=process.env.RNS_DEMO_DIR||path.join(root,'dist/browser-demo');
const fixture=path.join(bundle,'demo-data.json');

test('browser demo keeps replay, recording, analysis and map edits isolated', {skip:!fs.existsSync(fixture)}, async()=>{
  const text=fs.readFileSync(fixture,'utf8'),data=JSON.parse(text);
  for(const name of ['calculator.html','geodesic.html'])assert.match(fs.readFileSync(path.join(bundle,name),'utf8'),/parent.fetch/);
  assert.ok(text.length<10*1024*1024,'demo data stays below 10 MB');
  assert.doesNotMatch(text,/\/home\/|\/tmp\/|\/mnt\/|C:\\\\Users/);
  assert.equal(data.works.works.length,1);
  assert.equal(data.track.sk42.rows.length,361);
  assert.ok(data.recordings.recordings.every(r=>r.demo));
  assert.ok(data['grid/view'].cells.length>=3);
  assert.equal(data['grid/tables'].tables.length,1);
  let clock=0;
  const store=()=>({setItem(){},getItem(){return null;}});
  const context={URL,Response,structuredClone,crypto,console,performance:{now:()=>clock},
    location:{href:'https://example.test/rns-trim/',reload(){}},
    document:{currentScript:{src:'https://example.test/rns-trim/browser-demo.js'},documentElement:{lang:'en'},addEventListener(){}},
    localStorage:store(),sessionStorage:store(),GeoFactor,
    fetch:async()=>new Response(text)};
  context.window=context;
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(root,'web/browser-demo.js'),'utf8'),context);
  await context.BrowserDemo.ready;
  const request=async(p,body)=>{
    const response=await context.fetch('/api/'+p,body?{body:JSON.stringify(body)}:{});
    return {ok:response.ok,value:await response.json()};
  };

  const cell=data['grid/view'].cells[0];
  const preview=await request('grid/cell',{cell:cell.cell});
  assert.equal(preview.ok,true);
  assert.equal(preview.value.values.lp1,cell.values.lp1);
  const bounds=cell.bounds_sk42;
  const picked=await request('grid/cell',{lat:bounds.reduce((s,p)=>s+p[0],0)/bounds.length,lon:bounds.reduce((s,p)=>s+p[1],0)/bounds.length});
  assert.equal(picked.value.cell,cell.cell);
  let live=(await request('live')).value;
  assert.ok(live.running&&live.gnss.fix&&live.rns.reported_fix&&live.rns2.reported_fix);
  await request('logger/stop',{});
  const first=context.BrowserDemo.snapshot().index;
  await request('emulator/pause',{});clock+=120000;await request('live');
  assert.equal(context.BrowserDemo.snapshot().index,first);
  await request('emulator/resume',{});
  const record=(await request('logger/start',{name:'Test recording'})).value;
  clock+=5000;live=(await request('live')).value;
  assert.ok(live.logger.count>0);
  await request('logger/stop',{});
  const rows=(await request('track/rows?session='+record.id)).value.rows;
  assert.equal(rows.length,live.logger.count);
  const result=(await request('processing/track-analysis',{recording:record.id,gnss_datum:'wgs84',rns_datum:'wgs84'})).value;
  assert.equal(result.rows.length,rows.length);
  assert.equal(result.summary.delta1.count,rows.length);
  const second=(await request('logger/start',{name:'Second recording'})).value;
  assert.notEqual(record.id,second.id);
  assert.equal((await request('track/rows?session='+record.id)).value.rows.length,rows.length);
  const workspace=(await request('map-workspace')).value;
  workspace.points[0].name='Changed in browser';
  assert.ok((await request('map-workspace',workspace)).ok);
  assert.equal((await request('map-workspace')).value.points[0].name,'Changed in browser');
  assert.equal(data['map-workspace'].points[0].name,'Kattegat 01');
  assert.equal((await request('model',{model:{}})).ok,false);
  const original=data.track.sk42.rows[100],expected=data.track.wgs84.rows[100];
  const converted=context.BrowserDemo.convert({lat:original.gnss_lat,lon:original.gnss_lon});
  assert.ok(Math.abs(converted.lat-expected.gnss_lat)<1e-6);
  assert.ok(Math.abs(converted.lon-expected.gnss_lon)<1e-6);
  const inverse=context.BrowserDemo.convert(converted,true);
  assert.ok(Math.abs(inverse.lat-original.gnss_lat)<1e-8);
  assert.ok(Math.abs(inverse.lon-original.gnss_lon)<1e-8);
});
