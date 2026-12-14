'use strict';
window.workflowUI=(()=>{
  let info=null,logger={status:'stopped'},selected=new Set(),pointFilter=new Set(),rows=[],page=0,total=0,summary=null,currentView='map',gridTables=[],gridActive=null,gridWork=null,gridReloadAt=0,requestVersion=0,gridRequest=0,gridBusy=0;
  const labels={crs:'Система координат',datum_operation:'Переход датума',gnss_raw_lat:'Исх. широта ГНСС, °',gnss_raw_lon:'Исх. долгота ГНСС, °',gnss_input_datum:'Система ГНСС',receiver_raw_lat:'Исх. широта РНС, °',receiver_raw_lon:'Исх. долгота РНС, °',rns_input_datum:'Система РНС',receiver_cog:'COG от приёмника РНС, °',receiver_sog:'SOG от приёмника РНС, уз',receiver_lat:'Широта от приёмника РНС, °',receiver_lon:'Долгота от приёмника РНС, °',position_seed:'Опора решения РНС',time_source:'Источник времени',utc:'Дата и время UTC',source_time:'Время источника UTC',segment:'Сегмент',point:'Измерительная точка',phase:'Этап',demo:'Демо',gnss_lat:'ГНСС широта СК-42, °',gnss_lon:'ГНСС долгота СК-42, °',rns_lat:'РНС широта СК-42, °',rns_lon:'РНС долгота СК-42, °',ref1:'Эталон ЛП1, мкс',ref2:'Эталон ЛП2, мкс',lp1:'РНС ЛП1, мкс',lp2:'РНС ЛП2, мкс',delta1:'Δ ЛП1, мкс',delta2:'Δ ЛП2, мкс',north:'На север, м',east:'На восток, м',bearing:'Направление ошибки, °',distance:'Расстояние, м',cog:'COG, °',sog:'SOG, уз',cell:'Квадрат',correction1:'δ ЛП1, мкс',correction2:'δ ЛП2, мкс',corrected_lp1:'Испр. ЛП1, мкс',corrected_lp2:'Испр. ЛП2, мкс',corrected_lat:'Испр. широта, °',corrected_lon:'Испр. долгота, °',corrected_north:'Испр. север, м',corrected_east:'Испр. восток, м',corrected_bearing:'Испр. направление, °',corrected_distance:'Испр. расстояние, м',correction_status:'Применение поправки',grid_version:'Версия поправки',model_version:'Версия модели'};
  const columns=['utc','point','gnss_lat','gnss_lon','lp1','lp2','rns_lat','rns_lon','bearing','distance'];
  labels.bearing='Курс ГНСС → РНС, °';
  const el=id=>document.getElementById(id);
  function value(key,v){if(v==null)return key==='crs'?'Не установлена (архив)':'—';if(typeof v==='boolean')return v?'Да':'Нет';if(typeof v==='number')return format(v,['delta1','delta2','north','east','correction1','correction2','corrected_north','corrected_east'].includes(key),key.includes('lat')||key.includes('lon')?7:3);return String(v);}
  function bind(id,fn,error=null){el(id).addEventListener('click',()=>action(el(id),error,fn));}
  function filters(){const data={threshold:Number(el('analysis-threshold').value)};if(el('analysis-recording').value)data.recordings=[el('analysis-recording').value];if(pointFilter.size)data.points=[...pointFilter];if(el('analysis-scope').value==='selected')data.ids=[...selected];if(el('analysis-start').value.trim())data.start=el('analysis-start').value.trim();if(el('analysis-end').value.trim())data.end=el('analysis-end').value.trim();return data;}
  function renderLogger(){
    const active=['recording','paused'].includes(logger.status);el('logger-status').textContent=logger.status==='recording'?(state.live.running?'Идёт запись':'Запись ожидает подключения'):logger.status==='paused'?'Запись на паузе':'Запись остановлена';el('logger-count').textContent=`${logger.count||0} строк`;el('logger-lamp').classList.toggle('recording',logger.status==='recording');el('logger-lamp').classList.toggle('paused',logger.status==='paused');
    el('logger-start').disabled=state.busy||active||state.live.recording||!state.live.running;el('logger-pause').disabled=state.busy||!active;el('logger-stop').disabled=state.busy||!active;el('logger-pause').textContent=logger.status==='paused'?'Продолжить запись':'Пауза';for(const id of ['logger-name','logger-point','logger-interval'])el(id).disabled=active;
    el('logger-file').textContent=logger.filename?`Файл: ${logger.filename} · сегмент ${logger.segment} · шаг ${logger.interval} с`:'';
    if(active){el('disconnect-button').disabled=true;el('works-button').disabled=true;el('phase-open').disabled=true;}else{el('works-button').disabled=state.busy;el('phase-open').disabled=state.busy;}
  }
  async function loadInfo(){info=await api('/api/workflow');logger=info.logger;el('work-name').textContent=info.work.name;renderLogger();el('phase-history').innerHTML=info.phases.map(p=>`<tr><td>${p.id}</td><td>${escapeHTML(p.name)}</td><td>${format(p.delay1,false)} / ${format(p.delay2,false)}</td><td>${format(p.common1)} / ${format(p.common2)}</td><td>${escapeHTML(p.created)}</td></tr>`).join('');return info;}
  async function opened(project){requestVersion++;state.project=project;document.querySelectorAll('[data-initialize]').forEach(control=>{control.disabled=false;});state.history=[];state.gnssHistory=[];state.cloudAfter=state.gnssAfter=0;selected.clear();pointFilter.clear();page=0;summary=null;await refreshProject();await fillModel(project.model);await loadInfo();await navigationUI.workChanged(info.work);window.emulatorUI?.workChanged();switchView('map');notice('');}
  // The deleted scenario leaves the screen on the same view, emptied of its data.
  async function closed(){
    requestVersion++;state.project=null;state.history=[];state.gnssHistory=[];state.cloudAfter=state.gnssAfter=0;
    selected.clear();pointFilter.clear();page=0;total=0;rows=[];summary=null;info=null;logger={status:'stopped'};gridTables=[];gridActive=null;gridReloadAt=0;gridRequest++;
    el('work-name').textContent='';
    el('analysis-recording').replaceChildren(new Option('Все записи сценария',''));
    el('analysis-points-options').replaceChildren();el('analysis-points-filter').hidden=true;
    el('analysis-body').innerHTML=`<tr><td colspan="${columns.length+1}" class="empty-table">Сценарий не выбран. Создайте или выберите сценарий.</td></tr>`;
    el('analysis-count').textContent='Строк: 0';el('analysis-selection-count').textContent='Выделено: 0';
    el('analysis-page').textContent='Страница 1 из 1';el('analysis-prev').disabled=true;el('analysis-next').disabled=true;
    renderPoints();renderResidual();renderLogger();
    document.querySelectorAll('[data-initialize]').forEach(control=>{control.disabled=true;});
    await navigationUI.workCleared();window.emulatorUI?.workChanged();notice('');
  }
  async function loadRecordings(){
    await loadInfo();const select=el('analysis-recording'),old=select.value;select.replaceChildren(new Option('Все записи сценария',''),...info.recordings.map(r=>new Option(`${r.name} · ${r.count} строк${r.demo?' · ДЕМО':''} · ${r.created.slice(0,19)}`,r.id)));if(info.recordings.some(r=>r.id===old))select.value=old;
    const names=[...new Set(info.recordings.map(r=>r.point).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ru'));
    el('analysis-points-options').replaceChildren(...names.map(name=>{const label=document.createElement('label');label.className='check-label';const box=document.createElement('input');box.type='checkbox';box.value=name;box.checked=pointFilter.has(name);label.append(box,document.createTextNode(name));return label;}));
    for(const name of [...pointFilter])if(!names.includes(name))pointFilter.delete(name);
    el('analysis-points-filter').hidden=!names.length;el('analysis-points-filter').querySelector('summary').textContent=pointFilter.size?`Точки: ${pointFilter.size}`:'Точки: все';
    await loadRows();
  }
  async function loadRows(){
    const version=++requestVersion;const query=new URLSearchParams({page});if(el('analysis-recording').value)query.set('recording',el('analysis-recording').value);for(const name of pointFilter)query.append('point',name);if(el('analysis-start').value)query.set('start',el('analysis-start').value);if(el('analysis-end').value)query.set('end',el('analysis-end').value);
    const result=await api('/api/readings?'+query);if(version!==requestVersion)return;rows=result.rows;total=result.total;
    el('analysis-head').innerHTML='<tr><th>Выбор</th>'+columns.map(k=>`<th>${escapeHTML(labels[k])}</th>`).join('')+'</tr>';
    el('analysis-body').innerHTML=rows.length?rows.map(r=>`<tr class="${r.distance>Number(el('analysis-threshold').value)?'exceeds-threshold':''}"><td><input class="reading-select" type="checkbox" data-row="${r.id}" aria-label="Выбрать измерение ${r.id}" ${selected.has(r.id)?'checked':''}></td>${columns.map(k=>`<td>${escapeHTML(value(k,r[k]))}</td>`).join('')}</tr>`).join(''):`<tr><td colspan="${columns.length+1}" class="empty-table">Измерений пока нет. Подключите приборы и начните запись на экране приборов.</td></tr>`;
    el('analysis-count').textContent=`Строк: ${total}`;el('analysis-selection-count').textContent=`Выделено: ${selected.size}`;el('analysis-page').textContent=`Страница ${page+1} из ${Math.max(1,Math.ceil(total/100))}`;el('analysis-prev').disabled=page===0;el('analysis-next').disabled=(page+1)*100>=total;
    const file=info?.recordings.find(r=>r.id===el('analysis-recording').value);el('recording-download').hidden=!file;if(file)el('recording-download').href='/api/recording/download?id='+file.id;
    el('analysis-file-info').textContent=file?`${file.filename} · шаг ${file.interval==null?'из исходной записи':file.interval+' с'} · этап ${file.phase} · ${file.status==='recording'?'записывается':file.status==='paused'?'пауза':file.status==='interrupted'?'прервана при закрытии приложения':'завершена'}`:'Все записи текущего сценария. Для скачивания выберите один файл.';
  }
  function selectionChanged(){el('analysis-selection-count').textContent=`Выделено: ${selected.size}`;}
  async function calculate(){
    const requested=filters(),result=await api('/api/analysis',requested);if(JSON.stringify(requested)!==JSON.stringify(filters())){notice('Выбор данных изменился. Повторите расчёт.');return;}summary=result;const s=summary;
    el('analysis-recommendation').textContent=(s.warning||s.mean1==null)?'Нет совместимых парных измерений для рекомендации. '+s.warning:`По ${s.groups} точкам, ${s.paired} парам. Поправка = эталон − РНС. ${s.suggested_delay1==null?'Измерения другого этапа: итоговую задержку не рассчитываем.':''}`;
    el('analysis-delay-rows').innerHTML=[1,2].map(i=>`<tr><th>ЛП${i}</th><td>${escapeHTML(format(s.phase['delay'+i],false))}</td><td>${escapeHTML(format(s['mean'+i]))}</td><td>${escapeHTML(format(s['station_delay'+i],false))}</td><td>${escapeHTML(format(s['grid_rest'+i]))}</td></tr>`).join('');
    const stats=[['Измерений',s.count],['Пар с ЛП',s.paired],['Смещение на север, м',format(s.north)],['Смещение на восток, м',format(s.east)],['Курс ГНСС → РНС, °',format(s.bearing,false,3)],['За порогом '+format(s.threshold,false,3)+' м',s.outliers],['RMS ошибки, м',format(s.rms,false,3)],['95% ошибок, м',format(s.error95,false,3)],['R95 относительно среднего, м',format(s.r95,false,3)]];
    el('analysis-error-stats').innerHTML=stats.map(([k,v])=>`<dt>${escapeHTML(k)}</dt><dd>${escapeHTML(v)}</dd>`).join('');
    el('analysis-metrics').innerHTML=Object.entries(s.metrics).filter(([k])=>!['segment','phase','demo'].includes(k)).map(([k,m])=>`<tr><td>${escapeHTML(labels[k]||k)}</td>${['mean','median','sigma','min','max'].map(key=>`<td>${escapeHTML(value(k,m[key]))}</td>`).join('')}</tr>`).join('');
    const points=s.cloud,radius=Math.max(5,...points.map(p=>Math.hypot(p.x,p.y)));const dots=points.map(p=>`<circle cx="${150+p.x/radius*120}" cy="${150-p.y/radius*120}" r="2" class="sample-dot"><title>Измерение ${p.id}</title></circle>`).join('');
    el('analysis-cloud').innerHTML=`<svg viewBox="0 0 300 300" aria-hidden="true"><circle class="radar-ring" cx="150" cy="150" r="120"/><path class="radar-axis" d="M20 150h260M150 20v260"/><text x="154" y="25">${format(radius,false,3)} м</text><text x="145" y="12">С</text><text x="284" y="154">В</text>${dots}</svg>`;
    selectionChanged();notice(`Рассчитано измерений: ${s.count}, пар: ${s.paired}.`);
  }
  function analysisTab(cloud){el('analysis-points-filter').open=false;el('analysis-table-panel').hidden=cloud;el('analysis-cloud-panel').hidden=!cloud;el('analysis-table-tab').setAttribute('aria-pressed',String(!cloud));el('analysis-cloud-tab').setAttribute('aria-pressed',String(cloud));}
  // A cell step is written the way it is read off a chart: whole degrees where it
  // divides into them, whole minutes otherwise.
  const step=d=>{if(d==null)return '—';const m=Math.round(d*60);return m%60?`${m}′`:`${m/60}°`;};
  // The size of a cell is a property of the whole layer, so it is written where the
  // layer is named - in the tab's own heading and on the chart's legend.
  function renderGridArea(){
    const size=`${step(gridWork?.lat_step)} × ${step(gridWork?.lon_step)}`;
    document.querySelector('#correction-show-grid').closest('label').lastChild.textContent=` Фон ${size}`;
    el('correction-show-grid').setAttribute('aria-label',`Фон сетки ${size}`);
    el('map-show-grid')?.setAttribute('aria-label',`Сетка ${size}`);
  }
  // The file chosen is the whole layer: which one, what it covers and which station
  // delays it was left over from, because a correction only holds against those.
  function gridControls(){
    const chosen=gridTables.some(t=>t.id===el('grid-table-select').value);
    el('grid-table-select').disabled=!!gridBusy;
    el('grid-table-import').disabled=!!gridBusy;
    el('grid-table-load').disabled=!!gridBusy||el('grid-table-select').value===(gridActive||'');
    el('grid-table-remove').disabled=!!gridBusy||!chosen;
    el('grid-table-export').disabled=!!gridBusy;
  }
  function renderGridTables(selectActive=false){
    const select=el('grid-table-select'),previous=select.value;
    const keep=!selectActive&&select.dataset.work===gridWork?.id&&select.dataset.active!==undefined&&previous!==select.dataset.active&&(previous===''||gridTables.some(t=>t.id===previous));
    const signature=JSON.stringify([gridWork?.id,gridTables,gridActive]);
    if(select.dataset.signature!==signature){
      select.dataset.signature=signature;
      select.innerHTML='<option value="">Без файла — квадраты текущего этапа</option>'
        +gridTables.map(t=>`<option data-interface-label="true" value="${escapeHTML(t.id)}">${t.id===gridActive?'Текущий · ':''}${escapeHTML(t.name)} · ${t.count} кв. · ${format(t.delay1,false,1)} / ${format(t.delay2,false,1)} мкс</option>`).join('');
    }
    select.value=keep?previous:gridActive||'';select.dataset.active=gridActive||'';select.dataset.work=gridWork?.id||'';gridControls();
  }
  async function loadGrid(selectActive=false){
    const revision=++gridRequest;gridReloadAt=Date.now();const data=await api('/api/grid');
    if(revision!==gridRequest||data.work.id!==state.project?.work?.id)return;
    if(gridWork&&(gridWork.id!==data.work.id||gridActive!==data.active))closeCell();
    gridWork=data.work;gridTables=data.tables||[];gridActive=data.active||null;
    renderGridArea();renderGridTables(selectActive);const table=gridTables.find(t=>t.id===gridActive),delays=data.model_delays;el('grid-delay-info').textContent=delays?'Задержки текущей РНС: '+delays.map(n=>format(n,false,1)).join(' / ')+' мкс.'+(table&&[table.delay1,table.delay2].some((n,i)=>Math.abs(n-delays[i])>1e-8)?' Файл несовместим: '+[table.delay1,table.delay2].map(n=>format(n,false,1)).join(' / ')+' мкс. Применение запрещено.':''):'';
    selectionChanged();await Promise.all([navigationUI.refreshGrid(),window.correctionsMap?.refresh(data)]);
  }
  async function editGrid(task){
    if(gridBusy)throw Error('Дождитесь завершения загрузки поправок.');gridBusy++;gridRequest++;closeCell();gridControls();
    try{await task();await loadGrid(true);}finally{gridBusy--;gridControls();}
  }
  async function chooseGridTable(active){await editGrid(async()=>{await api('/api/grid/tables',{active});});const table=gridTables.find(t=>t.id===gridActive);notice(table?`Поправки «${table.name}» на карте: квадратов ${table.count}.`:'Показаны квадраты текущего этапа без файла.');}
  function live(data){
    if(data.work&&state.project?.work&&data.work.id!==state.project.work.id&&!el('works-dialog').open&&!state.busy){notice('В другой вкладке открыт другой сценарий. Выберите сценарий для этого окна.',true);window.scenariosUI.show().catch(error=>notice(error.message,true));}
    if(data.logger)logger=data.logger;renderLogger();const m=data.measurement;
    for(const k of ['north','east','bearing','distance'])el('vector-'+k).textContent=m?format(m[k],['north','east'].includes(k),3):'—';
    el('rns-measurement-time').textContent=m?.lp1!=null?`UTC ${m.time_source||'РНС'} ${m.source_time}`:'UTC РНС —';
    el('correction-live-status').textContent=m?`Картографические поправки: ${m.correction_status||'выключены'}${m.cell?' · квадрат '+m.cell:''}`:'Поправки: нет свежего измерения';
    const applied=m?.correction_status==='Применена';el('corrected-measurement').hidden=!applied;
    if(applied){el('corrected-position').textContent=`${m.corrected_lat.toFixed(7)}°, ${m.corrected_lon.toFixed(7)}° · δЛП1 ${format(m.correction1)}; δЛП2 ${format(m.correction2)} мкс`;el('corrected-vector').textContent=m.gnss_lat==null?'ГНСС недоступен — сравнение с эталоном отсутствует.':`От ГНСС: север ${format(m.corrected_north)} м; восток ${format(m.corrected_east)} м; направление ${format(m.corrected_bearing,false,3)}°; расстояние ${format(m.corrected_distance,false,3)} м`;}
    el('rns-coordinate-mode').textContent=m?.rns_lat!=null&&m?.gnss_lat==null?(m.position_seed==='Координаты приёмника РНС'?'автономно · приёмник РНС':'автономно · район работы'):'опора ГНСС';
    if(m?.gnss_lat==null&&m?.rns_lat!=null){el('rns-lat').textContent=displayCoordinate(m.rns_lat,true);el('rns-lon').textContent=displayCoordinate(m.rns_lon,false);}
    const pair=(a,b,digits=3)=>a==null||b==null?'—':`${format(a,false,digits)} / ${format(b,false,digits)}`;
    window.correctionsMap?.live(data);if(currentView==='corrections'&&!gridBusy&&Date.now()-gridReloadAt>2500)loadGrid().catch(error=>el('grid-error').textContent=error.message);
  }
  async function view(name){currentView=name;try{if(name==='analysis')await loadRecordings();if(name==='corrections'){await loadGrid();await window.correctionsMap?.routes();window.correctionsMap?.resize();}}catch(error){notice(error.message,true);}}
  async function init(){
    await loadInfo();
    el('logger-form').addEventListener('submit',event=>{event.preventDefault();action(el('logger-start'),'logger-error',async()=>{logger=await api('/api/logger/start',{name:el('logger-name').value,point:el('logger-point').value,interval:Number(el('logger-interval').value)});renderLogger();});});
    bind('logger-pause',async()=>{logger=await api('/api/logger/'+(logger.status==='paused'?'resume':'pause'),{});renderLogger();},'logger-error');bind('logger-stop',async()=>{logger=await api('/api/logger/stop',{});renderLogger();await loadGrid();notice('Запись завершена. Файл доступен в анализе.');},'logger-error');
    bind('analysis-refresh',loadRecordings,'analysis-error');bind('analysis-calculate',calculate,'analysis-error');bind('analysis-prev',async()=>{page--;await loadRows();},'analysis-error');bind('analysis-next',async()=>{page++;await loadRows();},'analysis-error');
    el('analysis-recording').addEventListener('change',()=>action(null,'analysis-error',async()=>{selected.clear();page=0;await loadRows();}));for(const id of ['analysis-start','analysis-end'])el(id).addEventListener('change',()=>action(null,'analysis-error',async()=>{page=0;await loadRows();}));
    el('analysis-points-options').addEventListener('change',event=>{if(event.target.type!=='checkbox')return;event.target.checked?pointFilter.add(event.target.value):pointFilter.delete(event.target.value);el('analysis-points-filter').querySelector('summary').textContent=pointFilter.size?`Точки: ${pointFilter.size}`:'Точки: все';page=0;action(null,'analysis-error',loadRows);});
    el('analysis-points-filter').addEventListener('keydown',event=>{if(event.key==='Escape'){el('analysis-points-filter').open=false;el('analysis-points-filter').querySelector('summary').focus();}});
    el('analysis-body').addEventListener('change',event=>{const key=Number(event.target.dataset.row);if(!key)return;event.target.checked?selected.add(key):selected.delete(key);el('analysis-scope').value='selected';selectionChanged();});
    bind('analysis-select-page',()=>{rows.forEach(r=>selected.add(r.id));el('analysis-scope').value='selected';el('analysis-body').querySelectorAll('input').forEach(c=>c.checked=true);selectionChanged();});bind('analysis-clear-selection',()=>{selected.clear();el('analysis-body').querySelectorAll('input').forEach(c=>c.checked=false);selectionChanged();});el('analysis-scope').addEventListener('change',selectionChanged);
    el('analysis-table-tab').addEventListener('click',()=>analysisTab(false));el('analysis-cloud-tab').addEventListener('click',()=>analysisTab(true));
    bind('phase-open',async()=>{await loadInfo();const p=info.phases.at(-1);// The station takes tenths, so the dialog offers the rounded value and declares
      // as removed exactly what the dial moved by.
      el('phase-delay1').value=summary?.station_delay1??p.delay1;el('phase-delay2').value=summary?.station_delay2??p.delay2;
      el('phase-common1').value=summary?.station_delay1==null?0:Number((summary.station_delay1-p.delay1).toFixed(4));
      el('phase-common2').value=summary?.station_delay2==null?0:Number((summary.station_delay2-p.delay2).toFixed(4));el('phase-error').textContent='';el('phase-dialog').showModal();});
    el('phase-form').addEventListener('submit',event=>{event.preventDefault();action(el('phase-save'),'phase-error',async()=>{await api('/api/phase',{name:el('phase-name').value,delay1:numeric('phase-delay1','phase-error'),delay2:numeric('phase-delay2','phase-error'),common1:numeric('phase-common1','phase-error'),common2:numeric('phase-common2','phase-error')});el('phase-dialog').close();await loadInfo();notice('Введённые задержки сохранены как новый этап. Применение старого слоя выключено.');});});
    el('grid-table-select').addEventListener('change',gridControls);
    el('grid-table-load').addEventListener('click',()=>action(null,'grid-error',()=>chooseGridTable(el('grid-table-select').value)));
    bind('grid-table-export',async()=>{const result=await api('/api/grid/export',{effective:true});const blob=new Blob([result.content],{type:'application/vnd.ms-excel;charset=utf-8'}),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=result.name.replace(/[\\/:*?"<>|]/g,'_')+'.xls';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);},'grid-error');
    el('grid-table-import').addEventListener('change',()=>{const input=el('grid-table-import'),file=input.files[0];input.value='';if(!file)return;action(null,'grid-error',async()=>{
      if(file.size>8*1024*1024)throw new Error('Выберите файл поправок размером до 8 МБ.');
      const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
      for(let i=0;i<bytes.length;i+=32768)binary+=String.fromCharCode(...bytes.subarray(i,i+32768));
      let result;await editGrid(async()=>{result=await api('/api/grid/import',{name:file.name.replace(/\.[^.]+$/,''),file:file.name,content:btoa(binary)});});const table=gridTables.find(t=>t.id===gridActive);
      notice(`Файл поправок ${result.replaced?'обновлён':'загружен'}: квадратов ${table?.count??0}.`);});});
    el('grid-table-remove').addEventListener('click',()=>action(null,'grid-error',async()=>{const table=gridTables.find(t=>t.id===el('grid-table-select').value);if(!table)return;await editGrid(()=>api('/api/grid/remove',{id:table.id}));notice(`Файл поправок «${table.name}» удалён.`);}));
    await window.correctionsMap?.init();
  }
  let cellDraft=null,cellRequest=0;
  function closeCell(){cellRequest++;cellDraft=null;el('grid-cell-panel').hidden=true;document.querySelector('.corrections-layout').classList.remove('editing-cell');window.correctionsMap?.resize();}
  async function showCell(key,position){const revision=++cellRequest;try{const data=await api('/api/grid/cell',key?{cell:key}:{...position,map_coordinates:true});if(revision!==cellRequest)return;cellDraft=data;el('grid-cell-title').textContent=data.cell;const points=data.bounds_sk42,south=Math.min(...points.map(p=>p[0])),north=Math.max(...points.map(p=>p[0])),west=Math.min(...points.map(p=>p[1])),east=Math.max(...points.map(p=>p[1]));el('grid-cell-bounds').textContent='Границы СК-42: '+south.toFixed(4)+'°–'+north.toFixed(4)+'°N; '+west.toFixed(4)+'°–'+east.toFixed(4)+'°E.';for(const lp of [1,2]){const field='lp'+lp;el('grid-cell-'+field).value=data.values[field]==null?'':String(data.values[field]).replace('.',',');el('grid-cell-'+field).removeAttribute('aria-invalid');const origin=data.provenance[field],text=[origin.text,origin.confirmation,...(origin.sources||[]).map(p=>p.cell+': '+format(p.value,true,2)+' мкс'+(p.distance_km!=null?', '+p.distance_km+' км':''))].filter(Boolean).join('\n');el('grid-cell-origin'+lp).title=text;el('grid-cell-origin'+lp).setAttribute('aria-description',text);}el('grid-cell-reliable').checked=data.reliable;el('grid-cell-error').textContent='';el('grid-cell-panel').hidden=false;document.querySelector('.corrections-layout').classList.add('editing-cell');window.correctionsMap?.resize();el('grid-cell-lp1').focus();}catch(error){el('grid-error').textContent=error.message;}}
  el('grid-cell-close').onclick=closeCell;
  el('grid-cell-form').addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();closeCell();}});
  el('grid-cell-form').addEventListener('submit',e=>{e.preventDefault();if(!cellDraft)return;action(el('grid-cell-save'),'grid-cell-error',async()=>{const values={};for(const field of ['lp1','lp2']){const input=el('grid-cell-'+field),text=input.value.trim();input.removeAttribute('aria-invalid');if(text&&!Number.isFinite(Number(text.replace(',','.')))){input.setAttribute('aria-invalid','true');input.focus();throw Error('Введите числовую поправку '+field.toUpperCase()+'.');}values[field]=text?Number(text.replace(',','.')):null;}el('grid-cell-close').disabled=true;try{await api('/api/grid/cell/save',{...cellDraft,...values,reliable:el('grid-cell-reliable').checked});closeCell();await loadGrid();notice('Поправки квадрата сохранены в сценарии.');}finally{el('grid-cell-close').disabled=false;}});});
  return {init,live,opened,closed,view,filters,loadGrid,showCell,refresh:async()=>{await loadInfo();await loadGrid();}};
})();
