/* Static demo transport. Only the synthetic Kattegat fixture is shipped. */
'use strict';
(() => {
  const nativeFetch = window.fetch.bind(window);
  const root = new URL('./', document.currentScript.src);
  const clone = value => structuredClone(value);
  let data, index = 100, status = 'running', connected = true, elapsed = 0;
  let clock = performance.now(), speed = 12.728, timeScale = 50;
  let logger = {status:'stopped',count:0}, recorded = [], recordingId = '';
  const recordings=new Map();
  const language = () => document.documentElement.lang === 'ru';
  const desktopOnly = () => { throw Error(language()
    ? 'Эта операция доступна в настольном приложении. Демо работает с синтетическим треком Каттегата.'
    : 'This operation requires the desktop app. The demo uses the synthetic Kattegat track.'); };
  const ready = nativeFetch(new URL('demo-data.json', root)).then(response => {
    if (!response.ok) throw Error('Could not load the demo. Reload the page.');
    return response.json();
  }).then(value => {
    data = value;
    sessionStorage.setItem('rns.scenario', data.state.work.id);
    for (const [key, value] of Object.entries(data.settings)) localStorage.setItem(key,value);
    const route = data['map-workspace'].points;
    localStorage.setItem('rns.emulator.route.'+data.state.work.id,JSON.stringify(route));
    localStorage.setItem('rns.emulator.speed','12.728');
    recordingId='browser-preview';recorded=clone(data.track.sk42.rows.slice(0,index+1));
    logger={...clone(data.recordings.recordings[0]),id:recordingId,name:'Three-receiver demo',status:'recording',count:recorded.length,interval:60};
    delete logger.ended;
    recordings.set(recordingId,{rows:recorded,info:clone(logger)});
    const source=data['map-workspace'].paths[0];source.visible=false;
    data['map-workspace'].paths.push({...clone(source),id:'browser-preview-path',session:recordingId,name:logger.name,visible:true});
    data['map-workspace'].current_path='browser-preview-path';
    return data;
  });
  function tick() {
    const now = performance.now(), delta = (now-clock)/1000;
    clock = now;
    if (connected && status === 'running') {
      elapsed += delta*timeScale*speed/12.728;
      while (elapsed >= 60) {
        elapsed -= 60;
        if (index >= data.frames.length-1) {status='finished';logger.status='stopped';break;}
        index++;
        if (logger.status === 'recording') {
          recorded.push(clone(data.track.sk42.rows[index]));
          logger.count=recorded.length;
        }
      }
    }
  }
  function emulator() {
    const row=data.analysis['sk42/sk42'].rows[index];
    return {...clone(data.emulator),status,progress:index/(data.frames.length-1),elapsed:index*60,
      position:{lat:row.gnss_lat,lon:row.gnss_lon,cog:row.cog},
      simulation_time:row.utc,speed_knots:speed,time_scale:timeScale,
      gnss_sent:index+1,rns_sent:index+1,rns2_sent:index+1};
  }
  function live() {
    const frame=clone(data.frames[index]);
    const history=data.frames.slice(Math.max(0,index-60),index+1);
    for(const key of ['positions','rns2_positions','gnss_positions'])frame[key]=history.flatMap(item=>clone(item[key]));
    frame.rnp_positions={rns:history.flatMap(item=>clone(item.rnp_positions.rns)),rns2:history.flatMap(item=>clone(item.rnp_positions.rns2))};
    frame.running=connected;frame.logger=clone(logger);frame.work=data.state.work;
    for (const role of ['gnss','rns','rns2']) {
      frame[role].age=connected?0:null;frame[role].fix_age=connected?0:null;
      frame[role].lp_age=connected?0:null;
    }
    if(!connected)frame.measurement=null;
    return frame;
  }
  function convert(point,inverse=false) {
    let x=Number(point.lon),y=Number(point.lat);
    if(!Number.isFinite(x+y)||Math.abs(y)>90||Math.abs(x)>180)throw Error('Invalid coordinates');
    if(inverse){const [lon,lat]=GeoFactor.mapToSk42([x,y]);return {lat,lon};}
    for(let n=0;n<4;n++){const [lon,lat]=GeoFactor.mapToSk42([x,y]);x+=point.lon-lon;y+=point.lat-lat;}
    return {lat:y,lon:x};
  }
  function trackRows(url) {
    const datum=url.searchParams.get('datum')||'sk42',after=Number(url.searchParams.get('after')||0);
    const session=url.searchParams.get('session');
    const saved=recordings.get(session);
    if(!saved&&session!==data.recordings.recordings[0].id)throw Error('Track not found.');
    let rows = saved?saved.rows:data.track[datum].rows;
    if(saved&&datum==='wgs84')rows=rows.map(row=>{
      const result={...row};
      for(const prefix of ['gnss','receiver','rns2']){
        const p=convert({lat:row[prefix+'_lat'],lon:row[prefix+'_lon']});
        result[prefix+'_lat']=p.lat;result[prefix+'_lon']=p.lon;
      }return result;
    });
    return {rows:rows.filter(row=>row.id>after),more:false};
  }
  function summarize(rows) {
    const result={};
    for(const prefix of ['', 'rns2_']){
      for(const field of ['delta1','delta2','north','east','distance']){
        const values=rows.map(row=>row[prefix+field]).filter(Number.isFinite),count=values.length;
        result[prefix+field]={count,mean:count?values.reduce((a,b)=>a+b,0)/count:null,rms:count?Math.sqrt(values.reduce((a,b)=>a+b*b,0)/count):null};
      }
      const n=result[prefix+'north'],e=result[prefix+'east'];
      result[prefix+'mean_vector']={count:n.count,distance:n.count?Math.hypot(n.mean,e.mean):null,bearing:n.count?(Math.atan2(e.mean,n.mean)*180/Math.PI+360)%360:null};
    }return result;
  }
  function records() {
    const rows=clone(data.recordings.recordings);
    for(const [id,saved] of recordings)rows.push({...clone(saved.info),id,count:saved.rows.length,status:id===recordingId?logger.status:'stopped'});
    return {recordings:rows};
  }
  async function handle(url,body) {
    await ready;tick();
    const path=url.pathname.slice(url.pathname.indexOf('/api/')+5);
    if(path==='live')return live();
    if(path==='emulator')return emulator();
    if(path==='live/config')return {connection:{}};
    if(path==='ports')return {ports:[]};
    if(path==='works/client-settings'){
      if(body)data.settings=body.settings||data.settings;
      return {settings:data.settings};
    }
    if(path==='works/open')return data.state;
    if(path==='works/demo')return {...data.works,id:data.state.work.id};
    if(path==='map-workspace'){
      if(body)data[path]=clone({...body,revision:(data[path].revision||0)+1});
      return data[path];
    }
    if(path==='map/convert'){
      if(body.vector){const [a,b]=body.map_coordinates?body.vector.map(p=>convert(p,true)):body.vector;
        const v=GeoFactor.geod.Inverse(a.lat,a.lon,b.lat,b.lon),r=v.azi1*Math.PI/180;
        return {distance:v.s12,bearing:(v.azi1+360)%360,north:v.s12*Math.cos(r),east:v.s12*Math.sin(r)};
      }
      return {points:(body.points||[]).map(p=>convert(p,body.direction==='to-sk42'))};
    }
    if(path==='track/rows')return trackRows(url);
    if(path==='track/settings'){
      const record=data.recordings.recordings.find(r=>r.id===body.id||r.id===body.session);
      if(record){if(body.interval!==record.interval)throw Error(language()?'Шаг записи уже записанного трека нельзя изменить.':'The interval of a recorded track cannot be changed.');Object.assign(record,body);}
      return record||desktopOnly();
    }
    if(path==='recordings')return records();
    if(path==='workflow')return {...clone(data.workflow),logger:clone(logger),recordings:records().recordings};
    if(path==='navigation')return {...clone(data.navigation),track:[]};
    if(path==='processing/track-analysis'){
      const saved=recordings.get(body.recording);
      if(!saved&&body.recording!==data.recordings.recordings[0].id)throw Error('Track not found.');
      const result=clone(data.analysis[(body.gnss_datum||'sk42')+'/'+(body.rns_datum||'sk42')]);
      if(saved){const ids=new Set(saved.rows.map(row=>row.id));result.rows=result.rows.filter(row=>ids.has(row.id));result.recording=clone(saved.info);result.summary=summarize(result.rows);}
      const sigma=Number(body.sigma??.1);
      for(const row of result.rows)if(row.factor!=null)row.estimated_rms=row.factor*result.model.speed*sigma;
      result.sigma=sigma;return result;
    }
    if(path==='processing/rows'){
      return {items:data[path].items.filter(part=>(body.items||[]).some(v=>v.recording===part.recording)).map(part=>{const after=(body.items.find(v=>v.recording===part.recording)||{}).after||0;const indices=part.id.map((id,i)=>id>after?i:-1).filter(i=>i>=0);return {...part,id:indices.map(i=>part.id[i]),columns:Object.fromEntries(Object.entries(part.columns).map(([k,v])=>[k,indices.map(i=>v[i])]))};})};
    }
    if(path==='grid/view')return data['grid/view'];
    if(path==='grid/cell'){
      const position=body.cell?null:(body.map_coordinates?convert(body,true):body);
      const cell=data['grid/view'].cells.find(cell=>{
        if(body.cell)return cell.cell===body.cell;
        const lat=cell.bounds_sk42.map(p=>p[0]),lon=cell.bounds_sk42.map(p=>p[1]);
        return position.lat>=Math.min(...lat)&&position.lat<Math.max(...lat)&&position.lon>=Math.min(...lon)&&position.lon<Math.max(...lon);
      });
      if(!cell)throw Error(language()?'В этой ячейке нет демонстрационных поправок.':'No demo corrections in this cell.');
      return clone(cell);
    }
    if(path==='geometry/uncertainty'){
      const model=data.state.model;
      const value=GeoFactor.calculate(body,['master','slave1','slave2'].map(k=>model[k]),body.sigma,model.speed);
      return {factor:value.factor,sigma_lp:value.sigma,rms:value.rms,radius2:2*value.rms,diameter2:4*value.rms};
    }
    if(path.startsWith('emulator/')){
      const command=path.split('/')[1];
      if(command==='config'){
        const allowed=['speed_knots','time_scale'];
        if(Object.keys(body).some(k=>!allowed.includes(k)))return desktopOnly();
        if(body.speed_knots!=null&&Math.abs(Number(body.speed_knots)-12.728)>.01)return desktopOnly();
        timeScale=Number(body.time_scale??timeScale);
      }else if(command==='prepare'){connected=true;status='ready';}
      else if(command==='start'){if(body.route&&JSON.stringify(body.route.map(p=>[p.lat,p.lon]))!==JSON.stringify(data.emulator.route.map(p=>[p.lat,p.lon])))return desktopOnly();connected=true;status='running';index=0;elapsed=0;speed=Number(body.speed_knots||speed);timeScale=Number(body.time_scale||timeScale);}
      else if(command==='pause')status='paused';
      else if(command==='resume')status='running';
      else if(command==='stop'){status='ready';logger.status='stopped';}
      else if(command==='disconnect'){connected=false;status='stopped';logger.status='stopped';}
      else return desktopOnly();
      return emulator();
    }
    if(path==='live/stop'){connected=false;status='stopped';return live();}
    if(path.startsWith('logger/')){
      const command=path.split('/')[1];
      if(command==='start'){
        if(body.interval!=null&&body.interval!==60)throw Error(language()?'Для демозаписи выберите шаг 60 с.':'Select a 60-second interval for the sample recording.');
        if(logger.status==='recording'||logger.status==='paused')throw Error(language()?'Сначала остановите запись.':'Stop the current recording first.');
        recordingId=crypto.randomUUID().replaceAll('-','');recorded=[];
        logger={...clone(data.recordings.recordings[0]),status:'recording',count:0,id:recordingId,name:body.name||'Browser recording',interval:60,created:data.track.sk42.rows[index].utc};
        recordings.set(recordingId,{rows:recorded,info:clone(logger)});
        if(body.auto_emulator){status='running';connected=true;}
      }else if(command==='pause')logger.status='paused';
      else if(command==='resume')logger.status='recording';
      else if(command==='stop')logger.status='stopped';
      else return desktopOnly();
      return logger;
    }
    if(path==='log/settings')return data[path];
    // Snapshot-backed read routes never silently accept unsupported writes.
    if(!body&&Object.hasOwn(data,path))return data[path];
    return desktopOnly();
  }
  window.fetch = async (input,options={}) => {
    const url=new URL(typeof input==='string'?input:input.url||input,location.href);
    if(url.origin===root.origin&&url.pathname.includes('/api/')){
      try{return new Response(JSON.stringify(await handle(url,options.body?JSON.parse(options.body):null)),{headers:{'Content-Type':'application/json'}});}
      catch(error){return new Response(JSON.stringify({error:error.message}),{status:400,headers:{'Content-Type':'application/json'}});}
    }
    return nativeFetch(input,options);
  };
  window.BrowserDemo={ready,convert,snapshot:()=>({index,status,connected,logger:clone(logger)})};
  document.addEventListener('DOMContentLoaded',()=>{
    const banner=document.createElement('div');banner.className='demo-banner';
    const description=document.createElement('span'),reset=document.createElement('button'),download=document.createElement('a');
    reset.type='button';reset.className='button secondary';reset.onclick=()=>location.reload();
    download.href='https://github.com/murpiano/rns-trim/releases/tag/v0.1.0';download.target='_blank';download.rel='noopener';
    const update=()=>{description.textContent=language()?'Демо · Синтетический трек Каттегата. Изменения карты и запись — до перезагрузки.':'Demo · Synthetic Kattegat track. Map edits and recordings last until reload.';reset.textContent=language()?'Сбросить демо':'Reset demo';download.textContent=language()?'Скачать':'Download';};
    banner.append(description,reset,download);document.body.append(banner);update();
    new MutationObserver(update).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    const style=document.createElement('style');style.textContent='.demo-banner{position:fixed;bottom:0;left:0;right:0;height:30px;display:flex;align-items:center;gap:12px;padding:0 12px;background:var(--surface,#fff);color:var(--ink,#173947);border-top:1px solid var(--border,#d4e2e8);font:12px system-ui;z-index:2000}.demo-banner span{flex:1}.demo-banner button{font:inherit;padding:2px 8px}.demo-banner a{color:inherit}body.workspace-app{height:calc(100dvh - 30px)}';document.head.append(style);
    ready.catch(error=>{description.textContent=error.message;});
    const overview=setInterval(()=>{
      if(!window.navigationUI?.getMapView()||typeof state==='undefined'||!state.live?.gnss?.fix)return;
      clearInterval(overview);
      for(const id of ['map-emulator-speed','live-emulator-speed','settings-emulator-speed']){const field=document.getElementById(id);if(field){field.readOnly=true;field.title=language()?'Скорость записана в демотреке; меняйте ускорение времени.':'Speed comes from the sample track; adjust the time multiplier.';}}
      window.navigationUI.setFollowing(false);
      window.navigationUI.setMapView({lat:56.90,lon:11.5,zoom:8.25,datum:'wgs84'});
    },300);
  });
})();
