/* Canonical offline chart appearance; each caller supplies data in its display datum. */
'use strict';
window.OfflineChart=(()=>{
 const LIMIT=85.0511287798066;
 function create(map,{world,copies=[-360,0,360]}){
  const css=getComputedStyle(map.getContainer()),color=name=>css.getPropertyValue('--chart-'+name).trim();
  const group=L.layerGroup();
  for(const [name,z] of [['worldLand',210],['detailLand',230]]){if(!map.getPane(name))map.createPane(name);const pane=map.getPane(name);pane.style.zIndex=z;pane.style.pointerEvents='none';}
  map.getContainer().style.background=color('water');
  for(const offset of copies)L.geoJSON(world,{pane:'worldLand',renderer:L.canvas({pane:'worldLand',padding:.2}),coordsToLatLng:c=>L.latLng(c[1],c[0]+offset),style:{color:color('coast'),weight:.8,fillColor:color('land'),fillOpacity:1},interactive:false}).addTo(group);
  return group;
 }
 /* Let Leaflet transform the canvas during zoom, then redraw once. */
 function smoothZoom(map){
  map.options.zoomSnap=.5;map.options.zoomDelta=.5;map.options.wheelPxPerZoomLevel=120;
  map.scrollWheelZoom.enable();
  return {cancel(){}};
 }
 function viewport(data){
  const polygons=[];
  for(const feature of data.features||[]){
   const geometry=feature.geometry;if(!geometry)continue;
   const parts=geometry.type==='MultiPolygon'?geometry.coordinates:geometry.type==='Polygon'?[geometry.coordinates]:[];
   for(const rings of parts){
    const outer=rings[0];if(!outer?.length)continue;
    let west=Infinity,east=-Infinity,south=Infinity,north=-Infinity;
    for(const [x,y] of outer){west=Math.min(west,x);east=Math.max(east,x);south=Math.min(south,y);north=Math.max(north,y);}
    polygons.push({rings,west,east,south,north});
   }
  }
  function clip(ring,b){
   let points=ring[0][0]===ring.at(-1)[0]&&ring[0][1]===ring.at(-1)[1]?ring.slice(0,-1):ring;
   for(const [axis,edge,sign] of [[0,b.west,1],[0,b.east,-1],[1,b.south,1],[1,b.north,-1]]){
    if(!points.length)break;
    const result=[];let a=points.at(-1),insideA=(a[axis]-edge)*sign>=0;
    for(const point of points){
     const insideB=(point[axis]-edge)*sign>=0;
     if(insideA!==insideB){const t=(edge-a[axis])/(point[axis]-a[axis]);const p=[a[0]+t*(point[0]-a[0]),a[1]+t*(point[1]-a[1])];p[axis]=edge;result.push(p);}
     if(insideB)result.push(point);
     a=point;insideA=insideB;
    }
    points=result;
   }
   if(points.length<3)return null;
   return [...points,points[0]];
  }
  return bounds=>{
   const b={west:bounds.getWest(),east:bounds.getEast(),south:bounds.getSouth(),north:bounds.getNorth()},visible=[];
   const offsets=[0];if(b.west< -180)offsets.push(-360);if(b.east>180)offsets.push(360);
   for(const offset of offsets)for(const polygon of polygons){
    if(polygon.east+offset<b.west||polygon.west+offset>b.east||polygon.north<b.south||polygon.south>b.north)continue;
    const shifted=ring=>offset?ring.map(([x,y])=>[x+offset,y]):ring;
    const outer=clip(shifted(polygon.rings[0]),b);if(!outer)continue;
    const rings=[outer];for(const hole of polygon.rings.slice(1)){const cut=clip(shifted(hole),b);if(cut)rings.push(cut);}
    visible.push(rings);
   }
   return {type:'Feature',properties:{},geometry:{type:'MultiPolygon',coordinates:visible}};
  };
 }
 /* Files are fetched and parsed once; embedded pages reuse the copy of the main window. */
 const sources=new Map(),host=(()=>{try{return window.parent!==window?window.parent.OfflineChart:null;}catch{return null;}})();
 function source(url){
  if(host?.source)return host.source(url);
  if(!sources.has(url))sources.set(url,fetch(url).then(response=>{if(!response.ok)throw Error('Карта недоступна.');return response.json();}).then(viewport).catch(e=>{sources.delete(url);throw e;}));
  return sources.get(url);
 }
 /* The chart of the "Карта" tab. `transform` moves [lon,lat] of fetched coast into the datum of the page;
    `detail` replaces the fetched coast in a standalone file. */
 function base(map,{world,detail=null,transform=null,files=true,error=()=>{}}){
  const overview=create(map,{world,copies:[0]});let wrapped=null;
  const images=files?[-360,0,360].map(offset=>L.imageOverlay('/world-land-flat.png',[[-LIMIT,-180+offset],[LIMIT,180+offset]],{pane:'worldLand',interactive:false})):[];
  const raster=L.layerGroup(images);let rasterReady=false,rasterFailed=!files;
  images[1]?.once('load',()=>{rasterReady=true;update();});
  images[1]?.once('error',()=>{rasterFailed=true;update();});
  map.createPane('highCoast');map.getPane('highCoast').style.zIndex=245;map.getPane('highCoast').style.pointerEvents='none';
  map.createPane('zoomPreview');map.getPane('zoomPreview').style.zIndex=249;map.getPane('zoomPreview').style.pointerEvents='none';
  const css=getComputedStyle(map.getContainer()),paint={color:css.getPropertyValue('--chart-coast').trim(),weight:1.1,fillColor:css.getPropertyValue('--chart-land').trim(),fillOpacity:1};
  const renderers={detail:L.canvas({pane:'detailLand',padding:.1}),coast:L.canvas({pane:'highCoast',padding:.1})};
  let globalSelect=null,globalLoading=null,globalLayer=null,globalCoverage=null,coastSelect=null,coastLoading=null,coastLayer=null,coastCoverage=null,highFailed=!files,zoomPreview=null,zoomTimer=null;
  const coverage=()=>map.getBounds().pad(.25),covers=(outer,inner)=>outer&&outer.contains(inner);
  const local=()=>viewport({features:[...world.features,...(detail?.features||[])]});
  const shifted=select=>!transform?select:bounds=>{
   const feature=select(L.latLngBounds([bounds.getSouth()-.02,bounds.getWest()-.02],[bounds.getNorth()+.02,bounds.getEast()+.02]));
   return {...feature,geometry:{type:'MultiPolygon',coordinates:feature.geometry.coordinates.map(rings=>rings.map(ring=>ring.map(transform)))}};
  };
  const show=layer=>{if(layer&&!map.hasLayer(layer))layer.addTo(map);},hide=layer=>{if(layer&&map.hasLayer(layer))map.removeLayer(layer);};
  function replace(layer,select,pane,previous){
   const bounds=coverage();if(covers(previous,bounds)){show(layer);return [layer,previous];}
   const next=L.geoJSON(select(bounds),{pane,renderer:renderers[pane==='highCoast'?'coast':'detail'],style:paint,interactive:false}).addTo(map);
   if(layer)map.removeLayer(layer);
   return [next,bounds];
  }
  function showOverview(view){
   const wrap=view.getWest()< -180||view.getEast()>180;
   if(wrap&&!wrapped)wrapped=create(map,{world});
   show(wrap?wrapped:overview);hide(wrap?overview:wrapped);
  }
  function update(){
   const size=map.getSize();if(zoomPreview||!size.x||!size.y)return;
   const view=map.getBounds(),zoom=map.getZoom(),high=zoom>=8&&view.getWest()>=7&&view.getEast()<=33&&view.getSouth()>=52&&view.getNorth()<=67;
   if(zoom<=4){
    if(!rasterFailed)show(raster);
    if(rasterReady){hide(overview);hide(wrapped);}else showOverview(view);
    hide(globalLayer);hide(coastLayer);
    return;
   }
   hide(raster);
   if(high&&!coastSelect&&!coastLoading&&!highFailed)coastLoading=source('/baltic-coast-full.geojson').then(select=>{coastSelect=shifted(select);update();}).catch(e=>{highFailed=true;error(e.message);});
   if(zoom>=6&&!globalSelect&&!globalLoading)globalLoading=(files?source('/world-land-10m.geojson').catch(()=>detail?null:source('/baltic.geojson')):Promise.resolve(null)).then(select=>{globalSelect=select?shifted(select):local();update();}).catch(e=>error(e.message));
   if(high&&coastSelect){
    [coastLayer,coastCoverage]=replace(coastLayer,coastSelect,'highCoast',coastCoverage);
    hide(globalLayer);hide(overview);hide(wrapped);
   }else if(zoom>=6&&globalSelect){
    [globalLayer,globalCoverage]=replace(globalLayer,globalSelect,'detailLand',globalCoverage);
    hide(coastLayer);hide(overview);hide(wrapped);
   }else{showOverview(view);hide(globalLayer);hide(coastLayer);}
  }
  function finishZoom(){
   if(!zoomPreview)return;
   const preview=zoomPreview;zoomPreview=null;
   update();if(preview.overlay)map.removeLayer(preview.overlay);
  }
  map.on('zoomstart',()=>{
   clearTimeout(zoomTimer);
   if(zoomPreview)return;
   const layer=coastLayer&&map.hasLayer(coastLayer)?coastLayer:globalLayer&&map.hasLayer(globalLayer)?globalLayer:null;
   const renderer=layer===coastLayer?renderers.coast:renderers.detail;
   let overlay=null;
   if(layer&&renderer._container?.width&&renderer._bounds){
    const bounds=renderer._bounds,sw=map.layerPointToLatLng([bounds.min.x,bounds.max.y]),ne=map.layerPointToLatLng([bounds.max.x,bounds.min.y]);
    overlay=L.imageOverlay(renderer._container.toDataURL('image/png'),[sw,ne],{pane:'zoomPreview',interactive:false}).addTo(map);
    map.removeLayer(layer);
   }
   zoomPreview={overlay};
  });
  map.on('zoomend',()=>{clearTimeout(zoomTimer);zoomTimer=setTimeout(finishZoom,220);});
  map.on('zoomend moveend',update);map.whenReady(update);
 }
 /* `distance(a,b)` returns metres or a promise of metres between two points of the map. */
 function scale(map,distance){
  const control=L.control({position:'bottomleft'});let bar,version=0;
  control.onAdd=()=>{const box=L.DomUtil.create('div','leaflet-control-scale');bar=L.DomUtil.create('div','leaflet-control-scale-line',box);return box;};control.addTo(map);
  async function update(){
   if(map.getSize().x<120)return;
   const seq=++version,y=map.getSize().y/2,a=map.containerPointToLatLng([0,y]).wrap(),b=map.containerPointToLatLng([120,y]).wrap();
   try{
    const metres=await distance(a,b);if(seq!==version||!metres)return;
    const power=10**Math.floor(Math.log10(metres)),unit=metres/power,n=(unit>=5?5:unit>=2?2:1)*power;
    bar.style.width=(120*n/metres)+'px';bar.textContent=n>=1000?n/1000+' км':n+' м';
   }catch{bar.textContent='—';}
  }
  map.on('moveend resize',update);map.whenReady(update);
 }
 /* Geometric-factor and geodesic pages: the same chart in SK-42, the datum of their inputs. */
 function sk42Map(id,G){
  const map=L.map(id,{attributionControl:false,zoomControl:false,minZoom:1,maxZoom:19,worldCopyJump:true}).setView([58,24],5);
  L.control.zoom({position:'topright'}).addTo(map);smoothZoom(map);
  base(map,{world:window.GeoFactorWorldCoast,detail:window.GeoFactorCoast,transform:G.mapToSk42,files:location.protocol!=='file:'});
  scale(map,(a,b)=>G.geod.Inverse(a.lat,a.lng,b.lat,b.lng).s12);
  const cursor=document.getElementById('map-cursor'),text=value=>{const n=Math.round(Math.abs(value)*6e6)/1e5,d=Math.floor(n/60);return (value<0?'-':'')+d+'° '+(n-d*60).toFixed(5).padStart(8,'0')+'′';};
  map.on('mousemove',event=>{const p=event.latlng.wrap();cursor.textContent='Курсор СК-42 · '+text(p.lat)+' '+text(p.lng);});
  map.on('mouseout',()=>{cursor.textContent='Курсор —';});
  return map;
 }
 function bindTrackTime(map,line,points){
  const formatter=new Intl.DateTimeFormat('ru-RU',{timeZone:'UTC',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'});
  let frame=0,pointer=null,cachedZoom=null,projected=[];
  line.bindTooltip('Время отсутствует',{sticky:true,direction:'top'});
  line.on('mousemove',event=>{
   pointer=event.latlng;if(frame)return;
   frame=requestAnimationFrame(()=>{
    frame=0;if(!pointer)return;const zoom=map.getZoom();if(zoom!==cachedZoom){projected=points.map(point=>map.project([point.lat,point.lon],zoom));cachedZoom=zoom;}const cursor=map.project(pointer,zoom);let nearest=null,distance=Infinity;
    for(let i=0;i<points.length;i++){const position=projected[i],dx=position.x-cursor.x,dy=position.y-cursor.y,d=dx*dx+dy*dy;if(d<distance){distance=d;nearest=points[i];}}
    const date=nearest?.utc?new Date(nearest.utc):null;
    line.setTooltipContent(date&&!Number.isNaN(date.getTime())?formatter.format(date)+' UTC':'Время отсутствует');
   });
  });
  line.on('mouseout remove',()=>{pointer=null;if(frame){cancelAnimationFrame(frame);frame=0;}});
 }
 return {create,smoothZoom,viewport,source,base,scale,sk42Map,bindTrackTime,limits:[[-LIMIT,-180],[LIMIT,180]]};
})();
