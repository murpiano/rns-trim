/* Shared SK-42 coordinate editor. Format changes deliberately clear this group. */
'use strict';
window.CoordinateInput=(()=>{
 const G=window.GeoFactor,$=id=>document.getElementById(id);
 function group(specs,initialMode='dm',signed=false){
  let mode=initialMode;const coordinateCache=new Map();
  const partsFor=mode=>{const parts=mode==='dd'?['degrees']:mode==='dms'?['degrees','minutes','seconds']:['degrees','minutes'];return signed?parts:[...parts,'hemisphere'];};
  function signature(prefix,axis,root=document){return partsFor(mode).map(k=>root.querySelector(`#${prefix}-${axis}-${k}`).value).join('|');}
  function remember(prefix,axis,value,root=document){coordinateCache.set(prefix+'-'+axis,{value,signature:signature(prefix,axis,root)});}
  function editor(prefix,title,position=null,hemispheres={}){
    const container=document.createElement('div');container.className='position-editor';container.id=prefix+'-editor';
    for(const axis of ['lat','lon']){
      const latitude=axis==='lat',hasValue=position?.[axis]!=null;
      const part=hasValue?G.split(position[axis],latitude,mode):{degrees:'',minutes:'',seconds:'',hemisphere:hemispheres[axis]||(latitude?'N':'E')};if(signed&&hasValue&&(position[axis]<0||Object.is(position[axis],-0)))part.degrees='-'+part.degrees;
      const fieldset=document.createElement('fieldset');fieldset.className='coordinate-axis';
      const legend=document.createElement('legend');legend.textContent=latitude?'Широта':'Долгота';fieldset.append(legend);
      const fields=document.createElement('div');fields.className='axis-fields';fields.dataset.format=mode;
      for(const suffix of partsFor(mode)){
        const label={degrees:'Градусы, °',minutes:'Минуты, ′',seconds:'Секунды, ″',hemisphere:'Полушарие'}[suffix];
        const box=document.createElement('div'),id=`${prefix}-${axis}-${suffix}`,lab=document.createElement('label');lab.htmlFor=id;lab.textContent=({degrees:'Град.',minutes:'Мин.',seconds:'Сек.',hemisphere:'П/ш'}[suffix]);
        const input=document.createElement(suffix==='hemisphere'?'select':'input');input.id=id;input.setAttribute('aria-label',`${title}: ${latitude?'широта':'долгота'}, ${label.toLowerCase()}`);input.setAttribute('aria-describedby','coordinate-help form-error');
        if(suffix==='hemisphere')for(const v of latitude?['N','S']:['E','W'])input.add(new Option(v,v));
        else{
          const integer=mode!=='dd'&&suffix==='degrees'||mode==='dms'&&suffix==='minutes';
          input.inputMode=integer?'numeric':'decimal';input.autocomplete='off';input.placeholder=suffix==='degrees'?(mode==='dd'?'60,029000':latitude?'60':'027'):suffix==='seconds'?'44,400000':mode==='dms'?'01':'01,740000';
        }
        input.value=String(part[suffix]).replace('.',',');box.append(lab,input);fields.append(box);
      }
      fieldset.append(fields);container.append(fieldset);
      if(hasValue)remember(prefix,axis,position[axis],container);else coordinateCache.delete(prefix+'-'+axis);
    }
    return container;
  }
  function setPosition(prefix,p){
    for(const axis of ['lat','lon']){const v=G.split(p[axis],axis==='lat',mode);if(signed&&(p[axis]<0||Object.is(p[axis],-0)))v.degrees='-'+v.degrees;for(const k of partsFor(mode))$(`${prefix}-${axis}-${k}`).value=String(v[k]).replace('.',',');remember(prefix,axis,p[axis]);}
  }
  function fail(id,message){const e=Error(message);e.field=id;throw e;}
  function readNumber(id,{min=-Infinity,max=Infinity,integer=false,exclusive=false}={}){
    let n;try{n=G.number($(id).value);}catch(error){fail(id,error.message);}
    if(integer&&!Number.isInteger(n))fail(id,'Введите целое число. Доли задайте в последнем числовом поле координаты.');
    if(n<min||n>max||(exclusive&&n===max))fail(id,`Допустимый диапазон: от ${min} до ${max}${exclusive?' (верхняя граница не включается)':''}.`);
    return n;
  }
  function readAxis(prefix,axis){
    const latitude=axis==='lat',limit=latitude?90:180;
    const degreeInput=$(`${prefix}-${axis}-degrees`),degrees=readNumber(degreeInput.id,{min:signed?-limit:0,max:limit,integer:mode!=='dd'}),negative=signed&&/^\s*-/.test(degreeInput.value),parts={degrees:Math.abs(degrees),hemisphere:signed?(negative?(latitude?'S':'W'):(latitude?'N':'E')):$(`${prefix}-${axis}-hemisphere`).value};
    if(mode!=='dd')parts.minutes=readNumber(`${prefix}-${axis}-minutes`,{min:0,max:60,exclusive:true,integer:mode==='dms'});
    if(mode==='dms')parts.seconds=readNumber(`${prefix}-${axis}-seconds`,{min:0,max:60,exclusive:true});
    if(parts.degrees===limit&&(parts.minutes||parts.seconds))fail(`${prefix}-${axis}-${parts.minutes?'minutes':'seconds'}`,`При ${limit}° минуты и секунды должны быть равны нулю.`);
    const value=G.coordinateValue(mode,parts,latitude),key=prefix+'-'+axis,cached=coordinateCache.get(key);
    if(cached&&cached.signature===signature(prefix,axis))return cached.value;
    remember(prefix,axis,value);return value;
  }
  function readPosition(prefix){return {lat:readAxis(prefix,'lat'),lon:readAxis(prefix,'lon')};}

  function switchFormat(next){
   if(!['dd','dm','dms'].includes(next))throw Error('Неизвестный формат координат');
   if(next===mode)return false;
   mode=next;coordinateCache.clear();
   for(const spec of specs)$(spec.prefix+'-editor').replaceWith(editor(spec.prefix,spec.title));
   return true;
  }
  return {editor,setPosition,readPosition,switchFormat,get mode(){return mode;}};
 }
 return {group};
})();
