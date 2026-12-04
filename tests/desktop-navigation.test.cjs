'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createGateway}=require('../desktop/gateway.cjs');
const listen=s=>new Promise(resolve=>s.listen(0,'127.0.0.1',resolve)),close=s=>new Promise(resolve=>s.close(resolve));
test('map document: file persistence, Russian text, revision and work boundaries without receiver restart',async()=>{
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'rns-map-')),work='a'.repeat(32);let gateway,backend,receivers=0;
 try{
  fs.mkdirSync(path.join(directory,'calibration'));fs.copyFileSync(path.join(__dirname,'../calibration/navworkspace.py'),path.join(directory,'calibration/navworkspace.py'));fs.mkdirSync(path.join(directory,'data/works',work),{recursive:true});
  backend=http.createServer((req,res)=>{if(req.url==='/api/works'){res.setHeader('Content-Type','application/json');res.end(JSON.stringify({current:{id:work}}));}else if(req.url==='/api/navigation'){res.setHeader('Content-Type','application/json');res.end(JSON.stringify({waypoints:[]}));}else{receivers++;res.writeHead(404);res.end();}});await listen(backend);
  gateway=createGateway(directory,`http://127.0.0.1:${backend.address().port}`,{python:process.env.PYTHON||(fs.existsSync(path.resolve(__dirname,'../.venv/bin/python'))?path.resolve(__dirname,'../.venv/bin/python'):'python3')});await listen(gateway);const base=`http://127.0.0.1:${gateway.address().port}`;
  const request=async(data,id=work)=>{const response=await fetch(base+'/api/map-workspace',{method:data?'POST':'GET',headers:{Origin:base,'X-Work-Id':id,'Content-Type':'application/json'},body:data?JSON.stringify(data):undefined});return {status:response.status,value:await response.json()};};
  const initial=await request();assert.equal(initial.status,200);const draft=initial.value;draft.routes.push({id:'route1',name:'Проверка маршрута',deleted:false});draft.points.push({id:'p1',route:'route1',name:'Точка 1',description:'Описание',lat:60,lon:30,symbol:'flag',order:1,deleted:false});
  assert.equal((await request(draft)).status,200);const saved=await request();assert.equal(saved.value.points[0].description,'Описание');assert.equal(saved.value.routes[0].name,'Проверка маршрута');assert.equal(saved.value.revision,1);
  assert.equal((await request(draft)).status,409);assert.equal((await request(undefined,'b'.repeat(32))).status,409);assert.equal(receivers,0);assert.ok(fs.existsSync(path.join(directory,'data/works',work,'navigation.json')));
 }finally{if(gateway)await close(gateway);if(backend)await close(backend);fs.rmSync(directory,{recursive:true,force:true});}
});
