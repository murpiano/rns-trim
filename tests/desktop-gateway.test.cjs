'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createGateway}=require('../desktop/gateway.cjs');
const listen=server=>new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const close=server=>new Promise(resolve=>server.close(resolve));
function request(port,route,options={}){return new Promise((resolve,reject)=>{const r=http.request({hostname:'127.0.0.1',port,path:route,method:options.method||'GET',headers:options.headers||{}},res=>{let body='';res.on('data',part=>body+=part);res.on('end',()=>resolve({status:res.statusCode,body,headers:res.headers}));});r.on('error',reject);r.end(options.body);});}
test('desktop gateway: local assets, calculator, streamed API and same-origin guard',async()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'rns-desktop-'));let gateway,upstream,received;
 try{
  fs.mkdirSync(path.join(root,'web'));fs.mkdirSync(path.join(root,'dist'));fs.writeFileSync(path.join(root,'web/index.html'),'main-app');fs.writeFileSync(path.join(root,'web/map-display.js'),'shared-map-display');fs.writeFileSync(path.join(root,'web/world-land-10m.geojson'),'{"type":"FeatureCollection"}');fs.writeFileSync(path.join(root,'web/baltic-coast-full.geojson'),'{"type":"FeatureCollection"}');fs.writeFileSync(path.join(root,'web/world-land-flat.png'),'raster');fs.writeFileSync(path.join(root,'dist/geofactor.html'),'calculator');fs.writeFileSync(path.join(root,'dist/geodesic.html'),'geodesic');
  upstream=http.createServer((req,res)=>{let body='';req.on('data',x=>body+=x);req.on('end',()=>{received={body,host:req.headers.host,origin:req.headers.origin,work:req.headers['x-work-id'],path:req.url};res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({ok:true}));});});await listen(upstream);
  gateway=createGateway(root,`http://127.0.0.1:${upstream.address().port}`,{pickLogFolder:async()=>path.join(root,'logs')});await listen(gateway);const port=gateway.address().port;
  assert.equal((await request(port,'/')).body,'main-app');assert.equal((await request(port,'/map-display.js')).body,'shared-map-display');for(const route of ['/world-land-10m.geojson','/baltic-coast-full.geojson']){const asset=await request(port,route);assert.equal(asset.status,200);assert.equal(JSON.parse(asset.body).type,'FeatureCollection');}const raster=await request(port,'/world-land-flat.png');assert.equal(raster.status,200);assert.equal(raster.headers['content-type'],'image/png');const calculator=await request(port,'/calculator?embedded=1');assert.equal(calculator.body,'calculator');assert.match(calculator.headers['content-security-policy'],/script-src 'self' 'unsafe-inline'/);
  const geodesic=await request(port,'/geodesic?embedded=1');assert.equal(geodesic.body,'geodesic');assert.match(geodesic.headers['content-security-policy'],/script-src 'self' 'unsafe-inline'/);
  assert.equal((await request(port,'/api/state',{headers:{Host:'attacker.invalid'}})).status,403);
  assert.equal((await request(port,'/api/action',{method:'POST',headers:{Origin:'https://attacker.invalid'},body:'{}'})).status,403);
  const result=await request(port,'/api/action?x=1',{method:'POST',headers:{Origin:`http://127.0.0.1:${port}`,'X-Work-Id':'synthetic-work','Content-Type':'application/json'},body:'{"signed":-1}'});
  const folder=await request(port,'/api/dialog/log-folder',{method:'POST',headers:{Origin:`http://127.0.0.1:${port}`},body:'{}'});assert.equal(JSON.parse(folder.body).folder,path.join(root,'logs'));
  assert.equal(result.status,200);assert.equal(received.body,'{"signed":-1}');assert.equal(received.origin,`http://127.0.0.1:${upstream.address().port}`);assert.equal(received.work,'synthetic-work');assert.equal(received.path,'/api/action?x=1');
  assert.equal((await request(port,'/../desktop/main.cjs')).status,404);
 }finally{if(gateway)await close(gateway);if(upstream)await close(upstream);fs.rmSync(root,{recursive:true,force:true});}
});

 test('desktop gateway serves every local entry-point stylesheet and script',async()=>{
 const root=path.resolve(__dirname,'..');
 const gateway=createGateway(root,'http://127.0.0.1:1');
 try{
  await listen(gateway);
  const html=fs.readFileSync(path.join(root,'web/index.html'),'utf8');
  const urls=[...html.matchAll(/(?:src|href)="(\/[^"?]+\.(?:js|css))"/g)].map(m=>m[1]);
  assert.ok(urls.length>10);
  for(const url of urls)assert.equal((await request(gateway.address().port,url)).status,200,url);
 }finally{await close(gateway);}
});
