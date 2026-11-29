/* Local differential geometry for two range-difference lines of position. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./vendor/geographiclib-geodesic.min.js'));
  else root.GeoFactor=factory(root.geodesic);
})(typeof globalThis==='object'?globalThis:this,function(library){
  'use strict';
  const geod=new library.Geodesic.Geodesic(6378245,1/298.3),rad=Math.PI/180;
  const defaults={speed:299.53,sigma:.1,stations:[
    {name:'ВЩ',lat:58.0,lon:25.0},
    {name:'ВМ1',lat:61.0,lon:30.0},
    {name:'ВМ2',lat:55.0,lon:20.0}
  ]};
  function number(value){
    if(typeof value!=='number'&&String(value).trim()==='')throw Error('Заполните поле.');
    const n=Number(String(value).trim().replace(',','.'));
    if(!Number.isFinite(n))throw Error('Введите конечное число.');
    return n;
  }
  function coordinateValue(mode,parts,latitude){
    const d=number(parts.degrees),limit=latitude?90:180;
    if(!['dm','dms','dd'].includes(mode))throw Error('Неизвестный формат координат.');
    if(d<0||d>limit||(mode!=='dd'&&!Number.isInteger(d)))throw Error(`Градусы: ${mode==='dd'?'число':'целое число'} от 0 до ${limit}.`);
    const m=mode==='dd'?0:number(parts.minutes),seconds=mode==='dms'?number(parts.seconds):0;
    if(m<0||m>=60||(mode==='dms'&&!Number.isInteger(m)))throw Error(mode==='dms'?'Минуты: целое число от 0 до 59.':'Минуты должны быть от 0 до 60, не включая 60.');
    if(seconds<0||seconds>=60)throw Error('Секунды должны быть от 0 до 60, не включая 60.');
    if(d===limit&&(m!==0||seconds!==0))throw Error(`При ${limit}° минуты и секунды должны равняться нулю.`);
    if(!(latitude?['N','S']:['E','W']).includes(parts.hemisphere))throw Error('Выберите полушарие.');
    return (d+m/60+seconds/3600)*(['S','W'].includes(parts.hemisphere)?-1:1);
  }
  function coordinate(degrees,minutes,hemisphere,latitude){return coordinateValue('dm',{degrees,minutes,hemisphere},latitude);}
  function split(value,latitude,mode='dm'){
    const signed=number(value),n=Math.abs(signed),hemisphere=signed<0||Object.is(signed,-0)?(latitude?'S':'W'):(latitude?'N':'E');
    if(mode==='dd')return {degrees:n.toFixed(12),hemisphere};
    if(mode==='dms'){
      const total=Math.round(n*3600*1e6)/1e6;
      let degrees=Math.floor(total/3600),minutes=Math.floor((total-degrees*3600)/60),seconds=Number((total-degrees*3600-minutes*60).toFixed(6));
      if(seconds>=60){minutes++;seconds=0;}if(minutes>=60){degrees++;minutes=0;}
      return {degrees,minutes,seconds:Math.max(0,seconds).toFixed(6),hemisphere};
    }
    if(mode!=='dm')throw Error('Неизвестный формат координат.');
    let d=Math.floor(n),m=Number(((n-d)*60).toFixed(8));if(m>=60){d++;m=0;}
    return {degrees:d,minutes:m.toFixed(8),hemisphere};
  }
  function validPosition(p){
    const lat=number(p.lat),lon=number(p.lon);
    if(Math.abs(lat)>90||Math.abs(lon)>180)throw Error('Координаты вне диапазона.');
    return {lat,lon};
  }
  function calculate(point,stations=defaults.stations,sigma=defaults.sigma,speed=defaults.speed){
    point=validPosition(point);sigma=number(sigma);speed=number(speed);
    if(sigma<0)throw Error('СКО ЛП не может быть отрицательной.');
    if(!(speed>200&&speed<400))throw Error('Скорость должна быть между 200 и 400 м/мкс.');
    if(!Array.isArray(stations)||stations.length!==3)throw Error('Нужны ведущая и две ведомые станции.');
    const observations=stations.map((station,index)=>{
      const p=validPosition(station),r=geod.Inverse(point.lat,point.lon,p.lat,p.lon);
      return {name:station.name||['ВЩ','ВМ1','ВМ2'][index],...p,distance:r.s12,azimuth:(r.azi1+360)%360};
    });
    if(observations.some(p=>p.distance<.001))return {finite:false,point,observations,reason:'Точка совпадает со станцией. Направление на неё не определено.'};
    const az=observations.map(p=>p.azimuth*rad),h=az.slice(1).map(a=>[Math.cos(az[0])-Math.cos(a),Math.sin(az[0])-Math.sin(a)]);
    const angles=az.slice(1).map(a=>Math.atan2(Math.abs(Math.sin(a-az[0])),Math.cos(a-az[0]))/rad);
    const [[a,b],[c,d]]=h,det=a*d-b*c,g1=Math.hypot(a,b),g2=Math.hypot(c,d);
    const crossing=Math.atan2(Math.abs(det),Math.abs(a*c+b*d))/rad;
    if(g1<1e-12||g2<1e-12||Math.abs(det)/(g1*g2)<1e-12)return {finite:false,point,observations,angles,crossing,h,reason:'Геометрия вырождена или численно неустойчива. Конечную оценку фактора получить нельзя.'};
    const factor=Math.hypot(g1,g2)/Math.abs(det);
    if(!Number.isFinite(sigma*speed*factor))throw Error('СКО слишком велика для конечной оценки. Уменьшите значение.');
    return {finite:true,point,observations,angles,crossing,h,factor,sigma,speed,
      metresPerMicrosecond:speed*factor,rms:sigma*speed*factor,
      sensitivity:[speed*g2/Math.abs(det),speed*g1/Math.abs(det)]};
  }
  /* Chart boundary only: WGS84 [lon,lat] to SK-42, inverse EPSG:5044 (position of the coast, not of a calculation). */
  const sec=rad/3600,H={x:23.57,y:-140.95,z:-79.8,rx:0,ry:-.35*sec,rz:-.79*sec,s:1-.22e-6};
  function mapToSk42([lon,lat]){
    const wa=6378137,wf=1/298.257223563,we=wf*(2-wf),a=6378245,f=1/298.3,e=f*(2-f);
    const p=lat*rad,l=lon*rad,N=wa/Math.sqrt(1-we*Math.sin(p)**2);
    const X=(N*Math.cos(p)*Math.cos(l)-H.x)/H.s,Y=(N*Math.cos(p)*Math.sin(l)-H.y)/H.s,Z=(N*(1-we)*Math.sin(p)-H.z)/H.s;
    const x=X-H.rz*Y+H.ry*Z,y=H.rz*X+Y-H.rx*Z,z=-H.ry*X+H.rx*Y+Z;
    const r=Math.hypot(x,y),b=a*(1-f),t=Math.atan2(z*a,r*b),phi=Math.atan2(z+e/(1-e)*b*Math.sin(t)**3,r-e*a*Math.cos(t)**3),lambda=Math.atan2(y,x)/rad;
    return [lambda+360*Math.round((lon-lambda)/360),phi/rad];
  }
  return {mapToSk42,calculate,coordinate,coordinateValue,split,number,defaults,geod};
});
