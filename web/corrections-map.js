'use strict';
window.correctionsMap=(()=>{
 let gridRenderer=null;
 const el=id=>document.getElementById(id);
 let map,routeLayer,gridLayer,shipLayer,trackLayer,stationLayer,baselineLayer,workId='',gridVersion=0,gridData=null,shipPosition=null,gridSignature='',viewSignature='',markerSignature='',markers=new Map(),shipMarker=null;
 function resize(){setTimeout(()=>map?.invalidateSize({animate:false,pan:false}),0);}
 const run=fn=>fn().catch(e=>el('grid-error').textContent=e.message);
 async function routes(){
  if(!routeLayer)return;
  routeLayer.clearLayers();const showRoutes=el('correction-show-routes').checked,showPoints=el('correction-show-points')?.checked??true;if(!showRoutes&&!showPoints)return;
  const doc=await api('/api/map-workspace'),points=(doc.points||[]).filter(p=>!p.deleted),converted=points.length?await api('/api/map/convert',{points}):{points:[]};
  points.forEach((p,i)=>p.map_position=converted.points[i]);
  for(const route of doc.routes||[]){if(!showRoutes||route.deleted||route.visible===false)continue;const ordered=points.filter(p=>p.route===route.id).sort((a,b)=>a.order-b.order);if(ordered.length>1)L.polyline(ordered.map(p=>[p.map_position.lat,p.map_position.lon]),{color:'#125c78',weight:2,interactive:false}).addTo(routeLayer);}
  if(showPoints)for(const p of points.filter(p=>p.visible!==false))L.circleMarker([p.map_position.lat,p.map_position.lon],{radius:4,color:'#125c78',fillColor:'#fff',fillOpacity:1,weight:2,interactive:false}).bindTooltip(p.name).addTo(routeLayer);
 }
 // Legible zoom scales with the cell's latitude step: 0.09 degrees (about 10 km) needs
 // zoom 7, a step eight times that is readable three steps further out.
 const zoomFloor=latStep=>Math.max(2,7-Math.round(Math.log2((latStep||.09)/.09)));
 async function grid(){
  if(!gridLayer)return;
  const background=el('correction-show-grid').checked,values=el('correction-show-grid-values').checked;
  const version=++gridVersion;if((!background&&!values)||!gridData?.cells?.length){gridLayer.clearLayers();viewSignature='';return;}
  const requested=JSON.stringify([gridSignature,background,values,map.getCenter().lat,map.getCenter().lng,map.getZoom()]);if(requested===viewSignature)return;
  const c=map.getCenter().wrap();let value;try{value=await api('/api/grid/view',{lat:c.lat,lon:c.lng,half:8,map_coordinates:true});}catch(error){if(version===gridVersion)throw error;return;}if(version!==gridVersion)return;
  // Two steps above the zoom that draws the cells: at one step a cell is narrower
  // than the label, and neighbouring labels overlap and clip each other's names.
  const estimatedRenderer=gridRenderer||(gridRenderer=L.svg());
  const labelZoom=zoomFloor(value.lat_step)+2,next=L.layerGroup();
  const palette=getComputedStyle(document.documentElement);
  for(const cell of value.cells){const polygon=L.polygon(cell.polygon,{renderer:cell.reliable?undefined:estimatedRenderer,className:cell.reliable?'grid-reliable':'grid-estimated',dashArray:cell.reliable?null:'6 3',color:cell.reliable?'#185b91':'#965600',fillColor:palette.getPropertyValue(cell.reliable?'--grid-reliable-fill':'--grid-estimated-fill').trim(),weight:background?1:0,fillOpacity:background?.35:0,interactive:true}).addTo(next);polygon.on('click',e=>{if(e.originalEvent?.ctrlKey){L.DomEvent.stopPropagation(e.originalEvent);window.workflowUI.showCell(cell.cell);}});polygon.bindTooltip(()=>window.InterfacePreferences.t(cell.cell+' · '+(cell.reliable?'достоверные':'расчётные / недостоверные')+' · Ctrl+клик: открыть'),{direction:'top',offset:[0,0]});polygon.on('tooltipopen',()=>{const bounds=polygon.getBounds();polygon.getTooltip().setLatLng([bounds.getNorth(),bounds.getCenter().lng]);});const labelWidth=Math.min(128,Math.abs(map.latLngToLayerPoint(cell.polygon[1]).x-map.latLngToLayerPoint(cell.polygon[0]).x)-6);if(values&&map.getZoom()>=labelZoom&&labelWidth>=100){const div=document.createElement('div');div.className='grid-cell-label';const title=document.createElement('span');title.className='grid-cell-name';title.textContent=cell.cell;div.append(title);for(const [i,n]of [cell.values.lp1,cell.values.lp2].entries()){const span=document.createElement('span');span.className=i?'grid-lp2':'grid-lp1';span.textContent='ЛП'+(i+1)+' = '+(n==null?'—':format(n,true,2));div.append(span);}L.marker(polygon.getBounds().getCenter(),{interactive:false,icon:L.divIcon({className:'',html:div,iconSize:[labelWidth,56],iconAnchor:[Math.round(labelWidth/2),28]})}).addTo(next);}}

  const previous=gridLayer;gridLayer=next.addTo(map);map.removeLayer(previous);viewSignature=requested;el('grid-error').textContent='';
  const svg=map.getPanes().overlayPane.querySelector('svg');if(svg&&!svg.querySelector('#grid-hatch')){svg.insertAdjacentHTML('afterbegin','<defs><pattern id="grid-hatch" width="8" height="8" patternUnits="userSpaceOnUse"><rect width="8" height="8" fill="#f4bd75"/><path d="M-2 2L2 -2M0 8L8 0M6 10L10 6" stroke="#965600" stroke-width="1"/></pattern></defs>');}for(const path of map.getPanes().overlayPane.querySelectorAll('.grid-estimated'))path.setAttribute('fill','url(#grid-hatch)');

 }
 function stations(){if(map&&stationLayer)window.navigationUI?.renderStationOverlay(map,stationLayer,baselineLayer,{stations:el('correction-show-rns').checked,baselines:el('correction-show-baselines').checked});}
 function tracks(){if(map&&trackLayer)window.navigationUI?.renderTrackOverlay(map,trackLayer,{gnss:el('correction-show-gnss-track').checked,rns:el('correction-show-rns-track').checked,rns2:el('correction-show-rns2-track').checked});}
 async function refresh(data){
  gridData=data;if(!map||!gridLayer)return;
  const signature=JSON.stringify([data.work.id,data.work.lat_step,data.work.lon_step,data.work.radius,data.active,data.cells]);
  if(data.work.id!==workId){workId=data.work.id;shipPosition=null;markerSignature='';markers.clear();shipMarker=null;shipLayer.clearLayers();viewSignature='';await routes();tracks();}
  if(signature!==gridSignature){gridSignature=signature;viewSignature='';await grid();}
 }
 function live(data){
  if(!map)return;
  for(const key of ['status','cog','sog'])el('correction-'+key).textContent=el('map-'+key).textContent;
  const points=window.navigationUI?.instrumentPositions(data)||[];
  shipPosition=points.length?[points[0].map_position.lat,points[0].map_position.lon]:null;
  const ship=window.navigationUI?.shipPosition(),heading=window.navigationUI?.shipCourse()??null,showShip=window.MapDisplay?.get('ship')??true;
  const signature=JSON.stringify([points,ship,heading,showShip]);if(signature===markerSignature)return;markerSignature=signature;
  const active=new Set(points.map(p=>p.role));for(const [role,marker]of markers)if(!active.has(role)){shipLayer.removeLayer(marker);markers.delete(role);}
  if(ship&&showShip){const icon=window.OfflineChart.shipIcon(heading);if(!shipMarker)shipMarker=L.marker([ship.lat,ship.lon],{icon,title:'Судно'}).addTo(shipLayer);else shipMarker.setLatLng([ship.lat,ship.lon]).setIcon(icon);}else if(shipMarker){shipLayer.removeLayer(shipMarker);shipMarker=null;}
  for(const p of points){const style={pane:window.OfflineChart.receiverPane(map),radius:p.role==='gnss'?7:6,color:'#000000',fillColor:p.color,fillOpacity:.75,weight:2};let marker=markers.get(p.role);if(marker)marker.setLatLng([p.map_position.lat,p.map_position.lon]).setStyle(style).setTooltipContent(window.navigationUI.positionTooltip(p));else{marker=L.circleMarker([p.map_position.lat,p.map_position.lon],style).bindTooltip(window.navigationUI.positionTooltip(p)).addTo(shipLayer);markers.set(p.role,marker);}}
 }
 async function init(){
  map=L.map('corrections-map',{attributionControl:false,zoomControl:false,preferCanvas:true,minZoom:1,maxZoom:19,worldCopyJump:true}).setView([58,24],5);window.OfflineChart.smoothZoom(map);
  L.control.zoom({position:'topright'}).addTo(map);
  const response=await fetch('/world-land.geojson');if(!response.ok)throw Error('Карта недоступна.');
  window.OfflineChart.base(map,{world:await response.json(),error:message=>el('grid-error').textContent=message});
  window.OfflineChart.scale(map,async(a,b)=>(await api('/api/map/convert',{vector:[{lat:a.lat,lon:a.lng},{lat:b.lat,lon:b.lng}],map_coordinates:true})).distance);
  window.OfflineChart.controls(map,{menu:el('corrections-view').querySelector('.map-display-menu'),distance:async(a,b)=>(await api('/api/map/convert',{vector:[{lat:a.lat,lon:a.lng},{lat:b.lat,lon:b.lng}],map_coordinates:true})).distance});
  window.OfflineChart.cursorSettings(el('correction-cursor'));
  let cursorSequence=0;
  map.on('mousemove',event=>{const seq=++cursorSequence,p=event.latlng.wrap();window.navigationUI.showCursor({lat:p.lat,lon:p.lng},el('correction-cursor'),()=>seq===cursorSequence);});
  map.on('mouseout',()=>{cursorSequence++;el('correction-cursor').textContent='Курсор —';});
  map.on('click',event=>{if(!event.originalEvent?.ctrlKey)return;const p=event.latlng.wrap();window.workflowUI.showCell(null,{lat:p.lat,lon:p.lng});});
  el('correction-ship').addEventListener('click',()=>{if(shipPosition)map.panTo(shipPosition);});
  el('correction-world').addEventListener('click',()=>map.fitBounds(window.OfflineChart.limits,{animate:false}));
  routeLayer=L.layerGroup().addTo(map);gridLayer=L.layerGroup().addTo(map);trackLayer=L.layerGroup().addTo(map);shipLayer=L.layerGroup().addTo(map);stationLayer=L.layerGroup().addTo(map);baselineLayer=L.layerGroup().addTo(map);stations();
  map.on('dragstart',()=>window.MapDisplay?.follow(false));
  map.on('moveend',()=>grid().catch(e=>el('grid-error').textContent=e.message));
  el('correction-show-routes').addEventListener('change',()=>routes().catch(e=>el('grid-error').textContent=e.message));for(const id of ['correction-show-grid','correction-show-grid-values'])el(id).addEventListener('change',()=>grid().catch(e=>el('grid-error').textContent=e.message));
  for(const id of ['correction-show-rns','correction-show-baselines'])el(id).addEventListener('change',stations);
  el('correction-show-positions').addEventListener('change',()=>live(state.live));
  document.addEventListener('navigation-stations-changed',stations);
  document.addEventListener('navigation-positions-changed',()=>live(state.live));
  for(const role of ['gnss','rns','rns2'])el('correction-show-'+role+'-track').addEventListener('change',tracks);
  document.addEventListener('navigation-tracks-changed',tracks);
  new ResizeObserver(resize).observe(el('corrections-view'));
 }
 return {init,refresh,resize,live,routes,tracks,displayChanged:key=>{if(['init','points'].includes(key))run(routes);if(key==='init'){tracks();stations();}if(['init','ship'].includes(key))live(state.live);},getMapView:()=>map?{lat:map.getCenter().lat,lon:map.getCenter().lng,zoom:map.getZoom(),datum:'wgs84'}:null,setMapView:view=>{if(map&&view){map.invalidateSize({pan:false});map.setView([view.lat,view.lon],view.zoom,{animate:false});}}};
})();
