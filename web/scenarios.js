'use strict';
/* Диспетчер сценариев: выбор при запуске, создание, порядок, удаление и обмен файлами. */
window.scenariosUI=(()=>{
  const el=id=>document.getElementById(id),SESSION='rns.scenario';
  let overview={works:[],deleted:[],current:null,recent:null},selected='',deletedSelected='',busy=false,started=null;
  const session={get(){try{return sessionStorage.getItem(SESSION);}catch{return null;}},set(id){try{sessionStorage.setItem(SESSION,id);}catch{}}};
  const chosen=()=>!!overview.current&&overview.current.id===state.project?.work?.id;
  const find=id=>overview.works.find(work=>work.id===id);
  const portableKey=key=>/^(rns\.instrument\.|rns\.connection$|rns\.emulator\.|rns\.shortcuts$|map-|route-|point-|settings-)/.test(key);
  function settingsSnapshot(id){
    const values={};
    try{for(let index=0;index<localStorage.length;index++){
      const key=localStorage.key(index);
      if(portableKey(key)&&!key.startsWith('rns.emulator.route.'))values[key]=localStorage.getItem(key);
    }
    const route=localStorage.getItem('rns.emulator.route.'+id);if(route!==null)values['rns.emulator.route']=route;
    }catch{}return values;
  }
  async function saveSettings(id){await api('/api/works/client-settings',{id,settings:settingsSnapshot(id)});}
  async function restoreSettings(id){
    const {settings}=await api('/api/works/client-settings?id='+encodeURIComponent(id));
    if(!Object.keys(settings).length)return false;
    try{for(const key of Object.keys(localStorage))if(portableKey(key)&&!key.startsWith('rns.emulator.route.'))localStorage.removeItem(key);}catch{}
    for(const [key,value] of Object.entries(settings)){
      const target=key==='rns.emulator.route'?'rns.emulator.route.'+id:key;
      if(target==='rns.emulator.route.'+id||portableKey(target))preferences.set(target,value);
    }
    return true;
  }
  const label=(text,className='')=>{const span=document.createElement('span');span.textContent=text;span.title=text;span.className=className;return span;};
  function date(value){const time=new Date(value||NaN);return Number.isNaN(time.getTime())?'—':time.toLocaleString(window.InterfacePreferences?.locale||'en-GB',{day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}).replace(',','');}
  function status(id,text,failed=false){el(id).textContent=text;el(id).classList.toggle('success',!!text&&!failed);}
  async function run(button,statusId,fn){
    if(busy)return;
    const focused=document.activeElement;busy=true;status(statusId,'');button?.setAttribute('aria-busy','true');controls();
    try{await fn();}catch(error){status(statusId,error.name==='TimeoutError'?'Служба измерений не отвечает. Повторите действие.':error.message,true);}
    finally{busy=false;button?.removeAttribute('aria-busy');controls();if(['BODY','DIALOG'].includes(document.activeElement?.tagName)&&focused?.isConnected)focused.focus();}
  }
  function controls(){
    const work=find(selected);
    for(const id of ['scenario-choose','scenario-edit','scenario-duplicate','scenario-delete','scenario-export'])el(id).disabled=busy||!work;
    for(const id of ['scenario-create','scenario-demo','scenario-import','scenario-show-deleted','scenario-exit','scenario-create-save','scenario-create-close','scenario-create-cancel','scenario-deleted-close','works-close'])el(id).disabled=busy;
    el('scenario-restore').disabled=busy||!overview.deleted.some(item=>item.id===deletedSelected);
    el('works-close').hidden=!chosen();el('works-dialog').setAttribute('closedby',chosen()&&!busy?'closerequest':'none');
  }
  function selectRow(list,id){for(const row of list.querySelectorAll('.route-table-row')){const active=row.dataset.scenario===id;row.classList.toggle('active',active);row.setAttribute('aria-selected',String(active));}controls();}
  function tableRow(list,id,choose){
    const row=document.createElement('div');row.className='route-table-row';row.dataset.scenario=id;row.tabIndex=0;row.setAttribute('role','option');
    row.addEventListener('click',()=>choose(id));
    row.addEventListener('keydown',event=>{
      if(event.target!==row)return;
      if(event.key==='Enter'||event.key===' '){event.preventDefault();row.click();}
      else if(!event.altKey&&(event.key==='ArrowUp'||event.key==='ArrowDown')){event.preventDefault();const next=event.key==='ArrowUp'?row.previousElementSibling:row.nextElementSibling;if(next?.dataset.scenario){next.focus();next.click();}}
    });
    list.append(row);return row;
  }
  function empty(list,text){const p=document.createElement('p');p.className='manager-empty';p.textContent=text;list.append(p);}
  function apply(value){overview=value;if(!find(selected))selected='';if(!overview.deleted.some(item=>item.id===deletedSelected))deletedSelected='';render();}
  function render(){
    const list=el('scenario-list');list.replaceChildren();
    overview.works.forEach((work,index)=>{
      const row=tableRow(list,work.id,id=>{selected=id;selectRow(list,id);});
      const handle=document.createElement('button');handle.type='button';handle.className='route-manager-handle';handle.draggable=true;handle.tabIndex=-1;handle.innerHTML='<svg viewBox="0 0 12 20" fill="currentColor" aria-hidden="true"><circle cx="3.5" cy="3.5" r="1.5"/><circle cx="8.5" cy="3.5" r="1.5"/><circle cx="3.5" cy="10" r="1.5"/><circle cx="8.5" cy="10" r="1.5"/><circle cx="3.5" cy="16.5" r="1.5"/><circle cx="8.5" cy="16.5" r="1.5"/></svg>';handle.title='Переместить сценарий';handle.setAttribute('aria-label',`Переместить сценарий ${work.name}. Alt+стрелки — изменить порядок`);
      const stateText=work.id===overview.current?.id?'Текущий':work.id===overview.recent?'Недавний':'';
      row.append(handle,label(String(index+1)),label(work.name,'route-name-cell'),label(date(work.created)),label(stateText));
      handle.addEventListener('dragstart',event=>{if(busy){event.preventDefault();return;}row.classList.add('dragging');event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/plain',work.id);});
      handle.addEventListener('dragend',()=>{if(row.classList.contains('dragging'))render();});
      row.addEventListener('dragover',event=>{const source=list.querySelector('.dragging');if(!source)return;event.preventDefault();if(source===row)return;const box=row.getBoundingClientRect();list.insertBefore(source,event.clientY<box.top+box.height/2?row:row.nextSibling);});
      row.addEventListener('drop',event=>{const source=list.querySelector('.dragging');if(!source)return;event.preventDefault();source.classList.remove('dragging');saveOrder([...list.querySelectorAll('[data-scenario]')].map(item=>item.dataset.scenario));});
      row.addEventListener('keydown',event=>{
        if(!event.altKey||!['ArrowUp','ArrowDown'].includes(event.key))return;
        event.preventDefault();const ids=overview.works.map(item=>item.id),target=index+(event.key==='ArrowUp'?-1:1);
        if(target<0||target>=ids.length)return;
        [ids[index],ids[target]]=[ids[target],ids[index]];saveOrder(ids,work.id);
      });
      row.addEventListener('dblclick',event=>{if(event.target.closest('.route-manager-handle'))return;selected=work.id;selectRow(list,work.id);choose();});
    });
    if(!overview.works.length)empty(list,'Сценариев пока нет. Нажмите «Создать».');
    selectRow(list,selected);renderDeleted();
  }
  function renderDeleted(){
    const list=el('scenario-deleted-list');list.replaceChildren();
    for(const work of overview.deleted){const row=tableRow(list,work.id,id=>{deletedSelected=id;selectRow(list,id);});row.append(label(work.name,'route-name-cell'),label(date(work.deleted)));}
    if(!overview.deleted.length)empty(list,'Удалённых сценариев нет.');
    selectRow(list,deletedSelected);
  }
  function saveOrder(ids,focus=''){
    if(ids.every((id,index)=>id===overview.works[index]?.id)){render();return;}
    return run(null,'works-error',async()=>{try{apply(await api('/api/works/order',{ids}));}catch(error){render();throw error;}if(focus)el('scenario-list').querySelector(`[data-scenario="${focus}"]`)?.focus();});
  }
  function reveal(id){selected=id;render();const row=el('scenario-list').querySelector(`[data-scenario="${id}"]`);row?.scrollIntoView({block:'nearest'});row?.focus();}
  function openDialog(id){const dialog=el(id);dialog.hidden=false;if(!dialog.open)dialog.showModal();}
  async function show(){
    overview=await api('/api/works');status('works-error','');
    selected=chosen()?overview.current.id:'';deletedSelected='';render();openDialog('works-dialog');
    (el('scenario-list').querySelector('.active')||(overview.works.length?el('works-dialog'):el('scenario-create'))).focus();
  }
  function close(){el('works-dialog').close();}
  function choose(){
    const work=find(selected);if(!work)return;
    return run(el('scenario-choose'),'works-error',async()=>{
      if(chosen()&&work.id===overview.current.id){close();return;}
      if(chosen())await saveSettings(overview.current.id);
      let project;
      try{project=await api('/api/works/open',{id:work.id});}
      catch(error){apply(await api('/api/works'));throw error;}
      session.set(work.id);overview={...overview,current:project.work};
      if(await restoreSettings(work.id)){location.reload();return;}
      if(started){const finish=started;started=null;close();finish();return;}
      await window.workflowUI.opened(project);close();
    });
  }
  function create(){el('scenario-create-dialog').dataset.editing='';el('scenario-create-title').textContent='Создать сценарий';el('scenario-create-save').textContent='Создать';el('scenario-name').value='';el('scenario-description').value='';el('scenario-name').removeAttribute('aria-invalid');status('scenario-create-error','');openDialog('scenario-create-dialog');el('scenario-name').focus();}
  function submitCreate(event){
    event.preventDefault();const field=el('scenario-name'),name=field.value.trim();
    run(el('scenario-create-save'),'scenario-create-error',async()=>{
      field.removeAttribute('aria-invalid');
      if(!name){field.setAttribute('aria-invalid','true');field.focus();throw Error('Введите название сценария.');}
      let result;
      try{const id=el('scenario-create-dialog').dataset.editing;result=await api(id?'/api/works/update':'/api/works/create',{id,name,description:el('scenario-description').value});}catch(error){field.setAttribute('aria-invalid','true');field.focus();throw error;}
      el('scenario-create-dialog').close();apply(result);reveal(result.id);status('works-error',`Сценарий «${name}» создан.`);
    });
  }
  const duplicate=()=>run(el('scenario-duplicate'),'works-error',async()=>{if(chosen()&&selected===overview.current.id)await saveSettings(selected);const result=await api('/api/works/duplicate',{id:selected});apply(result);reveal(result.id);status('works-error',`Создана копия «${find(result.id).name}».`);});
  async function remove(){
    const work=find(selected);if(!work||busy)return;
    if(!await window.navigationUI.askConfirmation(`Удалить сценарий «${work.name}»? Его можно вернуть в списке «Показать удалённые».`))return;
    return run(el('scenario-delete'),'works-error',async()=>{const current=work.id===overview.current?.id;apply(await api('/api/works/archive',{id:work.id}));if(current){session.set('');await window.workflowUI.closed();}status('works-error',`Сценарий «${work.name}» удалён.`);(el('scenario-list').querySelector('.route-table-row')||el('scenario-create')).focus();});
  }
  async function failure(response){let message='';try{message=(await response.json()).error;}catch{}return Error(message||'Не удалось выполнить запрос. Повторите действие.');}
  const exportFile=()=>run(el('scenario-export'),'works-error',async()=>{
    const work=find(selected);if(chosen()&&work.id===overview.current.id)await saveSettings(work.id);
    const response=await fetch('/api/works/export?id='+encodeURIComponent(work.id),{signal:AbortSignal.timeout(1800000)});
    if(!response.ok)throw await failure(response);
    const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');a.href=url;a.download=(work.name.replace(/[\\/:*?"<>|]+/g,'_').trim()||'Сценарий')+'.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),60000);
    status('works-error',`Файл сценария «${work.name}» подготовлен.`);
  });
  function importFile(){
    const input=el('scenario-import-file'),file=input.files[0];input.value='';if(!file)return;
    run(el('scenario-import'),'works-error',async()=>{
      if(!file.size)throw Error('Файл сценария пуст.');
      if(file.size>2*1024*1024*1024)throw Error('Файл сценария должен быть не больше 2 ГБ.');
      const response=await fetch('/api/works/import?name='+encodeURIComponent(file.name.replace(/\.[^.]+$/,'').slice(0,80)),{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file,signal:AbortSignal.timeout(1800000)});
      if(!response.ok)throw await failure(response);
      const result=await response.json();apply(result);reveal(result.id);status('works-error',`Сценарий «${find(result.id).name}» импортирован.`);
    });
  }
  const showDeleted=()=>run(el('scenario-show-deleted'),'works-error',async()=>{const result=await api('/api/works');deletedSelected='';apply(result);status('scenario-deleted-status','');openDialog('scenario-deleted-dialog');(el('scenario-deleted-list').querySelector('.route-table-row')||el('scenario-deleted-close')).focus();});
  const restore=()=>run(el('scenario-restore'),'scenario-deleted-status',async()=>{const result=await api('/api/works/restore',{id:deletedSelected});selected=result.id;apply(result);status('scenario-deleted-status',`Сценарий «${find(result.id).name}» восстановлен.`);});
  const exit=()=>run(el('scenario-exit'),'works-error',async()=>{
    const response=await fetch('/api/app/exit',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',signal:AbortSignal.timeout(5000)});
    if(response.ok)return;
    window.close();throw Error('Закройте окно программы.');
  });
  function resizers(){
    const head=document.querySelector('.scenario-head'),table=head.closest('.manager-table'),defaults=[5,2,1.5],minimums=[90,100,75];
    const weights=(preferences.get('scenario-manager-weights')||'').split(',').map(Number),valid=weights.length===3&&weights.every(value=>Number.isFinite(value)&&value>.1),current=valid?weights:[...defaults];
    const applyWeights=()=>['name','date','state'].forEach((name,index)=>table.style.setProperty(`--scenario-${name}-weight`,current[index]+'fr'));
    [2,3].forEach((column,index)=>{
      const header=head.children[column],grip=document.createElement('span');header.classList.add('resizable-column');grip.className='column-resizer';grip.setAttribute('aria-hidden','true');header.append(grip);
      grip.addEventListener('pointerdown',event=>{
        event.preventDefault();event.stopPropagation();const start=event.clientX,a=head.children[column].getBoundingClientRect().width,b=head.children[column+1].getBoundingClientRect().width,pair=current[index]+current[index+1];grip.setPointerCapture(event.pointerId);
        const move=moveEvent=>{const delta=Math.max(minimums[index]-a,Math.min(b-minimums[index+1],moveEvent.clientX-start));current[index]=pair*(a+delta)/(a+b);current[index+1]=pair*(b-delta)/(a+b);applyWeights();};
        const end=()=>{grip.removeEventListener('pointermove',move);grip.removeEventListener('pointerup',end);grip.removeEventListener('pointercancel',end);preferences.set('scenario-manager-weights',current.join(','));};
        grip.addEventListener('pointermove',move);grip.addEventListener('pointerup',end);grip.addEventListener('pointercancel',end);
      });
    });
    applyWeights();
  }
  /* A click inside the window but outside rows and controls clears the selection; the backdrop and window dragging do not. */
  function clearOnOutsideClick(dialog,clear){
    let down=null;
    dialog.addEventListener('pointerdown',event=>{down={x:event.clientX,y:event.clientY};},true);
    dialog.addEventListener('click',event=>{
      const box=dialog.getBoundingClientRect(),start=down;down=null;
      if(busy||!start||event.target.closest('.route-table-row,button,input,.column-resizer,.window-resize-handle'))return;
      if(start.x<box.left||start.x>box.right||start.y<box.top||start.y>box.bottom||Math.hypot(event.clientX-start.x,event.clientY-start.y)>4)return;
      clear();
    });
  }
  function bind(){
    clearOnOutsideClick(el('works-dialog'),()=>{selected='';selectRow(el('scenario-list'),'');});
    clearOnOutsideClick(el('scenario-deleted-dialog'),()=>{deletedSelected='';selectRow(el('scenario-deleted-list'),'');});
    const dialog=el('works-dialog');resizers();
    el('scenario-demo').addEventListener('click',()=>run(el('scenario-demo'),'works-error',async()=>{const result=await api('/api/works/demo',{});apply(result);reveal(result.id);status('works-error','Демонстрационный сценарий готов.');}));
    el('scenario-create').addEventListener('click',create);el('scenario-edit').addEventListener('click',()=>{const work=find(selected);if(!work)return;el('scenario-create-dialog').dataset.editing=work.id;el('scenario-create-title').textContent='Параметры сценария';el('scenario-create-save').textContent='Сохранить';el('scenario-name').value=work.name;el('scenario-description').value=work.description||'';status('scenario-create-error','');openDialog('scenario-create-dialog');el('scenario-name').focus();});el('scenario-create-form').addEventListener('submit',submitCreate);
    for(const id of ['scenario-create-close','scenario-create-cancel'])el(id).addEventListener('click',()=>el('scenario-create-dialog').close());
    el('scenario-create-dialog').addEventListener('cancel',event=>{if(busy)event.preventDefault();});
    el('scenario-duplicate').addEventListener('click',duplicate);el('scenario-delete').addEventListener('click',remove);el('scenario-export').addEventListener('click',exportFile);
    el('scenario-import').addEventListener('click',()=>el('scenario-import-file').click());el('scenario-import-file').addEventListener('change',importFile);
    el('scenario-show-deleted').addEventListener('click',showDeleted);el('scenario-restore').addEventListener('click',restore);el('scenario-deleted-close').addEventListener('click',()=>el('scenario-deleted-dialog').close());
    el('scenario-choose').addEventListener('click',choose);el('scenario-exit').addEventListener('click',exit);
    el('works-close').addEventListener('click',close);
    // Without a scenario the window cannot be dismissed; with one, Esc works as in other windows.
    dialog.addEventListener('cancel',event=>{if(event.target===dialog&&(busy||!chosen()))event.preventDefault();});
    dialog.addEventListener('close',()=>{if(started||!overview.current)openDialog('works-dialog');});
    el('works-button').addEventListener('click',()=>action(el('works-button'),null,show));
  }
  /* Resolves once a scenario is open. After a page reload the same scenario continues without asking. */
  async function start(){
    bind();overview=await api('/api/works');
    if(overview.current&&session.get()===overview.current.id)return;
    const ready=new Promise(resolve=>started=resolve);await show();await ready;
  }
  return {start,show};
})();
