'use strict';
const http=require('node:http'),fs=require('node:fs'),path=require('node:path');
const assets={'/app-logo.png':['web/app-logo.png','image/png'],'/content-layout.js':['web/content-layout.js','text/javascript'],'/content-layout.css':['web/content-layout.css','text/css'],'/preferences.css':['web/preferences.css','text/css'],'/preferences.js':['web/preferences.js','text/javascript'],'/authorship.css':['web/authorship.css','text/css'],'/authorship.js':['web/authorship.js','text/javascript'],'/chart-labels.js':['web/chart-labels.js','text/javascript'],'/processing.css':['web/processing.css','text/css'],'/processing-core.js':['web/processing-core.js','text/javascript'],'/processing-plot.js':['web/processing-plot.js','text/javascript'],'/processing.js':['web/processing.js','text/javascript'],'/geodesic':['dist/geodesic.html','text/html; charset=utf-8'],'/chart-base.js':['web/chart-base.js','text/javascript'],'/world-land.geojson':['web/world-land.geojson','application/geo+json'],'/world-land-flat.png':['web/world-land-flat.png','image/png'],'/world-land-10m.geojson':['web/world-land-10m.geojson','application/geo+json'],'/baltic-coast-full.geojson':['web/baltic-coast-full.geojson','application/geo+json'],'/world-relief.png':['web/world-relief.png','image/png'],'/baltic-relief.png':['web/baltic-relief.png','image/png'],'/':['web/index.html','text/html; charset=utf-8'],'/app.js':['web/app.js','text/javascript'],'/style.css':['web/style.css','text/css'],'/map-controls.css':['web/map-controls.css','text/css'],'/map-display.js':['web/map-display.js','text/javascript'],'/map.js':['web/map.js','text/javascript'],'/corrections-map.js':['web/corrections-map.js','text/javascript'],'/workflow.js':['web/workflow.js','text/javascript'],'/scenarios.js':['web/scenarios.js','text/javascript'],'/emulator.js':['web/emulator.js','text/javascript'],'/baltic.geojson':['web/baltic.geojson','application/geo+json'],'/leaflet.js':['vendor/leaflet/leaflet.js','text/javascript'],'/leaflet.css':['vendor/leaflet/leaflet.css','text/css'],'/calculator':['dist/geofactor.html','text/html; charset=utf-8']};
function createGateway(root,backend,options={}){
  const upstream=new URL(backend);
  if(upstream.hostname!=='127.0.0.1'||upstream.protocol!=='http:')throw Error('Backend must be loopback HTTP');
  return http.createServer((req,res)=>{
    const host=req.headers.host,port=res.socket.localPort;
    if(![`127.0.0.1:${port}`,`localhost:${port}`].includes(host)){res.writeHead(403);res.end();return;}
    const url=new URL(req.url,`http://${host}`);
    if(req.method!=='GET'&&req.headers.origin!==`http://${host}`){res.writeHead(403);res.end();return;}
    if(url.pathname==='/api/dialog/log-folder'){
      if(req.method!=='POST'||!options.pickLogFolder){res.writeHead(405);res.end();return;}
      options.pickLogFolder().then(folder=>{res.writeHead(200,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify({folder:folder||''}));}).catch(error=>{res.writeHead(500,{'Content-Type':'application/json; charset=utf-8'});res.end(JSON.stringify({error:error.message}));});return;
    }
    if(url.pathname==='/api/app/exit'){
      if(req.method!=='POST'||!options.exit){res.writeHead(405);res.end();return;}
      res.writeHead(200,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end('{}',()=>options.exit());return;
    }
    if(url.pathname==='/api/map-workspace'){
      if(!['GET','POST'].includes(req.method)){res.writeHead(405);res.end();return;}
      const send=(code,body)=>{res.writeHead(code,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(body));};
      let body='';req.on('data',chunk=>{body+=chunk;if(Buffer.byteLength(body)>2*1024*1024)req.destroy();});
      req.on('end',async()=>{try{
        const current=await new Promise((resolve,reject)=>{const check=http.get(new URL('/api/works',upstream),reply=>{let value='';reply.on('data',x=>value+=x);reply.on('end',()=>{try{if(reply.statusCode!==200)throw Error('Нет связи со сценарием');resolve(JSON.parse(value).current);}catch(e){reject(e);}});});check.on('error',reject);check.setTimeout(3000,()=>check.destroy(Error('Нет связи со службой измерений.')));});
        if(!current||!(/^(legacy|[a-f0-9]{32})$/).test(current.id))throw Error('Сначала выберите сценарий.');
        if(req.headers['x-work-id']&&req.headers['x-work-id']!==current.id){send(409,{error:'В другом окне выбран другой сценарий.'});return;}
        const directory=path.join(options.dataRoot||root,'data',...(current.id==='legacy'?[]:['works',current.id]));
        const python=options.python||path.join(root,'.venv','bin','python');
        let document=req.method==='GET'?{legacy:[]}:JSON.parse(body);
        if(req.method==='GET'&&!fs.existsSync(path.join(directory,'navigation.json'))){
          const snapshot=await new Promise((resolve,reject)=>{const check=http.get(new URL('/api/navigation',upstream),{headers:{'X-Work-Id':current.id}},reply=>{let value='';reply.on('data',x=>value+=x);reply.on('end',()=>{try{if(reply.statusCode!==200)throw Error('Не удалось открыть точки сценария.');resolve(JSON.parse(value));}catch(e){reject(e);}});});check.on('error',reject);check.setTimeout(5000,()=>check.destroy(Error('Не удалось открыть точки сценария.')));});
          document={legacy:snapshot.waypoints||[]};
        }
        const input=JSON.stringify(document);
        const {execFile}=require('node:child_process');
        const child=execFile(python,[path.join(root,'calibration','navworkspace.py'),directory,req.method==='GET'?'read':'save'],{windowsHide:true,maxBuffer:4*1024*1024,timeout:15000,env:{...process.env,PYTHONUTF8:'1',PYTHONIOENCODING:'utf-8'}},(error,output)=>{try{const value=JSON.parse(output);send(error?409:200,value);}catch{send(500,{error:'Не удалось сохранить карту. Повторите действие.'});}});
        child.stdin.on('error',()=>{});child.stdin.end(input);
      }catch(error){send(400,{error:error.message});}});return;
    }
    if(url.pathname.startsWith('/api/')){
      if(!['GET','POST'].includes(req.method)){res.writeHead(405);res.end();return;}
      const headers={...req.headers,host:upstream.host,origin:upstream.origin};delete headers.connection;
      const proxy=http.request({hostname:'127.0.0.1',port:upstream.port,path:url.pathname+url.search,method:req.method,headers},reply=>{
        res.writeHead(reply.statusCode,{...reply.headers,'cache-control':'no-store'});reply.pipe(res);
      });
      proxy.on('error',()=>{if(!res.headersSent)res.writeHead(502,{'Content-Type':'application/json; charset=utf-8'});res.end(JSON.stringify({error:'Нет связи со службой измерений. Откройте приложение заново.'}));});
      req.on('aborted',()=>proxy.destroy());req.pipe(proxy);return;
    }
    const asset=assets[url.pathname];
    if(req.method!=='GET'||!asset){res.writeHead(404);res.end();return;}
    fs.readFile(path.join(root,asset[0]),(error,body)=>{
      if(error){res.writeHead(404);res.end('Файл приложения не найден.');return;}
      const calculator=['/calculator','/geodesic'].includes(url.pathname);
      res.writeHead(200,{'Content-Type':asset[1],'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':`default-src 'self'; script-src 'self'${calculator?" 'unsafe-inline'":''}; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-src 'self'; frame-ancestors 'self'; object-src 'none'; base-uri 'self'`});res.end(body);
    });
  });
}
module.exports={createGateway};
