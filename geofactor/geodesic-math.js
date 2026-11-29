/* Inverse geodesic on SK-42, matching the application's signed displacement. */
(function(root,factory){
 if(typeof module==='object'&&module.exports)module.exports=factory(require('./math.js'));
 else root.GeodesicTask=factory(root.GeoFactor);
})(typeof globalThis==='object'?globalThis:this,function(G){
 'use strict';
 function inverse(a,b){
  for(const p of [a,b])if(!Number.isFinite(p.lat)||!Number.isFinite(p.lon)||Math.abs(p.lat)>90||Math.abs(p.lon)>180)throw Error('Недопустимые координаты точки.');
  const r=G.geod.Inverse(a.lat,a.lon,b.lat,b.lon),bearing=r.s12>1e-4?(r.azi1+360)%360:null;
  const rad=(bearing??0)*Math.PI/180;
  // At antipodes an initial direction is not unique; retain the distance only.
  const ambiguous=Math.abs(a.lat+b.lat)<1e-10&&(Math.abs(Math.abs(a.lon-b.lon)-180)<1e-10||Math.abs(a.lat)===90);
  return {a,b,distance:r.s12,bearing:ambiguous?null:bearing,north:ambiguous?null:r.s12*Math.cos(rad),east:ambiguous?null:r.s12*Math.sin(rad),ambiguous};
 }
 return {inverse};
});
