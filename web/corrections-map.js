'use strict';
window.correctionsMap=(()=>{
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
  const version=++gridVersion;if(!el('correction-show-grid').checked||map.getZoom()<zoomFloor(gridData?.work?.lat_step)){gridLayer.clearLayers();viewSignature='';return;}
  const requested=JSON.stringify([gridSignature,map.getCenter().lat,map.getCenter().lng,map.getZoom()]);if(requested===viewSignature)return;
  const c=map.getCenter().wrap();let value;try{value=await api('/api/grid/view',{lat:c.lat,lon:c.lng,half:8,map_coordinates:true});}catch(error){if(version===gridVersion)throw error;return;}if(version!==gridVersion)return;
  // Two steps above the zoom that draws the cells: at one step a cell is narrower
  // than the label, and neighbouring labels overlap and clip each other's names.
  const labelZoom=zoomFloor(value.lat_step)+2,next=L.layerGroup();
  for(const cell of value.cells){const polygon=L.polygon(cell.polygon,{color:cell.approved?'#24704e':'#7f998d',weight:1,fillOpacity:cell.approved?.08:0,interactive:false}).addTo(next);if(cell.approved&&map.getZoom()>=labelZoom){const div=document.createElement('div');div.className='grid-cell-label';
   // The square's own name first, then what to enter: LP1 red above, LP2 green below.
   const title=document.createElement('span');title.className='grid-cell-name';title.textContent=cell.cell;div.append(title);
   for(const [i,n] of [cell.approved.lp1,cell.approved.lp2].entries()){const span=document.createElement('span');span.className=i?'grid-lp2':'grid-lp1';span.textContent=format(n);div.append(span);}L.marker(polygon.getBounds().getCenter(),{interactive:false,icon:L.divIcon({className:'',html:div,iconSize:[82,44],iconAnchor:[41,22]})}).addTo(next);}}
  const previous=gridLayer;gridLayer=next.addTo(map);map.removeLayer(previous);viewSignature=requested;el('grid-error').textContent='';
 }
 function stations(){if(map&&stationLayer)window.navigationUI?.renderStationOverlay(map,stationLayer,baselineLayer,{stations:el('correction-show-rns').checked,baselines:el('correction-show-baselines').checked});}
 function tracks(){if(map&&trackLayer)window.navigationUI?.renderTrackOverlay(map,trackLayer,{gnss:el('correction-show-gnss-track').checked,rns:el('correction-show-rns-track').checked,rns2:el('correction-show-rns2-track').checked});}
 async function refresh(data){
  gridData=data;if(!map||!gridLayer)return;
  const signature=JSON.stringify([data.work.id,data.work.lat_step,data.work.lon_step,data.cells]);
  if(data.work.id!==workId){workId=data.work.id;shipPosition=null;markerSignature='';markers.clear();shipMarker=null;shipLayer.clearLayers();viewSignature='';await routes();tracks();}
  if(signature!==gridSignature){gridSignature=signature;viewSignature='';await grid();}
 }
 function live(data){
  if(!map)return;
  for(const key of ['status','cog','sog'])el('correction-'+key).textContent=el('map-'+key).textContent;
  const points=window.navigationUI?.instrumentPositions(data)||[];
  shipPosition=points.length?[points[0].map_position.lat,points[0].map_position.lon]:null;
  const ship=window.navigationUI?.shipPosition(),heading=window.navigationUI?.shipCourse()||0,showShip=window.MapDisplay?.get('ship')??true;
  const signature=JSON.stringify([points,ship,heading,showShip]);if(signature===markerSignature)return;markerSignature=signature;
  const active=new Set(points.map(p=>p.role));for(const [role,marker]of markers)if(!active.has(role)){shipLayer.removeLayer(marker);markers.delete(role);}
  if(ship&&showShip){const icon=L.divIcon({className:'',html:`<svg viewBox="0 0 24 34" class="ship-symbol" style="transform:rotate(${heading}deg)" aria-hidden="true"><path d="M12 2L22 29 12 24 2 29Z"/></svg>`,iconSize:[36,51],iconAnchor:[18,25]});if(!shipMarker)shipMarker=L.marker([ship.lat,ship.lon],{icon,title:'Судно'}).addTo(shipLayer);else shipMarker.setLatLng([ship.lat,ship.lon]).setIcon(icon);}else if(shipMarker){shipLayer.removeLayer(shipMarker);shipMarker=null;}
  for(const p of points){const style={radius:p.role==='gnss'?7:6,color:p.color,fillColor:p.color,fillOpacity:.75,weight:2};let marker=markers.get(p.role);if(marker)marker.setLatLng([p.map_position.lat,p.map_position.lon]).setStyle(style).setTooltipContent(window.navigationUI.positionTooltip(p));else{marker=L.circleMarker([p.map_position.lat,p.map_position.lon],style).bindTooltip(window.navigationUI.positionTooltip(p)).addTo(shipLayer);markers.set(p.role,marker);}}
 }
 async function init(){
  map=L.map('corrections-map',{attributionControl:false,zoomControl:false,preferCanvas:true,minZoom:1,maxZoom:19,worldCopyJump:true}).setView([58,24],5);window.OfflineChart.smoothZoom(map);
  L.control.zoom({position:'topright'}).addTo(map);
  const response=await fetch('/world-land.geojson');if(!response.ok)throw Error('Карта недоступна.');
  window.OfflineChart.base(map,{world:await response.json(),error:message=>el('grid-error').textContent=message});
  window.OfflineChart.scale(map,async(a,b)=>(await api('/api/map/convert',{vector:[{lat:a.lat,lon:a.lng},{lat:b.lat,lon:b.lng}],map_coordinates:true})).distance);
  let cursorSequence=0;
  map.on('mousemove',event=>{const seq=++cursorSequence,p=event.latlng.wrap();window.navigationUI.showCursor({lat:p.lat,lon:p.lng},el('correction-cursor'),()=>seq===cursorSequence);});
  map.on('mouseout',()=>{cursorSequence++;el('correction-cursor').textContent='Курсор —';});
  map.on('click',event=>{const p=event.latlng.wrap();run(async()=>{
   const value=await api('/api/grid/view',{lat:p.lat,lon:p.lng,half:1,map_coordinates:true});
   window.workflowUI.showCell(value.current,{lat:p.lat,lon:p.lng});
  });});
  el('correction-ship').addEventListener('click',()=>{if(shipPosition)map.panTo(shipPosition);});
  el('correction-world').addEventListener('click',()=>map.fitBounds(window.OfflineChart.limits,{animate:false}));
  routeLayer=L.layerGroup().addTo(map);gridLayer=L.layerGroup().addTo(map);trackLayer=L.layerGroup().addTo(map);shipLayer=L.layerGroup().addTo(map);stationLayer=L.layerGroup().addTo(map);baselineLayer=L.layerGroup().addTo(map);stations();
  map.on('dragstart',()=>window.MapDisplay?.follow(false));
  map.on('moveend',()=>grid().catch(e=>el('grid-error').textContent=e.message));
  el('correction-show-routes').addEventListener('change',()=>routes().catch(e=>el('grid-error').textContent=e.message));el('correction-show-grid').addEventListener('change',()=>grid().catch(e=>el('grid-error').textContent=e.message));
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
