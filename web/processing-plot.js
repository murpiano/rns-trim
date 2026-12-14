/* Canvas charts of the "Обсчёт" tab: lines, points, bars; hover, zoom, exclusion by frame. */
'use strict';
window.ProcessingPlot=(()=>{
 const INK='#172d40',MUTED='#5a6f7e',GRID='#e6edf0',AXIS='#c3cfd6',FONT='10px Segoe UI, Arial, sans-serif';
 const translated=s=>window.InterfacePreferences?.t(String(s))||String(s);
 const drawText=(context,value,...args)=>context.fillText(translated(value),...args);
 const comma=s=>(window.InterfacePreferences?.locale==='ru-RU'?String(s).replace('.',','):String(s)).replace('-','−');
 function ticks(lo,hi,count){const span=hi-lo;if(!(span>0))return [lo];const raw=span/Math.max(1,count),p=10**Math.floor(Math.log10(raw)),u=raw/p,step=(u>5?10:u>2?5:u>1?2:1)*p,out=[];for(let v=Math.ceil(lo/step-1e-9)*step;v<=hi+step*1e-9;v+=step)out.push(Math.abs(v)<step*1e-9?0:v);return out;}
 const STEPS=[1,2,5,10,15,30,60,120,300,600,900,1800,3600,7200,10800,21600,43200,86400,172800,432000,864000,2592000,7776000,31536000];
 function timeTicks(lo,hi,count){const need=(hi-lo)/1000/Math.max(1,count),step=(STEPS.find(s=>s>=need)||STEPS.at(-1))*1000,out=[];for(let v=Math.ceil(lo/step)*step;v<=hi;v+=step)out.push(v);return out;}
 const two=n=>String(n).padStart(2,'0');
 function clock(ms,span){const d=new Date(ms),day=two(d.getUTCDate())+'.'+two(d.getUTCMonth()+1),t=two(d.getUTCHours())+':'+two(d.getUTCMinutes());return span>3*864e5?day:span>864e5?day+' '+t:span<600e3?t+':'+two(d.getUTCSeconds()):t;}
 const stamp=ms=>{const d=new Date(ms);return two(d.getUTCDate())+'.'+two(d.getUTCMonth()+1)+'.'+d.getUTCFullYear()+' '+two(d.getUTCHours())+':'+two(d.getUTCMinutes())+':'+two(d.getUTCSeconds());};
 function label(v,step){if(v===0)return '0';const digits=step>=1?0:Math.min(8,Math.ceil(-Math.log10(step)-1e-9)),a=Math.abs(v);if(a>=1e6||(a<1e-4&&a>0))return comma(v.toExponential(1));return comma(v.toFixed(digits));}
 const tip=(()=>{let node;return ()=>{if(!node){node=document.createElement('div');node.className='processing-tip';node.hidden=true;document.body.appendChild(node);}return node;};})();

 class Plot{
  /* series: {name,color,type:'line'|'dot'|'cross'|'bar'|'range',x,y,y2,idx,group,width,dash,size,alpha,quiet}. */
  constructor(box,options){
   this.box=box;this.o={height:190,xType:'num',...options};this.link=this.o.link||null;this.view=null;
   box.classList.add('processing-plot');box.replaceChildren();
   const head=document.createElement('div');head.className='processing-plot-head';
   const title=document.createElement('strong');title.textContent=this.o.title||'';head.appendChild(title);
   const named=this.o.series.filter(s=>s.name&&!s.quiet);
   if(named.length>1){const legend=document.createElement('span');legend.className='processing-legend';for(const s of named){const i=document.createElement('span'),k=document.createElement('i');k.className='key-'+(s.type||'line');k.style.color=s.color;i.append(k,document.createTextNode(s.name));legend.appendChild(i);}head.appendChild(legend);}
   const save=document.createElement('button');save.type='button';save.className='text-button';save.textContent='PNG';save.title='Сохранить график';save.addEventListener('click',()=>this.png());head.appendChild(save);
   this.canvas=document.createElement('canvas');this.canvas.tabIndex=0;this.canvas.setAttribute('role','img');this.canvas.setAttribute('aria-label',(this.o.title||'График')+(this.o.summary?'. '+this.o.summary:''));
   box.append(head,this.canvas);
   this.observer=new ResizeObserver(()=>this.draw());this.observer.observe(box);
   if(this.link)this.link.add(this);
   this.onLanguage=()=>this.draw();window.addEventListener('interface-preferences-changed',this.onLanguage);
   this.events();this.draw();
  }
  destroy(){window.removeEventListener('interface-preferences-changed',this.onLanguage);this.observer.disconnect();this.link?.delete(this);}
  extent(){
   let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity;const inX=this.view&&this.view.x;
   for(const s of this.o.series){for(let i=0;i<s.x.length;i++){const x=s.x[i],y=s.y[i],z=s.y2?s.y2[i]:y;if(!Number.isFinite(x)||!Number.isFinite(y))continue;if(!s.noExtent){if(x<x0)x0=x;if(x>x1)x1=x;}if(inX&&(x<inX[0]||x>inX[1]))continue;if(s.noExtentY)continue;if(y<y0)y0=y;if(y>y1)y1=y;if(z<y0)y0=z;if(z>y1)y1=z;}if(s.type==='bar'&&s.x.length){x0=Math.min(x0,s.x[0]-s.step/2);x1=Math.max(x1,s.x[s.x.length-1]+s.step/2);if(y0>0)y0=0;}}
   for(const h of this.o.lines||[])if(Number.isFinite(h.y)){y0=Math.min(y0,h.y);y1=Math.max(y1,h.y);}
   if(x0===Infinity){x0=0;x1=1;}if(y0===Infinity){y0=0;y1=1;}
   if(x0===x1){const d=this.o.xType==='time'?30000:Math.abs(x0)*.05||1;x0-=d;x1+=d;}if(y0===y1){const d=Math.abs(y0)*.05||1;y0-=d;y1+=d;}
   const bars=this.o.series.some(s=>s.type==='bar');
   const py=(y1-y0)*.07;if(!(bars&&y0===0))y0-=py;y1+=py;
   if(this.o.xType==='num'&&!bars){const px=(x1-x0)*.03;x0-=px;x1+=px;}
   if(this.o.logX){x0=Math.max(x0,1e-9);}
   return {x:[x0,x1],y:[y0,y1]};
  }
  frame(){
   const e=this.extent();let x=this.view?.x||e.x,y=this.view?.y||e.y;
   if(this.o.equal&&!this.view){const w=this.w-this.m.l-this.m.r,h=this.hh-this.m.t-this.m.b,s=Math.max((x[1]-x[0])/w,(y[1]-y[0])/h),cx=(x[0]+x[1])/2,cy=(y[0]+y[1])/2;x=[cx-s*w/2,cx+s*w/2];y=[cy-s*h/2,cy+s*h/2];}
   return {x,y};
  }
  fx(v){return this.o.logX?Math.log(v):v;}
  px(v){const [a,b]=this.f.x;return this.m.l+(this.fx(v)-this.fx(a))/(this.fx(b)-this.fx(a))*(this.w-this.m.l-this.m.r);}
  py(v){const [a,b]=this.f.y;return this.hh-this.m.b-(v-a)/(b-a)*(this.hh-this.m.t-this.m.b);}
  ix(p){const [a,b]=this.f.x,t=(p-this.m.l)/(this.w-this.m.l-this.m.r);return this.o.logX?Math.exp(Math.log(a)+t*(Math.log(b)-Math.log(a))):a+t*(b-a);}
  iy(p){const [a,b]=this.f.y;return a+(this.hh-this.m.b-p)/(this.hh-this.m.t-this.m.b)*(b-a);}
  draw(){
   const w=this.box.clientWidth-2;if(w<60)return;
   const dpr=window.devicePixelRatio||1;this.w=w;this.hh=this.o.equal?Math.min(this.o.maxHeight||620,Math.max(240,w*.92)):this.o.height;this.m={l:54,r:12,t:8,b:this.o.xLabel?32:20};
   const c=this.canvas;c.width=w*dpr;c.height=this.hh*dpr;c.style.width=w+'px';c.style.height=this.hh+'px';
   const g=c.getContext('2d');this.g=g;g.setTransform(dpr,0,0,dpr,0,0);g.fillStyle='#fff';g.fillRect(0,0,w,this.hh);this.f=this.frame();
   const {l,r,t,b}=this.m,plotW=w-l-r,plotH=this.hh-t-b;
   g.font=FONT;g.lineWidth=1;
   const ny=Math.max(2,Math.round(plotH/38)),nx=Math.max(2,Math.round(plotW/(this.o.xType==='time'?95:80)));
   const yt=ticks(...this.f.y,ny),ys=yt.length>1?yt[1]-yt[0]:1;
   g.textAlign='right';g.textBaseline='middle';
   for(const v of yt){const y=Math.round(this.py(v))+.5;g.strokeStyle=v===0&&!this.o.categories?AXIS:GRID;g.beginPath();g.moveTo(l,y);g.lineTo(w-r,y);g.stroke();g.fillStyle=MUTED;if(!this.o.hideY)drawText(g,label(v,ys),l-5,y);}
   g.textAlign='center';g.textBaseline='top';
   if(this.o.categories){const every=Math.ceil(this.o.categories.length/Math.max(1,plotW/70));this.o.categories.forEach((name,i)=>{if(i%every)return;name=translated(name);g.fillStyle=MUTED;drawText(g,name.length>14?name.slice(0,13)+'…':name,this.px(i),this.hh-b+5);});}
   else if(this.o.logX){const [a,z]=this.f.x;for(let k=Math.floor(Math.log10(a));k<=Math.ceil(Math.log10(z));k++)for(const u of [1,3]){const v=u*10**k;if(v<a||v>z)continue;const x=Math.round(this.px(v))+.5;g.strokeStyle=GRID;g.beginPath();g.moveTo(x,t);g.lineTo(x,this.hh-b);g.stroke();g.fillStyle=MUTED;drawText(g,this.o.xFormat?this.o.xFormat(v):label(v,v),x,this.hh-b+5);}}
   else{const xt=this.o.xType==='time'?timeTicks(...this.f.x,nx):ticks(...this.f.x,nx),xs=xt.length>1?xt[1]-xt[0]:1,span=this.f.x[1]-this.f.x[0];for(const v of xt){const x=Math.round(this.px(v))+.5;g.strokeStyle=this.o.equal&&v===0?AXIS:GRID;g.beginPath();g.moveTo(x,t);g.lineTo(x,this.hh-b);g.stroke();g.fillStyle=MUTED;drawText(g,this.o.xType==='time'?clock(v,span):label(v,xs),x,this.hh-b+5);}}
   g.strokeStyle=AXIS;g.strokeRect(l+.5,t+.5,plotW-1,plotH-1);
   if(this.o.xLabel){g.fillStyle=MUTED;drawText(g,this.o.xLabel,l+plotW/2,this.hh-12);}
   g.save();g.beginPath();g.rect(l,t,plotW,plotH);g.clip();
   for(const band of this.o.bands||[]){g.fillStyle=band.color||'#125c7812';const x0=band.x?this.px(band.x[0]):l,x1=band.x?this.px(band.x[1]):w-r,y1=band.y?this.py(band.y[0]):this.hh-b,y0=band.y?this.py(band.y[1]):t;g.fillRect(x0,y0,x1-x0,y1-y0);}
   for(const s of this.o.series)this.paint(s);
   for(const e of this.o.shapes||[]){g.strokeStyle=e.color;g.lineWidth=e.width||1.5;g.setLineDash(e.dash||[]);g.beginPath();for(let k=0;k<=72;k++){const a=k/72*2*Math.PI,u=e.major*Math.cos(a),v=e.minor*Math.sin(a),n=e.north+u*Math.cos(e.angle)-v*Math.sin(e.angle),x=e.east+u*Math.sin(e.angle)+v*Math.cos(e.angle);k?g.lineTo(this.px(x),this.py(n)):g.moveTo(this.px(x),this.py(n));}g.stroke();g.setLineDash([]);}
   for(const h of this.o.lines||[]){if(!Number.isFinite(h.y))continue;const y=this.py(h.y);g.strokeStyle=h.color||INK;g.lineWidth=1;g.setLineDash(h.dash||[4,3]);g.beginPath();g.moveTo(l,y);g.lineTo(w-r,y);g.stroke();g.setLineDash([]);if(h.name){g.font=FONT;const tw=g.measureText(translated(h.name)).width;g.fillStyle='#ffffffd9';g.fillRect(w-r-tw-9,y-13,tw+7,12);g.fillStyle=INK;g.textAlign='right';g.textBaseline='bottom';drawText(g,h.name,w-r-5,y-2);}}
   if(this.drag){const d=this.drag;g.fillStyle=d.mode==='exclude'?'#a12e371f':'#125c781f';g.strokeStyle=d.mode==='exclude'?'#a12e37':'#125c78';const y0=d.full?t:Math.min(d.y0,d.y1),hh=d.full?plotH:Math.abs(d.y1-d.y0);g.fillRect(Math.min(d.x0,d.x1),y0,Math.abs(d.x1-d.x0),hh);g.strokeRect(Math.min(d.x0,d.x1)+.5,y0+.5,Math.abs(d.x1-d.x0),hh);}
   if(this.hover&&!this.drag){const h=this.hover;g.lineWidth=1;g.strokeStyle='#5a6f7e88';g.beginPath();if(!this.o.equal&&!this.o.scatter){g.moveTo(Math.round(this.px(h.x))+.5,t);g.lineTo(Math.round(this.px(h.x))+.5,this.hh-b);}g.stroke();for(const p of h.points||[]){g.beginPath();g.arc(this.px(p.x),this.py(p.y),4.5,0,7);g.fillStyle='#fff';g.fill();g.beginPath();g.arc(this.px(p.x),this.py(p.y),3.5,0,7);g.fillStyle=p.color;g.fill();}}
   g.restore();
   if(this.o.series.every(s=>!s.x.length||![...s.y].some(Number.isFinite))){g.fillStyle=MUTED;g.textAlign='center';g.textBaseline='middle';g.font='12px Segoe UI, Arial, sans-serif';drawText(g,this.o.empty||'Нет данных для этого графика',l+plotW/2,t+plotH/2);}
  }
  paint(s){
   const g=this.g,n=s.x.length,[vx0,vx1]=this.f.x;g.globalAlpha=s.alpha||1;g.strokeStyle=g.fillStyle=s.color;
   if(s.type==='bar'){const bw=Math.max(1,Math.abs(this.px(s.x[0]+s.step/2)-this.px(s.x[0]-s.step/2))-2),y0=this.py(Math.max(0,this.f.y[0]));for(let i=0;i<n;i++){if(!Number.isFinite(s.y[i]))continue;const y=this.py(s.y[i]);g.beginPath();const top=Math.min(y,y0),h=Math.abs(y-y0);g.roundRect(this.px(s.x[i])-bw/2,top,bw,h,s.y[i]>=0?[Math.min(3,h),Math.min(3,h),0,0]:[0,0,Math.min(3,h),Math.min(3,h)]);g.fill();}}
   else if(s.type==='range'){g.lineWidth=s.width||2;for(let i=0;i<n;i++){if(!Number.isFinite(s.y[i])||!Number.isFinite(s.y2[i]))continue;const x=this.px(s.x[i]);g.beginPath();g.moveTo(x,this.py(s.y[i]));g.lineTo(x,this.py(s.y2[i]));g.stroke();}}
   else if(s.type==='dot'||s.type==='cross'){
    const r=(s.size||4)/2,seen=n>6000?new Set():null;
    for(let i=0;i<n;i++){const x=s.x[i],y=s.y[i];if(!(x>=vx0&&x<=vx1)||!Number.isFinite(y))continue;const X=this.px(x),Y=this.py(y);if(seen){const key=(X|0)*8192+(Y|0);if(seen.has(key))continue;seen.add(key);}
     if(s.type==='cross'){g.lineWidth=1.5;g.beginPath();g.moveTo(X-3.5,Y-3.5);g.lineTo(X+3.5,Y+3.5);g.moveTo(X+3.5,Y-3.5);g.lineTo(X-3.5,Y+3.5);g.stroke();}
     else{g.fillStyle=s.colors?s.colors[i]:s.color;g.beginPath();if(s.ring){g.fillStyle='#fff';g.arc(X,Y,r+1.5,0,7);g.fill();g.beginPath();g.fillStyle=s.colors?s.colors[i]:s.color;}g.arc(X,Y,r,0,7);g.fill();}}
   }else{
    g.lineWidth=s.width||1.5;g.setLineDash(s.dash||[]);g.lineJoin='round';g.beginPath();let pen=false,last=null;
    const dense=n>3*this.w;let bx=-1,lo=0,hi=0,ly=0;
    const flush=()=>{if(bx>=0){g.lineTo(bx,lo);g.lineTo(bx,hi);g.lineTo(bx,ly);}};
    for(let i=0;i<n;i++){const x=s.x[i],y=s.y[i];if(!Number.isFinite(y)||!Number.isFinite(x)||(s.group&&last!==null&&s.group[i]!==last)){if(dense)flush();bx=-1;pen=false;}if(!Number.isFinite(y)||!Number.isFinite(x)){last=null;continue;}last=s.group?s.group[i]:0;
     if(x<vx0&&s.x[i+1]<vx0||x>vx1&&s.x[i-1]>vx1)continue;
     const X=this.px(x),Y=this.py(y);if(!pen){g.moveTo(X,Y);pen=true;if(dense){bx=Math.round(X);lo=hi=ly=Y;}continue;}
     if(!dense){g.lineTo(X,Y);continue;}const q=Math.round(X);if(q===bx){lo=Math.min(lo,Y);hi=Math.max(hi,Y);ly=Y;}else{flush();bx=q;lo=hi=ly=Y;}}
    if(dense)flush();g.stroke();g.setLineDash([]);
   }
   g.globalAlpha=1;
  }
  nearest(X,Y){
   const flat=!this.o.equal&&!this.o.scatter;let best=null;const out=[];
   for(const s of this.o.series){if(s.quiet)continue;let hit=null,d=Infinity;for(let i=0;i<s.x.length;i++){const x=s.x[i],y=s.y[i];if(!Number.isFinite(x)||!Number.isFinite(y)||x<this.f.x[0]||x>this.f.x[1])continue;const dx=Math.abs(this.px(x)-X),q=flat?dx:Math.hypot(dx,this.py(y)-Y);if(q<d){d=q;hit=i;}}
    if(hit!==null&&(flat?d<40:d<22)){const p={series:s,i:hit,x:s.x[hit],y:s.y[hit],y2:s.y2?.[hit],color:s.colors?s.colors[hit]:s.color,d};out.push(p);if(!best||d<best.d)best=p;}}
   if(!best)return null;return {x:best.x,best,points:flat?out.filter(p=>Math.abs(this.px(p.x)-this.px(best.x))<3):[best]};
  }
  events(){
   const c=this.canvas,at=e=>{const r=c.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];};
   const flat=()=>!this.o.equal&&!this.o.scatter;
   c.addEventListener('pointermove',e=>{const [X,Y]=at(e);if(this.drag){this.drag.x1=Math.max(this.m.l,Math.min(this.w-this.m.r,X));this.drag.y1=Math.max(this.m.t,Math.min(this.hh-this.m.b,Y));tip().hidden=true;this.draw();return;}this.hover=this.nearest(X,Y);this.draw();this.tooltip(e.clientX,e.clientY);});
   c.addEventListener('pointerleave',()=>{if(this.drag)return;this.hover=null;tip().hidden=true;this.draw();});
   c.addEventListener('pointerdown',e=>{if(e.button)return;const [X,Y]=at(e);const mode=this.o.mode?.()==='exclude'&&this.o.onExclude?'exclude':'zoom';this.drag={x0:X,x1:X,y0:Y,y1:Y,mode,full:flat()&&mode==='zoom'};c.setPointerCapture(e.pointerId);});
   c.addEventListener('pointerup',e=>{
    const d=this.drag;if(!d)return;this.drag=null;const moved=Math.hypot(d.x1-d.x0,d.y1-d.y0)>6;
    const x=[this.ix(Math.min(d.x0,d.x1)),this.ix(Math.max(d.x0,d.x1))],y=[this.iy(Math.max(d.y0,d.y1)),this.iy(Math.min(d.y0,d.y1))];
    if(d.mode==='exclude'){
     const picked=[];
     if(moved)for(const s of this.o.series)if(s.idx)for(let i=0;i<s.x.length;i++)if(s.x[i]>=x[0]&&s.x[i]<=x[1]&&s.y[i]>=y[0]&&s.y[i]<=y[1])picked.push(s.idx[i]);
     if(!moved){const h=this.nearest(d.x0,d.y0);if(h?.best.series.idx)picked.push(h.best.series.idx[h.best.i]);}
     if(picked.length)this.o.onExclude([...new Set(picked)]);
    }else if(moved&&Math.abs(d.x1-d.x0)>4){if(d.full)this.zoom({x});else if(Math.abs(d.y1-d.y0)>4)this.zoom({x,y});}
    else if(this.o.onPick){const h=this.nearest(d.x0,d.y0);if(h?.best.series.idx)this.o.onPick(h.best.series.idx[h.best.i]);}
    this.draw();
   });
   c.addEventListener('pointercancel',()=>{this.drag=null;this.draw();});
   c.addEventListener('dblclick',()=>this.zoom(null));
   c.addEventListener('wheel',e=>{if(!e.ctrlKey&&!this.o.equal)return;e.preventDefault();const [X,Y]=at(e),k=e.deltaY>0?1.25:.8,x=this.ix(X),y=this.iy(Y),v={x:this.f.x.map(q=>this.o.logX?Math.exp(Math.log(x)+(Math.log(q)-Math.log(x))*k):x+(q-x)*k)};if(!flat())v.y=this.f.y.map(q=>y+(q-y)*k);this.zoom(v);},{passive:false});
   c.addEventListener('keydown',e=>{if(e.key==='Escape')this.zoom(null);if(!['ArrowLeft','ArrowRight'].includes(e.key))return;const s=this.o.series.find(q=>!q.quiet&&q.x.length);if(!s)return;e.preventDefault();let i=this.hover?.best.series===s?this.hover.best.i+(e.key==='ArrowRight'?1:-1):0;i=Math.max(0,Math.min(s.x.length-1,i));const p={series:s,i,x:s.x[i],y:s.y[i],color:s.color,d:0};this.hover={x:p.x,best:p,points:[p]};this.draw();const r=c.getBoundingClientRect();this.tooltip(r.left+this.px(p.x),r.top+this.py(p.y));});
   c.addEventListener('blur',()=>{tip().hidden=true;this.hover=null;this.draw();});
  }
  zoom(view){const set=p=>{p.view=view?(p===this?view:{x:view.x}):null;p.draw();};if(this.link){for(const p of this.link)set(p);this.link.onzoom?.(view);}else set(this);}
  tooltip(cx,cy){
   const node=tip(),h=this.hover;if(!h){node.hidden=true;return;}node.replaceChildren();
   const head=document.createElement('div');head.className='processing-tip-head';head.textContent=this.o.tipHead?this.o.tipHead(h.best):this.o.categories?this.o.categories[h.best.x]??'':this.o.xType==='time'?stamp(h.best.x)+' UTC':(this.o.xName?this.o.xName+': ':'')+(this.o.xFormat?this.o.xFormat(h.best.x):comma(Number(h.best.x.toPrecision(6))));node.appendChild(head);
   for(const p of h.points){const row=document.createElement('div'),key=document.createElement('i'),value=document.createElement('b'),name=document.createElement('span');key.style.background=p.color;value.textContent=p.series.tip?p.series.tip(p.i):comma(p.y.toFixed(this.o.digits??3))+(this.o.unit?' '+this.o.unit:'');name.textContent=p.series.name||'';row.append(key,value,name);node.appendChild(row);}
   const extra=this.o.tipExtra?.(h.best);if(extra){const line=document.createElement('div');line.className='processing-tip-extra';line.textContent=extra;node.appendChild(line);}
   node.hidden=false;const w=node.offsetWidth,hh=node.offsetHeight;node.style.left=Math.min(innerWidth-w-8,cx+14+w>innerWidth-8?cx-w-14:cx+14)+'px';node.style.top=Math.max(4,Math.min(innerHeight-hh-6,cy-hh/2))+'px';
  }
  png(){const a=document.createElement('a');a.href=this.canvas.toDataURL('image/png');a.download=(this.o.title||'График').replace(/[\\/:*?"<>|]+/g,'_')+'.png';a.click();}
 }
 return {Plot,comma,stamp,clock,hide:()=>{tip().hidden=true;}};
})();
