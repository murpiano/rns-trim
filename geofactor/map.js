/* Offline SK-42 overview. All overlay paths use the Krasovsky geodesic. */
'use strict';
window.GeoFactorMap=(()=>{
  let map,layers,bounds,lastResult=null,rmsBounds=null,rnsLayers,shipMarker,shipPosition,routeLayers,pointLayers,trackLayers,pickHandler=null,calculationMarker,pointDragCallback=null,draggingPoint=false;const embedded=new URL(location.href).searchParams.get('embedded')==='1';
  const G=window.GeoFactor,$=id=>document.getElementById(id),latlng=p=>[p.lat,p.lon];
  const token=name=>getComputedStyle(document.documentElement).getPropertyValue('--'+name).trim();
  function path(origin,bearing,length,steps=48){
    return Array.from({length:steps+1},(_,i)=>{const p=G.geod.Direct(origin.lat,origin.lon,bearing,length*i/steps);return [p.lat2,p.lon2];});
  }
  function connect(a,b,style){const inv=G.geod.Inverse(a.lat,a.lon,b.lat,b.lon);return L.polyline(path(a,inv.azi1,inv.s12),{...style,interactive:false}).addTo(layers);}
  function label(text){const span=document.createElement('span');span.textContent=text;return span;}
  function point(p,title,isShip=false){
    if(embedded&&isShip){if(!calculationMarker){const icon=L.divIcon({className:'factor-calculation-marker',html:'<span></span>',iconSize:[20,20],iconAnchor:[10,10]});calculationMarker=L.marker(latlng(p),{icon,draggable:true,title:'Перетащите точку расчёта',keyboard:true}).addTo(map);calculationMarker.on('dragstart',()=>{draggingPoint=true;});calculationMarker.on('drag',()=>{const q=calculationMarker.getLatLng().wrap();pointDragCallback?.({lat:q.lat,lon:q.lng});});calculationMarker.on('dragend',()=>{draggingPoint=false;const q=calculationMarker.getLatLng().wrap();pointDragCallback?.({lat:q.lat,lon:q.lng});});}else if(!draggingPoint)calculationMarker.setLatLng(latlng(p));return;}
    const marker=L.circleMarker(latlng(p),{radius:isShip?7:6,color:token('surface'),weight:2,fillColor:token(isShip?'secondary':'primary'),fillOpacity:1}).addTo(layers);if(!embedded||!isShip)marker.bindTooltip(label(title),{permanent:true,direction:isShip?'right':'top',offset:isShip?[12,0]:[0,-8],className:'factor-map-label'});
  }
  function angleDiagram(r){
    if(!r.angles||!r.observations?.length)return;
    const center=220,num=n=>n.toFixed(3),at=(bearing,radius)=>{const a=bearing*Math.PI/180;return [center+Math.sin(a)*radius,center-Math.cos(a)*radius];};
    const arc=(start,diff,radius,cls,color,text)=>{const begin=at(start,radius),end=at(start+diff,radius),middle=at(start+diff/2,radius+16),sweep=diff>=0?1:0;return `<g class="${cls}"><path class="diagram-arc${cls.startsWith('diagram-alpha')?' angle-arc':''}" d="M ${num(begin[0])} ${num(begin[1])} A ${radius} ${radius} 0 ${Math.abs(diff)>180?1:0} ${sweep} ${num(end[0])} ${num(end[1])}" fill="none" stroke="${color}" stroke-width="2.5"/><text x="${num(middle[0])}" y="${num(middle[1])}" text-anchor="middle" dominant-baseline="central" fill="${color}" stroke="#fff" stroke-width="4" paint-order="stroke" font-size="15" font-weight="700">${text}</text></g>`;};
    const first=r.observations[0].azimuth,alphas=r.observations.slice(1).map((station,i)=>{const diff=((station.azimuth-first+540)%360)-180;return arc(first,diff,i===0?105:70,'diagram-alpha'+(i+1),i===0?'#e00000':'#008000',i===0?'α₁':'α₂');}).join('');
    let gamma='';if(r.h&&r.h.every(v=>Math.hypot(...v)>=1e-12)&&Number.isFinite(r.crossing)){
      const toBearing=([north,east])=>Math.atan2(east,north)*180/Math.PI+90,start=toBearing(r.h[0]),second=toBearing(r.h[1]),diff=((second-start+270)%180+180)%180-90;
      const line=(bearing,color)=>{const a=at(bearing,205),b=at(bearing+180,205);return `<line x1="${num(a[0])}" y1="${num(a[1])}" x2="${num(b[0])}" y2="${num(b[1])}" stroke="${color}" stroke-width="2" stroke-dasharray="5 4"/>`;};
      gamma=`<g class="diagram-gamma">${line(start,'#e00000')}${line(start+diff,'#008000')}${arc(start,diff,37,'diagram-gamma-arc','#111','γ')}</g>`;
    }
    const svg=`<svg viewBox="0 0 440 440" width="440" height="440" aria-label="Схема углов α₁, α₂ и γ"><title>α — углы направлений на станции; γ — угол касательных ЛП</title>${gamma}${alphas}</svg>`;
    L.marker(latlng(r.point),{interactive:false,keyboard:false,icon:L.divIcon({className:'angle-diagram',html:svg,iconSize:[440,440],iconAnchor:[center,center]})}).addTo(layers);
  }
  function stations(rows){
    if(embedded)return;
    const colors=[token('primary'),token('secondary')];
    rows.slice(1).forEach((p,i)=>connect(rows[0],p,{color:colors[i],weight:3,className:'baseline baseline'+(i+1)}));
    rows.forEach((p,i)=>point(p,['ВЩ','ВМ1','ВМ2'][i]));
  }
  function fit(){if(bounds)map.fitBounds(bounds,{paddingTopLeft:[55,95],paddingBottomRight:[55,55],maxZoom:12,animate:false});}
  function clear(){if(!map)return;layers.clearLayers();if(calculationMarker&&!draggingPoint){map.removeLayer(calculationMarker);calculationMarker=null;}bounds=null;lastResult=null;rmsBounds=null;$('focus-point').disabled=true;$('map-state').textContent='Ввод изменён. Рассчитайте точку слева.';}
  function draw(r){
    layers.clearLayers();lastResult=r;rmsBounds=null;stations(r.observations);$('focus-point').disabled=false;
    const colors=['#e00000','#008000'],rows=r.observations;
    rows.forEach((p,i)=>connect(r.point,p,{color:i?colors[i-1]:token('muted'),weight:1.6,dashArray:'7 7',className:'station-ray station-ray-'+i}));
    if(r.finite&&r.rms>=0){
      for(const multiplier of [2,1]){
        const ring=Array.from({length:97},(_,i)=>{const p=G.geod.Direct(r.point.lat,r.point.lon,i*360/96,r.rms*multiplier);return [p.lat2,p.lon2];});
        const circle=L.polygon(ring,{color:token('danger'),weight:2,fillColor:token('danger'),fillOpacity:multiplier===2?.04:.12,dashArray:multiplier===2?'6 4':null,className:multiplier===2?'rms2-circle':'rms-circle'}).addTo(layers);
        circle.bindTooltip(label('Радиус '+(multiplier===2?'2σᵣ':'σᵣ')+': '+new Intl.NumberFormat(window.InterfacePreferences?.locale||'ru-RU',{minimumFractionDigits:3,maximumFractionDigits:3}).format(r.rms*multiplier)+' м'));
        if(multiplier===2)rmsBounds=circle.getBounds();
      }
    }
    angleDiagram(r);point(r.point,'Точка измерений',true);
    bounds=L.latLngBounds([latlng(r.point),...rows.map(latlng)]);if(!embedded)fit();
    $('map-state').textContent=r.finite?'СК-42 · точка, станции и углы рассчитаны.':'СК-42 · '+r.reason;
  }
  function init(rows){
    map=window.OfflineChart.sk42Map('geometry',G);if(embedded)map.on('dragstart',()=>window.parent.MapDisplay?.follow(false));
    routeLayers=L.layerGroup().addTo(map);trackLayers=L.layerGroup().addTo(map);pointLayers=L.layerGroup().addTo(map);layers=L.layerGroup().addTo(map);rnsLayers=L.layerGroup().addTo(map);stations(rows);bounds=L.latLngBounds(rows.map(latlng));fit();
    $('focus-point').addEventListener('click',()=>{
      if(!lastResult)return;
      if(lastResult.finite&&lastResult.rms>0&&rmsBounds)map.fitBounds(rmsBounds,{padding:[65,65],maxZoom:19,animate:false});
      else map.setView(latlng(lastResult.point),16,{animate:false});
    });
    $('focus-point').disabled=true;
    $('factor-focus-ship').addEventListener('click',()=>{if(shipPosition)map.panTo(shipPosition,{animate:false});else $('map-state').textContent='Положение судна пока неизвестно.';});
    $('world-map').addEventListener('click',()=>map.fitBounds(window.OfflineChart.limits,{padding:[10,10],animate:false}));
    $('fit-map').addEventListener('click',()=>{if(bounds)fit();else map.setView([58,24],5,{animate:false});});
    new ResizeObserver(()=>{map.invalidateSize({pan:false});if(!embedded)fit();}).observe($('geometry'));
  }
  function setSystems(systems){if(!rnsLayers)return;rnsLayers.clearLayers();const all=[];for(const item of systems){if(item.visible===false)continue;const m=item.model,points=['master','slave1','slave2'].map(k=>m[k]);if(points.some(p=>!p))continue;all.push(...points);for(const p of points.slice(1))L.polyline([latlng(points[0]),latlng(p)],{color:'#000',weight:2,className:'baseline',interactive:false}).addTo(rnsLayers);points.forEach((p,i)=>{const name=m.station_names?.[['master','slave1','slave2'][i]]||['ВЩ','ВМ1','ВМ2'][i],icon=L.divIcon({className:'factor-rns-station',html:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2 23 22H1Z" fill="#000"/></svg>',iconSize:[28,28],iconAnchor:[14,14]});L.marker(latlng(p),{icon,keyboard:false}).bindTooltip(label(name),{permanent:true,direction:'right',className:'factor-rns-label',offset:[20,0]}).addTo(rnsLayers);});}if(all.length){bounds=L.latLngBounds(all.map(latlng));if(!embedded)fit();}}
  let receiverMarkers={};
  function setReceivers(positions){if(!map)return;const active=new Set(positions.map(p=>p.role));for(const role of Object.keys(receiverMarkers))if(!active.has(role)){map.removeLayer(receiverMarkers[role]);delete receiverMarkers[role];}for(const p of positions){const style={pane:window.OfflineChart.receiverPane(map),radius:5,color:'#000000',fillColor:p.color,weight:2,fillOpacity:.65};if(!receiverMarkers[p.role])receiverMarkers[p.role]=L.circleMarker([p.lat,p.lon],style).bindTooltip(window.parent.navigationUI.positionTooltip(p)).addTo(map);else receiverMarkers[p.role].setLatLng([p.lat,p.lon]).setStyle(style).setTooltipContent(window.parent.navigationUI.positionTooltip(p));}}
  function setShip(p,visible=true){if(!map)return;if(p)shipPosition=latlng(p);if(!p||!visible){if(shipMarker){map.removeLayer(shipMarker);shipMarker=null;}return;}const heading=Number.isFinite(p.cog)?p.cog:null,icon=window.OfflineChart.shipIcon(heading);if(!shipMarker)shipMarker=L.marker(latlng(p),{icon,title:'Судно'}).addTo(map);else shipMarker.setLatLng(latlng(p)).setIcon(icon);}
  function pickPoint(callback){if(pickHandler){map.off('click',pickHandler);pickHandler=null;}$('geometry').classList.toggle('factor-picking',!!callback);if(!callback)return;pickHandler=event=>{const p=event.latlng.wrap();pickPoint(null);callback({lat:p.lat,lon:p.lng});};map.on('click',pickHandler);}
  function setWorkspace(doc,tracks){if(!embedded||!map)return;routeLayers.clearLayers();pointLayers.clearLayers();trackLayers.clearLayers();const visible=id=>(id||'base')==='base'?localStorage.getItem('map-base-layer-visible')!=='false':doc.layers?.find(l=>l.id===id)?.visible!==false,points=(doc.points||[]).filter(p=>!p.deleted&&p.visible!==false&&visible(p.layer)),routes=(doc.routes||[]).filter(r=>!r.deleted&&r.visible!==false&&visible(r.layer));if($('factor-show-routes').checked)for(const route of routes){const ps=points.filter(p=>p.route===route.id).sort((a,b)=>a.order-b.order);if(ps.length>1)L.polyline(ps.map(latlng),{color:'#788f9a',weight:1.5,interactive:false,className:'factor-route'}).addTo(routeLayers);}if($('factor-show-points').checked)for(const p of points){const route=p.route&&routes.find(r=>r.id===p.route);if(p.route&&!route)continue;const text=route?String((doc.points||[]).filter(q=>!q.deleted&&q.route===p.route&&(q.layer||'base')===(p.layer||'base')).sort((a,b)=>a.order-b.order).findIndex(q=>q.id===p.id)+1):({circle:'●',square:'■',diamond:'◆',flag:'⚑',triangle:'▲',star:'★',pin:'⌖',anchor:'⚓',buoy:'◉'}[(p.symbol||'circle').split(':')[0]]||'●'),node=document.createElement('span');node.className=route?'waypoint-symbol route-map-point':'plain-point-symbol';node.textContent=text;node.style.color=(p.symbol||'').split(':')[1]||'#202020';const marker=L.marker(latlng(p),{icon:L.divIcon({className:'',html:node,iconSize:[25,25],iconAnchor:[12,12]}),interactive:true}).addTo(pointLayers);OfflineChart.bindPointInfo(map,marker,p);if(p.show_label&&p.name)marker.bindTooltip(label(p.name),{permanent:true,direction:'right',className:'route-point-label',offset:[18,0]});}for(const path of doc.paths||[]){if(path.deleted||path.visible===false||!visible(path.layer))continue;let labelPlaced=false;for(const role of ['gnss','rns','rns2']){const style=path.styles?.[role]||{visible:true,color:role==='gnss'?'#125c78':role==='rns2'?'#ffffff':'#b35729',width:2,line:'solid'};if(style.visible===false||!visible(style.layer||path.layer)||!$('factor-show-'+role+'-track').checked)continue;const parts=new Map();let gap=0;for(const row of tracks[path.session]||[]){const prefix=role==='gnss'?'gnss':role==='rns2'?'rns2':'receiver',lat=row[prefix+'_lat'],lon=row[prefix+'_lon'];if(lat==null||lon==null){gap++;continue;}const key=(row.segment||1)+':'+gap;if(!parts.has(key))parts.set(key,[]);parts.get(key).push({lat,lon,utc:row.utc});}for(const coords of parts.values()){if(coords.length>1){const line=L.polyline(coords.map(p=>[p.lat,p.lon]),{color:style.color,weight:style.width,opacity:.8,dashArray:style.line==='dashed'?'8 6':style.line==='dotted'?'2 5':null,className:'factor-track factor-track-'+role}).addTo(trackLayers);OfflineChart.bindTrackTime(map,line,coords,path);}}if(path.show_label&&!labelPlaced)labelPlaced=OfflineChart.drawTrackLabel(map,trackLayers,path.name,[...parts.values()].flat());}}}
  return {init,draw,clear,fit,getMapView:()=>map?{lat:map.getCenter().lat,lon:map.getCenter().lng,zoom:map.getZoom(),datum:'sk42'}:null,setMapView:view=>{if(map&&view){map.invalidateSize({pan:false});map.setView([view.lat,view.lon],view.zoom,{animate:false});}},setSystems,setShip,setReceivers,setWorkspace,pickPoint,isPointDragging:()=>draggingPoint,onPointDrag:callback=>{pointDragCallback=callback;}};
})();
