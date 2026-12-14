'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function load(language='en'){
 const root={dataset:{},style:{}},document={documentElement:root,readyState:'loading',addEventListener(){},querySelectorAll:()=>[],createTreeWalker:()=>({nextNode:()=>false})};
 const window={dispatchEvent(){}};window.parent=window;
 vm.runInNewContext(fs.readFileSync('web/preferences.js','utf8'),{window,document,localStorage:{getItem:()=>JSON.stringify({language}),setItem(){}},NodeFilter:{SHOW_ELEMENT:1,SHOW_TEXT:4},CustomEvent:class{}});
 return window.InterfacePreferences;
}
test('English translates analysis labels, generated instrument columns and calculator prompts',()=>{
 const p=load();for(const source of ['Выберите трек.','Средняя Δ ЛП1, мкс','СКП общее, м','Demo RNS 2 · смещение по широте, м','Demo RNS ЛП1, мкс','Вставить координаты судна','Расчёт в месте судна','Погрешность прибора, мкс','Показывать название трека Baltic на карте','Базовые задержки ЛП1 / ЛП2: 10 / 10 мкс'])assert(!/[А-Яа-яЁё]/.test(p.t(source)),source);
 assert.equal(p.t('Demo RNS 2 · Δ ЛП1, мкс'),'Demo RNS 2 · Δ LOP1, µs');
 assert.equal(p.t('Мой маршрут · 5 точек'),'Мой маршрут · 5 points');
 assert.equal(p.t('Балтийский маршрут'),'Балтийский маршрут');
});
test('language switching restores source strings and preserves user names',()=>{
 const p=load('ru');assert.equal(p.t('Выберите трек'),'Выберите трек');
 p.apply({language:'en',theme:'light'});assert.equal(p.t('Выберите трек'),'Select a track');
 p.apply({language:'ru',theme:'light'});assert.equal(p.t('Выберите трек'),'Выберите трек');
});
