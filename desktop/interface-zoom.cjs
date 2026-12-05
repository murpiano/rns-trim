'use strict';
const views=new Set(['map','measurement','calculator','geodesic','corrections','track-analysis','analysis','points']);
const validFactor=n=>typeof n==='number'&&Number.isFinite(n)&&n>=.5&&n<=2;
function createInterfaceZoom({read,write,apply}){
 let saved;try{saved=read();}catch{}const factors={};
 if(validFactor(saved))factors.map=saved;
 else for(const [key,value]of Object.entries(saved?.views||{}))if(views.has(key)&&validFactor(value))factors[key]=value;
 let active='map';
 const activate=view=>{if(!views.has(view))return false;active=view;apply(factors[active]||1);return true;};
 const change=(view,direction)=>{if(!views.has(view)||!['in','out','reset'].includes(direction))return false;active=view;factors[active]=direction==='reset'?1:Math.max(.5,Math.min(2,Math.round(((factors[active]||1)+(direction==='in'?.1:-.1))*10)/10));apply(factors[active]);write({version:2,views:{...factors}});return true;};
 return {activate,change,factor:()=>factors[active]||1};
}
module.exports={createInterfaceZoom};
