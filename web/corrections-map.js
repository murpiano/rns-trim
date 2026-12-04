'use strict';
window.correctionsMap=(()=>{
 const el=id=>document.getElementById(id);
 const color=(role,fallback)=>window.instrumentProfile?.color(role)||fallback,name=role=>window.instrumentProfile?.name(role)||(role==='gnss'?'ГНСС':'РНС');
 let map,routeLayer,gridLayer,shipLayer,trackLayer,workId='',gridVersion=0,track=[],lastTrackKey='',lastPosition=null,gridData=null,shipPosition=null;
 function resize(){setTimeout(()=>map?.invalidateSize({animate:false}),0);}
 const run=fn=>fn().catch(e=>el('grid-error').textContent=e.message);
 async function routes(){
  routeLayer.clearLayers();if(!el('correction-show-routes').checked)return;
  const doc=await api('/api/map-workspace'),points=(doc.points||[]).filter(p=>!p.deleted),converted=points.length?await api('/api/map/convert',{points}):{points:[]};
  points.forEach((p,i)=>p.map_position=converted.points[i]);
  for(const route of doc.routes||[]){if(route.deleted)continue;const ordered=points.filter(p=>p.route===route.id).sort((a,b)=>a.order-b.order);if(ordered.length>1)L.polyline(ordered.map(p=>[p.map_position.lat,p.map_position.lon]),{color:'#125c78',weight:2,interactive:false}).addTo(routeLayer);}
  for(const p of points)L.circleMarker([p.map_position.lat,p.map_position.lon],{radius:4,color:'#125c78',fillColor:'#fff',fillOpacity:1,weight:2,interactive:false}).bindTooltip(p.name).addTo(routeLayer);
 }
 // Legible zoom scales with the cell's latitude step: 0.09 degrees (about 10 km) needs
 // zoom 7, a step eight times that is readable three steps further out.
 const zoomFloor=latStep=>Math.max(2,7-Math.round(Math.log2((latStep||.09)/.09)));
 async function grid(){
  if(!gridLayer)return;
  const version=++gridVersion;gridLayer.clearLayers();if(!el('correction-show-grid').checked||map.getZoom()<zoomFloor(gridData?.work?.lat_step))return;
  const c=map.getCenter().wrap(),value=await api('/api/grid/view',{lat:c.lat,lon:c.lng,half:8,map_coordinates:true});if(version!==gridVersion)return;
  // Two steps above the zoom that draws the cells: at one step a cell is narrower
  // than the label, and neighbouring labels overlap and clip each other's names.
  const labelZoom=zoomFloor(value.lat_step)+2;
  for(const cell of value.cells){const polygon=L.polygon(cell.polygon,{color:cell.approved?'#24704e':'#7f998d',weight:1,fillOpacity:cell.approved?.08:0,interactive:false}).addTo(gridLayer);if(cell.approved&&map.getZoom()>=labelZoom){const div=document.createElement('div');div.className='grid-cell-label';
   // The square's own name first, then what to enter: LP1 red above, LP2 green below.
   const title=document.createElement('span');title.className='grid-cell-name';title.textContent=cell.cell;div.append(title);
   for(const [i,n] of [cell.approved.lp1,cell.approved.lp2].entries()){const span=document.createElement('span');span.className=i?'grid-lp2':'grid-lp1';span.textContent=format(n);div.append(span);}L.marker(polygon.getBounds().getCenter(),{interactive:false,icon:L.divIcon({className:'',html:div,iconSize:[82,44],iconAnchor:[41,22]})}).addTo(gridLayer);}}
 }
 async function refresh(data){gridData=data;if(!map||!gridLayer)return;if(data.work.id!==workId){workId=data.work.id;track=[];lastTrackKey='';lastPosition=null;shipLayer.clearLayers();trackLayer.clearLayers();const converted=await api('/api/map/convert',{points:[data.work]});map.setView([converted.points[0].lat,converted.points[0].lon],Math.max(3,9-Math.round(Math.log2((data.work.radius||50000)/50000))),{animate:false});await routes();}await grid();resize();}
 function live(data){if(!map)return;for(const name of ['status','cog','sog'])el('correction-'+name).textContent=el('map-'+name).textContent;if(!data.running)return;const fix=data.gnss?.fix,p=data.measurement?.map_position;shipPosition=fix?.map_position?[fix.map_position.lat,fix.map_position.lon]:p?[p.lat,p.lon]:shipPosition;shipLayer.clearLayers();if(fix?.map_position)L.circleMarker([fix.map_position.lat,fix.map_position.lon],{radius:7,color:color('gnss','#125c78'),fillColor:color('gnss','#125c78'),fillOpacity:.75,weight:2}).bindTooltip(name('gnss')).addTo(shipLayer);if(p&&el('correction-show-rns').checked)L.circleMarker([p.lat,p.lon],{radius:6,color:color('rns','#b35729'),fillColor:color('rns','#b35729'),fillOpacity:.7,weight:2}).bindTooltip(name('rns')).addTo(shipLayer);
  if(fix?.map_position&&el('correction-show-gnss-track').checked){const key=[fix.time,fix.lat,fix.lon].join('|');if(key!==lastTrackKey){lastTrackKey=key;track.push([fix.map_position.lat,fix.map_position.lon]);if(track.length>10000)track.shift();trackLayer.clearLayers();if(track.length>1)L.polyline(track,{color:color('gnss','#125c78'),weight:2,interactive:false}).addTo(trackLayer);}}
  else if(!el('correction-show-gnss-track').checked)trackLayer.clearLayers();
  if(fix?.map_position&&!lastPosition){map.panTo([fix.map_position.lat,fix.map_position.lon],{animate:false});lastPosition=true;}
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
  routeLayer=L.layerGroup().addTo(map);gridLayer=L.layerGroup().addTo(map);trackLayer=L.layerGroup().addTo(map);shipLayer=L.layerGroup().addTo(map);
  map.on('moveend',()=>grid().catch(e=>el('grid-error').textContent=e.message));
  el('correction-show-routes').addEventListener('change',()=>routes().catch(e=>el('grid-error').textContent=e.message));el('correction-show-grid').addEventListener('change',()=>grid().catch(e=>el('grid-error').textContent=e.message));
  for(const id of ['correction-show-rns','correction-show-gnss-track'])el(id).addEventListener('change',()=>{live(state.live);});
  new ResizeObserver(resize).observe(el('corrections-view'));
 }
 return {init,refresh,resize,live,routes};
})();
