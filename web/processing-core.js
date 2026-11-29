/* Calculations of the "Обсчёт" tab: statistics, outliers, geodesy on Krasovsky, atmosphere. No DOM. */
'use strict';
window.ProcessingCore=(()=>{
 const RAD=Math.PI/180,A=6378245,F=1/298.3,B=A*(1-F);
 const finite=values=>{const out=[];for(const v of values)if(Number.isFinite(v))out.push(v);return out;};
 const sum=v=>{let s=0;for(const x of v)s+=x;return s;};
 const mean=v=>v.length?sum(v)/v.length:NaN;
 const variance=v=>{if(v.length<2)return NaN;const m=mean(v);let s=0;for(const x of v)s+=(x-m)**2;return s/(v.length-1);};
 const sd=v=>Math.sqrt(variance(v));
 const sorted=v=>Float64Array.from(v).sort();
 const quantileSorted=(s,q)=>{if(!s.length)return NaN;const p=(s.length-1)*q,i=Math.floor(p);return i+1<s.length?s[i]+(p-i)*(s[i+1]-s[i]):s[i];};
 const quantile=(v,q)=>quantileSorted(sorted(v),q);
 const median=v=>quantile(v,.5);
 const mad=v=>{const m=median(v);return 1.4826*median(v.map(x=>Math.abs(x-m)));};
 const rms=v=>v.length?Math.sqrt(mean(v.map(x=>x*x))):NaN;

 /* Distributions. */
 const normalCdf=z=>{const t=1/(1+.2316419*Math.abs(z)),d=.3989422804*Math.exp(-z*z/2),p=d*t*(.31938153+t*(-.356563782+t*(1.781477937+t*(-1.821255978+t*1.330274429))));return z>0?1-p:p;};
 function normalInv(p){
  if(p<=0)return -Infinity;if(p>=1)return Infinity;
  const a=[-39.69683028665376,220.9460984245205,-275.9285104469687,138.357751867269,-30.66479806614716,2.506628277459239],b=[-54.47609879822406,161.5858368580409,-155.6989798598866,66.80131188771972,-13.28068155288572],c=[-.007784894002430293,-.3223964580411365,-2.400758277161838,-2.549732539343734,4.374664141464968,2.938163982698783],d=[.007784695709041462,.3224671290700398,2.445134137142996,3.754408661907416];
  if(p<.02425){const q=Math.sqrt(-2*Math.log(p));return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5])/((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1);}
  if(p>.97575)return -normalInv(1-p);
  const q=p-.5,r=q*q;return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q/(((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1);
 }
 function gammaLn(x){let y=x,t=x+5.5,s=1.000000000190015;t-=(x+.5)*Math.log(t);for(const c of [76.18009172947146,-86.50532032941677,24.01409824083091,-1.231739572450155,.1208650973866179e-2,-.5395239384953e-5])s+=c/++y;return -t+Math.log(2.5066282746310005*s/x);}
 function betaFraction(a,b,x){let c=1,d=1-(a+b)*x/(a+1);d=1/(Math.abs(d)<1e-30?1e-30:d);let h=d;for(let m=1;m<300;m++){let t=m*(b-m)*x/((a+2*m-1)*(a+2*m));d=1+t*d;c=1+t/c;d=1/(Math.abs(d)<1e-30?1e-30:d);if(Math.abs(c)<1e-30)c=1e-30;h*=d*c;t=-(a+m)*(a+b+m)*x/((a+2*m)*(a+2*m+1));d=1+t*d;c=1+t/c;d=1/(Math.abs(d)<1e-30?1e-30:d);if(Math.abs(c)<1e-30)c=1e-30;const e=d*c;h*=e;if(Math.abs(e-1)<3e-9)break;}return h;}
 function beta(a,b,x){if(x<=0)return 0;if(x>=1)return 1;const f=Math.exp(gammaLn(a+b)-gammaLn(a)-gammaLn(b)+a*Math.log(x)+b*Math.log(1-x));return x<(a+1)/(a+b+2)?f*betaFraction(a,b,x)/a:1-f*betaFraction(b,a,1-x)/b;}
 const tPvalue=(t,df)=>Number.isFinite(t)&&df>0?beta(df/2,.5,df/(df+t*t)):NaN;
 const fPvalue=(f,d1,d2)=>Number.isFinite(f)&&f>=0?beta(d2/2,d1/2,d2/(d2+d1*f)):NaN;
 const tCache=new Map();
 function tQuantile(df,p=.975){
  if(!(df>0))return NaN;const key=Math.round(df*10)/10+'|'+p;if(tCache.has(key))return tCache.get(key);
  let lo=0,hi=1000;for(let i=0;i<80;i++){const m=(lo+hi)/2;if(tPvalue(m,df)>2*(1-p))lo=m;else hi=m;}
  tCache.set(key,(lo+hi)/2);return (lo+hi)/2;
 }

 function autocorrelation(values,maxLag){
  const v=finite(values),m=mean(v),n=v.length,out=[1];let zero=0;for(const x of v)zero+=(x-m)**2;
  if(!zero)return [1];
  for(let lag=1;lag<=Math.min(maxLag,n-2);lag++){let s=0;for(let i=lag;i<n;i++)s+=(v[i]-m)*(v[i-lag]-m);out.push(s/zero);}
  return out;
 }
 /* Independent-sample count: initial positive sequence of the autocorrelation. */
 function effective(values){
  const v=finite(values),n=v.length;if(n<4)return n;
  const r=autocorrelation(v,Math.min(400,n>>1));let s=0;for(let k=1;k<r.length&&r[k]>0.05;k++)s+=r[k]*(1-k/n);
  return Math.max(1,Math.min(n,n/(1+2*s)));
 }
 function describe(values,correlated=true){
  const v=finite(values),n=v.length;if(!n)return {n:0,mean:NaN,sd:NaN};
  const s=sorted(v),m=mean(v),d=sd(v),neff=correlated?effective(v):n,se=d/Math.sqrt(neff),half=neff>1?tQuantile(Math.max(1,neff-1))*se:NaN;
  let m3=0,m4=0;const p=Math.sqrt(v.reduce((a,x)=>a+(x-m)**2,0)/n)||NaN;for(const x of v){const z=(x-m)/p;m3+=z**3;m4+=z**4;}
  const skew=m3/n,kurt=m4/n-3,jb=n/6*(skew*skew+kurt*kurt/4);
  return {n,mean:m,sd:d,se,half,neff,median:quantileSorted(s,.5),min:s[0],max:s[n-1],rms:rms(v),mad:mad(v),q25:quantileSorted(s,.25),q75:quantileSorted(s,.75),p05:quantileSorted(s,.05),p95:quantileSorted(s,.95),abs95:quantile(v.map(Math.abs),.95),skew,kurt,normalP:n>=8?Math.exp(-jb/2):NaN};
 }
 const trimmed=(values,share=.1)=>{const s=sorted(finite(values)),k=Math.floor(s.length*share);return mean([...s.slice(k,s.length-k)]);};
 function huber(values,c=1.345){const v=finite(values);if(!v.length)return NaN;let m=median(v);const s=mad(v)||sd(v)||1;for(let i=0;i<60;i++){let w=0,t=0;for(const x of v){const z=Math.abs(x-m)/s,k=z<=c?1:c/z;w+=k;t+=k*x;}const next=t/w;if(Math.abs(next-m)<1e-9)break;m=next;}return m;}

 /* Least squares y = b0 + sum(bk xk). Columns are centred, so big numbers such as time stay stable. */
 function regression(y,columns){
  const p=columns.length,rows=[];
  for(let i=0;i<y.length;i++)if(Number.isFinite(y[i])&&columns.every(c=>Number.isFinite(c[i])))rows.push(i);
  const n=rows.length;if(n<p+2)return null;
  const centre=columns.map(c=>mean(rows.map(i=>c[i]))),scale=columns.map((c,k)=>Math.sqrt(mean(rows.map(i=>(c[i]-centre[k])**2))));
  if(scale.some(s=>!(s>1e-12)))return null;
  const ym=mean(rows.map(i=>y[i])),M=Array.from({length:p},()=>new Float64Array(2*p)),v=new Float64Array(p);
  for(const i of rows){const z=columns.map((c,k)=>(c[i]-centre[k])/scale[k]);for(let a=0;a<p;a++){v[a]+=z[a]*(y[i]-ym);for(let b=0;b<p;b++)M[a][b]+=z[a]*z[b];}}
  for(let a=0;a<p;a++)M[a][p+a]=1;
  for(let a=0;a<p;a++){let best=a;for(let b=a+1;b<p;b++)if(Math.abs(M[b][a])>Math.abs(M[best][a]))best=b;if(Math.abs(M[best][a])<1e-9*n)return null;[M[a],M[best]]=[M[best],M[a]];const d=M[a][a];for(let c=0;c<2*p;c++)M[a][c]/=d;for(let b=0;b<p;b++)if(b!==a){const f=M[b][a];if(f)for(let c=0;c<2*p;c++)M[b][c]-=f*M[a][c];}}
  const beta0=Array.from({length:p},(_,a)=>{let s=0;for(let b=0;b<p;b++)s+=M[a][p+b]*v[b];return s;});
  let sse=0,sst=0;for(const i of rows){let f=ym;columns.forEach((c,k)=>f+=beta0[k]*(c[i]-centre[k])/scale[k]);sse+=(y[i]-f)**2;sst+=(y[i]-ym)**2;}
  const df=n-p-1,s2=sse/df,coef=beta0.map((b,k)=>b/scale[k]),se=beta0.map((_,k)=>Math.sqrt(Math.max(0,s2*M[k][p+k]))/scale[k]);
  return {n,df,centre,coef,se,p:coef.map((c,k)=>tPvalue(c/se[k],df)),mean:ym,intercept:ym-coef.reduce((s,c,k)=>s+c*centre[k],0),r2:sst?1-sse/sst:NaN,sigma:Math.sqrt(s2),
   fit:values=>coef.reduce((s,c,k)=>s+c*values[k],ym-coef.reduce((s,c,k)=>s+c*centre[k],0)),deviation:values=>coef.reduce((s,c,k)=>s+c*(values[k]-centre[k]),0)};
 }
 function correlation(x,y){const r=regression(y,[x]);if(!r)return null;const c=Math.sign(r.coef[0])*Math.sqrt(Math.max(0,r.r2));return {...r,r:c,slope:r.coef[0],pvalue:r.p[0]};}
 function welch(a,b){
  const x=describe(a),y=describe(b);if(x.n<2||y.n<2)return null;
  const va=x.se**2,vb=y.se**2,t=(x.mean-y.mean)/Math.sqrt(va+vb),df=(va+vb)**2/(va**2/Math.max(1,x.neff-1)+vb**2/Math.max(1,y.neff-1)),half=tQuantile(df)*Math.sqrt(va+vb);
  const f=x.sd>=y.sd?x.sd**2/y.sd**2:y.sd**2/x.sd**2,d1=(x.sd>=y.sd?x:y).neff-1,d2=(x.sd>=y.sd?y:x).neff-1;
  return {diff:x.mean-y.mean,half,t,df,p:tPvalue(t,df),f,fp:Math.min(1,2*fPvalue(f,Math.max(1,d1),Math.max(1,d2)))};
 }

 function histogram(values,bins){
  const v=finite(values);if(v.length<2)return [];
  const s=sorted(v),lo=s[0],hi=s[s.length-1],iqr=quantileSorted(s,.75)-quantileSorted(s,.25);
  if(hi===lo)return [{x0:lo-.5,x1:lo+.5,n:v.length}];
  const k=bins||Math.max(6,Math.min(60,Math.ceil((hi-lo)/((2*iqr/Math.cbrt(v.length))||((hi-lo)/10))))),w=(hi-lo)/k,out=Array.from({length:k},(_,i)=>({x0:lo+i*w,x1:lo+(i+1)*w,n:0}));
  for(const x of v)out[Math.min(k-1,Math.floor((x-lo)/w))].n++;
  return out;
 }
 /* Overlapping Allan deviation of a uniformly sampled series. */
 function allan(values,dt){
  const v=finite(values),n=v.length,out=[];if(n<6)return out;
  const c=new Float64Array(n+1);for(let i=0;i<n;i++)c[i+1]=c[i]+v[i];
  for(let m=1;m<=n/3;m=Math.max(m+1,Math.round(m*1.35))){let s=0,k=0;for(let i=0;i+2*m<=n;i++){const a=(c[i+m]-c[i])/m,b=(c[i+2*m]-c[i+m])/m;s+=(b-a)**2;k++;}out.push({tau:m*dt,dev:Math.sqrt(s/(2*k)),n:k});}
  return out;
 }
 /* Lomb-Scargle: works with gaps. */
 function periodogram(time,values,count=240){
  const rows=[];for(let i=0;i<values.length;i++)if(Number.isFinite(values[i])&&Number.isFinite(time[i]))rows.push(i);
  if(rows.length<16)return [];const step=Math.ceil(rows.length/2500),use=rows.filter((_,k)=>k%step===0),t=use.map(i=>time[i]),m=mean(use.map(i=>values[i])),y=use.map(i=>values[i]-m),span=t[t.length-1]-t[0],s2=variance(y);
  const gaps=[];for(let i=1;i<t.length;i++)gaps.push(t[i]-t[i-1]);const dt=median(gaps.filter(g=>g>0));
  if(!(span>0)||!(dt>0)||!(s2>0))return [];
  const lo=1/span,hi=.5/dt,out=[];
  for(let k=0;k<count;k++){const f=lo*(hi/lo)**(k/(count-1)),w=2*Math.PI*f;let ss=0,cc=0;for(const x of t){ss+=Math.sin(2*w*x);cc+=Math.cos(2*w*x);}const tau=Math.atan2(ss,cc)/(2*w);let a=0,b=0,c=0,d=0;for(let i=0;i<t.length;i++){const q=w*(t[i]-tau),co=Math.cos(q),si=Math.sin(q);a+=y[i]*co;b+=co*co;c+=y[i]*si;d+=si*si;}out.push({period:1/f,power:(a*a/(b||1)+c*c/(d||1))/(2*s2)});}
  return out;
 }

 /* Outlier rules. Return a Uint8Array of flags for `values`. */
 const RULES={none:'Не искать',sigma:'Сигма: |x − среднее| > k·σ',mad:'Медиана и MAD',iqr:'Межквартильный размах',hampel:'Скользящая медиана (Хампель)',chauvenet:'Критерий Шовене',limit:'Отклонение больше порога',jump:'Скачок между измерениями'};
 function flag(values,{rule,k=3,window=21,limit=1,iterative=true}){
  const n=values.length,out=new Uint8Array(n);if(rule==='none')return out;
  const index=[];for(let i=0;i<n;i++)if(Number.isFinite(values[i]))index.push(i);
  if(index.length<4)return out;
  if(rule==='hampel'){
   const half=Math.max(2,Math.floor(window/2));
   for(let p=0;p<index.length;p++){const part=[];for(let q=Math.max(0,p-half);q<=Math.min(index.length-1,p+half);q++)part.push(values[index[q]]);const m=median(part),s=mad(part);if(Math.abs(values[index[p]]-m)>k*s&&s>0)out[index[p]]=1;}
   return out;
  }
  if(rule==='jump'){
   let last=values[index[0]],held=0;
   for(let p=1;p<index.length;p++){const x=values[index[p]];if(Math.abs(x-last)>limit&&held<5){out[index[p]]=1;held++;}else{last=x;held=0;}}
   return out;
  }
  let keep=index;
  for(let pass=0;pass<(iterative?20:1);pass++){
   const v=keep.map(i=>values[i]);if(v.length<4)break;let test;
   if(rule==='sigma'){const m=mean(v),s=sd(v);test=x=>Math.abs(x-m)>k*s;}
   else if(rule==='mad'){const m=median(v),s=mad(v);if(!(s>0))break;test=x=>Math.abs(x-m)>k*s;}
   else if(rule==='iqr'){const s=sorted(v),a=quantileSorted(s,.25),b=quantileSorted(s,.75);test=x=>x<a-k*(b-a)||x>b+k*(b-a);}
   else if(rule==='chauvenet'){const m=mean(v),s=sd(v),z=-normalInv(.25/v.length);test=x=>Math.abs(x-m)>z*s;}
   else {const m=median(v);test=x=>Math.abs(x-m)>limit;}
   const bad=keep.filter(i=>test(values[i]));if(!bad.length||bad.length>=keep.length)break;
   bad.forEach(i=>out[i]=1);keep=keep.filter(i=>!out[i]);
   if(rule==='limit')break;
  }
  return out;
 }
 /* Level shifts: medians before and after differ by more than `limit`. */
 function shifts(values,limit,w=6){
  const index=[];for(let i=0;i<values.length;i++)if(Number.isFinite(values[i]))index.push(i);
  const found=[];
  for(let p=w;p<=index.length-w;p++){const a=median(index.slice(p-w,p).map(i=>values[i])),b=median(index.slice(p,p+w).map(i=>values[i])),d=b-a;if(Math.abs(d)>limit){const last=found[found.length-1];if(last&&p-last.p<=w){if(Math.abs(d)>Math.abs(last.size)){last.p=p;last.index=index[p];last.size=d;}}else found.push({p,index:index[p],size:d});}}
  return found;
 }

 /* Vincenty inverse on Krasovsky: metres and azimuth from point 1. */
 function inverse(lat1,lon1,lat2,lon2){
  const L=(lon2-lon1)*RAD,U1=Math.atan((1-F)*Math.tan(lat1*RAD)),U2=Math.atan((1-F)*Math.tan(lat2*RAD)),s1=Math.sin(U1),c1=Math.cos(U1),s2=Math.sin(U2),c2=Math.cos(U2);
  let lam=L,sl,cl,ss=0,cs=1,sig=0,ca2=1,c2m=0;
  for(let i=0;i<100;i++){
   sl=Math.sin(lam);cl=Math.cos(lam);ss=Math.hypot(c2*sl,c1*s2-s1*c2*cl);if(ss<1e-15)return {s:0,az:0};
   cs=s1*s2+c1*c2*cl;sig=Math.atan2(ss,cs);const sa=c1*c2*sl/ss;ca2=1-sa*sa;c2m=ca2?cs-2*s1*s2/ca2:0;
   const C=F/16*ca2*(4+F*(4-3*ca2)),old=lam;lam=L+(1-C)*F*sa*(sig+C*ss*(c2m+C*cs*(2*c2m*c2m-1)));if(Math.abs(lam-old)<1e-13)break;
  }
  const u2=ca2*(A*A-B*B)/(B*B),AA=1+u2/16384*(4096+u2*(-768+u2*(320-175*u2))),BB=u2/1024*(256+u2*(-128+u2*(74-47*u2)));
  const ds=BB*ss*(c2m+BB/4*(cs*(2*c2m*c2m-1)-BB/6*c2m*(4*ss*ss-3)*(4*c2m*c2m-3)));
  return {s:B*AA*(sig-ds),az:Math.atan2(c2*sl,c1*s2-s1*c2*cl)};
 }
 const radii=lat=>{const e2=F*(2-F),w=Math.sqrt(1-e2*Math.sin(lat*RAD)**2);return {m:A*(1-e2)/w**3,n:A/w*Math.cos(lat*RAD)};};
 const move=(lat,lon,north,east)=>{const r=radii(lat);return [lat+north/r.m/RAD,lon+east/r.n/RAD];};
 const vector=(lat,lon,lat2,lon2)=>{const r=inverse(lat,lon,lat2,lon2);return {north:r.s*Math.cos(r.az),east:r.s*Math.sin(r.az),distance:r.s};};
 function lines(lat,lon,model){
  const d=['master','slave1','slave2'].map(k=>inverse(lat,lon,Number(model[k].lat),Number(model[k].lon))),v=Number(model.speed);
  return {ranges:d.map(x=>x.s),lp:[1,2].map(i=>(d[i].s-d[0].s)/v+Number(model['base'+i])+Number(model['delay'+i])),
   grad:[1,2].map(i=>[(Math.cos(d[0].az)-Math.cos(d[i].az))/v,(Math.sin(d[0].az)-Math.sin(d[i].az))/v])};
 }
 function solve(lp1,lp2,lat,lon,model){
  let a=lat,b=lon;
  for(let k=0;k<30;k++){
   const q=lines(a,b,model),e1=lp1-q.lp[0],e2=lp2-q.lp[1],[[a1,b1],[a2,b2]]=q.grad,det=a1*b2-a2*b1;
   if(Math.abs(det)<1e-6*Math.hypot(a1,b1)*Math.hypot(a2,b2)||!det)return null;
   if(Math.max(Math.abs(e1),Math.abs(e2))<1e-7)return [a,b];
   let n=(e1*b2-e2*b1)/det,e=(a1*e2-a2*e1)/det;const step=Math.hypot(n,e);if(!Number.isFinite(step))return null;
   if(step>5000){n*=5000/step;e*=5000/step;}
   [a,b]=move(a,b,n,e);if(Math.abs(a)>89||inverse(lat,lon,a,b).s>100000)return null;
  }
  return null;
 }
 /* Position error covariance for given LP errors (µs): metres. */
 function accuracy(grad,s1,s2,rho=0){
  const [[a1,b1],[a2,b2]]=grad,det=a1*b2-a2*b1;if(!det)return null;
  const J=[[b2/det,-b1/det],[-a2/det,a1/det]],S=[[s1*s1,rho*s1*s2],[rho*s1*s2,s2*s2]],mul=(x,y)=>[0,1].map(i=>[0,1].map(j=>x[i][0]*y[0][j]+x[i][1]*y[1][j])),C=mul(mul(J,S),[[J[0][0],J[1][0]],[J[0][1],J[1][1]]]);
  const g1=Math.hypot(a1,b1),g2=Math.hypot(a2,b2),sin=Math.abs(det)/(g1*g2);
  return {drms:Math.sqrt(C[0][0]+C[1][1]),cov:C,scale1:1/g1,scale2:1/g2,angle:Math.asin(Math.min(1,sin))/RAD,factor:Math.hypot(1/g1,1/g2)/sin};
 }
 function ellipse(north,east,k2=5.991){
  const n=[],e=[];for(let i=0;i<north.length;i++)if(Number.isFinite(north[i])&&Number.isFinite(east[i])){n.push(north[i]);e.push(east[i]);}
  if(n.length<3)return null;
  const mn=mean(n),me=mean(e);let nn=0,ee=0,ne=0;for(let i=0;i<n.length;i++){nn+=(n[i]-mn)**2;ee+=(e[i]-me)**2;ne+=(n[i]-mn)*(e[i]-me);}
  nn/=n.length-1;ee/=n.length-1;ne/=n.length-1;
  const t=(nn+ee)/2,d=Math.sqrt(((nn-ee)/2)**2+ne*ne),angle=.5*Math.atan2(2*ne,nn-ee),r=[];for(let i=0;i<n.length;i++)r.push(Math.hypot(n[i]-mn,e[i]-me));
  return {n:n.length,north:mn,east:me,major:Math.sqrt(t+d),minor:Math.sqrt(Math.max(0,t-d)),angle,sn:Math.sqrt(nn),se:Math.sqrt(ee),rho:ne/Math.sqrt(nn*ee||1),k:Math.sqrt(k2),cep:quantile(r,.5),r95:quantile(r,.95),r99:quantile(r,.99),drms2:2*Math.sqrt(nn+ee),max:Math.max(...r.length<1e5?r:[quantile(r,1)])};
 }

 /* Radio refractivity (N-units) and Sun elevation. */
 function refractivity(temp,pressure,humidity){
  if(![temp,pressure,humidity].every(Number.isFinite))return NaN;
  const T=temp+273.15,es=6.1121*Math.exp((18.678-temp/234.5)*(temp/(257.14+temp))),e=es*humidity/100;
  return 77.6*pressure/T+3.73e5*e/(T*T);
 }
 function sun(ms,lat,lon){
  const d=ms/864e5-10957.5,g=(357.529+.98560028*d)*RAD,q=280.459+.98564736*d,l=(q+1.915*Math.sin(g)+.02*Math.sin(2*g))*RAD,e=(23.439-3.6e-7*d)*RAD;
  const ra=Math.atan2(Math.cos(e)*Math.sin(l),Math.cos(l)),dec=Math.asin(Math.sin(e)*Math.sin(l)),gmst=(18.697374558+24.06570982441908*d)%24*15,h=(gmst+lon)*RAD-ra;
  return Math.asin(Math.sin(lat*RAD)*Math.sin(dec)+Math.cos(lat*RAD)*Math.cos(dec)*Math.cos(h))/RAD;
 }
 return {finite,sum,mean,sd,median,mad,quantile,rms,normalInv,normalCdf,describe,trimmed,huber,regression,correlation,welch,histogram,autocorrelation,effective,allan,periodogram,RULES,flag,shifts,inverse,vector,lines,solve,accuracy,ellipse,refractivity,sun,tQuantile,tPvalue};
})();
