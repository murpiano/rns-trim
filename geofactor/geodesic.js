'use strict';
(()=>{
 const $=id=>document.getElementById(id),G=window.GeoFactor;
 const specs=[{prefix:'first',title:'Точка 1'},{prefix:'second',title:'Точка 2'}],embedded=new URL(location.href).searchParams.get('embedded')==='1';
 const groups=embedded?Object.fromEntries(specs.map(spec=>[spec.prefix,window.CoordinateInput.group([spec],'dm',true)])):null,shared=embedded?null:window.CoordinateInput.group(specs);
 const inputs=embedded?{editor:(prefix,title)=>groups[prefix].editor(prefix,title),readPosition:prefix=>groups[prefix].readPosition(prefix),setPosition:(prefix,point)=>groups[prefix].setPosition(prefix,point)}:shared;
 async function convert(point,toSk42){const state=await (await fetch('/api/state')).json(),response=await fetch('/api/map/convert',{method:'POST',headers:{'Content-Type':'application/json',...(state.work?.id?{'X-Work-Id':state.work.id}:{})},body:JSON.stringify({points:[point],...(toSk42?{direction:'to-sk42'}:{})})}),data=await response.json();if(!response.ok)throw Error(data.error||'Не удалось пересчитать координаты.');return data.points[0];}
 if(embedded)document.addEventListener('keydown',event=>window.parent.navigationUI?.widgetShortcut?.(event));
 const fmt=(v,d=3)=>new Intl.NumberFormat(window.InterfacePreferences?.locale||'ru-RU',{minimumFractionDigits:d,maximumFractionDigits:d}).format(v);
 const signed=v=>v==null?'—':(Math.abs(v)<.0005?'0,000':(v>0?'+':'−')+fmt(Math.abs(v)))+' м';
 if(new URL(location.href).searchParams.get('embedded')==='1')document.body.classList.add('factor-embedded');
 specs.forEach(spec=>$(spec.prefix+'-editor').replaceWith(inputs.editor(spec.prefix,spec.title)));
 if(embedded){$('coordinate-format').hidden=true;for(const spec of specs){const section=$(spec.prefix+'-editor').parentElement,settings=document.createElement('div');settings.className='geodesic-point-settings';settings.innerHTML=`<label>Система<select id="${spec.prefix}-datum"><option value="wgs84">WGS-84</option><option value="sk42">СК-42</option></select></label><label>Формат<select id="${spec.prefix}-format"><option value="dd">Градусы</option><option value="dm" selected>Градусы, минуты</option><option value="dms">Градусы, минуты, секунды</option></select></label>`;section.querySelector('h3').after(settings);const datum=$(spec.prefix+'-datum');datum.dataset.previous='wgs84';datum.addEventListener('change',async()=>{const previous=datum.dataset.previous;try{let position;try{position=inputs.readPosition(spec.prefix);}catch{}if(position)inputs.setPosition(spec.prefix,await convert(position,datum.value==='sk42'));datum.dataset.previous=datum.value;clear();}catch(error){datum.value=previous;$('form-error').textContent=error.message;}});$(spec.prefix+'-format').addEventListener('change',event=>{let position;try{position=inputs.readPosition(spec.prefix);}catch{}groups[spec.prefix].switchFormat(event.target.value);if(position)inputs.setPosition(spec.prefix,position);clear();});} }
 window.setGeodesicPoint=point=>{if(!point||!embedded)return;const datum=$('first-datum');datum.value='wgs84';datum.dataset.previous='wgs84';inputs.setPosition('first',point);clear();window.parent.geodesicPendingPoint=null;};
 if(embedded&&window.parent.geodesicPendingPoint)window.setGeodesicPoint(window.parent.geodesicPendingPoint);
 const map=window.OfflineChart.sk42Map('geometry',G);
 window.geodesicMapView={getMapView:()=>({lat:map.getCenter().lat,lon:map.getCenter().lng,zoom:map.getZoom(),datum:'sk42'}),setMapView:view=>{if(view){map.invalidateSize({pan:false});map.setView([view.lat,view.lon],view.zoom,{animate:false});}}};
 if(embedded){const scenario=window.createScenarioLayer(map);window.refreshScenarioMap=()=>scenario.refresh();scenario.refresh();setInterval(()=>scenario.refresh(),1500);window.parent.syncMapFrameReady?.('geodesic');}
 const layers=L.layerGroup().addTo(map);let bounds=null;
 function clear(){layers.clearLayers();bounds=null;window.geodesicLastResult=null;$('fit-map').disabled=true;for(const id of ['bearing','distance','north','east'])$(id).textContent='—';$('form-error').textContent='';document.querySelectorAll('[aria-invalid]').forEach(e=>e.removeAttribute('aria-invalid'));}
 function fit(){if(bounds)map.fitBounds(bounds,{padding:[50,50],maxZoom:17,animate:false});}
 function draw(r){
  layers.clearLayers();
  const path=[],count=Math.max(32,Math.ceil(r.distance/80000));let longitude=r.a.lon;
  const inv=G.geod.Inverse(r.a.lat,r.a.lon,r.b.lat,r.b.lon);
  for(let i=0;i<=count;i++){
   const p=G.geod.Direct(r.a.lat,r.a.lon,inv.azi1,r.distance*i/count);
   longitude=p.lon2+360*Math.round((longitude-p.lon2)/360);path.push([p.lat2,longitude]);
  }
  const color=getComputedStyle(document.documentElement).getPropertyValue('--primary').trim();
  L.polyline(path,{color,weight:2,className:'task-geodesic',interactive:false}).addTo(layers);
  [path[0],path.at(-1)].forEach((p,i)=>{const name=document.createElement('span');name.textContent='Точка '+(i+1);L.circleMarker(p,{radius:6,color,weight:2,fillColor:'white',fillOpacity:1,className:'task-marker'}).addTo(layers).bindTooltip(name,{permanent:true,direction:i?'right':'left',className:'factor-map-label'});});
  bounds=L.latLngBounds(path);$('fit-map').disabled=false;fit();
 }
 async function calculate(){clear();try{
  let a=inputs.readPosition('first'),b=inputs.readPosition('second');if(embedded){[a,b]=await Promise.all([$('first-datum').value==='wgs84'?convert(a,true):a,$('second-datum').value==='wgs84'?convert(b,true):b]);}const r=window.GeodesicTask.inverse(a,b);window.geodesicLastResult=r;
  $('bearing').textContent=r.bearing==null?'Не определено':fmt(r.bearing,3)+'°';$('distance').textContent=fmt(r.distance)+' м';$('north').textContent=signed(r.north);$('east').textContent=signed(r.east);
  if(r.ambiguous)$('form-error').textContent='Антиподы: направление неоднозначно. Показан один из кратчайших путей.';
  $('result-announcement').textContent='Расстояние '+fmt(r.distance)+' м. Направление '+$('bearing').textContent;draw(r);
 }catch(e){$('form-error').textContent=e.message;if(e.field){$(e.field).setAttribute('aria-invalid','true');$(e.field).focus();}}}
 $('geodesic-form').addEventListener('submit',e=>{e.preventDefault();calculate();});
 $('coordinate-format').addEventListener('change',e=>{inputs.switchFormat(e.target.value);clear();$('result-announcement').textContent='Формат изменён. Поля обеих точек очищены.';});
 for(const type of ['input','change'])$('geodesic-form').addEventListener(type,e=>{if(e.target.closest('.position-editor'))clear();});
 let pickingFirst=false;
 const stopPicking=()=>{pickingFirst=false;$('pick-first-point').setAttribute('aria-pressed','false');$('geometry').style.cursor='';};
 $('pick-first-point').addEventListener('click',()=>{pickingFirst=!pickingFirst;$('pick-first-point').setAttribute('aria-pressed',String(pickingFirst));$('geometry').style.cursor=pickingFirst?'crosshair':'';if(pickingFirst&&embedded)window.parent.MapDisplay?.follow(false);});
 document.addEventListener('keydown',event=>{if(event.key==='Escape')stopPicking();});
 map.on('click',async event=>{if(!pickingFirst)return;stopPicking();try{let point={lat:event.latlng.lat,lon:event.latlng.lng};if(embedded&&$('first-datum').value==='wgs84')point=await convert(point,false);inputs.setPosition('first',point);clear();L.circleMarker(event.latlng,{radius:6,color:'#173846',weight:2,fillColor:'white',fillOpacity:1}).addTo(layers).bindTooltip('Точка 1',{permanent:true,direction:'right'});}catch(error){$('form-error').textContent=error.message;}});
 $('use-current-position').addEventListener('click',async()=>{if(embedded){try{let point=window.parent.navigationUI?.shipPosition?.();if(!point)throw Error('Нет координат судна.');if($('first-datum').value==='sk42')point=await convert(point,true);inputs.setPosition('first',point);clear();}catch(error){$('form-error').textContent=error.message;}return;}const button=$('use-current-position');button.disabled=true;try{const response=await fetch('/api/live');if(!response.ok)throw Error('Нет связи с приложением.');const live=await response.json(),fix=live.gnss?.fix;if(!live.running||!fix||live.gnss.age>=3)throw Error('Нет свежих координат ГНСС. Дождитесь фиксации места.');inputs.setPosition('first',{lat:fix.lat,lon:fix.lon});clear();$('form-error').textContent='Точка 1: место судна по ГНСС, СК-42.';}catch(error){$('form-error').textContent=error.message;}finally{button.disabled=false;}});
 for(const [id,cls] of [['geodesic-show-line','hide-task-line'],['geodesic-show-points','hide-task-points']])$(id).addEventListener('change',()=>$('geometry').classList.toggle(cls,!$(id).checked));
 $('swap').addEventListener('click',()=>{
  const snapshot=prefix=>Object.fromEntries([...$(prefix+'-editor').querySelectorAll('input,select')].map(field=>[field.id.slice(prefix.length+1),field.value]));
  const firstValues=snapshot('first'),secondValues=snapshot('second');
  if(embedded){const a=groups.first.mode,b=groups.second.mode;groups.first.switchFormat(b);groups.second.switchFormat(a);$('first-format').value=b;$('second-format').value=a;const first=$('first-datum'),second=$('second-datum'),datum=first.value;first.value=second.value;second.value=datum;first.dataset.previous=first.value;second.dataset.previous=second.value;}
  for(const [prefix,values] of [['first',secondValues],['second',firstValues]])for(const [suffix,value] of Object.entries(values)){const field=$(prefix+'-'+suffix);if(field)field.value=value;}
  clear();try{inputs.readPosition('first');inputs.readPosition('second');calculate();}catch{};
 });
 if(embedded){map.on('dragstart',()=>window.parent.MapDisplay?.follow(false));$('geodesic-focus-ship').hidden=false;window.parent.MapDisplay?.mount(document.querySelector('.map-display-menu'),{prefix:'geodesic-scenario',specials:[{title:'Задача',items:[[$('geodesic-show-line'),'Линия'],[$('geodesic-show-points'),'Точки']]}],onChange:()=>window.refreshScenarioMap?.()});window.parent.MapDisplay?.bindFollow($('geodesic-focus-ship'));}
 $('world-map').addEventListener('click',()=>map.fitBounds(window.OfflineChart.limits,{animate:false}));$('fit-map').addEventListener('click',fit);
 document.querySelectorAll('[data-initialize]').forEach(e=>e.disabled=false);
 new ResizeObserver(()=>map.invalidateSize({pan:false})).observe($('geometry'));
})();
