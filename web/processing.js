/* "Обсчёт": stand-alone processing of recorded measurements. Recordings are never changed. */
'use strict';
window.processingUI=(()=>{
 const C=window.ProcessingCore,{Plot,comma,stamp}=window.ProcessingPlot,el=id=>document.getElementById(id),esc=v=>escapeHTML(v??'');
 const css=name=>getComputedStyle(document.documentElement).getPropertyValue(name).trim();
 const color=()=>({gnss:css('--primary')||'#125c78',rns:css('--secondary')||'#b35729',receiver:'#7a4fb0',fixed:'#2f8f5b',bad:css('--danger')||'#a12e37',ink:'#172d40',grey:'#8fa3ae'});
 const TABS=[['summary','Сводка'],['series','Графики'],['dist','Распределение'],['cloud','Кучность'],['gnss','ГНСС'],['rns','РНС'],['fix','Поправки'],['stab','Стабильность'],['weather','Погода'],['rel','Зависимости'],['cmp','Сравнение'],['map','Карта'],['out','Выбросы'],['table','Таблица']];
 const DEFAULT={t0:'',t1:'',point:'',phase:'',kind:'all',vmin:'',vmax:'',dmax:'',light:'all',rainOut:false,
  rule:'none',ruleOn:'delta',k:'3',window:'21',limit:'1',iterative:true,reject:true,
  fix:'none',fix1:'0',fix2:'0',group:'point',weatherMode:'none',gap:'6',syncBase:false,factors:['temp','pressure','humidity','wind'],
  model:'record',speed:'',base1:'',base2:'',delay1:'',delay2:'',
  x:'time',series:['d1','d2','err','sog'],smooth:'0',distVar:'d1',cloud:['rns','fixed'],cloudBy:'source',relX:'hour',relY:'d1',cmpBy:'rec',cmpVar:'d1',cmpA:'',cmpB:'',stabVar:'d1',shift:'1',target:'0,05',mapVar:'err',vectors:true,gnssMode:'auto'};
 /* key: [title, unit, digits, signed, colour] */
 const VARS={d1:['δЛП1','мкс',3,1,'rns'],d2:['δЛП2','мкс',3,1,'rns'],c1:['Остаток ЛП1 после поправки','мкс',3,1,'fixed'],c2:['Остаток ЛП2 после поправки','мкс',3,1,'fixed'],
  err:['Ошибка места РНС','м',1,0,'rns'],errc:['Ошибка места после поправки','м',1,0,'fixed'],n:['Ошибка РНС на север','м',1,1,'rns'],e:['Ошибка РНС на восток','м',1,1,'rns'],rerr:['Ошибка координат приёмника РНС','м',1,0,'receiver'],rcalc:['Координаты приёмника РНС − расчётные','м',1,0,'receiver'],
  lp1:['ЛП1 принятая','мкс',3,0,'rns'],lp2:['ЛП2 принятая','мкс',3,0,'rns'],ref1:['ЛП1 эталонная','мкс',3,0,'gnss'],ref2:['ЛП2 эталонная','мкс',3,0,'gnss'],
  gd:['Разброс ГНСС','м',2,0,'gnss'],gn:['Отклонение ГНСС на север','м',2,1,'gnss'],ge:['Отклонение ГНСС на восток','м',2,1,'gnss'],sog:['Скорость','уз',2,0,'gnss'],cog:['Курс','°',1,0,'gnss'],vs:['Скорость по координатам ГНСС','уз',2,0,'gnss'],gap:['Промежуток между измерениями','с',1,0,'gnss'],
  r0:['Расстояние до ведущей','км',2,0,'ink'],r1:['Расстояние до ведомой 1','км',2,0,'ink'],r2:['Расстояние до ведомой 2','км',2,0,'ink'],angle:['Угол пересечения линий','°',2,0,'ink'],factor:['Геометрический фактор','м/мкс',0,0,'ink'],lat:['Широта','°',5,0,'ink'],lon:['Долгота','°',5,0,'ink'],
  hour:['Час суток UTC','ч',2,0,'ink'],sun:['Высота Солнца','°',1,1,'ink'],elapsed:['Время от начала записи','мин',1,0,'ink'],num:['Номер измерения','',0,0,'ink'],
  temp:['Температура','°C',1,1,'ink'],pressure:['Давление','гПа',1,0,'ink'],humidity:['Влажность','%',0,0,'ink'],wind:['Ветер','м/с',1,0,'ink'],wind_dir:['Направление ветра','°',0,0,'ink'],wave:['Высота волны','м',1,0,'ink'],visibility:['Видимость','км',1,0,'ink'],refr:['Преломление воздуха N','N-ед.',1,0,'ink'],a1:['Атмосферная поправка ЛП1','мкс',4,1,'ink'],a2:['Атмосферная поправка ЛП2','мкс',4,1,'ink']};
 const WEATHER=['temp','pressure','humidity','wind','wind_dir','wave','visibility'],RAIN=['','нет','дождь','ливень','снег','туман','гроза'];
 const GROUPS={rec:'Запись',point:'Точка',work:'Сценарий',phase:'Этап',segment:'Участок записи',day:'Сутки UTC',hour:'Час суток UTC',light:'День или ночь',rain:'Осадки',course:'Курс по секторам 45°',kind:'Демо или реальные'};
 const FIXES={none:'Без поправки',point:'Среднее по точкам (равный вес)',mean:'Среднее всех измерений',median:'Медиана',trim:'Усечённое среднее 10 %',huber:'Робастное (Хьюбер)',weight:'По точкам с весом 1/σ²',manual:'Ввести вручную'};
 const S={ready:false,loaded:'',works:[],model:null,phase:null,selected:new Set(),blocks:new Map(),files:[],weather:[],excluded:new Map(),presets:[],set:{...DEFAULT},tab:'summary',D:null,mode:'zoom',undo:null,page:0,only:'all',sort:'',busy:false,link:new Set(),linkView:null};
 let plots=[],timer=null,mapView=null,visible=false,mapJob=0;
 const num=v=>{const x=Number(String(v??'').trim().replace(',','.'));return String(v??'').trim()!==''&&Number.isFinite(x)?x:NaN;};
 const fmt=(v,d=3,signed=false)=>Number.isFinite(v)?(signed&&v>0?'+':'')+comma(v.toFixed(d)).replace(/^−(0(,0+)?)$/,'$1'):'—';
 const show=(key,v)=>fmt(v,VARS[key][2],!!VARS[key][3]);
 const unit=key=>VARS[key][1]?', '+VARS[key][1]:'';
 const pct=v=>Number.isFinite(v)?comma((100*v).toFixed(1))+' %':'—';
 const pv=p=>!Number.isFinite(p)?'—':p<.001?'< 0,001':comma(p.toFixed(3));
 const plural=(n,a,b,c)=>{const m=n%100,k=n%10;return m>10&&m<15?c:k===1?a:k>1&&k<5?b:c;};
 const span=s=>!Number.isFinite(s)?'—':s<90?fmt(s,0)+' с':s<5400?fmt(s/60,1)+' мин':s<172800?fmt(s/3600,1)+' ч':fmt(s/86400,1)+' сут';
 const table=(head,rows,cls='')=>`<div class="processing-scroll"><table class="processing-table ${cls}"><thead><tr>${head.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.length?rows.map(r=>Array.isArray(r)?`<tr>${r.map((c,i)=>`<td${i?'':' class="name"'}>${c}</td>`).join('')}</tr>`:r).join(''):`<tr><td colspan="${head.length}" class="empty">Нет данных</td></tr>`}</tbody></table></div>`;
 const options=(list,value)=>list.map(([v,t])=>`<option value="${esc(v)}"${String(v)===String(value)?' selected':''}>${esc(t)}</option>`).join('');
 const select=(key,list)=>`<select data-p="${key}">${options(list,S.set[key])}</select>`;
 const varList=keys=>(keys||Object.keys(VARS)).map(k=>[k,VARS[k][0]+unit(k)]);
 const dt=value=>value?String(value).slice(0,19):'';

 /* ---------- data ---------- */
 const blockKey=(work,rec)=>work+'|'+rec;
 async function sources(){
  const s=await api('/api/processing/sources');S.works=s.works;S.model=s.model;S.phase=s.phase;S.info=new Map();
  for(const w of s.works)for(const r of w.recordings)S.info.set(blockKey(w.id,r.id),{...r,work:w.id,workName:w.name});
 }
 async function load(){
  const items=[],wanted=[...S.selected];
  for(const key of wanted){const info=S.info.get(key);if(!info)continue;const block=S.blocks.get(key),count=block?.id.length||0;if(block&&info.status!=='recording'&&count>=info.count)continue;items.push({work:info.work,recording:info.id,after:count?block.id[count-1]:0});}
  if(items.length){
   const answer=await api('/api/processing/rows',{items});
   for(const part of answer.items){const key=blockKey(part.work,part.recording),old=S.blocks.get(key);if(!old)S.blocks.set(key,part);else{old.id.push(...part.id);for(const c in old.columns)old.columns[c].push(...part.columns[c]);}}
  }
  assemble();
 }
 function parseTime(utc,source,info){
  if(utc){const t=Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(utc)?utc:utc+'Z');if(Number.isFinite(t))return t;}
  const m=/^(\d{1,2}):(\d{2}):(\d{2}(?:\.\d+)?)/.exec(source||'');if(!m)return NaN;
  const day=Date.parse(String(info?.created||'').slice(0,10)+'T00:00:00Z');
  return (Number.isFinite(day)?day:0)+((+m[1])*3600+(+m[2])*60+(+m[3]))*1000;
 }
 function assemble(){
  const parts=[];
  for(const key of S.selected){const b=S.blocks.get(key);if(b)parts.push({block:b,info:S.info.get(key)});}
  for(const f of S.files)if(f.on)parts.push({block:f.block,info:f.info});
  const n=parts.reduce((s,p)=>s+p.block.id.length,0),f=()=>new Float64Array(n).fill(NaN),D={n,recs:[],rec:new Int32Array(n),id:new Float64Array(n),t:f(),point:new Array(n),phase:new Array(n),segment:new Float64Array(n),demo:new Uint8Array(n),mv:new Array(n),group:new Float64Array(n)};
  for(const c of ['lat','lon','rlat','rlon','lp1','lp2','sref1','sref2','sn','se','cog','sog','qlat','qlon'])D[c]=f();
  let i=0;
  for(const {block,info} of parts){
   const r=D.recs.length,c=block.columns;D.recs.push({...info,from:i,n:block.id.length});
   const put=(name,key,k)=>{const v=c[key]?.[k];if(typeof v==='number'&&Number.isFinite(v))D[name][i]=v;};
   let day=0,prev=NaN;
   for(let k=0;k<block.id.length;k++,i++){
    D.rec[i]=r;D.id[i]=block.id[k];let t=parseTime(c.utc[k],c.source_time[k],info);if(!c.utc[k]&&Number.isFinite(prev)&&t+day<prev-432e5)day+=864e5;t+=day;D.t[i]=prev=t;
    D.point[i]=c.point[k]||'';D.phase[i]=c.phase[k]??'';D.segment[i]=c.segment[k]??1;D.demo[i]=c.demo[k]?1:0;D.mv[i]=c.model_version[k]||'';D.group[i]=r*10000+D.segment[i];
    put('lat','gnss_lat',k);put('lon','gnss_lon',k);put('rlat','rns_lat',k);put('rlon','rns_lon',k);put('lp1','lp1',k);put('lp2','lp2',k);put('sref1','ref1',k);put('sref2','ref2',k);put('sn','north',k);put('se','east',k);put('cog','cog',k);put('sog','sog',k);put('qlat','receiver_lat',k);put('qlon','receiver_lon',k);
   }
  }
  S.D=D;derive();
 }
 function modelOf(rec){
  if(S.set.model==='record')return rec.model||S.model;
  const base=S.model,out={...base};for(const k of ['speed','base1','base2','delay1','delay2']){const v=num(S.set[k]);if(Number.isFinite(v))out[k]=v;}
  return out;
 }
 function weatherAt(D){
  const f=()=>new Float64Array(D.n).fill(NaN);for(const k of WEATHER)D[k]=f();D.refr=f();D.rain=new Array(D.n).fill('');
  const gap=(num(S.set.gap)||6)*36e5,obs=S.weather.map(w=>({...w,t:Date.parse(w.utc)})).sort((a,b)=>a.t-b.t);if(!obs.length)return;
  const find=(list,t)=>{let lo=0,hi=list.length;while(lo<hi){const m=(lo+hi)>>1;if(list[m].t<=t)lo=m+1;else hi=m;}return lo;};
  for(const k of WEATHER){
   const list=obs.filter(o=>Number.isFinite(o[k]));if(!list.length)continue;
   for(let i=0;i<D.n;i++){const t=D.t[i];if(!Number.isFinite(t))continue;const j=find(list,t),a=list[j-1],b=list[j],da=a?t-a.t:Infinity,db=b?b.t-t:Infinity;
    if(a&&b&&da<=gap&&db<=gap){const u=b.t>a.t?da/(b.t-a.t):0;if(k==='wind_dir'){const d=((b[k]-a[k]+540)%360)-180;D[k][i]=(a[k]+u*d+360)%360;}else D[k][i]=a[k]+u*(b[k]-a[k]);}
    else if(da<=gap&&da<=db)D[k][i]=a[k];else if(db<=gap)D[k][i]=b[k];}
  }
  const rain=obs.filter(o=>o.rain);if(rain.length)for(let i=0;i<D.n;i++){const j=find(rain,D.t[i]),a=rain[j-1],b=rain[j],da=a?D.t[i]-a.t:Infinity,db=b?b.t-D.t[i]:Infinity;if(Math.min(da,db)<=gap)D.rain[i]=(da<=db?a:b).rain;}
  for(let i=0;i<D.n;i++)D.refr[i]=C.refractivity(D.temp[i],D.pressure[i],D.humidity[i]);
 }
 function smoothGnss(D){
  for(const k of ['gn','ge','gd','vs','gap'])D[k]=new Float64Array(D.n).fill(NaN);D.moving=new Map();
  let i=0;
  while(i<D.n){
   let j=i;while(j<D.n&&D.group[j]===D.group[i])j++;
   const idx=[];for(let k=i;k<j;k++){if(k>i&&Number.isFinite(D.t[k]-D.t[k-1]))D.gap[k]=(D.t[k]-D.t[k-1])/1000;if(Number.isFinite(D.lat[k])&&Number.isFinite(D.lon[k]))idx.push(k);}
   if(idx.length>1){
    const lat0=C.median(idx.map(k=>D.lat[k])),lon0=C.median(idx.map(k=>D.lon[k])),m=111200,c=111320*Math.cos(lat0*Math.PI/180)*1.0034,N=idx.map(k=>(D.lat[k]-lat0)*m),E=idx.map(k=>(D.lon[k]-lon0)*c);
    const speeds=C.finite(idx.map(k=>D.sog[k])),spread=C.mad(N)+C.mad(E),moving=S.set.gnssMode==='track'||(S.set.gnssMode==='auto'&&(speeds.length?C.median(speeds)>1:spread>150));D.moving.set(D.group[i],moving);
    for(let p=0;p<idx.length;p++){
     const k=idx[p];if(p){const h=(D.t[k]-D.t[idx[p-1]])/36e5;if(h>0)D.vs[k]=Math.hypot(N[p]-N[p-1],E[p]-E[p-1])/1852/h;}
     if(!moving){D.gn[k]=N[p];D.ge[k]=E[p];}
     else{const a=Math.max(0,p-5),b=Math.min(idx.length-1,p+5);if(b-a<4)continue;let st=0,sn=0,se=0,cnt=0;for(let q=a;q<=b;q++)if(q!==p){st+=D.t[idx[q]];sn+=N[q];se+=E[q];cnt++;}st/=cnt;sn/=cnt;se/=cnt;let tt=0,tn=0,te=0;for(let q=a;q<=b;q++)if(q!==p){const u=D.t[idx[q]]-st;tt+=u*u;tn+=u*(N[q]-sn);te+=u*(E[q]-se);}if(!tt)continue;const u=D.t[k]-st;D.gn[k]=N[p]-sn-tn/tt*u;D.ge[k]=E[p]-se-te/tt*u;}
     D.gd[k]=Math.hypot(D.gn[k],D.ge[k]);
    }
   }
   i=j;
  }
 }
 function derive(){
  const D=S.D;if(!D)return;const n=D.n,f=()=>new Float64Array(n).fill(NaN);
  for(const k of ['d1','d2','c1','c2','ref1','ref2','n','e','err','nc','ec','errc','rn','re','rerr','rcalc','r0','r1','r2','angle','factor','hour','sun','elapsed','num','a1','a2','g1n','g1e','g2n','g2e'])D[k]=f();
  D.status=new Uint8Array(n);D.reason=new Array(n).fill('');
  weatherAt(D);smoothGnss(D);
  const custom=S.set.model!=='record',models=D.recs.map(modelOf),start=D.recs.map(r=>{for(let i=r.from;i<r.from+r.n;i++)if(Number.isFinite(D.t[i]))return D.t[i];return NaN;});
  const refN=C.finite(D.refr),N0=refN.length?C.mean(refN):NaN;D.N0=N0;
  for(let i=0;i<n;i++){
   const r=D.rec[i],model=models[r],t=D.t[i];D.num[i]=i+1;if(Number.isFinite(t)){D.hour[i]=(t%864e5)/36e5;D.elapsed[i]=(t-start[r])/6e4;}
   const la=Number.isFinite(D.lat[i])?D.lat[i]:D.rlat[i],lo=Number.isFinite(D.lat[i])?D.lon[i]:D.rlon[i];
   if(Number.isFinite(la)&&Number.isFinite(t))D.sun[i]=C.sun(t,la,lo);
   if(!Number.isFinite(la))continue;
   const q=C.lines(la,lo,model);D.r0[i]=q.ranges[0]/1000;D.r1[i]=q.ranges[1]/1000;D.r2[i]=q.ranges[2]/1000;[[D.g1n[i],D.g1e[i]],[D.g2n[i],D.g2e[i]]]=q.grad;
   const acc=C.accuracy(q.grad,1,1);if(acc){D.angle[i]=acc.angle;D.factor[i]=acc.factor;}
   if(!Number.isFinite(D.lat[i]))continue;
   const keep=!custom&&Number.isFinite(D.sref1[i]);D.ref1[i]=keep?D.sref1[i]:q.lp[0];D.ref2[i]=keep?D.sref2[i]:q.lp[1];
   for(const k of [1,2])if(Number.isFinite(D.refr[i])){const diff=q.lp[k-1]-model['delay'+k]-(S.set.syncBase?0:Number(model['base'+k]));D['a'+k][i]=diff*(D.refr[i]-N0)*1e-6;}
   if(Number.isFinite(D.lp1[i])&&Number.isFinite(D.lp2[i])){D.d1[i]=D.ref1[i]-D.lp1[i];D.d2[i]=D.ref2[i]-D.lp2[i];
    if(S.set.weatherMode==='physical'){if(Number.isFinite(D.a1[i]))D.d1[i]+=D.a1[i];if(Number.isFinite(D.a2[i]))D.d2[i]+=D.a2[i];}
    if(keep&&Number.isFinite(D.sn[i])){D.n[i]=D.sn[i];D.e[i]=D.se[i];}
    else{const p=C.solve(D.lp1[i],D.lp2[i],D.lat[i],D.lon[i],model);if(p){const v=C.vector(D.lat[i],D.lon[i],p[0],p[1]);D.n[i]=v.north;D.e[i]=v.east;}}
    D.err[i]=Math.hypot(D.n[i],D.e[i]);}
   if(Number.isFinite(D.qlat[i])){const v=C.vector(D.lat[i],D.lon[i],D.qlat[i],D.qlon[i]);D.rn[i]=v.north;D.re[i]=v.east;D.rerr[i]=v.distance;}
   if(Number.isFinite(D.qlat[i])&&Number.isFinite(D.rlat[i]))D.rcalc[i]=C.vector(D.rlat[i],D.rlon[i],D.qlat[i],D.qlon[i]).distance;
  }
  for(let i=0;i<n;i++)if(!Number.isFinite(D.rcalc[i])&&Number.isFinite(D.qlat[i])&&Number.isFinite(D.rlat[i]))D.rcalc[i]=C.vector(D.rlat[i],D.rlon[i],D.qlat[i],D.qlon[i]).distance;
  D.models=models;filter();
 }
 const rowKey=(D,i)=>D.recs[D.rec[i]].work+'|'+D.id[i];
 function filter(){
  const D=S.D,s=S.set,t0=s.t0?Date.parse(dt(s.t0)+'Z'):NaN,t1=s.t1?Date.parse(dt(s.t1)+'Z'):NaN,vmin=num(s.vmin),vmax=num(s.vmax),dmax=num(s.dmax);
  for(let i=0;i<D.n;i++){
   let out=false;D.reason[i]='';
   if(Number.isFinite(t0)&&!(D.t[i]>=t0)||Number.isFinite(t1)&&!(D.t[i]<=t1))out=true;
   else if(s.point&&D.point[i]!==s.point||s.phase!==''&&String(D.phase[i])!==s.phase)out=true;
   else if(s.kind!=='all'&&(s.kind==='demo')!==!!D.demo[i])out=true;
   else if(Number.isFinite(vmin)&&!(D.sog[i]>=vmin)||Number.isFinite(vmax)&&!(D.sog[i]<=vmax)||Number.isFinite(dmax)&&D.err[i]>dmax)out=true;
   else if(s.light!=='all'&&!(s.light==='day'?D.sun[i]>0:s.light==='night'?D.sun[i]<-6:D.sun[i]<=0&&D.sun[i]>=-6))out=true;
   else if(s.rainOut&&D.rain[i]==='гроза')out=true;
   const key=rowKey(D,i);D.status[i]=out?1:S.excluded.has(key)?3:0;if(D.status[i]===3)D.reason[i]=S.excluded.get(key);
  }
  if(s.rule!=='none'){
   const params={rule:s.rule,k:num(s.k)||3,window:num(s.window)||21,limit:num(s.limit)||1,iterative:s.iterative},targets={delta:['d1','d2'],d1:['d1'],d2:['d2'],pos:['pos'],gnss:['gd'],lp:['lp1','lp2']}[s.ruleOn];
   for(const r of D.recs){
    const part=[];for(let i=r.from;i<r.from+r.n;i++)if(!D.status[i])part.push(i);if(part.length<4)continue;
    for(const target of targets){
     let values;if(target==='pos'){const mn=C.median(C.finite(part.map(i=>D.n[i]))),me=C.median(C.finite(part.map(i=>D.e[i])));values=part.map(i=>Math.hypot(D.n[i]-mn,D.e[i]-me));}else values=part.map(i=>D[target][i]);
     const marks=C.flag(values,params);part.forEach((i,k)=>{if(marks[k]&&!D.status[i]){D.status[i]=2;D.reason[i]=C.RULES[s.rule].split(':')[0]+' · '+({pos:'место',gd:'ГНСС'}[target]||VARS[target][0]);}});
    }
   }
  }
  correct();
 }
 const ok=i=>S.D.status[i]===0||(S.D.status[i]===2&&!S.set.reject);
 const used=()=>{const out=[];for(let i=0;i<S.D.n;i++)if(ok(i))out.push(i);return out;};
 const values=(key,list=used())=>{const a=S.D[key],out=[];for(const i of list)if(Number.isFinite(a[i]))out.push(a[i]);return out;};
 function groupName(i,by){
  const D=S.D,r=D.recs[D.rec[i]];
  if(by==='rec')return r.name+(D.recs.filter(x=>x.name===r.name).length>1?' · '+stampShort(r):'');
  if(by==='point')return D.point[i]||groupName(i,'rec');if(by==='work')return r.workName;if(by==='phase')return 'Этап '+D.phase[i];if(by==='segment')return groupName(i,'rec')+' / '+D.segment[i];
  if(by==='day')return Number.isFinite(D.t[i])?stamp(D.t[i]).slice(0,10):'Без даты';if(by==='hour')return Number.isFinite(D.hour[i])?String(Math.floor(D.hour[i])).padStart(2,'0')+':00':'Без времени';
  if(by==='light')return !Number.isFinite(D.sun[i])?'Не определено':D.sun[i]>0?'День':D.sun[i]<-6?'Ночь':'Сумерки';if(by==='rain')return D.rain[i]||'Нет сведений';
  if(by==='course')return Number.isFinite(D.cog[i])&&D.sog[i]>.5?['С','СВ','В','ЮВ','Ю','ЮЗ','З','СЗ'][Math.round(D.cog[i]/45)%8]:'Без хода';
  return D.demo[i]?'Демо':'Реальные';
 }
 const stampShort=r=>{const t=Date.parse(r.created||'');return Number.isFinite(t)?stamp(t).slice(0,16):'';};
 function groups(by,list=used()){const out=new Map();for(const i of list){const name=groupName(i,by);if(!out.has(name))out.set(name,[]);out.get(name).push(i);}return out;}
 function corrections(list){
  const D=S.D,pairs=list.filter(i=>Number.isFinite(D.d1[i])&&Number.isFinite(D.d2[i])),byGroup=groups(S.set.group,pairs),out={pairs:pairs.length,groups:[],methods:{}};
  for(const [name,part] of byGroup){const a=C.describe(part.map(i=>D.d1[i])),b=C.describe(part.map(i=>D.d2[i]));out.groups.push({name,part,a,b});}
  if(!pairs.length)return out;
  const all=[1,2].map(k=>pairs.map(i=>D['d'+k][i])),desc=all.map(v=>C.describe(v)),G=out.groups,one=(fn,half)=>({v:[fn(0),fn(1)],half:[half(0),half(1)]}),side=k=>k?'b':'a';
  const own=k=>desc[k].half;
  out.methods.point=one(k=>C.mean(G.map(g=>g[side(k)].mean)),k=>{if(G.length<2)return own(k);return C.tQuantile(G.length-1)*C.sd(G.map(g=>g[side(k)].mean))/Math.sqrt(G.length);});
  out.methods.mean=one(k=>desc[k].mean,own);
  out.methods.median=one(k=>desc[k].median,k=>1.2533*own(k));
  out.methods.trim=one(k=>C.trimmed(all[k]),own);
  out.methods.huber=one(k=>C.huber(all[k]),own);
  out.methods.weight=one(k=>{const w=G.map(g=>1/((g[side(k)].se||desc[k].sd||1)**2||1));return G.reduce((s,g,j)=>s+w[j]*g[side(k)].mean,0)/C.sum(w);},k=>{const w=G.map(g=>1/((g[side(k)].se||desc[k].sd||1)**2||1));return 1.96/Math.sqrt(C.sum(w));});
  const m=[num(S.set.fix1)||0,num(S.set.fix2)||0];out.methods.manual={v:m,half:[NaN,NaN]};out.methods.none={v:[0,0],half:[NaN,NaN]};
  return out;
 }
 function correct(){
  const D=S.D;D.wfit=null;
  if(D.base1){D.d1=D.base1;D.d2=D.base2;D.base1=null;}
  if(S.set.weatherMode==='regression'){
   const list=used(),keys=S.set.factors.filter(k=>D[k]&&list.filter(i=>Number.isFinite(D[k][i])).length>10);
   if(keys.length){const fit=[1,2].map(k=>C.regression(list.map(i=>D['d'+k][i]),keys.map(q=>list.map(i=>D[q][i]))));
    if(fit[0]&&fit[1]){D.wfit={keys,fit};D.base1=D.d1;D.base2=D.d2;D.d1=Float64Array.from(D.base1);D.d2=Float64Array.from(D.base2);for(let i=0;i<D.n;i++){const v=keys.map(q=>D[q][i]);if(v.every(Number.isFinite)){D.d1[i]-=fit[0].deviation(v);D.d2[i]-=fit[1].deviation(v);}}}}
  }
  const list=used(),fix=corrections(list);S.fix=fix;const c=(fix.methods[S.set.fix]||fix.methods.none||{v:[0,0]}).v;S.applied=c;
  const touched=c[0]||c[1]||S.set.weatherMode!=='none';
  for(let i=0;i<D.n;i++){
   D.c1[i]=D.d1[i]-c[0];D.c2[i]=D.d2[i]-c[1];
   if(!touched){D.nc[i]=D.n[i];D.ec[i]=D.e[i];}
   else if(Number.isFinite(D.c1[i])){const p=C.solve(D.ref1[i]-D.c1[i],D.ref2[i]-D.c2[i],D.lat[i],D.lon[i],D.models[D.rec[i]]);if(p){const v=C.vector(D.lat[i],D.lon[i],p[0],p[1]);D.nc[i]=v.north;D.ec[i]=v.east;}}
   D.errc[i]=Math.hypot(D.nc[i],D.ec[i]);
  }
  render();
 }
 function recompute(level){if(!S.D)return;try{({derive,filter,correct}[level])();}catch(error){console.error(error);status('processing-error',error.message,true);}}

 /* ---------- actions ---------- */
 function status(id,text,bad=false){const node=el(id);if(!node)return;node.textContent=text;node.classList.toggle('bad',bad);node.classList.toggle('good',!bad&&!!text);}
 async function act(id,fn){if(S.busy)return;S.busy=true;status(id,'Выполняется…');try{status(id,await fn()||'');}catch(error){status(id,error.message,true);}finally{S.busy=false;}}
 const setExcluded=list=>{S.excluded=new Map(list.map(x=>[x.work+'|'+x.id,x.reason]));};
 const items=list=>list.map(i=>({work:S.D.recs[S.D.rec[i]].work,id:S.D.id[i]}));
 async function exclude(list,reason){
  list=list.filter(i=>S.D.status[i]!==3);if(!list.length)return 'Нечего исключать.';
  const what=items(list);setExcluded((await api('/api/processing/exclude',{items:what,reason})).excluded);S.undo={text:'Исключено: '+what.length,run:()=>api('/api/processing/exclude',{items:what,restore:true})};recompute('filter');return `Исключено: ${what.length}.`;
 }
 async function restore(list){
  const what=items(list.filter(i=>S.D.status[i]===3)),reason=list.length?S.D.reason[list[0]]:'';if(!what.length)return 'Нечего возвращать.';
  setExcluded((await api('/api/processing/exclude',{items:what,restore:true})).excluded);S.undo={text:'Возвращено: '+what.length,run:()=>api('/api/processing/exclude',{items:what,reason})};recompute('filter');return `Возвращено: ${what.length}.`;
 }
 async function undo(){if(!S.undo)return;const u=S.undo;S.undo=null;const answer=await u.run();if(answer.excluded)setExcluded(answer.excluded);if(answer.weather)S.weather=answer.weather;recompute('derive');side();return 'Отменено.';}
 function save(){if(state.project?.work)preferences.set('rns.processing.'+state.project.work.id,JSON.stringify({set:S.set,tab:S.tab,selected:[...S.selected]}));}

 /* ---------- sidebar ---------- */
 function side(){
  const box=el('processing-side'),open=new Set([...box.querySelectorAll('details[open]')].map(d=>d.dataset.name)),first=!box.children.length,top=box.scrollTop,isOpen=name=>(first?['data','out','fix'].includes(name):open.has(name))?' open':'';
  const D=S.D,s=S.set,points=D?[...new Set(D.point.filter(Boolean))].sort():[],phases=D?[...new Set(D.phase.filter(x=>x!==''))].sort((a,b)=>a-b):[];
  const tree=S.works.map(w=>{const list=w.recordings.map(r=>{const key=blockKey(w.id,r.id);return `<label class="check-label" title="${esc(r.name)}"><input type="checkbox" data-record="${esc(key)}"${S.selected.has(key)?' checked':''}><span>${esc(r.name)}</span><small>${r.demo?'демо · ':''}${r.count}</small></label>`;}).join('');
   return `<details class="processing-work" data-name="w${esc(w.id)}"${w.current||open.has('w'+w.id)||w.recordings.some(r=>S.selected.has(blockKey(w.id,r.id)))?' open':''}><summary>${esc(w.name)}${w.current?' <small>открыт</small>':''}</summary>${list||'<p class="hint">Записей нет.</p>'}</details>`;}).join('');
  const files=S.files.map((f,k)=>`<label class="check-label"><input type="checkbox" data-file="${k}"${f.on?' checked':''}><span>${esc(f.info.name)}</span><small>${f.info.count}</small></label>`).join('');
  const field=(key,label,extra='')=>`<div><label>${label}</label><input data-p="${key}" value="${esc(s[key])}" inputmode="decimal" ${extra}></div>`;
  const auto=D?[...D.status].filter(x=>x===2).length:0,manual=D?[...D.status].filter(x=>x===3).length:0;
  box.innerHTML=`<div class="corrections-title"><strong>Обсчёт</strong><button type="button" class="text-button" data-act="refresh">Обновить</button></div>
  <details class="grid-list" data-name="data"${isOpen('data')}><summary>Данные</summary><div class="processing-tree">${tree}${files}</div><div class="processing-buttons"><button type="button" class="button secondary" data-act="all">Все записи сценария</button><button type="button" class="button secondary" data-act="nothing">Снять</button><button type="button" class="button secondary" data-act="file">Открыть CSV</button></div><p id="processing-data-status" class="processing-status" role="status"></p></details>
  <details class="grid-list" data-name="filter"${isOpen('filter')}><summary>Отбор</summary><div class="two-fields"><div><label>С, UTC</label><input type="datetime-local" step="1" data-p="t0" value="${esc(s.t0)}"></div><div><label>По, UTC</label><input type="datetime-local" step="1" data-p="t1" value="${esc(s.t1)}"></div></div><div class="two-fields"><div><label>Точка</label><select data-p="point">${options([['','Все'],...points.map(p=>[p,p])],s.point)}</select></div><div><label>Этап</label><select data-p="phase">${options([['','Все'],...phases.map(p=>[p,'Этап '+p])],s.phase)}</select></div></div><div class="two-fields"><div><label>Тип данных</label>${select('kind',[['all','Все'],['real','Реальные'],['demo','Демо']])}</div><div><label>Освещённость</label>${select('light',[['all','Любая'],['day','День'],['dusk','Сумерки'],['night','Ночь']])}</div></div><div class="two-fields">${field('vmin','Скорость от, уз')}${field('vmax','до, уз')}</div>${field('dmax','Ошибка места не больше, м')}<label class="check-label"><input type="checkbox" data-p="rainOut"${s.rainOut?' checked':''}><span>Отбросить время грозы</span></label><div class="processing-buttons"><button type="button" class="button secondary" data-act="range"${S.linkView?'':' disabled'}>Взять интервал с графика</button><button type="button" class="button secondary" data-act="clear-filter">Сбросить отбор</button></div></details>
  <details class="grid-list" data-name="out"${isOpen('out')}><summary>Выбросы</summary><label>Правило</label>${select('rule',Object.entries(C.RULES))}<label>Искать по</label>${select('ruleOn',[['delta','δЛП1 и δЛП2'],['d1','δЛП1'],['d2','δЛП2'],['pos','Месту РНС'],['gnss','Разбросу ГНСС'],['lp','Принятым ЛП1 и ЛП2']])}<div class="two-fields">${['sigma','mad','iqr','hampel'].includes(s.rule)?field('k','Множитель k'):''}${s.rule==='hampel'?field('window','Окно, измерений'):''}${['limit','jump'].includes(s.rule)?field('limit','Порог, '+(['pos','gnss'].includes(s.ruleOn)?'м':'мкс')):''}</div>${['sigma','mad','iqr','chauvenet'].includes(s.rule)?`<label class="check-label"><input type="checkbox" data-p="iterative"${s.iterative?' checked':''}><span>Повторять, пока находятся</span></label>`:''}<label class="check-label"><input type="checkbox" data-p="reject"${s.reject?' checked':''}><span>Не брать найденные в расчёт</span></label><p class="processing-count">Найдено правилом: <b>${auto}</b> · исключено вручную: <b>${manual}</b></p><div class="processing-buttons"><button type="button" class="button secondary" data-act="keep"${auto?'':' disabled'}>Закрепить найденные</button><button type="button" class="button secondary" data-act="restore-all"${manual?'':' disabled'}>Вернуть все</button><button type="button" class="button secondary" data-act="undo"${S.undo?'':' disabled'} title="${esc(S.undo?.text||'')}">Отменить</button></div><p id="processing-out-status" class="processing-status" role="status"></p></details>
  <details class="grid-list" data-name="fix"${isOpen('fix')}><summary>Поправка</summary><label>Применить к результатам</label>${select('fix',Object.entries(FIXES))}${s.fix==='manual'?`<div class="two-fields">${field('fix1','ЛП1, мкс')}${field('fix2','ЛП2, мкс')}</div>`:''}<label>Считать точкой</label>${select('group',['point','rec','work','segment','day'].map(k=>[k,GROUPS[k]]))}<p class="processing-count">ЛП1 <b>${fmt(S.applied?.[0]??0,3,true)}</b> · ЛП2 <b>${fmt(S.applied?.[1]??0,3,true)}</b> мкс</p></details>
  <details class="grid-list" data-name="weather"${isOpen('weather')}><summary>Учёт погоды</summary><label>Способ</label>${select('weatherMode',[['none','Не учитывать'],['physical','По преломлению воздуха'],['regression','По найденной зависимости']])}<label>Наблюдение действует, ч</label><input data-p="gap" value="${esc(s.gap)}" inputmode="decimal"><label class="check-label"><input type="checkbox" data-p="syncBase"${s.syncBase?' checked':''}><span>Ведомые запускаются по сигналу ведущей</span></label><p class="hint">Наблюдения вводятся на вкладке «Погода».</p></details>
  <details class="grid-list" data-name="model"${isOpen('model')}><summary>Расчётная модель</summary><label>Эталонные ЛП</label>${select('model',[['record','Как при записи'],['custom','Проверить другие параметры']])}${s.model==='custom'?`${field('speed','Скорость распространения, м/мкс',`placeholder="${comma(S.model?.speed??'')}"`)}<div class="two-fields">${field('base1','База 1, мкс',`placeholder="${comma(Number(S.model?.base1||0).toFixed(3))}"`)}${field('base2','База 2, мкс',`placeholder="${comma(Number(S.model?.base2||0).toFixed(3))}"`)}</div><div class="two-fields">${field('delay1','Задержка 1, мкс',`placeholder="${comma(S.model?.delay1??'')}"`)}${field('delay2','Задержка 2, мкс',`placeholder="${comma(S.model?.delay2??'')}"`)}</div>`:''}</details>
  <details class="grid-list" data-name="preset"${isOpen('preset')}><summary>Наборы настроек</summary><div class="processing-preset"><select id="processing-preset">${options(S.presets.map(p=>[p.id,p.name]),'')||'<option value="">Нет сохранённых</option>'}</select><button type="button" class="button secondary" data-act="preset-load"${S.presets.length?'':' disabled'}>Применить</button><button type="button" class="button secondary" data-act="preset-delete"${S.presets.length?'':' disabled'}>Удалить</button></div><div class="processing-preset"><input id="processing-preset-name" placeholder="Название набора" maxlength="60"><button type="button" class="button secondary" data-act="preset-save">Сохранить</button></div><button type="button" class="text-button" data-act="defaults">Вернуть исходные настройки</button><p id="processing-preset-status" class="processing-status" role="status"></p></details>
  <p id="processing-error" class="processing-status" role="alert"></p>`;
  box.scrollTop=top;
  box.querySelectorAll('label:not(.check-label)').forEach((label,k)=>{const control=label.nextElementSibling;if(control&&/INPUT|SELECT/.test(control.tagName)){control.id=control.id||'processing-field-'+k;label.htmlFor=control.id;}});
 }
 const LEVEL={model:'derive',speed:'derive',base1:'derive',base2:'derive',delay1:'derive',delay2:'derive',gap:'derive',syncBase:'derive',weatherMode:'derive',factors:'derive',gnssMode:'derive',fix:'correct',fix1:'correct',fix2:'correct',group:'correct'};
 const VIEW=new Set(['x','series','smooth','distVar','cloud','cloudBy','relX','relY','cmpBy','cmpVar','cmpA','cmpB','stabVar','shift','target','mapVar','vectors']);
 function change(target){
  const key=target.dataset.p;if(!key)return false;
  if(target.type==='checkbox'&&target.dataset.v){const list=new Set(S.set[key]);target.checked?list.add(target.dataset.v):list.delete(target.dataset.v);S.set[key]=[...list];}
  else S.set[key]=target.type==='checkbox'?target.checked:target.value;
  if(key==='cmpBy'){S.set.cmpA='';S.set.cmpB='';}
  save();
  if(VIEW.has(key))render();else{recompute(LEVEL[key]||'filter');side();}
  return true;
 }
 async function command(name,button){
  const D=S.D;
  if(name==='refresh')return act('processing-error',async()=>{await sources();await remember();await load();side();return '';});
  if(name==='all'||name==='nothing'){for(const w of S.works)if(w.current||name==='nothing')for(const r of w.recordings)S.selected[name==='all'?'add':'delete'](blockKey(w.id,r.id));if(name==='nothing')S.files.forEach(f=>f.on=false);save();return act('processing-data-status',async()=>{await load();side();return '';});}
  if(name==='file')return el('processing-file').click();
  if(name==='clear-filter'){for(const k of ['t0','t1','point','phase','kind','vmin','vmax','dmax','light','rainOut'])S.set[k]=DEFAULT[k];save();recompute('filter');side();return;}
  if(name==='range'&&S.linkView){S.set.t0=new Date(S.linkView[0]).toISOString().slice(0,19);S.set.t1=new Date(S.linkView[1]).toISOString().slice(0,19);save();S.linkView=null;recompute('filter');side();return;}
  if(name==='keep'){const list=[];for(let i=0;i<D.n;i++)if(D.status[i]===2)list.push(i);return act('processing-out-status',async()=>{const by=new Map();for(const i of list){if(!by.has(D.reason[i]))by.set(D.reason[i],[]);by.get(D.reason[i]).push(i);}const all=items(list);for(const [reason,part] of by)setExcluded((await api('/api/processing/exclude',{items:items(part),reason})).excluded);S.undo={text:'Закреплено: '+all.length,run:()=>api('/api/processing/exclude',{items:all,restore:true})};recompute('filter');side();return `Исключено: ${all.length}.`;}).then(()=>status('processing-out-status',`Исключено: ${list.length}.`));}
  if(name==='restore-all'){const list=[];for(let i=0;i<D.n;i++)if(S.excluded.has(rowKey(D,i))){D.status[i]=3;list.push(i);}return act('processing-out-status',async()=>{const t=await restore(list);side();return t;}).then(()=>status('processing-out-status',`Возвращено: ${list.length}.`));}
  if(name==='undo')return act('processing-out-status',async()=>undo());
  if(name==='preset-save')return act('processing-preset-status',async()=>{S.presets=(await api('/api/processing/preset',{name:el('processing-preset-name').value,settings:S.set})).presets;side();return 'Сохранено.';}).then(()=>{});
  if(name==='preset-load'){const p=S.presets.find(x=>x.id===el('processing-preset').value);if(!p)return;S.set={...DEFAULT,...p.settings};save();recompute('derive');side();status('processing-preset-status','Применено: '+p.name);return;}
  if(name==='preset-delete')return act('processing-preset-status',async()=>{S.presets=(await api('/api/processing/preset',{delete:el('processing-preset').value})).presets;side();return 'Удалено.';});
  if(name==='defaults'){S.set={...DEFAULT};save();recompute('derive');side();return;}
  if(name==='mode-zoom'||name==='mode-exclude'){S.mode=name.slice(5);render();return;}
  if(name==='zoom-reset'){for(const p of plots)p.zoom(null);return;}
  if(name==='excel')return excel();if(name==='csv')return csv();if(name==='print')return window.print();
  if(name==='take')return (S.set.fix=button.dataset.method,save(),recompute('correct'),side());
  if(name==='take-speed'){S.set.model='custom';S.set.speed=button.dataset.value;save();recompute('derive');side();return;}
  if(name==='page'){S.page=Math.max(0,S.page+Number(button.dataset.step));render();return;}
  if(name==='row-exclude'||name==='row-restore'){const i=Number(button.dataset.row);return act('processing-panel-status',()=>name==='row-exclude'?exclude([i],'Вручную'):restore([i])).then(()=>side());}
  if(name==='reason-restore'){const list=[];for(let i=0;i<D.n;i++)if(S.excluded.get(rowKey(D,i))===button.dataset.reason){D.status[i]=3;list.push(i);}return act('processing-panel-status',()=>restore(list)).then(()=>side());}
  if(name==='weather-save')return weatherSave();
  if(name==='weather-edit')return weatherForm(S.weather.find(w=>w.id===button.dataset.id));
  if(name==='weather-delete'){const w=S.weather.find(x=>x.id===button.dataset.id);return act('processing-weather-status',async()=>{S.weather=(await api('/api/processing/weather',{delete:[w.id]})).weather;S.undo={text:'Наблюдение удалено',run:()=>api('/api/processing/weather',{items:[w]})};recompute('derive');side();}).then(()=>status('processing-weather-status','Наблюдение удалено. Вернуть — «Отменить».'));}
  if(name==='weather-cancel')return weatherForm(null);
  if(name==='weather-import')return el('processing-weather-file').click();
  if(name==='weather-template')return download('Погода.csv','﻿Время UTC;Температура, °C;Давление, гПа;Влажность, %;Ветер, м/с;Направление ветра, °;Волна, м;Видимость, км;Осадки;Примечание\n2026-11-24 09:00;-2,5;1013;85;6;240;0,5;10;снег;\n','text/csv;charset=utf-8');
 }
 function download(name,text,type){const url=URL.createObjectURL(new Blob([text],{type})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);}

 /* ---------- panels ---------- */
 function chart(id,opts){const box=el(id);if(!box)return null;const p=new Plot(box,opts);plots.push(p);return p;}
 const take=(key,list)=>{const a=S.D[key];return list.map(i=>a[i]);};
 const visibleRows=()=>{const out=[];for(let i=0;i<S.D.n;i++)if(S.D.status[i]!==1)out.push(i);return out;};
 const note=text=>`<p class="hint">${text}</p>`;
 const tools=()=>`<div class="processing-mode" role="group" aria-label="Мышь на графике"><button type="button" class="text-button" data-act="mode-zoom" aria-pressed="${S.mode==='zoom'}">Масштаб</button><button type="button" class="text-button" data-act="mode-exclude" aria-pressed="${S.mode==='exclude'}">Исключать рамкой</button><button type="button" class="text-button" data-act="zoom-reset">Показать всё</button></div>`;
 function series(key,list,extra={}){
  const D=S.D,c=color(),byTime=S.set.x==='time',good=list.filter(ok),bad=list.filter(i=>!ok(i)),x=l=>l.map(i=>byTime?D.t[i]:i+1),s=[{name:'Измерения',type:'line',color:c[VARS[key][4]],x:x(good),y:take(key,good),idx:good,group:good.map(i=>D.group[i]),width:1.4,tip:k=>show(key,D[key][good[k]])+' '+VARS[key][1],...extra}];
  if(good.length<400)s.push({type:'dot',quiet:true,color:c[VARS[key][4]],x:s[0].x,y:s[0].y,size:5,idx:good});
  const w=Number(S.set.smooth)||0;
  if(w>1&&key!=='cog'){const smooth=[];for(let k=0;k<good.length;k++){const part=[];for(let q=Math.max(0,k-(w>>1));q<=Math.min(good.length-1,k+(w>>1));q++)if(D.group[good[q]]===D.group[good[k]]&&Number.isFinite(D[key][good[q]]))part.push(D[key][good[q]]);smooth.push(part.length?C.median(part):NaN);}s[0].alpha=.35;s.push({name:'Сглажено',type:'line',color:c.ink,width:2,x:s[0].x,y:smooth,group:s[0].group});}
  if(bad.length)s.push({name:'Исключено',type:'cross',color:c.bad,x:x(bad),y:take(key,bad),idx:bad,noExtentY:!['d1','d2'].includes(key),tip:k=>show(key,D[key][bad[k]])+' '+VARS[key][1]+' · '+D.reason[bad[k]]});
  return s;
 }
 const onExclude=list=>act('processing-panel-status',()=>exclude(list,'Рамкой на графике')).then(()=>side());
 function checks(){
  const D=S.D,list=used(),fix=S.fix,out=[],add=(level,name,text)=>out.push({level,name,text}),pairs=list.filter(i=>Number.isFinite(D.d1[i])),target=num(S.set.target)||.05;
  if(!pairs.length){add('bad','Пары ГНСС и РНС','Нет совместных измерений. Выберите записи, где принимались оба прибора: поправка считается только по ним.');return out;}
  const minG=Math.min(...fix.groups.map(g=>g.a.n));add(minG>=30?'good':minG>=10?'warn':'bad','Число измерений',`${pairs.length} пар, минимум на точку — ${minG}.${minG<30?' Желательно от 30 на каждой точке.':''}`);
  add(fix.groups.length>=3?'good':'warn','Точки',`${fix.groups.length}. ${fix.groups.length>=3?'Достаточно, чтобы увидеть разницу между местами.':'По одной-двум точкам не видно, как поправка меняется по району.'}`);
  const mixed=[['этапы',new Set(pairs.map(i=>D.phase[i])).size],['модели',new Set(pairs.map(i=>D.mv[i])).size],['демо и реальные',new Set(pairs.map(i=>D.demo[i])).size]].filter(x=>x[1]>1).map(x=>x[0]);add(mixed.length?'bad':'good','Однородность',mixed.length?`Смешаны ${mixed.join(', ')}. Разделите их в «Отборе» или на вкладке «Сравнение».`:'Один этап, одна модель, один тип данных.');
  const all=visibleRows(),lost=all.filter(i=>!ok(i)).length,share=lost/all.length;add(share<=.02?'good':share<=.1?'warn':'bad','Выбросы',`Исключено ${lost} из ${all.length} (${pct(share)}).${share>.1?' Доля велика: проверьте приём, а не только данные.':''}`);
  for(const k of [1,2]){const a=C.describe(pairs.map(i=>D['d'+k][i])),q=C.regression(pairs.map(i=>D['d'+k][i]),[pairs.map(i=>D.t[i]/36e5)]);if(q){const hours=(D.t[pairs.at(-1)]-D.t[pairs[0]])/36e5,total=q.coef[0]*hours,strong=Math.abs(total)>a.sd&&q.r2>.1;add(strong?'warn':'good','Дрейф δЛП'+k,`${fmt(q.coef[0],3,true)} мкс/ч, за запись ${fmt(total,3,true)} мкс.${strong?' Больше собственного разброса: среднее зависит от времени.':''}`);}}
  for(const k of [0,1]){const a=k?'b':'a',neff=C.sum(fix.groups.map(g=>g[a].neff)),n=C.sum(fix.groups.map(g=>g[a].n));if(k===0)add(neff/n>.2?'good':'warn','Независимость',`Независимых измерений ≈ ${Math.round(neff)} из ${n}.${neff/n>.2?'':' Соседние измерения похожи: увеличьте интервал или длительность.'}`);}
  const m=fix.methods.point;add(Math.max(...m.half)<=target?'good':'warn','Точность поправки',`±${fmt(m.half[0],3)} и ±${fmt(m.half[1],3)} мкс (95 %), нужно ±${fmt(target,3)}.`);
  const angle=C.median(values('angle',pairs));add(angle>=30?'good':angle>=15?'warn':'bad','Геометрия',`Угол пересечения линий ${fmt(angle,1)}°, ошибка 1 мкс даёт ${fmt(C.median(values('factor',pairs)),0)} м.${angle<30?' Линии пересекаются остро: место чувствительно к шуму.':''}`);
  const gd=C.quantile(values('gd',pairs),.95);add(gd<=10?'good':gd<=30?'warn':'bad','Эталон ГНСС',`95 % отклонений до ${fmt(gd,1)} м.${gd>10?' Эталон неспокоен: проверьте антенну и режим.':''}`);
  const err=C.median(values('err',pairs));if(err>2000)add('bad','Грубая ошибка места',`Медиана ${fmt(err/1000,1)} км. Проверьте ЛП1 и ЛП2 местами, систему координат приёмников и параметры станций.`);
  if(fix.groups.length>1){const between=Math.max(C.sd(fix.groups.map(g=>g.a.mean)),C.sd(fix.groups.map(g=>g.b.mean))),within=Math.max(C.mean(fix.groups.map(g=>g.a.sd||0)),C.mean(fix.groups.map(g=>g.b.sd||0)));add(between>within?'warn':'good','Разница между точками',`Между точками ${fmt(between,3)}, внутри ${fmt(within,3)} мкс.${between>within?' Одной общей поправки мало: нужны картографические.':' Общая поправка описывает район.'}`);}
  const expected=S.D.recs.map(r=>{const n=list.filter(i=>D.rec[i]>=0&&D.recs[D.rec[i]]===r),g=n.map(i=>D.gap[i]).filter(x=>x>0),step=C.median(g);return g.length?{have:g.length,need:C.sum(g.map(x=>Math.max(1,Math.round(x/step))))}:null;}).filter(Boolean),av=expected.length?C.sum(expected.map(x=>x.have))/C.sum(expected.map(x=>x.need)):NaN;if(Number.isFinite(av))add(av>=.95?'good':av>=.8?'warn':'bad','Непрерывность',`Есть ${pct(av)} ожидаемых измерений.`);
  const shape=[1,2].map(k=>C.describe(pairs.map(i=>D['d'+k][i])));const odd=shape.some(q=>Math.abs(q.skew)>1||q.kurt>3);add(odd?'warn':'good','Форма распределения',odd?'Асимметрия или тяжёлые хвосты: надёжнее медиана или робастная оценка.':'Без выраженной асимметрии и хвостов.');
  const covered=pairs.filter(i=>Number.isFinite(D.temp[i])||Number.isFinite(D.wind[i])).length/pairs.length;add(covered>=.95?'good':'info','Погода',covered?`Наблюдения есть для ${pct(covered)} измерений.`:'Наблюдений нет. Введите их на вкладке «Погода», чтобы проверить влияние.');
  return out;
 }
 const ICON={good:['✓','Норма'],warn:['!','Внимание'],bad:['×','Мешает'],info:['i','К сведению']};
 const tile=(name,value,sub='')=>`<div class="processing-tile"><span>${name}</span><strong>${value}</strong><small>${sub}</small></div>`;
 const panels={
  summary(){
   const D=S.D,list=used(),pairs=list.filter(i=>Number.isFinite(D.d1[i])),a=C.describe(values('d1')),b=C.describe(values('d2')),err=values('err'),errc=values('errc'),c=checks(),count=k=>c.filter(x=>x.level===k).length,order={bad:0,warn:1,info:2,good:3};
   const seconds=D.recs.reduce((s,r)=>{const t=[];for(let i=r.from;i<r.from+r.n;i++)if(ok(i)&&Number.isFinite(D.t[i]))t.push(D.t[i]);return s+(t.length>1?(t.at(-1)-t[0])/1000:0);},0);
   const verdict=!pairs.length?'Считать поправку не из чего':count('bad')?'Калибровать рано':count('warn')?'Калибровать можно с оговорками':'Данные готовы для калибровки';
   return [`<div class="processing-tiles">${tile('Измерений в расчёте',list.length,`из ${D.n}, пар ${pairs.length}`)}${tile('Длительность',span(seconds),`${D.recs.length} ${plural(D.recs.length,'запись','записи','записей')}`)}${tile('δЛП1, мкс',fmt(a.mean,3,true),`±${fmt(a.half,3)} · σ ${fmt(a.sd,3)}`)}${tile('δЛП2, мкс',fmt(b.mean,3,true),`±${fmt(b.half,3)} · σ ${fmt(b.sd,3)}`)}${tile('Ошибка места РНС, м',fmt(C.rms(err),0),`95 %: ${fmt(C.quantile(err,.95),0)}`)}${tile('После поправки, м',S.set.fix==='none'&&S.set.weatherMode==='none'?'—':fmt(C.rms(errc),0),S.set.fix==='none'&&S.set.weatherMode==='none'?'поправка не выбрана':`95 %: ${fmt(C.quantile(errc,.95),0)}`)}</div>
    <div class="processing-two"><section class="processing-card"><h3>Готовность к калибровке: ${esc(verdict.toLowerCase())}</h3><ul class="processing-checks">${c.sort((x,y)=>order[x.level]-order[y.level]).map(x=>`<li class="${x.level}"><i aria-hidden="true">${ICON[x.level][0]}</i><b>${esc(x.name)}<span class="sr-only"> — ${ICON[x.level][1]}</span></b><span>${esc(x.text)}</span></li>`).join('')}</ul><div class="processing-inline"><label>Нужная точность поправки, ± мкс</label><input data-p="target" value="${esc(S.set.target)}" inputmode="decimal"></div></section><div><div id="pp-1"></div><div id="pp-2"></div><div id="pp-3"></div></div></div>`,()=>{
    const rows=visibleRows();for(const [k,key] of [[1,'d1'],[2,'d2']])chart('pp-'+k,{title:VARS[key][0]+unit(key),height:150,xType:S.set.x==='time'?'time':'num',series:series(key,rows),lines:[{y:(k===1?a:b).mean,name:'среднее'}],link:S.link});
    cloudChart('pp-3',['rns','fixed'],320);
   }];
  },
  series(){
   const keys=S.set.series.filter(k=>VARS[k]&&!['num'].includes(k)),pick=Object.keys(VARS).filter(k=>!['num','elapsed','hour','lat','lon'].includes(k));
   return [`<div class="processing-toolbar"><details class="processing-pick"><summary>Параметры: ${keys.length}</summary><div>${pick.map(k=>`<label class="check-label"><input type="checkbox" data-p="series" data-v="${k}"${keys.includes(k)?' checked':''}><span>${esc(VARS[k][0])}</span></label>`).join('')}</div></details><div class="processing-inline"><label>По оси</label>${select('x',[['time','Время UTC'],['num','Номер измерения']])}</div><div class="processing-inline"><label>Сглаживание</label>${select('smooth',[['0','Нет'],['5','5 измерений'],['15','15 измерений'],['51','51 измерение'],['151','151 измерение']])}</div>${tools()}</div>${note(S.mode==='exclude'?'Обведите точки рамкой или щёлкните по одной: они не войдут в расчёт. Вернуть можно в «Выбросах».':'Протяните мышью, чтобы увеличить участок сразу на всех графиках. Двойной щелчок — показать всё, Ctrl + колесо — масштаб.')}${keys.map(k=>`<div id="pp-${k}"></div>`).join('')}`,()=>{
    const rows=visibleRows();for(const k of keys){const m=C.mean(values(k));chart('pp-'+k,{title:VARS[k][0]+unit(k),height:165,xType:S.set.x==='time'?'time':'num',xName:'Измерение',series:series(k,rows),lines:['d1','d2','c1','c2','n','e','err','errc'].includes(k)?[{y:m,name:'среднее '+show(k,m)}]:[],link:S.link,mode:()=>S.mode,onExclude,empty:WEATHER.includes(k)||['refr','a1','a2'].includes(k)?'Нет наблюдений погоды на это время':undefined});}
    if(S.linkView)for(const p of plots)if(p.link){p.view={x:S.linkView};p.draw();}
   }];
  },
  dist(){
   const key=S.set.distVar,list=used(),v=values(key,list),d=C.describe(v),s=Float64Array.from(v).sort();
   return [`<div class="processing-toolbar"><div class="processing-inline"><label>Параметр</label>${select('distVar',varList(Object.keys(VARS).filter(k=>!['num','hour','elapsed','cog','wind_dir'].includes(k))))}</div></div><div class="processing-two"><div id="pp-hist"></div><div id="pp-qq"></div><div id="pp-ecdf"></div><div id="pp-box"></div></div><h3>Показатели</h3>${statTable([key])}`,()=>{
    const c=color(),bins=C.histogram(v),step=bins[0]?bins[0].x1-bins[0].x0:1,normal=[];if(bins.length>1)for(let i=0;i<=120;i++){const x=s[0]+(s.at(-1)-s[0])*i/120;normal.push([x,v.length*step/(d.sd*Math.sqrt(2*Math.PI))*Math.exp(-.5*((x-d.mean)/d.sd)**2)]);}
    chart('pp-hist',{title:'Гистограмма · '+VARS[key][0]+unit(key),height:240,digits:0,series:[{name:'Измерений',type:'bar',color:c[VARS[key][4]],x:bins.map(b=>(b.x0+b.x1)/2),y:bins.map(b=>b.n),step,tip:i=>bins[i].n+' шт.'},{name:'Нормальное распределение',type:'line',color:c.ink,dash:[5,3],x:normal.map(q=>q[0]),y:normal.map(q=>q[1]),tip:i=>fmt(normal[i][1],1)}],tipHead:p=>p.series.type==='bar'?fmt(bins[p.i].x0,3)+' … '+fmt(bins[p.i].x1,3):fmt(p.x,3)});
    const every=Math.ceil(s.length/1500),q=[...s].filter((_,i)=>i%every===0),z=q.map((_,i)=>C.normalInv((i*every+.5)/s.length));
    chart('pp-qq',{title:'Квантили против нормального закона',height:240,scatter:true,xLabel:'Нормальные квантили, σ',series:[{name:'Прямая нормального закона',type:'line',color:c.grey,quiet:false,x:[-4,4],y:[d.mean-4*d.sd,d.mean+4*d.sd],noExtent:true,noExtentY:true},{name:'Измерения',type:'dot',color:c[VARS[key][4]],x:z,y:q,size:4}]});
    chart('pp-ecdf',{title:'Доля измерений не больше значения, %',height:240,xLabel:VARS[key][0]+unit(key),series:[{name:'Доля, %',type:'line',color:c[VARS[key][4]],width:2,x:q,y:q.map((_,i)=>100*Math.min(1,(i*every+1)/s.length)),tip:i=>fmt(100*Math.min(1,(i*every+1)/s.length),1)+' %'}],xName:VARS[key][0],lines:[{y:50,name:'50 %'},{y:95,name:'95 %'}]});
    boxes('pp-box',key,S.set.group);
   }];
  },
  cloud(){
   const pick=[['rns','РНС по ЛП'],['fixed','РНС после поправки'],['receiver','Координаты приёмника РНС'],['gnss','ГНСС от центра']],rows=S.set.cloud.map(k=>[k,cloudData(k)]).filter(x=>x[1].i.length>2).map(([k,d])=>{const e=C.ellipse(d.n,d.e),r=d.n.map((v,i)=>Math.hypot(v,d.e[i]));return [pick.find(p=>p[0]===k)[1],e.n,fmt(e.north,1,true),fmt(e.east,1,true),fmt(Math.hypot(e.north,e.east),1),fmt((Math.atan2(e.east,e.north)*180/Math.PI+360)%360,0),fmt(e.sn,1),fmt(e.se,1),fmt(e.rho,2,true),fmt(e.cep,1),fmt(e.r95,1),fmt(e.drms2,1),`${fmt(e.major*e.k,0)} × ${fmt(e.minor*e.k,0)}`,fmt(C.rms(r),1),fmt(C.quantile(r,.95),1)];});
   return [`<div class="processing-toolbar">${pick.map(([k,t])=>`<label class="check-label"><input type="checkbox" data-p="cloud" data-v="${k}"${S.set.cloud.includes(k)?' checked':''}><span>${t}</span></label>`).join('')}${tools()}</div><div class="processing-cloud"><div id="pp-cloud"></div><div><div id="pp-rose"></div><div id="pp-radius"></div></div></div><h3>Место относительно ГНСС</h3>${table(['Источник','n','Север, м','Восток, м','Смещение, м','Направление, °','σ север','σ восток','Связь','CEP 50 %','R95','2DRMS','Эллипс 95 %, м','RMS ошибки','95 % ошибки'],rows)}${note('CEP, R95, 2DRMS и эллипс — кучность вокруг своего центра. RMS и 95 % ошибки — относительно ГНСС.')}`,()=>{
    cloudChart('pp-cloud',S.set.cloud,620,true);
    const c=color(),first=S.set.cloud.find(k=>cloudData(k).i.length)||'rns',d=cloudData(first),sectors=new Array(16).fill(0);d.n.forEach((n,i)=>{const a=(Math.atan2(d.e[i],n)*180/Math.PI+360)%360;sectors[Math.round(a/22.5)%16]++;});
    chart('pp-rose',{title:'Куда уводит место · '+pick.find(p=>p[0]===first)[1],height:200,categories:['С','ССВ','СВ','ВСВ','В','ВЮВ','ЮВ','ЮЮВ','Ю','ЮЮЗ','ЮЗ','ЗЮЗ','З','ЗСЗ','СЗ','ССЗ'],series:[{name:'Измерений',type:'bar',color:c[first],x:sectors.map((_,i)=>i),y:sectors,step:1,tip:i=>sectors[i]+' шт.'}]});
    const sets=S.set.cloud.map(k=>[k,cloudData(k)]).filter(x=>x[1].i.length>2).map(([k,q])=>{const e=C.ellipse(q.n,q.e),r=q.n.map((v,i)=>Math.hypot(v-e.north,q.e[i]-e.east)).sort((a,b)=>a-b),every=Math.ceil(r.length/800);return {k,r:r.filter((_,i)=>i%every===0)};});
    chart('pp-radius',{title:'Доля точек в круге вокруг своего центра, %',height:220,xLabel:'Радиус, м',xName:'Радиус, м',series:sets.map(q=>({name:pick.find(p=>p[0]===q.k)[1],type:'line',width:2,color:c[q.k],x:q.r,y:q.r.map((_,i)=>100*(i+1)/q.r.length),tip:i=>fmt(100*(i+1)/q.r.length,0)+' %'})),lines:[{y:50},{y:95}]});
   }];
  },
  gnss(){
   const D=S.D,list=used().filter(i=>Number.isFinite(D.lat[i])),rows=[...groups('segment',list)].map(([name,part])=>{const e=C.ellipse(part.map(i=>D.gn[i]),part.map(i=>D.ge[i])),g=part.map(i=>D.gap[i]).filter(x=>x>0),step=C.median(g),dur=(D.t[part.at(-1)]-D.t[part[0]])/1000,jump=part.filter(i=>D.vs[i]>Math.max(5,2.5*(D.sog[i]||0)+3)).length;return [esc(name),part.length,span(dur),D.moving.get(D.group[part[0]])?'Ход':'Стоянка',fmt(C.median(values('sog',part)),2),fmt(step,1),fmt(C.quantile(g,1),0),pct(g.length?g.length/C.sum(g.map(x=>Math.max(1,Math.round(x/step)))):NaN),fmt(e?.sn,2),fmt(e?.se,2),fmt(e?.cep,2),fmt(e?.r95,2),fmt(e?.drms2,2),fmt(C.quantile(values('gd',part),1),2),jump];});
   const only=list.filter(i=>!Number.isFinite(D.lp1[i])).length;
   return [`<div class="processing-toolbar"><div class="processing-inline"><label>Отклонение считать</label>${select('gnssMode',[['auto','Автоматически'],['centre','От центра участка'],['track','От сглаженного движения']])}</div>${tools()}</div>${table(['Участок','n','Длительность','Режим','Скорость, уз','Шаг, с','Пропуск до, с','Есть измерений','σ север, м','σ восток, м','CEP 50 %','R95','2DRMS','Максимум, м','Скачки'],rows)}${note(`Без сигнала РНС: ${only} ${plural(only,'измерение','измерения','измерений')}. Число спутников и HDOP в записях не сохраняются, поэтому качество оценено по самим координатам. Скачок — скорость по координатам намного больше показанной приёмником.`)}<div class="processing-cloud"><div id="pp-cloud"></div><div><div id="pp-gd"></div><div id="pp-vs"></div><div id="pp-gap"></div></div></div>`,()=>{
    cloudChart('pp-cloud',['gnss'],520);const rows2=visibleRows().filter(i=>Number.isFinite(D.lat[i])),c=color();
    chart('pp-gd',{title:VARS.gd[0]+unit('gd'),height:150,xType:'time',series:series('gd',rows2),link:S.link,mode:()=>S.mode,onExclude});
    const good=list;chart('pp-vs',{title:'Скорость, уз',height:150,xType:'time',series:[{name:'Приёмник',type:'line',color:c.gnss,x:take('t',good),y:take('sog',good),group:take('group',good),tip:i=>fmt(D.sog[good[i]],2)+' уз'},{name:'По координатам',type:'line',color:c.grey,x:take('t',good),y:take('vs',good),group:take('group',good),tip:i=>fmt(D.vs[good[i]],2)+' уз'}],link:S.link});
    chart('pp-gap',{title:'Промежуток между измерениями, с',height:130,xType:'time',series:[{name:'Промежуток',type:'dot',color:c.gnss,x:take('t',good),y:take('gap',good),tip:i=>fmt(D.gap[good[i]],1)+' с'}],link:S.link});
   }];
  },
  rns(){
   const D=S.D,list=used().filter(i=>Number.isFinite(D.lp1[i])),pairs=list.filter(i=>Number.isFinite(D.d1[i])),limit=num(S.set.shift)||1;
   const noise=(key,part)=>{const diff=[];for(let k=1;k<part.length;k++)if(D.group[part[k]]===D.group[part[k-1]]){const d=D[key][part[k]]-D[key][part[k-1]];if(Number.isFinite(d))diff.push(d);}return C.mad(diff)/Math.SQRT2;};
   const rows=[...groups('segment',list)].map(([name,part])=>{const frozen=part.filter((i,k)=>k&&D.lp1[i]===D.lp1[part[k-1]]&&D.lp2[i]===D.lp2[part[k-1]]).length,h=part.map(i=>D.t[i]/36e5),drift=k=>C.regression(part.map(i=>D['d'+k][i]),[h])?.coef[0],g=part.map(i=>D.gap[i]).filter(x=>x>0),step=C.median(g),q=key=>C.describe(values(key,part));const a=q('lp1'),b=q('lp2');return [esc(name),part.length,pct(g.length?g.length/C.sum(g.map(x=>Math.max(1,Math.round(x/step)))):NaN),fmt(a.mean,3),fmt(b.mean,3),fmt(noise('d1',part),3),fmt(noise('d2',part),3),fmt(drift(1),3,true),fmt(drift(2),3,true),pct(frozen/part.length),part.filter(i=>!Number.isFinite(D.rlat[i])).length,fmt(C.median(values('rcalc',part)),1)];});
   const jumps=[];for(const r of D.recs)for(const k of [1,2]){const part=pairs.filter(i=>D.recs[D.rec[i]]===r);for(const s of C.shifts(part.map(i=>D['d'+k][i]),limit))jumps.push([esc(r.name),Number.isFinite(D.t[part[s.index]])?stamp(D.t[part[s.index]]):'—','ЛП'+k,fmt(s.size,3,true)]);}
   const m=i=>C.mean(values(i,pairs)),s1=C.sd(values('d1',pairs)),s2=C.sd(values('d2',pairs)),rho=C.correlation(take('d1',pairs),take('d2',pairs))?.r||0,acc=pairs.length>2?C.accuracy([[m('g1n'),m('g1e')],[m('g2n'),m('g2e')]],s1,s2,rho):null,cloud=C.ellipse(values('n',pairs),values('e',pairs));
   return [`${table(['Участок','n','Есть измерений','ЛП1 средняя','ЛП2 средняя','Шум ЛП1, мкс','Шум ЛП2, мкс','Дрейф δЛП1, мкс/ч','Дрейф δЛП2, мкс/ч','Повторы подряд','Нет места','Прибор − расчёт, м'],rows)}${note('Шум — разброс разности соседних измерений, без медленных изменений. «Прибор − расчёт» — расстояние между координатами, которые выдал приёмник РНС, и рассчитанными по его ЛП: большое значение говорит о разных параметрах станций или системе координат.')}
   <div class="processing-two"><section class="processing-card"><h3>Геометрия и ожидаемая точность</h3>${table(['Величина','Значение'],acc?[['Расстояние до ведущей',fmt(m('r0'),1)+' км'],['До ведомых 1 и 2',fmt(m('r1'),1)+' и '+fmt(m('r2'),1)+' км'],['Угол пересечения линий',fmt(acc.angle,1)+'°'],['1 мкс ЛП1 сдвигает линию на',fmt(acc.scale1,0)+' м'],['1 мкс ЛП2 сдвигает линию на',fmt(acc.scale2,0)+' м'],['Геометрический фактор',fmt(acc.factor,0)+' м/мкс'],['σ δЛП1 и δЛП2',fmt(s1,3)+' и '+fmt(s2,3)+' мкс'],['Связь δЛП1 и δЛП2',fmt(rho,2,true)],['Ожидаемый разброс места (1σ)',fmt(acc.drms,0)+' м'],['Наблюдаемый разброс места (1σ)',fmt(cloud?cloud.drms2/2:NaN,0)+' м']]:[])}${note('Если наблюдаемый разброс заметно больше ожидаемого, место портит не шум ЛП, а ошибка модели, координат или перескок ветви решения.')}</section><section class="processing-card"><h3>Скачки уровня δЛП</h3><div class="processing-inline"><label>Считать скачком больше, мкс</label><input data-p="shift" value="${esc(S.set.shift)}" inputmode="decimal"></div>${table(['Запись','Время UTC','Линия','Скачок, мкс'],jumps.slice(0,60))}</section></div><div class="processing-toolbar">${tools()}</div><div class="processing-two"><div id="pp-lp1"></div><div id="pp-lp2"></div><div id="pp-d1"></div><div id="pp-d2"></div></div><div id="pp-rcalc"></div>`,()=>{
    const c=color(),x=take('t',list);for(const k of [1,2]){chart('pp-lp'+k,{title:'ЛП'+k+', мкс',height:170,xType:'time',series:[{name:'Принятая',type:'line',color:c.rns,x,y:take('lp'+k,list),group:take('group',list),tip:i=>fmt(D['lp'+k][list[i]],3)+' мкс'},{name:'Эталонная',type:'line',color:c.gnss,x,y:take('ref'+k,list),group:take('group',list),tip:i=>fmt(D['ref'+k][list[i]],3)+' мкс'}],link:S.link});
     chart('pp-d'+k,{title:'δЛП'+k+', мкс',height:170,xType:'time',series:series('d'+k,visibleRows().filter(i=>Number.isFinite(D.lp1[i]))),link:S.link,mode:()=>S.mode,onExclude});}
    chart('pp-rcalc',{title:VARS.rcalc[0]+unit('rcalc'),height:140,xType:'time',series:series('rcalc',visibleRows().filter(i=>Number.isFinite(D.lp1[i]))),link:S.link});
   }];
  },
  fix(){
   const D=S.D,f=S.fix,target=num(S.set.target)||.05,cur=S.phase||{},samePhase=used().every(i=>!D.recs[D.rec[i]].work&&String(D.phase[i])===String(cur.id));
   const groupRows=f.groups.map(g=>[esc(g.name),g.a.n,fmt(g.a.mean,3,true),fmt(g.a.sd,3),'±'+fmt(g.a.half,3),fmt(g.b.mean,3,true),fmt(g.b.sd,3),'±'+fmt(g.b.half,3),Math.round(g.a.neff)+' / '+Math.round(g.b.neff),fmt(C.median(values('angle',g.part)),1)]);
   const methods=Object.entries(f.methods).filter(([k])=>!['none','manual'].includes(k)).map(([k,m])=>`<tr class="${S.set.fix===k?'current':''}"><td class="name">${FIXES[k]}</td><td>${fmt(m.v[0],3,true)}</td><td>±${fmt(m.half[0],3)}</td><td>${fmt(m.v[1],3,true)}</td><td>±${fmt(m.half[1],3)}</td><td>${samePhase?fmt(cur.delay1+m.v[0],3)+' / '+fmt(cur.delay2+m.v[1],3):'—'}</td><td><button type="button" class="text-button" data-act="take" data-method="${k}">${S.set.fix===k?'Применена':'Применить'}</button></td></tr>`);
   const row=(name,v)=>{const d=C.describe(v);return [name,d.n,fmt(d.mean,3,true),fmt(d.sd,3),fmt(d.rms,3),fmt(d.abs95,3)];},pos=(name,v)=>[name,v.length,fmt(C.mean(v),0),fmt(C.median(v),0),fmt(C.rms(v),0),fmt(C.quantile(v,.95),0)];
   const cross=f.groups.length>1?f.groups.map(g=>{const rest=f.groups.filter(x=>x!==g),c=['a','b'].map(k=>C.mean(rest.map(x=>x[k].mean)));const e=g.part.map(i=>{const p=C.solve(D.ref1[i]-D.d1[i]+c[0],D.ref2[i]-D.d2[i]+c[1],D.lat[i],D.lon[i],D.models[D.rec[i]]);return p?C.vector(D.lat[i],D.lon[i],p[0],p[1]).distance:NaN;});return [esc(g.name),fmt(c[0],3,true),fmt(c[1],3,true),fmt(g.a.mean-c[0],3,true),fmt(g.b.mean-c[1],3,true),fmt(C.rms(values('err',g.part)),0),fmt(C.rms(C.finite(e)),0)];}):[];
   const need=f.groups.length?['a','b'].map(k=>{const s=Math.max(...f.groups.map(g=>g[k].sd||0));return Math.ceil((1.96*s/target)**2);}):[NaN,NaN];
   const speed=[1,2].map(k=>{const list=used().filter(i=>Number.isFinite(D.d1[i])),r=C.regression(list.map(i=>D['d'+k][i]),[list.map(i=>D.ref1[i]*0+(D['r'+k][i]-D.r0[i])*1000/D.models[D.rec[i]].speed)]);if(!r)return null;const v=Number(D.models[0]?.speed),s=r.coef[0],range=list.map(i=>D['r'+k][i]-D.r0[i]);return {v:v/(1-s),se:v*r.se[0],r2:r.r2,range:Math.max(...range.length<1e5?range:[C.quantile(range,1)])-Math.min(...range.length<1e5?range:[C.quantile(range,0)])};});
   return [`<h3>По точкам</h3>${table(['Точка','n','δЛП1','σ','95 %','δЛП2','σ','95 %','Независимых','Угол линий, °'],groupRows)}<h3>Общая поправка = эталон − РНС, мкс</h3>${table(['Способ','ЛП1','95 %','ЛП2','95 %','Новые задержки 1 / 2','',],methods)}${note(samePhase?`Текущие задержки: ${fmt(cur.delay1,3)} / ${fmt(cur.delay2,3)} мкс. «Применить» меняет только результаты этой вкладки: в станции и на другие вкладки ничего не отправляется.`:'Новые задержки показываются, когда все измерения относятся к текущему этапу открытого сценария. «Применить» меняет только результаты этой вкладки.')}
   <div class="processing-two"><section class="processing-card"><h3>До и после поправки</h3>${table(['Величина','n','Среднее','σ','RMS','95 % модуля'],[row('δЛП1, мкс',values('d1')),row('ЛП1 после поправки',values('c1')),row('δЛП2, мкс',values('d2')),row('ЛП2 после поправки',values('c2'))])}${table(['Место РНС','n','Среднее, м','Медиана','RMS','95 %'],[pos('До поправки',values('err')),pos('После поправки',values('errc'))])}</section><section class="processing-card"><h3>Хватает ли измерений</h3><div class="processing-inline"><label>Нужная точность, ± мкс</label><input data-p="target" value="${esc(S.set.target)}" inputmode="decimal"></div>${table(['Линия','Нужно независимых на точку','Сейчас минимум'],[['ЛП1',need[0],f.groups.length?Math.round(Math.min(...f.groups.map(g=>g.a.neff))):'—'],['ЛП2',need[1],f.groups.length?Math.round(Math.min(...f.groups.map(g=>g.b.neff))):'—']])}<h3>Скорость распространения по данным</h3>${table(['Линия','Скорость, м/мкс','95 %','R²','Размах разности расстояний, км',''],speed.map((q,k)=>q?['ЛП'+(k+1),fmt(q.v,3),'±'+fmt(1.96*q.se,3),fmt(q.r2,2),fmt(q.range,1),q.range>20&&q.r2>.3?`<button type="button" class="text-button" data-act="take-speed" data-value="${comma(q.v.toFixed(4))}">Проверить</button>`:'мало размаха']:['ЛП'+(k+1),'—','—','—','—','']))}</section></div>${cross.length?`<h3>Проверка: поправка по остальным точкам</h3>${table(['Точка','Поправка ЛП1','Поправка ЛП2','Остаток ЛП1','Остаток ЛП2','RMS места до, м','RMS места после, м'],cross)}${note('Каждая точка проверяется поправкой, в которой она не участвовала. Если остатки велики, общая поправка на новое место не переносится.')}`:''}<div class="processing-two"><div id="pp-f1"></div><div id="pp-f2"></div></div><div id="pp-cloud"></div>`,()=>{
    const c=color();[['a',1],['b',2]].forEach(([k,n])=>{const m=f.methods.point?.v[n-1];chart('pp-f'+n,{title:`δЛП${n} по точкам: среднее и 95 %, мкс`,height:210,scatter:true,categories:f.groups.map(g=>g.name),series:[{quiet:true,type:'range',color:c.rns,x:f.groups.map((_,i)=>i),y:f.groups.map(g=>g[k].mean-g[k].half),y2:f.groups.map(g=>g[k].mean+g[k].half)},{name:'Среднее',type:'dot',size:8,ring:true,color:c.rns,x:f.groups.map((_,i)=>i),y:f.groups.map(g=>g[k].mean),tip:i=>fmt(f.groups[i][k].mean,3,true)+' ± '+fmt(f.groups[i][k].half,3)+' мкс'}],lines:[{y:m,name:'по точкам'}]});});
    cloudChart('pp-cloud',['rns','fixed'],420);
   }];
  },
  stab(){
   const key=S.set.stabVar,D=S.D,list=used().filter(i=>Number.isFinite(D[key][i]));
   return [`<div class="processing-toolbar"><div class="processing-inline"><label>Параметр</label>${select('stabVar',varList(['d1','d2','c1','c2','err','errc','n','e','gd','gn','ge','lp1','lp2']))}</div></div><div class="processing-two"><div id="pp-run"></div><div id="pp-auto"></div><div id="pp-allan"></div><div id="pp-per"></div></div><h3>По участкам</h3>${table(['Участок','n','Независимых','Время корреляции','Дрейф за час','95 %','p','σ без дрейфа','Лучшее осреднение'],[...groups('segment',list)].map(([name,part])=>{const v=part.map(i=>D[key][i]),r=C.regression(v,[part.map(i=>D.t[i]/36e5)]),neff=C.effective(v),step=C.median(part.map(i=>D.gap[i]).filter(x=>x>0)),al=C.allan(v,step),best=al.length?al.reduce((a,b)=>b.dev<a.dev?b:a):null;return [esc(name),v.length,Math.round(neff),span(step*v.length/neff),r?show(key,r.coef[0]):'—',r?'±'+fmt(1.96*r.se[0],VARS[key][2]):'—',r?pv(r.p[0]):'—',r?fmt(r.sigma,VARS[key][2]):'—',best?span(best.tau):'—'];}))}${note('«Лучшее осреднение» — время, при котором отклонение Аллана минимально: дольше осреднять на одной точке нет смысла, растёт вклад дрейфа.')}`,()=>{
    const c=color(),main=[...groups('segment',list)].sort((a,b)=>b[1].length-a[1].length)[0];if(!main)return;const part=main[1],v=part.map(i=>D[key][i]),step=C.median(part.map(i=>D.gap[i]).filter(x=>x>0))||1,run=[],up=[],lo=[];let s=0,s2=0;v.forEach((x,i)=>{s+=x;s2+=x*x;const n=i+1,m=s/n,sdv=Math.sqrt(Math.max(0,(s2-n*m*m)/Math.max(1,n-1)));run.push(m);up.push(n>3?m+1.96*sdv/Math.sqrt(n):NaN);lo.push(n>3?m-1.96*sdv/Math.sqrt(n):NaN);});
    const x=take('t',part),name=main[0];
    chart('pp-run',{title:'Накопленное среднее · '+name,height:220,xType:'time',series:[{name:'Среднее',type:'line',width:2,color:c[VARS[key][4]],x,y:run,tip:i=>show(key,run[i])+' '+VARS[key][1]},{name:'Граница 95 %',type:'line',color:c.grey,dash:[4,3],x,y:up,tip:i=>show(key,up[i])},{type:'line',quiet:true,color:c.grey,dash:[4,3],x,y:lo}]});
    const a=C.autocorrelation(v,Math.min(200,v.length>>1)),b=1.96/Math.sqrt(v.length);chart('pp-auto',{title:'Автокорреляция',height:220,xLabel:'Сдвиг, с',xName:'Сдвиг, с',series:[{name:'Связь',type:'bar',color:c[VARS[key][4]],x:a.map((_,i)=>i*step),y:a,step,tip:i=>fmt(a[i],2,true)}],bands:[{y:[-b,b]}]});
    const al=C.allan(v,step);chart('pp-allan',{title:'Отклонение Аллана'+unit(key),height:220,logX:true,xLabel:'Время осреднения',xFormat:span,xName:'Осреднение',scatter:true,series:[{name:'Отклонение',type:'line',width:2,color:c[VARS[key][4]],x:al.map(q=>q.tau),y:al.map(q=>q.dev),tip:i=>fmt(al[i].dev,4)},{quiet:true,type:'dot',size:6,color:c[VARS[key][4]],x:al.map(q=>q.tau),y:al.map(q=>q.dev)}]});
    const p=C.periodogram(part.map(i=>D.t[i]/1000),v);chart('pp-per',{title:'Периодические колебания',height:220,logX:true,xLabel:'Период',xFormat:span,xName:'Период',series:[{name:'Мощность',type:'line',color:c[VARS[key][4]],x:p.map(q=>q.period).reverse(),y:p.map(q=>q.power).reverse(),tip:i=>fmt(p[p.length-1-i].power,1)}],empty:'Нужно не меньше 16 измерений'});
   }];
  },
  weather(){
   const D=S.D,list=used().filter(i=>Number.isFinite(D.d1[i])),factors=[...WEATHER,'refr','sun'],any=S.weather.length,outs=['d1','d2','err'];
   const rows=factors.map(k=>{const cells=outs.map(o=>C.correlation(take(k,list),take(o,list)));return cells.some(Boolean)?[`<label class="check-label"><input type="checkbox" data-p="factors" data-v="${k}"${S.set.factors.includes(k)?' checked':''}><span>${esc(VARS[k][0])}${unit(k)}</span></label>`,cells.find(Boolean).n,...cells.flatMap((q,j)=>q?[fmt(q.r,2,true),fmt(q.slope,4,true),pv(q.pvalue)]:['—','—','—'])]:null;}).filter(Boolean);
   const fit=D.wfit||(()=>{const keys=S.set.factors.filter(k=>D[k]&&values(k,list).length>10&&C.sd(values(k,list))>1e-9);if(!keys.length)return null;const f=[1,2].map(k=>C.regression(list.map(i=>D['d'+k][i]),keys.map(q=>list.map(i=>D[q][i]))));return f[0]&&f[1]?{keys,fit:f}:null;})();
   const phys=['a1','a2'].map(k=>C.describe(values(k,list)));
   return [`<section class="processing-card"><h3>Наблюдения</h3><form id="processing-weather-form" class="processing-weather" novalidate><input type="hidden" name="id"><div class="wide"><label for="pw-utc">Время UTC</label><input id="pw-utc" name="utc" type="datetime-local" step="60"></div>${WEATHER.map(k=>`<div><label for="pw-${k}">${VARS[k][0]}${unit(k)}</label><input id="pw-${k}" name="${k}" inputmode="decimal" autocomplete="off"></div>`).join('')}<div><label for="pw-rain">Осадки, явления</label><select id="pw-rain" name="rain">${options(RAIN.map(r=>[r,r||'—']),'')}</select></div><div class="wide"><label for="pw-note">Примечание</label><input id="pw-note" name="note" maxlength="200" autocomplete="off"></div><div class="processing-buttons"><button type="button" class="button primary" data-act="weather-save">Добавить</button><button type="button" class="button secondary" data-act="weather-cancel" hidden>Отмена</button><button type="button" class="button secondary" data-act="weather-import">Загрузить CSV</button><button type="button" class="button secondary" data-act="weather-template">Образец CSV</button></div></form><p id="processing-weather-status" class="processing-status" role="status"></p>${table(['Время UTC',...WEATHER.map(k=>VARS[k][0]+unit(k)),'Явления','Примечание',''],S.weather.map(w=>[stamp(Date.parse(w.utc)).slice(0,16),...WEATHER.map(k=>w[k]==null?'—':fmt(w[k],VARS[k][2])),esc(w.rain||'—'),esc(w.note||''),`<button type="button" class="text-button" data-act="weather-edit" data-id="${esc(w.id)}">Изменить</button><button type="button" class="text-button" data-act="weather-delete" data-id="${esc(w.id)}">Удалить</button>`]),'weather')}</section>
   <div class="processing-two"><section class="processing-card"><h3>Преломление воздуха</h3>${table(['Величина','Значение'],[['Среднее N по измерениям',fmt(D.N0,1)+' N-ед.'],['Размах N',Number.isFinite(D.N0)?fmt(C.quantile(values('refr',list),0),1)+' … '+fmt(C.quantile(values('refr',list),1),1):'—'],['Поправка ЛП1: размах',Number.isFinite(phys[0].sd)?fmt(phys[0].min,4,true)+' … '+fmt(phys[0].max,4,true)+' мкс':'—'],['Поправка ЛП2: размах',Number.isFinite(phys[1].sd)?fmt(phys[1].min,4,true)+' … '+fmt(phys[1].max,4,true)+' мкс':'—'],['σ δЛП1 / δЛП2 сейчас',fmt(C.sd(values('d1',list)),3)+' / '+fmt(C.sd(values('d2',list)),3)+' мкс']])}${note('Сухой и влажный воздух меняют скорость волны. Поправка считается от среднего N записи: учитывает изменение погоды, а не её среднее. Нужны температура, давление и влажность.')}</section><section class="processing-card"><h3>Совместная зависимость δЛП от отмеченных условий</h3>${fit?table(['Условие','на δЛП1','p','на δЛП2','p'],[...fit.keys.map((k,j)=>[esc(VARS[k][0])+unit(k),fmt(fit.fit[0].coef[j],4,true),pv(fit.fit[0].p[j]),fmt(fit.fit[1].coef[j],4,true),pv(fit.fit[1].p[j])]),['Объяснено разброса (R²)',fmt(fit.fit[0].r2,2),'',fmt(fit.fit[1].r2,2),''],['σ остатка, мкс',fmt(fit.fit[0].sigma,3),'',fmt(fit.fit[1].sigma,3),'']]):note(any?'Недостаточно меняющихся условий на время измерений.':'Введите наблюдения, перекрывающие время записей.')}${note('Чтобы убрать эту зависимость из расчёта, выберите слева «Учёт погоды» → «По найденной зависимости». На короткой записи погода меняется вместе со временем: связь может оказаться дрейфом прибора.')}</section></div><h3>Связь с каждым условием отдельно</h3>${table(['Условие','n','δЛП1: r','на единицу','p','δЛП2: r','на единицу','p','Ошибка места: r','на единицу','p'],rows)}<div id="pp-rain"></div>${factors.filter(k=>values(k,list).length).map(k=>`<div id="pp-${k}"></div>`).join('')}`,()=>{
    const rows2=visibleRows();if(D.rain.some(Boolean))boxes('pp-rain','d1','rain');
    for(const k of factors)if(el('pp-'+k))chart('pp-'+k,{title:VARS[k][0]+unit(k),height:120,xType:'time',series:series(k,rows2),link:S.link});
   }];
  },
  rel(){
   const x=S.set.relX,y=S.set.relY,list=used(),r=C.correlation(take(x,list),take(y,list)),keys=Object.keys(VARS).filter(k=>k!==y),rank=keys.map(k=>[k,C.correlation(take(k,list),take(y,list))]).filter(q=>q[1]&&!(['d1','d2','c1','c2','err','errc','n','e'].includes(q[0])&&['d1','d2','c1','c2','err','errc','n','e'].includes(y))).sort((a,b)=>Math.abs(b[1].r)-Math.abs(a[1].r)).slice(0,12);
   return [`<div class="processing-toolbar"><div class="processing-inline"><label>Что</label>${select('relY',varList(['d1','d2','c1','c2','err','errc','n','e','rerr','rcalc','gd','lp1','lp2']))}</div><div class="processing-inline"><label>От чего</label>${select('relX',varList())}</div>${tools()}</div><div class="processing-two"><div id="pp-rel"></div><div id="pp-bin"></div></div>${note(r?`Связь r = ${fmt(r.r,2,true)}, наклон ${fmt(r.slope,5,true)} на единицу, p ${pv(r.pvalue)}, n = ${r.n}. Соседние измерения зависимы, поэтому p занижено.`:'Связь не определена: мало данных или параметр не меняется.')}<div class="processing-two"><section class="processing-card"><h3>Что сильнее всего связано с «${esc(VARS[y][0])}»</h3>${table(['Параметр','r','На единицу','p','n'],rank.map(([k,q])=>[esc(VARS[k][0])+unit(k),fmt(q.r,2,true),fmt(q.slope,5,true),pv(q.pvalue),q.n]))}</section><div><div id="pp-course"></div><div id="pp-hour"></div></div></div>`,()=>{
    const c=color(),D=S.D,pick=list.filter(i=>Number.isFinite(D[x][i])&&Number.isFinite(D[y][i])),xv=take(x,pick),yv=take(y,pick),s=[{name:'Измерения',type:'dot',color:c[VARS[y][4]],alpha:pick.length>2000?.45:.8,size:4,x:xv,y:yv,idx:pick,tip:i=>show(y,yv[i])+' '+VARS[y][1]}];
    if(r&&pick.length){const a=Math.min(...xv.length<1e5?xv:[C.quantile(xv,0)]),b=Math.max(...xv.length<1e5?xv:[C.quantile(xv,1)]);s.push({name:'Прямая',type:'line',color:c.ink,width:2,x:[a,b],y:[r.fit([a]),r.fit([b])]});}
    chart('pp-rel',{title:`${VARS[y][0]}${unit(y)} от «${VARS[x][0]}${unit(x)}»`,height:300,scatter:true,xLabel:VARS[x][0]+unit(x),xName:VARS[x][0],series:s,mode:()=>S.mode,onExclude,tipExtra:p=>p.series.idx?rowText(p.series.idx[p.i]):''});
    const lo=C.quantile(xv,0),hi=C.quantile(xv,1),k=12,bins=Array.from({length:k},()=>[]);if(hi>lo)pick.forEach((i,j)=>bins[Math.min(k-1,Math.floor((xv[j]-lo)/(hi-lo)*k))].push(yv[j]));const ready=bins.map((v,i)=>({x:lo+(i+.5)*(hi-lo)/k,d:C.describe(v)})).filter(q=>q.d.n>2);
    chart('pp-bin',{title:'Среднее и σ по интервалам',height:300,scatter:true,xLabel:VARS[x][0]+unit(x),xName:VARS[x][0],series:[{quiet:true,type:'range',color:c[VARS[y][4]],alpha:.5,x:ready.map(q=>q.x),y:ready.map(q=>q.d.mean-q.d.sd),y2:ready.map(q=>q.d.mean+q.d.sd)},{name:'Среднее',type:'dot',size:8,ring:true,color:c[VARS[y][4]],x:ready.map(q=>q.x),y:ready.map(q=>q.d.mean),tip:i=>show(y,ready[i].d.mean)+' · σ '+fmt(ready[i].d.sd,VARS[y][2])+' · n '+ready[i].d.n}]});
    boxes('pp-course',y,'course',['С','СВ','В','ЮВ','Ю','ЮЗ','З','СЗ','Без хода']);boxes('pp-hour',y,'hour');
   }];
  },
  cmp(){
   const key=S.set.cmpVar,by=S.set.cmpBy,G=[...groups(by,used().filter(i=>Number.isFinite(S.D[key][i])))].sort((a,b)=>a[0].localeCompare(b[0],'ru',{numeric:true})),names=G.map(g=>g[0]),A=names.includes(S.set.cmpA)?S.set.cmpA:names[0],B=names.includes(S.set.cmpB)?S.set.cmpB:names[1],get=n=>(G.find(g=>g[0]===n)?.[1]||[]).map(i=>S.D[key][i]),w=A&&B&&A!==B?C.welch(get(A),get(B)):null;
   return [`<div class="processing-toolbar"><div class="processing-inline"><label>Параметр</label>${select('cmpVar',varList(['d1','d2','c1','c2','err','errc','n','e','rerr','rcalc','gd','sog','lp1','lp2']))}</div><div class="processing-inline"><label>Сравнить по</label>${select('cmpBy',Object.entries(GROUPS))}</div><div class="processing-inline"><label>А</label><select data-p="cmpA">${options(names.map(n=>[n,n]),A)}</select></div><div class="processing-inline"><label>Б</label><select data-p="cmpB">${options(names.map(n=>[n,n]),B)}</select></div></div>${w?`<div class="processing-tiles">${tile('Разность А − Б'+unit(key),show(key,w.diff),`±${fmt(w.half,VARS[key][2])} (95 %)`)}${tile('Различие средних',w.p<.05?'Есть':'Не доказано','p '+pv(w.p))}${tile('Различие разбросов',w.fp<.05?'Есть':'Не доказано',`отношение σ ${fmt(Math.sqrt(w.f),2)}, p ${pv(w.fp)}`)}</div>`:note('Для сравнения нужны две разные группы.')}<div id="pp-cmp"></div><div id="pp-box"></div>${table([GROUPS[by],'n','Среднее','95 %','Медиана','σ','RMS','Минимум','Максимум','Независимых'],G.map(([name,part])=>{const d=C.describe(part.map(i=>S.D[key][i]));return [esc(name),d.n,show(key,d.mean),'±'+fmt(d.half,VARS[key][2]),show(key,d.median),fmt(d.sd,VARS[key][2]),fmt(d.rms,VARS[key][2]),show(key,d.min),show(key,d.max),Math.round(d.neff)];}))}${note('Проверки учитывают зависимость соседних измерений: вместо n берётся число независимых.')}`,()=>{
    const c=color(),d=G.map(g=>C.describe(g[1].map(i=>S.D[key][i])));chart('pp-cmp',{title:VARS[key][0]+unit(key)+': среднее и 95 %',height:220,scatter:true,categories:names,series:[{quiet:true,type:'range',color:c[VARS[key][4]],x:names.map((_,i)=>i),y:d.map(q=>q.mean-q.half),y2:d.map(q=>q.mean+q.half)},{name:'Среднее',type:'dot',size:8,ring:true,color:c[VARS[key][4]],x:names.map((_,i)=>i),y:d.map(q=>q.mean),tip:i=>show(key,d[i].mean)+' ± '+fmt(d[i].half,VARS[key][2])+' · n '+d[i].n}]});boxes('pp-box',key,by);
   }];
  },
  map(){
   return [`<div class="processing-toolbar"><div class="processing-inline"><label>Цвет точки</label>${select('mapVar',varList(['err','errc','d1','d2','c1','c2','rerr','gd','sog','angle','factor','temp','wind']))}</div><label class="check-label"><input type="checkbox" data-p="vectors"${S.set.vectors?' checked':''}><span>Отрезок до места РНС</span></label><span id="processing-map-legend" class="processing-legend"></span></div><div class="chart-frame processing-map-frame"><div id="processing-map"></div></div><p id="processing-map-status" class="processing-status" role="status"></p>`,()=>mapDraw().catch(e=>status('processing-map-status',e.message,true))];
  },
  out(){
   const D=S.D,list=visibleRows().filter(i=>!ok(i)||D.status[i]===2),by=new Map();for(const i of list){const k=(D.status[i]===3?'Вручную · ':'Правило · ')+D.reason[i];if(!by.has(k))by.set(k,[]);by.get(k).push(i);}
   const all=visibleRows(),good=used(),row=(name,key)=>{const a=C.describe(values(key,all)),b=C.describe(values(key,good));return [name,a.n,show(key,a.mean),fmt(a.sd,VARS[key][2]),show(key,a.max),b.n,show(key,b.mean),fmt(b.sd,VARS[key][2]),show(key,b.max)];};
   const rules=Object.keys(C.RULES).filter(k=>k!=='none').map(rule=>{const p={rule,k:num(S.set.k)||3,window:num(S.set.window)||21,limit:num(S.set.limit)||1,iterative:S.set.iterative};let n=0;const keep=[[],[]];for(const r of D.recs){const part=all.filter(i=>D.recs[D.rec[i]]===r&&Number.isFinite(D.d1[i])&&D.status[i]!==3);if(part.length<4)continue;const f1=C.flag(part.map(i=>D.d1[i]),p),f2=C.flag(part.map(i=>D.d2[i]),p);part.forEach((i,k)=>{if(f1[k]||f2[k])n++;else{keep[0].push(D.d1[i]);keep[1].push(D.d2[i]);}});}return [C.RULES[rule],n,pct(n/(keep[0].length+n)),fmt(C.mean(keep[0]),3,true),fmt(C.sd(keep[0]),3),fmt(C.mean(keep[1]),3,true),fmt(C.sd(keep[1]),3)];});
   return [`<div class="processing-toolbar">${tools()}</div>${note(S.mode==='exclude'?'Обведите точки рамкой или щёлкните по одной.':'Чтобы исключать точки мышью, выберите «Исключать рамкой».')}<div class="processing-two"><div id="pp-d1"></div><div id="pp-d2"></div></div><div id="pp-err"></div><div class="processing-two"><section class="processing-card"><h3>Причины исключения</h3>${table(['Причина','Измерений','Доля',''],[...by].map(([k,v])=>[esc(k),v.length,pct(v.length/all.length),k.startsWith('Вручную')?`<button type="button" class="text-button" data-act="reason-restore" data-reason="${esc(k.slice(10))}">Вернуть</button>`:'']))}</section><section class="processing-card"><h3>Что дало исключение</h3>${table(['Величина','n до','Среднее','σ','Максимум','n после','Среднее','σ','Максимум'],[row('δЛП1','d1'),row('δЛП2','d2'),row('Ошибка места, м','err'),row('Разброс ГНСС, м','gd')])}</section></div><h3>Сравнение правил на этих данных (δЛП1 и δЛП2)</h3>${table(['Правило','Нашло бы','Доля','δЛП1','σ','δЛП2','σ'],rules)}`,()=>{
    for(const k of ['d1','d2'])chart('pp-'+k,{title:VARS[k][0]+unit(k),height:220,xType:S.set.x==='time'?'time':'num',series:series(k,all),link:S.link,mode:()=>S.mode,onExclude});
    chart('pp-err',{title:VARS.err[0]+unit('err'),height:170,xType:S.set.x==='time'?'time':'num',series:series('err',all),link:S.link,mode:()=>S.mode,onExclude});
   }];
  },
  table(){
   const D=S.D,cols=['d1','d2','c1','c2','lp1','lp2','ref1','ref2','err','errc','n','e','gd','sog','cog','temp','wind'],filterRows=visibleRows().filter(i=>S.only==='all'||(S.only==='good')===ok(i));
   if(S.sort)filterRows.sort((a,b)=>{const k=S.sort.replace('-',''),x=D[k][a],y=D[k][b];return (Number.isFinite(x)?0:1)-(Number.isFinite(y)?0:1)||(S.sort[0]==='-'?y-x:x-y);});
   const size=200,pages=Math.max(1,Math.ceil(filterRows.length/size));S.page=Math.min(S.page,pages-1);const part=filterRows.slice(S.page*size,(S.page+1)*size);
   return [`<div class="processing-toolbar"><div class="processing-inline"><label>Показать</label><select id="processing-only">${options([['all','Все'],['good','В расчёте'],['bad','Исключённые']],S.only)}</select></div><div class="processing-inline"><label>Сортировать</label><select id="processing-sort">${options([['','По порядку'],...['d1','d2','err','errc','gd','sog'].flatMap(k=>[[k,VARS[k][0]+' ↑'],['-'+k,VARS[k][0]+' ↓']])],S.sort)}</select></div><span class="hint">${filterRows.length} ${plural(filterRows.length,'строка','строки','строк')}</span><button type="button" class="text-button" data-act="page" data-step="-1"${S.page?'':' disabled'}>Назад</button><span class="hint">Страница ${S.page+1} из ${pages}</span><button type="button" class="text-button" data-act="page" data-step="1"${S.page<pages-1?'':' disabled'}>Далее</button></div>${table(['Время UTC','Запись','Точка',...cols.map(k=>VARS[k][0]+unit(k)),'Состояние',''],part.map(i=>`<tr class="${ok(i)?'':'rejected'}"><td class="name">${Number.isFinite(D.t[i])?stamp(D.t[i]):'—'}</td><td>${esc(D.recs[D.rec[i]].name)}</td><td>${esc(D.point[i]||'—')}</td>${cols.map(k=>`<td>${show(k,D[k][i])}</td>`).join('')}<td>${D.status[i]?esc(D.reason[i]):'В расчёте'}</td><td><button type="button" class="text-button" data-act="${D.status[i]===3?'row-restore':'row-exclude'}" data-row="${i}">${D.status[i]===3?'Вернуть':'Исключить'}</button></td></tr>`),'rows')}`,()=>{
    el('processing-only').addEventListener('change',e=>{S.only=e.target.value;S.page=0;render();});el('processing-sort').addEventListener('change',e=>{S.sort=e.target.value;S.page=0;render();});
   }];
  }
 };
 const rowText=i=>{const D=S.D;return (Number.isFinite(D.t[i])?stamp(D.t[i])+' · ':'')+D.recs[D.rec[i]].name+(D.point[i]?' · '+D.point[i]:'');};
 function statTable(keys,list=used()){return table(['Параметр','n','Независимых','Среднее','95 % среднего','Медиана','Усечённое','Хьюбер','σ','MAD','RMS','Минимум','5 %','25 %','75 %','95 %','Максимум','Асимметрия','Эксцесс','p нормальности'],keys.map(k=>{const v=values(k,list),d=C.describe(v),n=VARS[k][2];return [esc(VARS[k][0])+unit(k),d.n,Math.round(d.neff||0),show(k,d.mean),'±'+fmt(d.half,n),show(k,d.median),show(k,C.trimmed(v)),show(k,C.huber(v)),fmt(d.sd,n),fmt(d.mad,n),fmt(d.rms,n),show(k,d.min),show(k,d.p05),show(k,d.q25),show(k,d.q75),show(k,d.p95),show(k,d.max),fmt(d.skew,2,true),fmt(d.kurt,2,true),pv(d.normalP)];}));}
 function boxes(id,key,by,order){
  const c=color(),G=[...groups(by,used().filter(i=>Number.isFinite(S.D[key][i])))];if(order)G.sort((a,b)=>order.indexOf(a[0])-order.indexOf(b[0]));else G.sort((a,b)=>a[0].localeCompare(b[0],'ru',{numeric:true}));const d=G.map(g=>C.describe(g[1].map(i=>S.D[key][i]),false)),x=d.map((_,i)=>i);
  chart(id,{title:`${VARS[key][0]}${unit(key)} · ${GROUPS[by].toLowerCase()}: 5–95 %, 25–75 %, медиана`,height:220,scatter:true,categories:G.map(g=>g[0]),series:[{quiet:true,type:'range',width:1.5,color:c[VARS[key][4]],x,y:d.map(q=>q.p05),y2:d.map(q=>q.p95)},{quiet:true,type:'range',width:10,alpha:.35,color:c[VARS[key][4]],x,y:d.map(q=>q.q25),y2:d.map(q=>q.q75)},{name:'Медиана',type:'dot',ring:true,size:7,color:c[VARS[key][4]],x,y:d.map(q=>q.median),tip:i=>`${show(key,d[i].median)} · 25–75 %: ${show(key,d[i].q25)} … ${show(key,d[i].q75)} · n ${d[i].n}`}]});
 }
 function cloudData(kind){const D=S.D,[a,b]={rns:['n','e'],fixed:['nc','ec'],receiver:['rn','re'],gnss:['gn','ge']}[kind],i=used().filter(k=>Number.isFinite(D[a][k])&&Number.isFinite(D[b][k]));return {i,n:i.map(k=>D[a][k]),e:i.map(k=>D[b][k])};}
 function cloudChart(id,kinds,maxHeight,tool=false){
  const c=color(),D=S.D,names={rns:'РНС по ЛП',fixed:'После поправки',receiver:'Координаты приёмника РНС',gnss:'ГНСС'},changed=S.set.fix!=='none'||S.set.weatherMode!=='none',list=kinds.filter(k=>k!=='fixed'||changed),s=[],shapes=[];
  for(const k of list){const d=cloudData(k);if(!d.i.length)continue;s.push({name:names[k],type:'dot',color:c[k],alpha:d.i.length>1500?.4:.65,size:4,x:d.e,y:d.n,idx:d.i,tip:j=>`С ${fmt(d.n[j],1,true)} м, В ${fmt(d.e[j],1,true)} м`});const e=C.ellipse(d.n,d.e);if(e){shapes.push({...e,major:e.major*e.k,minor:e.minor*e.k,color:c[k],width:2},{north:e.north,east:e.east,major:e.cep,minor:e.cep,angle:0,color:c[k],dash:[3,3],width:1});}}
  if(tool){const [a,b]=['n','e'],bad=visibleRows().filter(i=>!ok(i)&&Number.isFinite(D.n[i]));if(bad.length&&kinds.includes('rns'))s.push({name:'Исключено',type:'cross',color:c.bad,x:take(b,bad),y:take(a,bad),idx:bad,noExtent:true,noExtentY:true});}
  if(!s.length)s.push({name:'',type:'dot',color:c.grey,x:[],y:[]});
  const origin=!(kinds.length===1&&kinds[0]==='gnss');if(origin&&s[0].x.length)s.push({name:'ГНСС (эталон)',type:'cross',color:c.gnss,x:[0],y:[0],tip:()=>'начало отсчёта'});
  chart(id,{title:origin?'Место РНС относительно ГНСС, м':'Отклонение ГНСС, м',equal:true,maxHeight,xLabel:'Восток, м',series:s,shapes,mode:()=>S.mode,onExclude:tool?onExclude:null,tipHead:p=>p.series.idx?rowText(p.series.idx[p.i]):p.series.name,empty:'Нет мест для этого графика'});
 }
 async function mapDraw(){
  const D=S.D,job=++mapJob,key=S.set.mapVar,box=el('processing-map');
  if(mapView){mapView.remove();mapView=null;}
  const map=mapView=L.map(box,{attributionControl:false,zoomControl:false,preferCanvas:true,minZoom:1,maxZoom:19,worldCopyJump:true}).setView([58,24],5);window.OfflineChart.smoothZoom(map);L.control.zoom({position:'topright'}).addTo(map);
  const response=await fetch('/world-land.geojson');if(!response.ok)throw Error('Карта недоступна.');if(job!==mapJob)return;
  window.OfflineChart.base(map,{world:await response.json(),error:m=>status('processing-map-status',m,true)});window.OfflineChart.scale(map,async(a,b)=>(await api('/api/map/convert',{vector:[{lat:a.lat,lon:a.lng},{lat:b.lat,lon:b.lng}],map_coordinates:true})).distance);
  const all=visibleRows().filter(i=>Number.isFinite(D.lat[i])||Number.isFinite(D.rlat[i])),step=Math.ceil(all.length/3000),pick=all.filter((_,k)=>k%step===0);if(!pick.length){status('processing-map-status','Нет координат для показа.');return;}
  const at=i=>Number.isFinite(D.lat[i])?{lat:D.lat[i],lon:D.lon[i]}:{lat:D.rlat[i],lon:D.rlon[i]},points=pick.map(at),vstep=Math.ceil(pick.length/400),vec=S.set.vectors?pick.filter((i,k)=>k%vstep===0&&ok(i)&&Number.isFinite(D.lat[i])&&Number.isFinite(D.rlat[i])&&D.err[i]<100000):[];
  const [p,q]=[await api('/api/map/convert',{points}),vec.length?await api('/api/map/convert',{points:vec.map(i=>({lat:D.rlat[i],lon:D.rlon[i]}))}):{points:[]}];if(job!==mapJob)return;
  const good=pick.filter(i=>ok(i)&&Number.isFinite(D[key][i])),v=good.map(i=>D[key][i]),lo=C.quantile(v,.02),hi=C.quantile(v,.98),signed=lo<0&&hi>0,c=color();
  const shade=x=>{if(!Number.isFinite(x))return '#8fa3ae';const mix=(a,b,t)=>'#'+[0,1,2].map(k=>Math.round(parseInt(a.slice(1+2*k,3+2*k),16)*(1-t)+parseInt(b.slice(1+2*k,3+2*k),16)*t).toString(16).padStart(2,'0')).join('');if(signed){const t=Math.max(-1,Math.min(1,x/Math.max(-lo,hi)));return t<0?mix('#eeeeee','#125c78',-t):mix('#eeeeee','#b35729',t);}return mix('#fbe6d8','#8a2f0b',hi>lo?Math.max(0,Math.min(1,(x-lo)/(hi-lo))):.6);};
  vec.forEach((i,k)=>{const a=p.points[pick.indexOf(i)],b=q.points[k];L.polyline([[a.lat,a.lon],[b.lat,b.lon]],{color:c.rns,weight:1,opacity:.6,interactive:false}).addTo(map);});
  const bounds=[];pick.forEach((i,k)=>{const a=p.points[k];bounds.push([a.lat,a.lon]);const good=ok(i);L.circleMarker([a.lat,a.lon],{radius:good?5:4,color:good?'#172d40':c.bad,weight:good?.6:1.5,fillColor:good?shade(D[key][i]):'#fff',fillOpacity:1}).bindTooltip(`${esc(rowText(i))}<br><b>${esc(VARS[key][0])}: ${show(key,D[key][i])} ${VARS[key][1]}</b>${good?'':'<br>'+esc(D.reason[i])}`).addTo(map);});
  map.fitBounds(bounds,{maxZoom:14,padding:[30,30],animate:false});
  const legend=el('processing-map-legend');if(legend)legend.innerHTML=v.length?`<span>${show(key,signed?-Math.max(-lo,hi):lo)}</span><i class="ramp" style="background:linear-gradient(90deg,${signed?'#125c78,#eeeeee,#b35729':'#fbe6d8,#8a2f0b'})"></i><span>${show(key,signed?Math.max(-lo,hi):hi)} ${VARS[key][1]}</span>`:'';
  status('processing-map-status',`Показано ${pick.length} из ${all.length}.`);
 }
 function render(){
  if(!visible||!S.D)return;
  const panel=el('processing-panel'),top=panel.scrollTop,same=panel.dataset.tab===S.tab,openPick=!!panel.querySelector('.processing-pick[open]');
  for(const p of plots)p.destroy();plots=[];S.link.clear();window.ProcessingPlot.hide();
  if(mapView&&S.tab!=='map'){mapJob++;mapView.remove();mapView=null;}
  panel.dataset.tab=S.tab;
  el('processing-tabs').querySelectorAll('button').forEach(b=>{const on=b.dataset.tab===S.tab;b.setAttribute('aria-selected',on);b.tabIndex=on?0:-1;});
  if(!S.D.n&&S.tab!=='weather'){panel.innerHTML=`<div class="processing-empty"><h3>Выберите записи слева</h3><p>${S.works.some(w=>w.recordings.length)?'Отметьте записи открытого сценария или любого другого: данные только читаются.':'Пока нет ни одной записи. Запишите измерения на вкладке «Карта» или откройте CSV.'}</p></div>`;return;}
  let html,after;try{[html,after]=panels[S.tab]();}catch(error){console.error(error);panel.innerHTML=`<p class="processing-status bad">Не удалось построить: ${esc(error.message)}</p>`;return;}
  panel.innerHTML=`${html}<p id="processing-panel-status" class="processing-status" role="status"></p>`;
  if(openPick&&same)panel.querySelector('.processing-pick')?.setAttribute('open','');
  panel.querySelectorAll('.processing-inline label').forEach((label,k)=>{const x=label.nextElementSibling;if(x){x.id=x.id||'processing-view-'+k;label.htmlFor=x.id;}});
  after?.();panel.scrollTop=same?top:0;
 }
 S.link.onzoom=view=>{S.linkView=view&&S.set.x==='time'?view.x:null;const b=document.querySelector('#processing-side [data-act=range]');if(b)b.disabled=!S.linkView;};

 /* ---------- weather ---------- */
 function weatherForm(w){
  const form=el('processing-weather-form');form.elements.id.value=w?.id||'';form.elements.utc.value=w?new Date(Date.parse(w.utc)).toISOString().slice(0,16):'';
  for(const k of [...WEATHER,'rain','note'])form.elements[k].value=w?(w[k]==null?'':typeof w[k]==='number'?comma(w[k]).replace('−','-'):w[k]):'';
  form.querySelector('[data-act=weather-save]').textContent=w?'Сохранить':'Добавить';form.querySelector('[data-act=weather-cancel]').hidden=!w;form.elements.utc.focus();
 }
 async function weatherSave(){
  const f=el('processing-weather-form').elements,item={utc:f.utc.value};if(f.id.value)item.id=f.id.value;for(const k of [...WEATHER,'rain','note'])item[k]=f[k].value;
  let done=false;await act('processing-weather-status',async()=>{S.weather=(await api('/api/processing/weather',{items:[item]})).weather;done=true;return '';});if(done){recompute('derive');side();status('processing-weather-status','Наблюдение сохранено.');}
 }
 const HEAD={temp:/темп/i,pressure:/давл/i,humidity:/влажн/i,wind_dir:/направ/i,wind:/ветер|ветра/i,wave:/волн/i,visibility:/видим/i,rain:/осадк|явлен/i,note:/примеч/i};
 function time(text){const m=/^(\d{1,2})\.(\d{1,2})\.(\d{4})[ T](\d{1,2}:\d{2}(?::\d{2})?)$/.exec(text.trim());if(m)return `${m[3]}-${m[2].padStart(2,'0')}-${m[1].padStart(2,'0')}T${m[4].padStart(5,'0')}`;return text.trim().replace(' ','T');}
 const cells=line=>line.split(line.includes(';')?';':line.includes('\t')?'\t':',').map(x=>x.trim().replace(/^"|"$/g,''));
 async function weatherFile(file){
  const lines=(await file.text()).replace(/^﻿/,'').split(/\r?\n/).filter(l=>l.trim());if(lines.length<2)throw Error('В файле нет строк.');
  const head=cells(lines[0]),map={};let t=head.findIndex(h=>/врем|дата|utc/i.test(h));if(t<0)t=0;
  head.forEach((h,i)=>{if(i===t)return;for(const k in HEAD)if(map[k]===undefined&&HEAD[k].test(h)){map[k]=i;break;}});
  const items=lines.slice(1).map(l=>{const c=cells(l),o={utc:time(c[t]||'')};for(const k in map)o[k]=c[map[k]]||'';return o;});
  S.weather=(await api('/api/processing/weather',{items})).weather;return items.length;
 }
 /* ---------- CSV of measurements ---------- */
 async function openFile(file){
  const lines=(await file.text()).replace(/^﻿/,'').split(/\r?\n/),head=cells(lines[0]),find=(...w)=>head.findIndex(h=>w.every(x=>x.test(h))),at={utc:find(/врем/i),point:find(/точка/i),gnss_lat:find(/гнсс/i,/широт/i),gnss_lon:find(/гнсс/i,/долгот/i),lp1:find(/рнс/i,/лп1/i),lp2:find(/рнс/i,/лп2/i),rns_lat:find(/рнс/i,/широт/i),rns_lon:find(/рнс/i,/долгот/i)};
  if(at.utc<0||(at.gnss_lat<0&&at.lp1<0))throw Error('Не найдены столбцы «Время UTC», «ГНСС широта», «РНС ЛП1». Откройте CSV, записанный программой.');
  const names=['utc','source_time','segment','point','phase','demo','gnss_lat','gnss_lon','rns_lat','rns_lon','ref1','ref2','lp1','lp2','delta1','delta2','north','east','cog','sog','receiver_lat','receiver_lon','model_version'],columns=Object.fromEntries(names.map(k=>[k,[]])),id=[];let segment=1,blank=0;
  lines.slice(1).forEach((l,i)=>{if(!l.trim()){blank++;return;}if(blank&&id.length)segment++;blank=0;const c=cells(l);id.push(i+2);for(const k of names)columns[k].push(k==='segment'?segment:k==='demo'?false:k==='phase'?'':at[k]>=0?(['utc','point'].includes(k)?c[at[k]]||'':Number.isFinite(num(c[at[k]]))?num(c[at[k]]):null):null);});
  if(!id.length)throw Error('В файле нет измерений.');
  S.files=S.files.filter(f=>f.info.name!==file.name);S.files.push({on:true,block:{id,columns},info:{id:file.name,name:file.name,work:'file:'+file.name.slice(0,60),workName:'Файлы',count:id.length,model:S.model,created:columns.utc[0]}});return id.length;
 }
 /* ---------- export ---------- */
 function excel(){
  const D=S.D;if(!D?.n)return;
  const x=s=>String(s??'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'),cell=v=>`<Cell><Data ss:Type="${typeof v==='number'&&Number.isFinite(v)?'Number':'String'}">${x(typeof v==='number'&&!Number.isFinite(v)?'':v)}</Data></Cell>`,sheet=(name,rows)=>`<Worksheet ss:Name="${x(name)}"><Table>${rows.map(r=>`<Row>${r.map(cell).join('')}</Row>`).join('')}</Table></Worksheet>`;
  const round=(v,d=4)=>Number.isFinite(v)?Number(v.toFixed(d)):'',list=used(),keys=['d1','d2','c1','c2','err','errc','n','e','rerr','rcalc','lp1','lp2','gd','sog','angle','factor',...WEATHER,'refr'].filter(k=>values(k,list).length);
  const info=[['Сценарий',state.project?.work?.name||''],['Записи',D.recs.map(r=>r.workName+' / '+r.name).join('; ')],['Система координат','СК-42'],['Измерений всего',D.n],['В расчёте',list.length],['Правило выбросов',C.RULES[S.set.rule]],['Поправка',FIXES[S.set.fix]],['Поправка ЛП1, мкс',round(S.applied[0])],['Поправка ЛП2, мкс',round(S.applied[1])],['Учёт погоды',{none:'Нет',physical:'По преломлению воздуха',regression:'По найденной зависимости'}[S.set.weatherMode]],['Расчётная модель',S.set.model==='record'?'Как при записи':'Другие параметры'],['Составлено',stamp(Date.now())+' UTC'],[],['Проверка','Состояние','Пояснение'],...checks().map(c=>[c.name,ICON[c.level][1],c.text])];
  const stat=[['Параметр','n','Независимых','Среднее','±95 %','Медиана','σ','RMS','Минимум','5 %','95 %','Максимум'],...keys.map(k=>{const d=C.describe(values(k,list));return [VARS[k][0]+unit(k),d.n,Math.round(d.neff),round(d.mean),round(d.half),round(d.median),round(d.sd),round(d.rms),round(d.min),round(d.p05),round(d.p95),round(d.max)];})];
  const fix=[['Способ','ЛП1, мкс','±95 %','ЛП2, мкс','±95 %'],...Object.entries(S.fix.methods).filter(([k])=>k!=='none').map(([k,m])=>[FIXES[k],round(m.v[0]),round(m.half[0]),round(m.v[1]),round(m.half[1])]),[],['Точка','n','δЛП1','σ','±95 %','δЛП2','σ','±95 %'],...S.fix.groups.map(g=>[g.name,g.a.n,round(g.a.mean),round(g.a.sd),round(g.a.half),round(g.b.mean),round(g.b.sd),round(g.b.half)])];
  const cloud=[['Источник','n','Север, м','Восток, м','σ север','σ восток','CEP','R95','2DRMS'],...[['rns','РНС по ЛП'],['fixed','После поправки'],['receiver','Координаты приёмника РНС'],['gnss','ГНСС']].map(([k,t])=>{const d=cloudData(k),e=C.ellipse(d.n,d.e);return e?[t,e.n,round(e.north,2),round(e.east,2),round(e.sn,2),round(e.se,2),round(e.cep,2),round(e.r95,2),round(e.drms2,2)]:[t,0];})];
  const weather=[['Время UTC',...WEATHER.map(k=>VARS[k][0]+unit(k)),'Явления','Примечание'],...S.weather.map(w=>[stamp(Date.parse(w.utc)),...WEATHER.map(k=>w[k]??''),w.rain||'',w.note||''])];
  const xml=`<?xml version="1.0" encoding="UTF-8"?><?mso-application progid="Excel.Sheet"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">${sheet('Сводка',info)}${sheet('Статистика',stat)}${sheet('Поправки',fix)}${sheet('Кучность',cloud)}${sheet('Погода',weather)}${sheet('Измерения',rowsOut())}</Workbook>`;
  download('Обсчёт '+(state.project?.work?.name||'').replace(/[\\/:*?"<>|]+/g,'_')+'.xls',xml,'application/vnd.ms-excel;charset=utf-8');
 }
 function rowsOut(){const D=S.D,cols=['lat','lon','lp1','lp2','ref1','ref2','d1','d2','c1','c2','n','e','err','errc','gd','sog','cog','angle',...WEATHER,'refr'];return [['Время UTC','Сценарий','Запись','Точка','Этап',...cols.map(k=>VARS[k][0]+unit(k)),'Осадки','Состояние'],...visibleRows().map(i=>[Number.isFinite(D.t[i])?stamp(D.t[i]):'',D.recs[D.rec[i]].workName,D.recs[D.rec[i]].name,D.point[i],D.phase[i],...cols.map(k=>Number.isFinite(D[k][i])?Number(D[k][i].toFixed(Math.max(4,VARS[k][2]+(k==='lat'||k==='lon'?2:0)))):''),D.rain[i],D.status[i]?D.reason[i]:'В расчёте'])];}
 function csv(){if(!S.D?.n)return;download('Обсчёт.csv','﻿'+rowsOut().map(r=>r.map(v=>typeof v==='number'?comma(v).replace('−','-'):/[;"\n]/.test(v)?'"'+String(v).replace(/"/g,'""')+'"':v).join(';')).join('\n'),'text/csv;charset=utf-8');}

 /* ---------- life cycle ---------- */
 async function remember(){const s=await api('/api/processing/state');S.weather=s.weather;S.presets=s.presets;setExcluded(s.excluded);}
 function build(){
  el('processing-view').innerHTML=`<div class="corrections-layout processing-layout"><aside id="processing-side" class="corrections-sidebar processing-side" aria-label="Настройки обсчёта"></aside><div class="processing-main"><div class="processing-top"><div id="processing-tabs" class="processing-tabs" role="tablist" aria-label="Разделы обсчёта">${TABS.map(([k,t])=>`<button type="button" class="text-button" role="tab" id="processing-tab-${k}" data-tab="${k}" aria-controls="processing-panel">${t}</button>`).join('')}</div><div class="processing-export"><button type="button" class="button secondary" data-act="excel">Excel</button><button type="button" class="button secondary" data-act="csv">CSV</button><button type="button" class="button secondary" data-act="print">Печать</button></div></div><div id="processing-panel" class="processing-panel" role="tabpanel" tabindex="0"></div></div></div><input id="processing-file" type="file" accept=".csv,.txt" multiple hidden><input id="processing-weather-file" type="file" accept=".csv,.txt" hidden>`;
  const root=el('processing-view');
  root.addEventListener('change',e=>{
   const t=e.target;
   if(t.dataset.record!==undefined){t.checked?S.selected.add(t.dataset.record):S.selected.delete(t.dataset.record);save();act('processing-data-status',async()=>{await load();side();return '';});return;}
   if(t.dataset.file!==undefined){S.files[t.dataset.file].on=t.checked;assemble();side();return;}
   if(t.id==='processing-file'){const list=[...t.files];t.value='';act('processing-data-status',async()=>{let n=0;for(const f of list)n+=await openFile(f);assemble();side();return n;}).then(()=>{});return;}
   if(t.id==='processing-weather-file'){const f=t.files[0];t.value='';if(!f)return;let n=0,done=false;act('processing-weather-status',async()=>{n=await weatherFile(f);done=true;return '';}).then(()=>{if(done){recompute('derive');side();status('processing-weather-status',`Загружено наблюдений: ${n}.`);}});return;}
   change(t);
  });
  root.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.tab){S.tab=b.dataset.tab;save();render();}else if(b.dataset.act)command(b.dataset.act,b);});
  el('processing-tabs').addEventListener('keydown',e=>{const k={ArrowRight:1,ArrowLeft:-1}[e.key];if(!k)return;e.preventDefault();const i=(TABS.findIndex(t=>t[0]===S.tab)+k+TABS.length)%TABS.length;S.tab=TABS[i][0];save();render();el('processing-tab-'+S.tab).focus();});
  root.addEventListener('submit',e=>{e.preventDefault();weatherSave();});
 }
 async function open(){
  const work=state.project?.work?.id;if(!work)return;
  if(!S.ready){build();S.ready=true;}
  if(S.loaded!==work){
   S.loaded=work;S.selected.clear();S.blocks.clear();S.files=[];S.undo=null;S.linkView=null;
   const saved=preferences.json('rns.processing.'+work);S.set={...DEFAULT,...(saved?.set||{})};S.tab=panels[saved?.tab]?saved.tab:'summary';
   await sources();await remember();
   for(const key of saved?.selected||[])if(S.info.has(key))S.selected.add(key);
   if(!saved)for(const w of S.works)if(w.current)for(const r of w.recordings)S.selected.add(blockKey(w.id,r.id));
  }else{await sources();await remember();}
  side();await load();side();
 }
 function live(){
  const logger=state.live?.logger;if(!visible||S.busy||!logger?.id||logger.status==='stopped')return;
  const key=blockKey('',logger.id),b=S.blocks.get(key);if(!S.selected.has(key)||!b||logger.count<=b.id.length)return;
  const active=document.activeElement;if(active&&el('processing-view').contains(active)&&/INPUT|SELECT/.test(active.tagName)&&active.type!=='checkbox')return;
  const info=S.info.get(key);if(info){info.status='recording';info.count=logger.count;}
  S.busy=true;load().catch(()=>{}).finally(()=>{S.busy=false;});
 }
 function view(name){
  visible=name==='processing';
  if(!visible){clearInterval(timer);timer=null;window.ProcessingPlot.hide();return;}
  if(!timer)timer=setInterval(live,5000);
  open().catch(error=>{S.loaded='';const box=el('processing-panel');if(box)box.innerHTML=`<p class="processing-status bad">${esc(error.message)}</p>`;});
 }
 return {view};
})();
