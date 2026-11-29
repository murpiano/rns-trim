'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),{spawnSync}=require('node:child_process');
const source=fs.readFileSync('web/map.js','utf8');
const start=source.indexOf(' function trackXlsXml('),end=source.indexOf(' async function exportTrack(',start);
const context={TRACK_PARTS:{dd:['°'],dm:['°','′'],dms:['°','′','″']},receiverName:role=>role==='rns'?'Первый':'Второй'};
vm.runInNewContext(source.slice(start,end)+';this.make=trackXlsXml;',context);
test('actual Excel export is importable for all coordinate formats',()=>{
 for(const mode of ['dd','dm','dms']){
  const coord=value=>mode==='dd'?[value]:mode==='dm'?[Math.trunc(value),Math.abs(value-Math.trunc(value))*60]:[Math.trunc(value),Math.trunc(Math.abs(value-Math.trunc(value))*60),(Math.abs(value-Math.trunc(value))*60%1)*60];
  const row=[1,'01.01.2026','12:34:56',...coord(10.5),...coord(20.25),101,202,...coord(10.51),...coord(20.26),303,404,...coord(10.52),...coord(20.27)];
  const xml=context.make('test',mode,[row],['Система координат: СК-42'],{system_name:'test'});
  const script='import base64,json,sys;from calibration.track_excel import parse_track;m,r=parse_track(base64.b64encode(sys.stdin.buffer.read()));print(json.dumps([m,r]))';
  const result=spawnSync('python3',['-c',script],{input:xml,encoding:'utf8'});assert.equal(result.status,0,result.stderr);
  const [meta,rows]=JSON.parse(result.stdout);assert.equal(meta.model.system_name,'test');assert.equal(rows.length,1);
  assert.ok(Math.abs(rows[0].gnss_lat-10.5)<1e-8);assert.ok(Math.abs(rows[0].rns2_lon-20.27)<1e-8);
  assert.equal(rows[0].rns2_lp2,404);
 }
});
