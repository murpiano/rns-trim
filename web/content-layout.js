/* Per-tab content scale and proportional panel resizing; independent of scenarios. */
(()=>{
 'use strict';
 const owner=window.parent===window?window:window.parent;
 if(owner!==window){owner.interfaceZoom?.registerFrame(window);return;}
 const KEY='rns-trim-content-layout',views=new Set(['map','measurement','calculator','geodesic','corrections','track-analysis','analysis','points']);
 let saved;try{saved=JSON.parse(localStorage.getItem(KEY));}catch{}
 const settings={views:saved?.views||{},panels:saved?.panels||{}};
 const clamp=n=>Math.max(.5,Math.min(2,Number(n)||1));
 let active='map',scheduled=false;
 const frames=new Set(),panels=new Map();
 const persist=()=>{try{localStorage.setItem(KEY,JSON.stringify(settings));}catch{}};
 const current=()=>document.querySelector('.tabs [data-view].active')?.dataset.view||active;
 const fixed=()=>['track-analysis','analysis'].includes(active);
 const factor=()=>fixed()?1:clamp(settings.views[active]||1);
 function constrainPanels(){
  for(const [node] of panels){
   if(!node.getClientRects().length)continue;
   const win=node.ownerDocument.defaultView,box=node.getBoundingClientRect(),ratio=box.width/node.offsetWidth||1;
   let bottom=win.innerHeight-32;
   const widgets=document.querySelector('.map-info-widgets');
   if(widgets&& !node.closest('.map-info-widgets') && !node.matches('.rns-map-tools')){
    const w=widgets.getBoundingClientRect();
    if(w.width&&box.left<w.right&&box.right>w.left&&w.top>box.top+80)bottom=Math.min(bottom,w.top-8);
   }
   node.style.setProperty('--panel-available-height',Math.max(80,(bottom-Math.max(0,box.top))/ratio)+'px');
  }
 }
 window.addEventListener('resize',()=>requestAnimationFrame(constrainPanels));
 function refreshMaps(){constrainPanels();window.navigationUI?.resize();window.correctionsMap?.resize();for(const frame of frames)frame.dispatchEvent(new frame.Event('resize'));window.dispatchEvent(new Event('content-layout-changed'));}
 function apply(){
  const value=factor(),section=document.getElementById(active+'-view');
  if(section){section.style.zoom=String(value);section.style.setProperty('--content-scale',value);}
  for(const frame of frames){frame.document.documentElement.style.setProperty('--content-scale',value);}
  scan();for(const [node,info] of panels){if(node.isConnected)applyPanel(node,info);}
  requestAnimationFrame(refreshMaps);
 }
 function activate(view){if(!views.has(view))return;active=view;apply();}
 function setFactor(value){if(fixed()){apply();return;}settings.views[active]=clamp(value);persist();apply();}
 function change(view,direction){active=views.has(view)?view:current();setFactor(direction==='reset'?1:factor()+(direction==='in'?.1:-.1));}
 function applyPanel(node,info){
  const scale=clamp(settings.panels[active+':'+info.key]||1);
  if(scale!==1&&node.getClientRects().length){if(!info.baseWidths[active]){node.style.width=info.width;node.style.maxWidth=info.maxWidth;node.style.zoom='1';info.baseWidths[active]=node.offsetWidth;}if(info.baseWidths[active]){node.style.width=info.baseWidths[active]+'px';node.style.maxWidth='none';node.style.maxHeight='none';}}else if(scale===1){node.style.width=info.width;node.style.maxWidth=info.maxWidth;node.style.maxHeight=info.maxHeight;}
  node.style.zoom=String(scale);node.dataset.panelScale=String(scale);
  node.style.setProperty('--panel-scale',scale);
 }
 function attach(node,key){
  if(panels.has(node))return;
  if(node.closest('[data-scalable-panel]'))return;
  const doc=node.ownerDocument,win=doc.defaultView;
  node.dataset.scalablePanel='true';
  const info={key,width:node.style.width,maxWidth:node.style.maxWidth,maxHeight:node.style.maxHeight,baseWidths:{}};panels.set(node,info);
  if(win.getComputedStyle(node).position==='static')node.style.position='relative';
  const handle=doc.createElement('button');handle.type='button';handle.className='panel-scale-handle';
  handle.title='Изменить размер блока';handle.setAttribute('aria-label','Изменить размер блока');handle.setAttribute('aria-keyshortcuts','ArrowUp ArrowDown ArrowLeft ArrowRight');
  handle.setAttribute('data-resize-grip','true');
  node.append(handle);const pin=()=>{handle.style.transform=`translate(${node.scrollLeft}px,${node.scrollTop}px)`;};node.addEventListener('scroll',pin,{passive:true});let drag=null;
  handle.addEventListener('pointerdown',event=>{
   if(event.button!==0)return;event.preventDefault();event.stopPropagation();
   const box=node.getBoundingClientRect();drag={x:event.clientX,y:event.clientY,width:box.width,height:box.height,scale:Number(node.dataset.panelScale)||1};handle.setPointerCapture(event.pointerId);
  });
  const update=value=>{settings.panels[active+':'+key]=clamp(value);applyPanel(node,info);refreshMaps();};
  handle.addEventListener('pointermove',event=>{if(!drag)return;const dx=(event.clientX-drag.x)/drag.width,dy=(event.clientY-drag.y)/drag.height;update(drag.scale*(1+(Math.abs(dx)>Math.abs(dy)?dx:dy)));});
  const stop=event=>{if(!drag)return;drag=null;persist();if(handle.hasPointerCapture(event.pointerId))handle.releasePointerCapture(event.pointerId);};
  handle.addEventListener('pointerup',stop);handle.addEventListener('pointercancel',stop);
  handle.addEventListener('dblclick',event=>{event.preventDefault();update(1);persist();});
  handle.addEventListener('keydown',event=>{if(!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Home'].includes(event.key))return;event.preventDefault();event.stopPropagation();update(event.key==='Home'?1:(Number(node.dataset.panelScale)||1)+(['ArrowUp','ArrowRight'].includes(event.key)?.05:-.05));persist();});
  applyPanel(node,info);
 }
 function scan(){
  for(const node of panels.keys())if(!node.isConnected)panels.delete(node);
  const docs=[document,...[...frames].map(frame=>frame.document)];
  for(const doc of docs){
   const list=[...doc.querySelectorAll('.receiver,.measurement-delta,.map-popup,.panel')];
   list.forEach(node=>{
    if(node.closest('#track-analysis-view,#analysis-view')||node.closest('dialog')||node.matches('.map-panel,.chart-frame,.measurement-controls,.logging-bar,.measurement-summary,.map-toolbar,.map-info-widget,.rns-map-tools,#map-ship-widget')||(node.closest('.leaflet-container')&&!node.matches('.rns-map-tools')))return;
    const prefix=doc===document?'main':doc.body.classList.contains('geodesic-app')?'geodesic':'calculator';
    attach(node,prefix+':'+(node.id||[...node.classList].filter(c=>c!=='instrument-collapsed').join('.')));
   });
  }
 }
 function scheduleScan(){if(scheduled)return;scheduled=true;requestAnimationFrame(()=>{scheduled=false;scan();});}
 function registerFrame(frame){frames.add(frame);new frame.MutationObserver(scheduleScan).observe(frame.document.body,{childList:true,subtree:true});apply();}
 function resetAll(){settings.views={};settings.panels={};persist();for(const view of views){const section=document.getElementById(view+'-view');if(section){section.style.zoom='1';section.style.setProperty('--content-scale','1');}}for(const info of panels.values())info.baseWidths={};apply();}
 document.getElementById('interface-scale-reset')?.addEventListener('click',resetAll);
 window.interfaceZoom={activate,change,setFactor,registerFrame,factor,settings,resetAll};
 new MutationObserver(scheduleScan).observe(document.body,{childList:true,subtree:true});
 activate(current());
})();
