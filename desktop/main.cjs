'use strict';
const {app,BrowserWindow,WebContentsView,Menu,dialog,shell}=require('electron');
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),{spawn}=require('node:child_process');
const {createGateway}=require('./gateway.cjs');
let window,gateway,backendProcess,quitting=false,owned=false;
const config=JSON.parse(fs.readFileSync(path.join(__dirname,'config.json'),'utf8'));
if(config.userData)app.setPath('userData',path.resolve(config.userData));
const startupLog=error=>{try{fs.writeFileSync(path.join(app.getPath('userData'),'startup-error.log'),String(error?.stack||error));}catch{}};
process.on('uncaughtException',startupLog);process.on('unhandledRejection',startupLog);
const bundled=path.join(process.resourcesPath,'project');
const sourceReady=()=>fs.existsSync(path.join(config.sourceRoot||'','web','index.html'));
let root=bundled,usingBundled=true;
async function resolveRoot(){
  if(config.bundledOnly)return;
  for(let i=0;i<40&&!sourceReady();i++){if(i===0)try{spawn('wsl.exe',['-e','true'],{windowsHide:true,stdio:'ignore'}).on('error',()=>{});}catch{}await new Promise(r=>setTimeout(r,500));}
  if(sourceReady()){root=config.sourceRoot;usingBundled=false;}
}
function syncBundled(){
  if(usingBundled)return;
  const skip=src=>!/__pycache__|\.pyc$/.test(src);
  for(const dir of ['web','calibration','vendor'])fs.promises.cp(path.join(root,dir),path.join(bundled,dir),{recursive:true,force:true,filter:skip}).catch(()=>{});
  for(const name of ['geofactor.html','geodesic.html'])fs.promises.copyFile(path.join(root,'dist',name),path.join(bundled,'dist',name)).catch(()=>{});
}
let backend='http://127.0.0.1:8765';
function getJSON(route){return new Promise((resolve,reject)=>{const req=http.get(backend+route,res=>{let body='';res.on('data',part=>{body+=part;if(body.length>4e6)req.destroy();});res.on('end',()=>{try{if(res.statusCode!==200)throw Error('HTTP '+res.statusCode);resolve(JSON.parse(body));}catch(e){reject(e);}});});req.setTimeout(2000,()=>req.destroy(Error('Timeout')));req.on('error',reject);});}
async function readyBackend(){
  const python=path.join(process.resourcesPath,'python','python.exe');
  // SQLite must live on the local Windows filesystem.  Accessing a database
  // through \\wsl.localhost is not reliable for SQLite file locks.
  const dataRoot=path.join(app.getPath('userData'),'measurements');
  fs.mkdirSync(dataRoot,{recursive:true});
  const expectedStorage=path.resolve(dataRoot,'data').toLowerCase();
  let freePort=null;
  for(const port of [8765,8780,8781,8782,8783]){
    backend=`http://127.0.0.1:${port}`;
    try{const runtime=await getJSON('/api/runtime');if(runtime.api_version>=2&&path.resolve(runtime.storage).toLowerCase()===expectedStorage)return;}
    catch(error){if(error.code==='ECONNREFUSED'){freePort=port;break;}if(error.message==='Timeout')continue;}
  }
  if(freePort==null)throw Error('Не удалось найти свободный порт для службы измерений.');
  backend=`http://127.0.0.1:${freePort}`;
  backendProcess=spawn(python,[path.join(__dirname,'backend.py'),root,dataRoot,String(freePort),path.join(app.getPath('documents'),'Калибровка РНС')],{cwd:dataRoot,windowsHide:true,stdio:['ignore','pipe','pipe']});owned=true;
  const log=fs.createWriteStream(path.join(app.getPath('userData'),'backend.log'),{flags:'a'});backendProcess.stdout.pipe(log);backendProcess.stderr.pipe(log);
  let failure;backendProcess.on('error',error=>failure=error);backendProcess.on('exit',code=>{if(!quitting&&code!==0)failure=Error('Служба измерений завершилась. Код '+code);});
  const deadline=Date.now()+25000;
  while(Date.now()<deadline){if(failure)throw failure;try{const runtime=await getJSON('/api/runtime');if(runtime.api_version>=2&&path.resolve(runtime.storage).toLowerCase()===expectedStorage)return;}catch{}await new Promise(resolve=>setTimeout(resolve,250));}
  throw Error('Служба измерений не запустилась. Подробности: '+path.join(app.getPath('userData'),'backend.log'));
}
function post(route){return new Promise((resolve,reject)=>{const data='{}',req=http.request(backend+route,{method:'POST',headers:{Origin:backend,'Content-Type':'application/json','Content-Length':2}},res=>{res.resume();res.on('end',()=>res.statusCode===200?resolve():reject(Error('HTTP '+res.statusCode)));});req.on('error',reject);req.end(data);});}
function postJSON(route,value){return new Promise((resolve,reject)=>{const data=JSON.stringify(value),req=http.request(backend+route,{method:'POST',headers:{Origin:backend,'Content-Type':'application/json','Content-Length':Buffer.byteLength(data)}},res=>{let body='';res.on('data',chunk=>body+=chunk);res.on('end',()=>res.statusCode===200?resolve():reject(Error(body||'HTTP '+res.statusCode)));});req.on('error',reject);req.end(data);});}
// The native overlay has no hover on minimize and maximize, and page buttons are inert under a modal dialog,
// so the caption buttons are a separate view above the page.
function addWindowControls(win){
  const width=138,height=32,icon=body=>`<svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor">${body}</svg>`;
  const html=`<!doctype html><html lang="ru"><meta charset="utf-8"><title>Управление окном</title><style>html,body{margin:0;height:100%;overflow:hidden;background:#fff}body{display:flex}button{width:46px;height:32px;padding:0;border:0;display:grid;place-items:center;background:#fff;color:#172d40;outline-offset:-2px}button:hover{background:#e5e5e5}button:active{background:#ccc}#close:hover{background:#e81123;color:#fff}#close:active{background:#f1707a;color:#fff}.on .max,body:not(.on) .restore{display:none}svg{grid-area:1/1}</style><body>
<button id="minimize" title="Свернуть" aria-label="Свернуть">${icon('<path d="M0 5.5h10"/>')}</button><button id="maximize" title="Развернуть" aria-label="Развернуть"><span class="max">${icon('<path d="M.5.5h9v9h-9z"/>')}</span><span class="restore">${icon('<path d="M.5 2.5h7v7h-7zM2.5 2.5v-2h7v7h-2"/>')}</span></button><button id="close" title="Закрыть" aria-label="Закрыть">${icon('<path d="M0 0l10 10M10 0L0 10"/>')}</button>
<script>for(const b of document.querySelectorAll('button'))b.onclick=()=>window.open('rns-window:'+b.id);window.setMaximized=on=>{document.body.classList.toggle('on',on);const b=document.getElementById('maximize');b.title=on?'Свернуть в окно':'Развернуть';b.setAttribute('aria-label',b.title);};</script></body></html>`;
  const view=new WebContentsView({webPreferences:{contextIsolation:true,nodeIntegration:false,sandbox:true}});
  const place=()=>view.setBounds({x:win.getContentBounds().width-width,y:0,width,height});
  const state=()=>view.webContents.executeJavaScript(`setMaximized(${win.isMaximized()})`).catch(()=>{});
  const actions={'rns-window:minimize':()=>win.minimize(),'rns-window:maximize':()=>win.isMaximized()?win.unmaximize():win.maximize(),'rns-window:close':()=>win.close()};
  view.webContents.setWindowOpenHandler(({url})=>{setImmediate(()=>{if(win.isDestroyed())return;win.webContents.focus();actions[url]?.();});return {action:'deny'};});
  view.webContents.on('will-navigate',event=>event.preventDefault());
  view.webContents.on('did-finish-load',state);
  win.contentView.addChildView(view);place();
  for(const name of ['resize','maximize','unmaximize','restore','enter-full-screen','leave-full-screen'])win.on(name,()=>{place();view.setVisible(!win.isFullScreen());state();});
  view.webContents.loadURL('data:text/html;charset=utf-8,'+encodeURIComponent(html));
}
async function closeWindow(event){
  if(quitting)return;event.preventDefault();
  try{
    const state=await getJSON('/api/live'),recording=state.recording||['recording','paused'].includes(state.logger?.status);
    if(recording){const choice=await dialog.showMessageBox(window,{type:'question',title:'Идёт запись',message:owned?'Завершить запись и закрыть приложение?':'Закрыть окно? Запись в службе измерений продолжится.',buttons:owned?['Продолжить работу','Завершить запись и закрыть']:['Продолжить работу','Закрыть окно'],defaultId:0,cancelId:0});if(choice.response!==1)return;}
    if(owned){if(['recording','paused'].includes(state.logger?.status))await post('/api/logger/stop');await post('/api/live/stop');}
  }catch(error){const result=await dialog.showMessageBox(window,{type:'warning',title:'Нет связи со службой',message:'Не удалось проверить состояние записи. Закрыть только окно?',detail:error.message,buttons:['Остаться','Закрыть окно'],defaultId:0,cancelId:0});if(result.response!==1)return;owned=false;}
  quitting=true;if(owned)backendProcess?.kill();gateway?.close();window.destroy();app.quit();
}
if(!app.requestSingleInstanceLock())app.quit();
else{
 app.on('second-instance',()=>{if(window){if(window.isMinimized())window.restore();window.focus();window.webContents.reloadIgnoringCache();}});
 app.setAppUserModelId('local.rns.calibration');
 app.whenReady().then(async()=>{
  await resolveRoot();
  if(usingBundled&&!config.bundledOnly)dialog.showErrorBox('Исходники недоступны','Не удалось открыть '+config.sourceRoot+'. Запущена вшитая копия интерфейса — она может быть устаревшей. Закройте приложение, запустите WSL и откройте снова.');
  await readyBackend();
  if(process.env.RNS_RESTORE_WORK){
   const current=(await getJSON('/api/works')).current;
   if(current?.id!==process.env.RNS_RESTORE_WORK)try{await postJSON('/api/works/open',{id:process.env.RNS_RESTORE_WORK});}catch(error){startupLog(error);}
  }
  gateway=createGateway(root,backend,{dataRoot:path.join(app.getPath('userData'),'measurements'),python:path.join(process.resourcesPath,'python','python.exe'),pickLogFolder:async()=>{const result=await dialog.showOpenDialog({title:'Папка для логов',properties:['openDirectory','createDirectory']});return result.canceled?'':result.filePaths[0];},exit:()=>window?.close()});await new Promise((resolve,reject)=>{gateway.once('error',reject);gateway.listen(8770,'127.0.0.1',resolve);});
  const origin=`http://127.0.0.1:${gateway.address().port}`;
  window=new BrowserWindow({width:1500,height:1000,minWidth:900,minHeight:650,title:'RNS-Trim',icon:path.join(__dirname,'icon.png'),show:false,backgroundColor:'#eef3f5',titleBarStyle:'hidden',webPreferences:{contextIsolation:true,nodeIntegration:false,sandbox:true,devTools:true}});
  addWindowControls(window);
  window.webContents.setVisualZoomLevelLimits(1,1);
  const zoomFile=path.join(app.getPath('userData'),'interface-zoom.json');
  const zoom=require('./interface-zoom.cjs').createInterfaceZoom({read:()=>JSON.parse(fs.readFileSync(zoomFile,'utf8')),write:value=>{try{fs.writeFileSync(zoomFile,JSON.stringify(value));}catch(error){startupLog(error);}},apply:value=>window.webContents.setZoomFactor(value)});
  window.webContents.on('did-finish-load',()=>{let view='map';try{view=new URL(window.webContents.getURL()).searchParams.get('view')||'map';}catch{}zoom.activate(view);});
  const external=url=>{try{if(new URL(url).protocol==='https:')shell.openExternal(url);}catch{}};
  window.webContents.setWindowOpenHandler(({url})=>{const match=/^rns-window:zoom-(in|out|reset|view)\?view=([a-z-]+)$/.exec(url);if(match)setImmediate(()=>{if(!window.isDestroyed()){if(match[1]==='view')zoom.activate(match[2]);else zoom.change(match[2],match[1]);}});else if(url==='rns-window:fullscreen')setImmediate(()=>{if(!window.isDestroyed())window.setFullScreen(!window.isFullScreen());});else external(url);return {action:'deny'};});
  window.webContents.on('will-navigate',(event,url)=>{if(new URL(url).origin!==origin){event.preventDefault();external(url);}});
  window.on('close',closeWindow);window.once('ready-to-show',()=>window.show());
  Menu.setApplicationMenu(null);
  window.webContents.on('before-input-event',(event,input)=>{
    if(input.type!=='keyDown')return;
    const key=input.key.toLowerCase();
    if(key==='f5'||(input.control&&key==='r')){event.preventDefault();window.webContents.reloadIgnoringCache();}
    else if(input.control&&input.shift&&key==='i'){event.preventDefault();window.webContents.toggleDevTools();}
  });
  await window.loadURL(origin+'/?desktop=1');
  syncBundled();
  if(!usingBundled){
   const stamp=()=>{let sum=0;const walk=dir=>{for(const e of fs.readdirSync(dir,{withFileTypes:true})){const p=path.join(dir,e.name);if(e.isDirectory())walk(p);else{const m=fs.statSync(p).mtimeMs;sum+=m;}}};try{walk(path.join(root,'web'));}catch{return null;}return sum;};
   let last=stamp();
   setInterval(()=>{const now=stamp();if(now!==null&&last!==null&&now!==last&&window&&!window.isDestroyed())window.webContents.reloadIgnoringCache();if(now!==null)last=now;},1000).unref();
  }
 }).catch(error=>{startupLog(error);dialog.showErrorBox('Не удалось запустить Калибровку РНС',error.message);quitting=true;if(owned)backendProcess?.kill();app.quit();});
}
