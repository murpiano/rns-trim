'use strict';
window.workflowUI=(()=>{
  let info=null,logger={status:'stopped'},selected=new Set(),pointFilter=new Set(),rows=[],page=0,total=0,summary=null,currentView='map',grid=[],areaDirty=false,pickedCell=null,gridWork=null,gridPhase=null,gridCurrentCell=null,gridReloadAt=0,requestVersion=0;
  const labels={crs:'Система координат',datum_operation:'Переход датума',gnss_raw_lat:'Исх. широта ГНСС, °',gnss_raw_lon:'Исх. долгота ГНСС, °',gnss_input_datum:'Система ГНСС',receiver_raw_lat:'Исх. широта РНС, °',receiver_raw_lon:'Исх. долгота РНС, °',rns_input_datum:'Система РНС',receiver_cog:'COG от приёмника РНС, °',receiver_sog:'SOG от приёмника РНС, уз',receiver_lat:'Широта от приёмника РНС, °',receiver_lon:'Долгота от приёмника РНС, °',position_seed:'Опора решения РНС',time_source:'Источник времени',utc:'Дата и время UTC',source_time:'Время источника UTC',segment:'Сегмент',point:'Измерительная точка',phase:'Этап',demo:'Демо',gnss_lat:'ГНСС широта СК-42, °',gnss_lon:'ГНСС долгота СК-42, °',rns_lat:'РНС широта СК-42, °',rns_lon:'РНС долгота СК-42, °',ref1:'Эталон ЛП1, мкс',ref2:'Эталон ЛП2, мкс',lp1:'РНС ЛП1, мкс',lp2:'РНС ЛП2, мкс',delta1:'Δ ЛП1, мкс',delta2:'Δ ЛП2, мкс',north:'На север, м',east:'На восток, м',bearing:'Направление ошибки, °',distance:'Расстояние, м',cog:'COG, °',sog:'SOG, уз',cell:'Квадрат',correction1:'δ ЛП1, мкс',correction2:'δ ЛП2, мкс',corrected_lp1:'Испр. ЛП1, мкс',corrected_lp2:'Испр. ЛП2, мкс',corrected_lat:'Испр. широта, °',corrected_lon:'Испр. долгота, °',corrected_north:'Испр. север, м',corrected_east:'Испр. восток, м',corrected_bearing:'Испр. направление, °',corrected_distance:'Испр. расстояние, м',correction_status:'Применение поправки',grid_version:'Версия поправки',model_version:'Версия модели'};
  const columns=['utc','point','gnss_lat','gnss_lon','lp1','lp2','rns_lat','rns_lon','bearing','distance'];
  labels.bearing='Курс ГНСС → РНС, °';
  const el=id=>document.getElementById(id);
  const needsApproval=cell=>cell.proposal&&!cell.proposal.pending&&(!cell.approved||cell.proposal.created>cell.approved.approved_at);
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
    selected.clear();pointFilter.clear();page=0;total=0;rows=[];summary=null;info=null;logger={status:'stopped'};grid=[];gridCurrentCell=null;gridReloadAt=0;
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
  function selectionChanged(){el('analysis-selection-count').textContent=`Выделено: ${selected.size}`;el('grid-selection').textContent=el('analysis-scope').value==='selected'?`Выделено измерений: ${selected.size}. Учитываются фильтры анализа.`:'Все строки выбранных файлов с учётом фильтров анализа.';}
  async function calculate(){
    const requested=filters(),result=await api('/api/analysis',requested);if(JSON.stringify(requested)!==JSON.stringify(filters())){notice('Выбор данных изменился. Повторите расчёт.');return;}summary=result;const s=summary;
    el('analysis-recommendation').textContent=(s.warning||s.mean1==null)?'Нет совместимых парных измерений для рекомендации. '+s.warning:`По ${s.groups} точкам, ${s.paired} парам. Поправка = эталон − РНС. ${s.suggested_delay1==null?'Измерения другого этапа: итоговую задержку не рассчитываем.':''}`;
    el('analysis-delay-rows').innerHTML=[1,2].map(i=>`<tr><th>ЛП${i}</th><td>${escapeHTML(format(s.phase['delay'+i],false))}</td><td>${escapeHTML(format(s['mean'+i]))}</td><td>${escapeHTML(format(s['station_delay'+i],false))}</td><td>${escapeHTML(format(s['grid_rest'+i]))}</td></tr>`).join('');
    el('grid-common1').value=s.mean1??0;el('grid-common2').value=s.mean2??0;
    const stats=[['Измерений',s.count],['Пар с ЛП',s.paired],['Смещение на север, м',format(s.north)],['Смещение на восток, м',format(s.east)],['Курс ГНСС → РНС, °',format(s.bearing,false,3)],['За порогом '+format(s.threshold,false,3)+' м',s.outliers],['RMS ошибки, м',format(s.rms,false,3)],['95% ошибок, м',format(s.error95,false,3)],['R95 относительно среднего, м',format(s.r95,false,3)]];
    el('analysis-error-stats').innerHTML=stats.map(([k,v])=>`<dt>${escapeHTML(k)}</dt><dd>${escapeHTML(v)}</dd>`).join('');
    el('analysis-metrics').innerHTML=Object.entries(s.metrics).filter(([k])=>!['segment','phase','demo'].includes(k)).map(([k,m])=>`<tr><td>${escapeHTML(labels[k]||k)}</td>${['mean','median','sigma','min','max'].map(key=>`<td>${escapeHTML(value(k,m[key]))}</td>`).join('')}</tr>`).join('');
    const points=s.cloud,radius=Math.max(5,...points.map(p=>Math.hypot(p.x,p.y)));const dots=points.map(p=>`<circle cx="${150+p.x/radius*120}" cy="${150-p.y/radius*120}" r="2" class="sample-dot"><title>Измерение ${p.id}</title></circle>`).join('');
    el('analysis-cloud').innerHTML=`<svg viewBox="0 0 300 300" aria-hidden="true"><circle class="radar-ring" cx="150" cy="150" r="120"/><path class="radar-axis" d="M20 150h260M150 20v260"/><text x="154" y="25">${format(radius,false,3)} м</text><text x="145" y="12">С</text><text x="284" y="154">В</text>${dots}</svg>`;
    selectionChanged();notice(`Рассчитано измерений: ${s.count}, пар: ${s.paired}.`);
  }
  function analysisTab(cloud){el('analysis-points-filter').open=false;el('analysis-table-panel').hidden=cloud;el('analysis-cloud-panel').hidden=!cloud;el('analysis-table-tab').setAttribute('aria-pressed',String(!cloud));el('analysis-cloud-tab').setAttribute('aria-pressed',String(cloud));}
  const km=m=>m==null?'—':String(Number((m/1000).toFixed(3)));
  // A cell step is written the way it is read off a chart: whole degrees where it
  // divides into them, whole minutes otherwise.
  const step=d=>{if(d==null)return '—';const m=Math.round(d*60);return m%60?`${m}′`:`${m/60}°`;};
  function renderGridArea(){
    const lat=gridWork?.lat_step,lon=gridWork?.lon_step,radius=gridWork?.radius;
    const size=`${step(lat)} × ${step(lon)}`;
    el('grid-title').textContent=`Поправки ${size}`;
    document.querySelector('#correction-show-grid').closest('label').lastChild.textContent=` Сетка ${size}`;
    el('correction-show-grid').setAttribute('aria-label',`Сетка ${size}`);
    el('map-show-grid')?.setAttribute('aria-label',`Сетка ${size}`);
    if(areaDirty||document.activeElement?.closest('#grid-area-form'))return;
    el('grid-lat-step').value=lat==null?'':Math.round(lat*60);
    el('grid-lon-step').value=lon==null?'':Math.round(lon*60);
    el('grid-radius').value=km(radius);
    el('grid-centre-lat').value=gridWork?.lat??'';el('grid-centre-lon').value=gridWork?.lon??'';
  }
  function renderGridPhases(){
    const phases=info?.phases||[];
    el('grid-phase-rows').innerHTML=phases.length?phases.map(p=>{
      const origin=p.grid_origin||{},current=p.id===gridPhase?.id;
      return `<tr${current?' class="current-phase"':''}><td>${p.id}${current?' · текущий':''}</td><td>${escapeHTML(p.name)}</td><td>${format(p.delay1,false)} / ${format(p.delay2,false)}</td><td>${format(p.common1)} / ${format(p.common2)}</td><td>${origin.lat_step?escapeHTML(`${step(origin.lat_step)} × ${step(origin.lon_step)}`):'—'}</td><td>${current?grid.length:'—'}</td><td>${escapeHTML(p.created)}</td></tr>`;
    }).join(''):'<tr><td colspan="7" class="empty-table">Этапов нет.</td></tr>';
  }
  // What to dial into the receiver here and now: the delay of the current phase plus the
  // approved residual of the square the ship is in. The station route is the alternative,
  // never an addition - applying both would double the correction.
  function renderGridEntry(measurement){
    const phase=gridPhase;
    if(!phase){el('grid-entry-rows').innerHTML='';el('grid-entry-when').textContent='Сценарий не выбран.';el('grid-entry-note').textContent='';return;}
    // The ship's own square wins; without a live fix the square picked on the chart is shown.
    const key=measurement?.cell||gridCurrentCell||pickedCell;
    const source=measurement?.cell||gridCurrentCell?'судно':pickedCell?'выбран на карте':null;
    const found=grid.find(c=>c.cell===key),cell=found?.approved?found:null;
    el('grid-entry-when').textContent=cell
      ?`Этап ${phase.id} · квадрат ${cell.cell} (${source}) · утверждён ${cell.approved.approved_at} · ${cell.approved.count} пар`
      :key?`Этап ${phase.id} · квадрат ${key} (${source})${found?' подготовлен, но не утверждён':' не измерен'} — поправки нет.`
      :`Этап ${phase.id} · квадрат не выбран: нет свежего измерения, укажите точку на карте.`;
    el('grid-entry-rows').innerHTML=[1,2].map(i=>{
      const delay=phase['delay'+i],correction=cell?.approved?.['lp'+i];
      const sigma=cell?.approved?.['sigma'+i];
      return `<tr><th>ЛП${i}</th><td>${format(delay,false)}</td><td>${correction==null?'—':format(correction)+(sigma==null?'':' ± '+format(sigma))}</td><td>${correction==null?'—':`<strong>${format(delay+correction,false)}</strong>`}</td></tr>`;
    }).join('');
    el('grid-entry-note').textContent=cell
      ?'Это путь через прибор: кодовая задержка в модели приёмника. Если ту же поправку вводят на станции, её там вычитают, а в приборе не меняют — применить оба нельзя, ошибка удвоится.'
      :'';
  }
  async function loadGrid(){
    gridReloadAt=Date.now();const data=await api('/api/grid');grid=data.cells;gridWork=data.work;gridPhase=data.phase;gridCurrentCell=data.options.current_cell;el('grid-position-source').value=data.options.position_source;const mode=data.options.mode||'off';document.querySelector(`input[name="grid-mode"][value="${mode}"]`).checked=true;el('grid-corrected-row').hidden=mode!=='apply';el('grid-phase').textContent=`Этап ${data.phase.id} · ${data.phase.name}${data.options.status?' · '+data.options.status:''}`;
    renderGridArea();renderGridPhases();renderGridEntry(state.live?.measurement);
    el('grid-cell-count').textContent=grid.length;el('grid-body').innerHTML=grid.length?grid.map(c=>{const v=c.approved||c.proposal||{};return `<tr><td>${escapeHTML(c.cell)}${c.proposal?.pending?' · запись':''}${needsApproval(c)?' · кандидат':''}</td><td>${c.proposal?.count||0}</td><td class="grid-lp1">${format(v.lp1)}</td><td class="grid-lp2">${format(v.lp2)}</td></tr>`;}).join(''):'<tr><td colspan="4" class="empty-table">Измеренных квадратов нет.</td></tr>';el('grid-approve-all').disabled=!grid.some(needsApproval)||mode==='calculate';
    selectionChanged();await navigationUI.refreshGrid();await window.correctionsMap?.refresh(data);
  }
  async function setGridMode(){const mode=document.querySelector('input[name="grid-mode"]:checked').value;try{await api('/api/grid/mode',{mode,position_source:el('grid-position-source').value});notice(mode==='calculate'?'Идёт запись и расчёт поправок по квадратам.':mode==='apply'?'Утверждённые поправки применяются к РНС.':'Расчёт и применение выключены.');}finally{await loadGrid();}}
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
    el('grid-gnss-position').textContent=pair(m?.gnss_lat,m?.gnss_lon,7);el('grid-reference-lp').textContent=pair(m?.ref1,m?.ref2);el('grid-rns-lp').textContent=pair(m?.lp1,m?.lp2);el('grid-rns-position').textContent=pair(m?.rns_lat,m?.rns_lon,7);el('grid-corrected-position').textContent=pair(m?.corrected_lat,m?.corrected_lon,7);const pending=grid.find(c=>c.cell===gridCurrentCell);el('grid-current-values').textContent=pending?.proposal?.pending?`${gridCurrentCell} · ${pair(pending.proposal.lp1,pending.proposal.lp2)} · ${pending.proposal.count} пар`:m?.cell?`${m.cell} · ${pair(m.correction1,m.correction2)}`:'—';renderGridEntry(m);window.correctionsMap?.live(data);if(currentView==='corrections'&&Date.now()-gridReloadAt>2500)loadGrid().catch(error=>el('grid-error').textContent=error.message);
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
    bind('grid-refresh',loadGrid,'grid-error');
    for(const id of ['grid-lat-step','grid-lon-step','grid-radius','grid-centre-lat','grid-centre-lon'])el(id).addEventListener('input',()=>{areaDirty=true;});
    bind('grid-area-fit',async()=>{
      const fit=await api('/api/grid/fit',{});
      areaDirty=true;el('grid-centre-lat').value=fit.lat;el('grid-centre-lon').value=fit.lon;el('grid-radius').value=km(fit.radius);
      notice(`Район подобран по ${fit.points} записям: самая дальняя точка в ${(fit.span/1000).toFixed(1)} км от центра. Проверьте шаг квадрата и сохраните.`);
    },'grid-error');
    el('grid-area-form').addEventListener('submit',event=>{event.preventDefault();action(el('grid-area-save'),'grid-error',async()=>{
      const metres=(id,name)=>{const v=Number(String(el(id).value).replace(',','.'));if(!Number.isFinite(v)||v<=0)throw new Error(name+': укажите число километров больше нуля.');return Math.round(v*1000);};
      // A cell is named by whole minutes, so the step is entered in whole minutes.
      const minutes=(id,name)=>{const v=Number(String(el(id).value).replace(',','.'));if(!Number.isInteger(v)||v<=0)throw new Error(name+': укажите целое число минут больше нуля.');return v/60;};
      await api('/api/work/centre',{lat:numeric('grid-centre-lat','grid-error'),lon:numeric('grid-centre-lon','grid-error'),lat_step:minutes('grid-lat-step','Квадрат по широте'),lon_step:minutes('grid-lon-step','Квадрат по долготе'),radius:metres('grid-radius','Радиус района')});
      areaDirty=false;await refreshProject();await loadInfo();await navigationUI.workChanged(info.work);await loadGrid();
      notice(`Район сетки сохранён: квадрат ${el('grid-lat-step').value}′ на ${el('grid-lon-step').value}′, радиус ${el('grid-radius').value} км.`);});});el('grid-build-form').addEventListener('submit',event=>{event.preventDefault();action(el('grid-build'),'grid-error',async()=>{const r=await api('/api/grid/build',{...filters(),baseline:el('grid-baseline').value,common1:numeric('grid-common1','grid-error'),common2:numeric('grid-common2','grid-error'),threshold:el('grid-threshold').value.trim()});await loadGrid();const f=r.folding,lane=f.lane1||f.lane2?` Норма района ЛП1 / ЛП2: ${format(f.norm1)} / ${format(f.norm2)} мкс; возвращено на дорожку строк: ${f.folded1} / ${f.folded2}.`:'';notice(`Подготовлено квадратов: ${r.cells.length}.${r.outside?' Вне района: '+r.outside+'.':''}${lane}${f.dropped1||f.dropped2?` Отброшено по порогу: ${f.dropped1} / ${f.dropped2}.`:''} Проверьте кандидаты перед применением.`);});});
    bind('grid-approve-all',async()=>{const cells=grid.filter(needsApproval).map(c=>c.cell);if(!cells.length)return;await api('/api/grid/approve',{cells,approve:true});await loadGrid();notice(`Утверждено квадратов: ${cells.length}.`);},'grid-error');
    document.querySelectorAll('input[name="grid-mode"]').forEach(input=>input.addEventListener('change',()=>action(null,'grid-error',setGridMode)));el('grid-position-source').addEventListener('change',()=>action(null,'grid-error',setGridMode));
    await window.correctionsMap?.init();
  }
  function showCell(key,position){pickedCell=key||null;if(position)el('grid-picked').textContent=key?`Точка ${format(position.lat,false,7)}°, ${format(position.lon,false,7)}° · квадрат ${key}`:'Точка вне района сетки.';renderGridEntry(state.live?.measurement);}
  return {init,live,opened,closed,view,filters,loadGrid,showCell,refresh:async()=>{await loadInfo();await loadGrid();}};
})();
